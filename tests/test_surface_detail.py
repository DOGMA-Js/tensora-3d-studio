"""Boundary alignment and conservative foot detail on synthetic, non-personal data."""
from types import SimpleNamespace
import unittest

import numpy as np

from engine.surface_detail import FootDetail, GarmentBoundary, _toe_photo


def seam(contrast=True, cropped=False):
    # Two cameras see the same strip of fabric, with their lower hems 8 px apart.
    points = np.array([[35., y, 0.] for y in range(180, 650)])
    coords = points[:, :2].copy()
    cameras = []
    photos = {slot: SimpleNamespace(step=1.) for slot in (0, 2, 4, 6)}
    for edge in (280, 288, 280, 288):
        image = np.full((680, 70, 3), [130, 170, 210], np.uint8)
        image[220:edge] = [65, 65, 65] if contrast else [129, 168, 210]
        cameras.append((coords.copy(), None, image))
    weights = np.zeros((len(points), 4))
    weights[:, 0] = 1
    weights[90:125] = [.5,.5,0,0]
    if cropped:
        del photos[6]
    solver = GarmentBoundary(points, np.ones(len(points),bool), photos, cameras, weights)
    rows = np.arange(268, 306)
    before = np.mean([c[2][rows, 35] for c in cameras[:2]], axis=0).astype('f')
    out = before.copy()
    faces = np.repeat((rows-180)[:,None],3,axis=1)
    solver.resolve(out, faces, np.tile([1.,0.,0.],(len(rows),1)))
    return before, out, solver


class SurfaceDetailTest(unittest.TestCase):
    def test_competing_hem_becomes_one_edge(self):
        before, out, solver = seam()
        self.assertGreater(solver.changed,0)
        self.assertEqual(np.count_nonzero((before[:,2]>85)&(before[:,2]<190)),8)
        self.assertLessEqual(np.count_nonzero((out[:,2]>85)&(out[:,2]<190)),2)
        self.assertTrue(np.all(np.diff(out[:,2])>=-1.))
        np.testing.assert_array_equal(out[[0,-1]],before[[0,-1]])

    def test_low_contrast_and_incomplete_cameras_remain_unchanged(self):
        for flags in [dict(contrast=False),dict(cropped=True)]:
            before, out, solver = seam(**flags)
            self.assertEqual(solver.changed,0)
            np.testing.assert_array_equal(out,before)

    def photo(self):
        fg = np.zeros((1020,300),np.uint8)
        fg[950:1001,180:240]=1
        image = np.full((1020,300,3),180,np.uint8)
        for k in (19,31,40,51):
            image[978:996,180+k:182+k]=60
        return SimpleNamespace(foreground=fg,image=image,top=0,cx=150,step=1.)

    def test_front_foot_needs_four_credible_gaps(self):
        photo=self.photo()
        cue=_toe_photo(photo,1)
        self.assertEqual(len(cue['creases']),4)
        self.assertIsNone(_toe_photo(photo,-1))
        photo.image[:,230:]=180
        self.assertIsNone(_toe_photo(photo,1))

    def test_left_and_right_follow_anatomical_order(self):
        photo=self.photo()
        cue=_toe_photo(photo,1)
        photo.foreground=photo.foreground[:,::-1]
        photo.image=photo.image[:,::-1]
        np.testing.assert_allclose(_toe_photo(photo,-1)['creases'],cue['creases'])

    def test_unusable_input_never_changes_geometry_or_uv(self):
        photo=self.photo()
        photo.image[:]=120
        p=np.zeros((350,3))
        model=SimpleNamespace(groups={'skin_exterior':np.ones(len(p),bool)})
        f=FootDetail(model,p,photo)
        self.assertIs(f.shape(p,np.array([[0,1,2]])),p)
        uv=np.zeros((350,2))
        weights=np.zeros((350,4))
        f.project([(uv,None,None)],weights)
        self.assertFalse(uv.any() or weights.any())

    def test_folding_relief_is_rejected(self):
        f=FootDetail.__new__(FootDetail)
        points=np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]])
        f.parts=[(np.array([2]),np.array([[0.,-10.,0.]]))]
        self.assertIs(f.shape(points,np.array([[0,1,2]])),points)
        self.assertEqual(f.mm,0)
