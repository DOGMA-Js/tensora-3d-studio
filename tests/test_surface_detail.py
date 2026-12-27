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

class WaistbandTests(unittest.TestCase):
    @staticmethod
    def photos(plain=False):
        photos={}
        for k,top in [(0,416),(2,391),(4,402),(6,393)]:
            im=np.full((1000,240,3),[156,185,201],dtype=np.uint8)
            if not plain:im[top:top+(76 if k in (0,4) else 21)]=[65,63,64]
            photos[k]=SimpleNamespace(rows=np.tile([15,225],(1000,1)),image=im,top=0,step=1.,
                foreground=np.ones(im.shape[:2],dtype=np.uint8),iy=lambda y:y.astype(int))
        return photos

    def test_confidence_and_missing_views(self):
        from engine.waistband import _profiles
        raw=self.photos()
        self.assertIsNotNone(_profiles(raw))
        self.assertIsNone(_profiles(self.photos(True)))
        del raw[2]
        self.assertIsNone(_profiles(raw))

    def test_band_is_continuous_around_the_final_mesh(self):
        from engine.waistband import _profiles,_paint
        strips,edges=_profiles(self.photos())
        a=np.linspace(-np.pi,np.pi,361)
        y=np.arange(360,520)
        x,h=np.meshgrid(np.sin(a)*98.,y)
        z=np.broadcast_to(np.cos(a)*63.,x.shape)
        p=np.column_stack([x.ravel(),h.ravel(),z.ravel()])
        geom=(np.array([300.,560.]),np.array([[-98.,98.,-63.,63.]]*2))
        old=np.full_like(p,180)
        result,_=_paint(p,strips,edges,geom,old)
        fabric=result[:,0].reshape(x.shape)<105
        self.assertGreaterEqual(np.min(fabric.sum(axis=0)),18)
        self.assertLessEqual(np.max(abs(np.diff(fabric.argmax(axis=0)))),3)
        self.assertAlmostEqual(y[fabric[:,0].argmax()],402,delta=1)
        self.assertAlmostEqual(y[fabric[:,180].argmax()],416,delta=1)

    def test_lower_waist_is_measured_below_the_skin_sample(self):
        from engine.waistband import _profiles
        photos=self.photos(True)
        for i,p in photos.items():
            top={0:454,2:408,4:406,6:410}[i]
            p.image[top:top+(76 if i in (0,4) else 18)]=[65,63,64]
        result=_profiles(photos)
        self.assertIsNotNone(result)
        for profile,expected in zip(result[1],(454,408,406,410)):
            self.assertAlmostEqual(profile[160,0],expected,delta=1)
        photos[2].image[408:600]=[65,63,64]
        self.assertIsNone(_profiles(photos))
