"""Six disjoint nose patches and conservative photometric support on GNM v4."""
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import patch

import numpy as np

ENGINE = str(Path(__file__).resolve().parents[1] / 'engine')
with patch.object(sys, 'path', [ENGINE, *sys.path]):
    from runtime import HEAD, GLR
    from body_head_camera import PerspectiveCamera, indices
    from feature_fit import supports
    from nose_fit import PARTS, regions, refine, _aperture
    from skull_guard import _new_contacts, _new_folds


class ApertureTests(TestCase):
    def test_low_contrast_or_cropped_or_ambiguous_openings_are_not_evidence(self):
        uv = np.array([[22., 30.], [58., 50.]])
        photo = np.full((80, 80, 3), 150, np.uint8)
        self.assertIsNone(_aperture(photo, uv, 3.))
        photo[34:46, 26:37] = 20
        self.assertIsNotNone(_aperture(photo, uv, 3.))
        self.assertIsNone(_aperture(photo, uv-22, 3.))
        photo[34:46, 43:54] = 20
        self.assertIsNone(_aperture(photo, uv, 3.))


@skipUnless(HEAD.is_file() and GLR.exists(), 'GNM v4 assets required')
class NasalTests(TestCase):
    @classmethod
    def setUpClass(cls):
        with np.load(HEAD, allow_pickle=False) as model:
            cls.ref = model['template_vertex_positions']
            cls.tri = model['triangles']
            cls.g = dict(zip(model['vertex_group_names'], model['vertex_groups'] > .5))
        cls.xyz = cls.ref.astype(float)*1000.
        cls.support = supports(cls.xyz, cls.g, cls.tri)['nose']
        cls.masks = regions(cls.xyz, cls.g, cls.tri, cls.support)
        cls.ids = indices()
        cls.cam = PerspectiveCamera(np.diag([1., -1., 1.]), np.zeros(3), 3., 0.,
                                    np.array([500., 1200.]))

    def fit(self, only=None, hold=None):
        use = (self.support[self.ids] > .05)
        if hold is not None:
            use &= ~self.masks[hold][self.ids]
        ix = self.ids[use]
        obs = self.cam.project(self.xyz[ix])
        obs[:, 0] += .6*self.support[ix]
        tracks = {0: (ix, self.cam, self.xyz[ix], obs, np.ones(len(ix)))}
        with patch.object(sys, 'path', [ENGINE, *sys.path]):
            return refine(SimpleNamespace(), self.xyz, self.xyz, self.g, self.tri,
                          self.support, self.ids, tracks, np.zeros(3), self.ref.dtype, 1., only)

    def test_masks_partition_only_the_free_exterior(self):
        self.assertEqual(tuple(self.masks), PARTS)
        np.testing.assert_array_equal(sum(self.masks.values()), self.support > 0.)
        for name, mask in self.masks.items():
            self.assertGreaterEqual(mask[self.ids].sum(), 2)
            self.assertTrue(self.g['skin_exterior'][mask].all())
            if name.startswith(('left', 'right')):
                sign = 1 if name.startswith('left') else -1
                self.assertTrue((self.xyz[mask, 0]*sign > 0.).all())

    def test_only_the_requested_part_moves_and_no_frontal_depth_is_invented(self):
        for name, mask in self.masks.items():
            with self.subTest(name=name):
                move, info = self.fit({name})
                self.assertTrue(info['applied'], info)
                self.assertEqual(set(info['parts']), {name})
                self.assertFalse(move[~mask].any())
                self.assertFalse(move[:, 2].any())
                self.assertLess(info['afterMm']['0'], info['beforeMm']['0'])

    def test_unobserved_wing_is_pinned_without_blocking_other_parts(self):
        move, info = self.fit({'nose'}, 'leftAla')
        self.assertTrue(info['applied'])
        self.assertFalse(info['parts']['leftAla']['applied'])
        self.assertTrue(info['parts']['rightAla']['applied'])
        self.assertFalse(move[self.masks['leftAla']].any())
        self.assertFalse(move[self.support == 0.].any())
        for check in (_new_contacts, _new_folds):
            self.assertFalse(len(check(self.xyz, self.xyz+move, self.tri, self.support > 0.)))
