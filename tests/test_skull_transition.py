"""Protect a neutral neck and the rigid face when easing the skull attachment."""
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import patch
import sys

import numpy as np


engine = str(Path(__file__).resolve().parents[1]/'engine')
with patch.object(sys, 'path', [engine, *sys.path]):
    from body_posture import fair_nape
    from body_skull import _bridge
    from runtime import BODY, HEAD, head_to_body
    from skull_mask import skull_weights


@skipUnless(BODY.exists() and HEAD.exists(), 'requires local GNM v4')
class SkullTransitionTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mapping = head_to_body()
        cls.skull = skull_weights(cls.mapping)
        with np.load(BODY, allow_pickle=False) as model:
            cls.body = model['template_vertex_positions']
        with np.load(HEAD, allow_pickle=False) as model:
            template = model['template_vertex_positions']
            groups = dict(zip(model['vertex_group_names'], model['vertex_groups'] > .5))
            cls.surface = template, groups, model['triangles'], None
        cls.head = SimpleNamespace(mapping=cls.mapping, surface=cls.surface)
        cls.body_head = cls.body[cls.mapping].astype(float)*1000.

    def bridge(self, native, refine):
        template, groups, tri, _ = self.surface
        return _bridge(native, self.body_head, groups, tri, self.skull, np.float32,
                       template=template if refine else None)

    def bend(self, points):
        vertices = self.body.copy()
        vertices[self.mapping] = points*.001
        return fair_nape(vertices, self.head)[1]['beforeP95Deg']

    def test_neutral_seam_preserves_legacy_geometry(self):
        original, _ = self.bridge(self.body_head, refine=False)
        placed, report = self.bridge(self.body_head, refine=True)
        np.testing.assert_array_equal(original, placed)
        self.assertEqual(report['neckSeatingMm'], [0., 0., 0.])

    def test_rear_crease_eases_with_a_bounded_rigid_head_shift(self):
        template = self.surface[0]
        gain = (np.clip((-template[:, 2]-.012)/.030, 0., 1.) *
                np.clip((.280-template[:, 1])/.060, 0., 1.))
        native = self.body_head + gain[:, None] * np.array([0., -5., 14.])
        original, baseline = self.bridge(native, refine=False)
        placed, report = self.bridge(native, refine=True)
        self.assertTrue(report['applied'])
        self.assertAlmostEqual(report['scale'], baseline['scale'], delta=1.e-10)
        self.assertEqual(report['rotation'], baseline['rotation'])
        shift = np.array(report['neckSeatingMm'])
        self.assertEqual(shift[0], 0.)
        self.assertGreater(np.linalg.norm(shift), 0.)
        self.assertLessEqual(np.linalg.norm(shift), 1.50001)
        np.testing.assert_array_equal(placed[self.skull == 0.], original[self.skull == 0.])
        core = self.skull == 1.
        expected = report['scale'] * native[core] @ report['rotation'] + report['translationMm']
        np.testing.assert_allclose(placed[core], expected, atol=.0001, rtol=0.)
        self.assertEqual(report['bandGuard']['addedCrossings'], 0)
        self.assertEqual(report['bandGuard']['addedFolds'], 0)
        self.assertLess(self.bend(placed), self.bend(original))
