"""Regression tests for a mouth lining poking through skin at a lip corner."""
from pathlib import Path
import sys
from unittest import TestCase, skipUnless
from unittest.mock import patch

import numpy as np

ENGINE = str(Path(__file__).resolve().parents[1] / 'engine')
with patch.object(sys, 'path', [ENGINE, *sys.path]):
    from face_auto import crossings
    from oral_clearance import correct
    from runtime import HEAD


def sample(depth=.3, blocker=False, dtype=np.float32):
    # A flat cheek, an inward-facing wall and two immobile lip landmarks.
    mm = [[15, -4, 0], [25, -4, 0], [25, 4, 0], [15, 4, 0],
          [19, -2, -1], [20, 2, depth], [21, -2, -1], [-20, 3, 0], [20, 3, 0]]
    tri = [[0, 1, 2], [0, 2, 3], [4, 5, 6]]
    if blocker:
        # A stationary tooth blocks the proposed inset but not the original wall.
        mm += [[19., 0., -.56], [21., 0., -.56], [20., 3., -.56]]
        tri.append([9, 10, 11])
    coords = (np.array(mm) * .001).astype(dtype)
    groups = {key: np.zeros(len(coords), bool) for key in (
        'skin', 'skin_exterior', 'upper_lip', 'lower_lip', 'mouth_sock',
        'lower_lip_region', 'upper_lip_region', 'left_cheek_region', 'right_cheek_region')}
    groups['skin'][:9] = True
    groups['skin_exterior'][[0, 1, 2, 3, 7, 8]] = True
    groups['mouth_sock'][4:7] = True
    groups['lower_lip_region'][:4] = True
    groups['upper_lip'][7] = True
    groups['lower_lip'][8] = True
    return coords, coords.copy(), groups, np.array(tri, int)


class OralClearanceTests(TestCase):
    def test_only_penetrating_inner_wall_moves_and_second_pass_is_stable(self):
        for dtype in (np.float32, np.float64):
            with self.subTest(dtype=dtype):
                coords, template, groups, tri = sample(dtype=dtype)
                result, report = correct(coords, template, groups, tri)
                self.assertTrue(report['applied'], report)
                self.assertGreater(report['beforePairs'], 0)
                self.assertEqual(report['afterPairs'], 0)
                self.assertEqual(report['addedCrossings'], 0)
                self.assertEqual(report['addedFolds'], 0)
                self.assertEqual(result.dtype, dtype)
                np.testing.assert_array_equal(coords, template)
                np.testing.assert_array_equal(np.flatnonzero((coords != result).any(1)), [5])
                self.assertLess(result[5, 2], 0.)
                self.assertFalse(crossings(result.astype(float)*1000., tri, np.ones(len(tri), bool)))
                again, second = correct(result, template, groups, tri)
                self.assertFalse(second['applied'])
                np.testing.assert_array_equal(again, result)

    def test_no_intersection_keeps_nearby_wall(self):
        args = sample(depth=-.02)
        result, report = correct(*args)
        self.assertFalse(report['applied'])
        np.testing.assert_array_equal(result, args[0])

    def test_central_contact_between_lips_is_not_a_corner(self):
        coords, template, groups, tri = sample()
        template[4:7, 0] -= .020
        result, report = correct(coords, template, groups, tri)
        self.assertFalse(report['applied'])
        np.testing.assert_array_equal(result, coords)

    def test_blocked_inset_or_large_protrusion_keeps_original_mesh(self):
        for args in (sample(blocker=True), sample(depth=1.2)):
            result, report = correct(*args)
            self.assertGreater(report['beforePairs'], 0)
            self.assertFalse(report['applied'], report)
            self.assertEqual(report['afterPairs'], report['beforePairs'])
            np.testing.assert_array_equal(result, args[0])


@skipUnless(HEAD.is_file(), 'GNM v4 assets required')
class NeutralHeadTests(TestCase):
    def test_neutral_lip_contact_is_unchanged(self):
        with np.load(HEAD, allow_pickle=False) as data:
            coords = data['template_vertex_positions']
            groups = dict(zip(data['vertex_group_names'], data['vertex_groups'] > .5))
            result, report = correct(coords, coords.copy(), groups, data['triangles'])
        self.assertFalse(report['applied'])
        np.testing.assert_array_equal(result, coords)
