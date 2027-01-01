"""Cross-mode invariants for the common neutral skull and the neck band."""
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import patch
import sys
import numpy as np

engine = str(Path(__file__).resolve().parents[1]/'engine')
with patch.object(sys, 'path', [engine, *sys.path]):
    from runtime import BODY, HEAD, head_to_body
    from skull_mask import skull_weights
    from body_skull import _bridge, _register, fit_body


class PortraitEntryTest(TestCase):
    def test_legacy_worker_prefers_native_modules_and_preserves_job_argument(self):
        import shutil
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            native = root / 'native_head'
            native.mkdir()
            shutil.copyfile(Path(engine) / 'portrait.py', root / 'portrait.py')
            (root / 'combined.py').write_text('raise AssertionError("legacy import")', encoding='utf8')
            (native / 'combined.py').write_text('marker = "native"', encoding='utf8')
            (native / 'portrait.py').write_text(
                'import sys; from combined import marker; print(__name__, marker, sys.argv[1])',
                encoding='utf8')
            result = subprocess.run([sys.executable, '-B', str(root / 'portrait.py'), 'job path'],
                                    capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.strip(), '__main__ native job path')


class RegistrationTest(TestCase):
    def test_one_scale_and_proper_rotation(self):
        src = np.array([[1.,2.,3.],[0.,3.,4.],[7.,-1.,2.],[2.,4.,1.],[5.,6.,1.]])
        expected = np.array([[0.,1.,0.],[-1.,0.,0.],[0.,0.,1.]])
        dst = .91*src@expected+[2.,10.,12.]
        scale, rot, shift = _register(src, dst, np.arange(len(src)), np.ones(len(src)))
        np.testing.assert_allclose(rot, expected, atol=1.e-10)
        np.testing.assert_allclose(shift, [2.,10.,12.], atol=1.e-10)
        self.assertAlmostEqual(scale, .91)
        self.assertAlmostEqual(np.linalg.det(rot), 1.)
        dst[:, 0] *= -1
        _, rot, _ = _register(src, dst, np.arange(len(src)), np.ones(len(src)))
        self.assertAlmostEqual(np.linalg.det(rot), 1.)

    def test_invalid_scale_rejected(self):
        src = np.eye(3)
        with self.assertRaises(ValueError):
            _register(src, src*2., np.arange(len(src)), np.ones(len(src)))


@skipUnless(BODY.exists() and HEAD.exists(), 'requires local GNM v4')
class SharedSkullTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mapping = head_to_body()
        cls.skull = skull_weights(cls.mapping)
        with np.load(HEAD) as ref:
            cls.g = dict(zip(ref['vertex_group_names'],ref['vertex_groups']>.5))
            cls.tri = ref['triangles']
            cls.template = ref['template_vertex_positions']
        with np.load(BODY) as ref:
            cls.v = ref['template_vertex_positions']
        cls.body = cls.v[cls.mapping].astype(float)*1000.

    def test_incident_neck_is_fixed_and_facial_deformation_survives(self):
        native = self.body.copy()
        native[self.g['nose_region'],2] += .3
        native[self.g['ears'],0] *= 1.005
        native[self.skull == 0.] += [2., 4., 8.]
        final, stats = _bridge(native, self.body, self.g, self.tri, self.skull, np.float32)
        self.assertTrue(stats['applied'])
        skull = self.skull == 1.
        fixed = self.skull == 0.
        expected = stats['scale']*native[skull]@np.array(stats['rotation']) + stats['translationMm']
        np.testing.assert_allclose(final[skull], expected, atol=.0001, rtol=0.)
        np.testing.assert_array_equal(final[fixed], self.body[fixed])
        self.assertEqual(stats['bandGuard']['addedCrossings'], 0)
        self.assertEqual(stats['bandGuard']['addedFolds'], 0)

    def test_band_rejection_cannot_partially_deform_face(self):
        with patch('body_skull.check_band', return_value=None):
            final, stats = _bridge(self.body, self.body, self.g, self.tri, self.skull, np.float32)
        self.assertFalse(stats['applied'])
        np.testing.assert_array_equal(final, self.body)

    def test_zero_strength_preserves_body(self):
        head = SimpleNamespace(mapping=self.mapping, surface=(self.template,self.g,self.tri,None),
                               percent=0, detail=False, automatic=True, skull=self.skull)
        with patch.object(sys, 'path', [engine, *sys.path]):
            result, report = fit_body(head, None, self.v)
        np.testing.assert_array_equal(result, self.v)
        self.assertEqual(report['bodySkull']['reason'], 'zero-strength')


class MotionFrameTests(TestCase):
    def test_legacy_rig_does_not_require_portrait_metadata(self):
        with patch.object(sys, 'path', [engine, *sys.path]):
            import rig
            with patch.object(rig, 'expression_directions', return_value='original') as legacy:
                self.assertEqual(rig.fitted_directions(None, None, {}, 'body', None), 'original')
                legacy.assert_called_once_with(None, None, {}, 'body')

    def test_anisotropic_frame_cannot_distort_a_face(self):
        with patch.object(sys, 'path', [engine, *sys.path]):
            import rig
            frame = dict(scale=1., center=[0., .25, 0.], rotation=np.diag([1., .85, 1.]))
            with self.assertRaisesRegex(ValueError, 'registration'):
                rig.fitted_directions(None, None, {}, 'body', frame)

    @skipUnless(BODY.exists() and HEAD.exists(), 'requires local GNM v4')
    def test_rotated_resized_head_uses_the_same_motion_but_locks_the_body(self):
        with patch.object(sys, 'path', [engine, *sys.path]):
            import rig
            m = head_to_body()
            skull = skull_weights(m)
            rigid = m[skull==1.]
            with np.load(HEAD) as h:
                names = h['expression_names']
                t = h['template_vertex_positions'].astype(float)
                masks = dict(zip(h['vertex_group_names'],h['vertex_groups']>.5))
            with np.load(BODY) as b:
                positions = b['template_vertex_positions'].copy()
            rot = np.array([[1.,0.,0.],[0.,.8,.6],[0.,-.6,.8]])
            positions[m] = 1.07*(t@rot) + [0.,1.1,0.]
            frame = dict(scale=1.07, rotation=rot, center=t[masks['hockey_mask']].mean(0))
            ref = dict(expression_names=names, expression_basis=np.zeros((2,len(positions),3),'f'))
            def calibrate(head, coords, groups, mode):
                self.assertEqual(mode, 'face')
                np.testing.assert_allclose(coords,t,rtol=0,atol=2.e-7)
                basis = np.zeros((2, len(m),3),'f')
                basis[1,:,1] = .001
                return basis, {}
            with patch.object(rig,'expression_directions',side_effect=calibrate):
                result, info = rig.fitted_directions(ref, positions, {}, 'body', frame)
            expected = np.tile(.00107*rot[1],(len(rigid),1))
            np.testing.assert_allclose(result[1,rigid], expected, rtol=1.e-6)
            self.assertTrue(info['portraitSpace'])
            self.assertFalse(result[:,m[skull==0.]].any())
            self.assertFalse(result[:,~np.isin(np.arange(len(positions)),m)].any())


@skipUnless(HEAD.exists(), 'native head required')
class PortraitFusionTests(TestCase):
    def test_identity_keeps_scalp_ears_and_collar_and_can_veto(self):
        with np.load(HEAD) as ref:
            t = ref['template_vertex_positions'].astype(float)
            tri = ref['triangles']
            groups = dict(zip(ref['vertex_group_names'], ref['vertex_groups']>.5))
        with patch.object(sys, 'path', [engine, *sys.path]):
            from portrait import _merge_identity
            protected = ((abs(t[:,0]) >= .062) | (t[:,1] <= .204) |
                         (t[:,2] <= .043) | groups['ears'])
            protected |= ~groups['skin_exterior'] | groups['upper_lip'] | groups['lower_lip']
            proposed = t + [0., 0., .008]
            out, report = _merge_identity(t, proposed, t, groups, tri, .5)
            self.assertTrue(report['applied'])
            np.testing.assert_array_equal(out[protected], t[protected])
            self.assertGreater(np.linalg.norm(out-t, axis=1).max(), .0001)
            self.assertLessEqual(report['maxMm'], 1.0001)
            self.assertEqual(report['surfaceGuard']['addedCrossings'], 0)
            with patch('skull_guard.check_band', return_value=None):
                out, report = _merge_identity(t, proposed, t, groups, tri, 1.)
                self.assertFalse(report['applied'])
                self.assertIs(out, t)

    def test_profile_does_not_apply_pose_or_expression_twice(self):
        with patch.object(sys, 'path', [engine, *sys.path]):
            from combined import Portrait
            template = np.array([[-2., 3., 4.], [2., 3., 4.]])
            model = SimpleNamespace(count=1, template=template,
                                    shape=lambda theta: template + theta[0])
            head = SimpleNamespace(solution=(model, np.array([1., 55.]), {}),
                                   mirror=np.array([1, 0]), lab={'neckTilt'})
            np.testing.assert_allclose(Portrait.neutral(head)*1000., template + [0., 1., 1.])
