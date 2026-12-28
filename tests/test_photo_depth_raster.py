"""Visibility, precision and batch-boundary invariants for photo depth maps."""
from unittest import TestCase
from unittest.mock import patch
import numpy as np

from engine import photo_depth_raster as raster
from engine.body_projection import PerspectiveCamera


def camera(inv_dist=0.):
    return PerspectiveCamera(np.eye(3), np.zeros(3), 1., inv_dist, np.zeros(2))


class PhotoDepthRasterTests(TestCase):
    def test_sample_pixel_centres_not_corners_and_include_image_edges(self):
        pts = np.array([[0., 0., -3.], [2., 0., -3.], [0., 2., -3.]])
        depth, owner = raster.rasterize(pts, [[0, 1, 2]], camera(), (2, 3))
        self.assertEqual(depth.dtype, np.float32)
        self.assertEqual(owner.dtype, np.int32)
        np.testing.assert_array_equal(owner, [[0, 0, -1], [0, -1, -1]])
        np.testing.assert_array_equal(np.isnan(depth), owner == -1)
        np.testing.assert_array_equal(depth[owner >= 0], -3.)

    def test_closest_face_wins_with_either_winding_and_stable_ties(self):
        xy = np.array([[-1., -1.], [6., -1.], [-1., 6.]])
        pts = np.vstack([np.column_stack((xy, np.full(3, z))) for z in (0., 3., 1.)])
        faces = np.array([[0, 1, 2], [5, 4, 3], [6, 7, 8], [3, 4, 5]], dtype=np.int32)
        for batch in (1, 3, 5, 8, 700):
            with patch.object(raster, '_BATCH', batch):
                depth, owner = raster.rasterize(pts, faces, camera(), (2, 3))
                np.testing.assert_array_equal(depth, np.full((2, 3), 3.))
                np.testing.assert_array_equal(owner, np.full((2, 3), 1))

    def test_perspective_visibility_changes_across_triangle_interior(self):
        # Projected triangle is (0,0),(4,0),(0,4). Pixel (1.5,.5) has
        # barycentrics .5, .375, .125. The second vertex has reciprocal w=2.
        pts = np.array([[0., 0., 0.], [2., 0., 5.], [0., 4., 0.]])
        depth, _ = raster.rasterize(pts, [[0, 1, 2]], camera(.1), (4, 4))
        self.assertAlmostEqual(depth[0, 1], 3.75/1.375, places=6)
        other = np.array([[0., 0., 2.2], [3.12, 0., 2.2], [0., 3.12, 2.2]])
        depth, owner = raster.rasterize(np.vstack([pts, other]), [[0,1,2],[3,4,5]], camera(.1), (4, 4))
        self.assertEqual(owner[0, 0], 1)
        self.assertEqual(owner[0, 1], 0)
        self.assertAlmostEqual(depth[0, 0], 2.2, places=6)

    def test_local_depth_uses_rotated_camera_and_anchor(self):
        pts = np.array([[5.,0.,0.],[5.,0.,-4.],[5.,4.,0.]])
        cam = PerspectiveCamera(np.array([[0.,0.,-1.],[0.,1.,0.],[1.,0.,0.]]),
                                np.array([2.,0.,0.]), 1., 0., np.zeros(2))
        depth, owner = raster.rasterize(pts, [[0, 1, 2]], cam, (2,2))
        np.testing.assert_array_equal(depth, np.full((2,2), 3.))
        np.testing.assert_array_equal(owner, 0)

    def test_outside_and_degenerate_faces_do_not_renumber_survivors(self):
        pts = np.array([[-2.,-2.,0.],[-3.,-9.,0.],[-5.,-2.,0.],
                        [-1.,0.,.5],[2.,0.,.5],[2.,5.,.5]])
        depth, owner = raster.rasterize(pts, [[0,1,2],[0,0,0],[3,4,5]], camera(), (3,3))
        self.assertEqual(owner[0,0], 2)
        self.assertAlmostEqual(depth[0,0], .5)
        empty = np.empty((0,3), dtype=np.int32)
        depth, owner = raster.rasterize(pts, empty, camera(), (1,2))
        self.assertTrue(np.isnan(depth).all())
        np.testing.assert_array_equal(owner, -1)

    def test_invalid_inputs_rejected(self):
        for points, faces, shape in [(np.eye(3),[[1,2,3]],(2,2)),
                                     (np.eye(3),[[-1,0,1]],(2,2)),
                                     (np.eye(3),[[0.,1.,2.]],(2,2)),
                                     (np.eye(3),[[0,1,2]],(0,2)),
                                     (np.eye(3),[[0,1,2]],(26000001,1)),
                                     (np.full((3,3), np.nan),[[0,1,2]],(2,2))]:
            with self.assertRaises(ValueError):
                raster.rasterize(points, faces, camera(), shape)
