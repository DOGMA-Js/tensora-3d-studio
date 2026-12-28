"""Pixel and topology checks for the optional upper-body illumination pass."""
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import patch
from types import SimpleNamespace

import cv2
import numpy as np

ENGINE = str(Path(__file__).resolve().parents[1]/'engine')
with patch.object(sys, 'path', [ENGINE,*sys.path]):
    import human_delight as dl


class LightingTests(TestCase):
    def test_needs_two_consistent_skin_regions(self):
        warm=np.tile([134.,152.,175.],(75,1))
        fabric=np.full_like(warm,62.)
        green=np.tile([120.,220.,30.],(75,1))
        self.assertIsNone(dl._tone([fabric,green,warm]))
        self.assertIsNone(dl._tone([warm,warm*.45]))
        np.testing.assert_allclose(dl._tone([warm,warm+2,fabric]),warm[0]+1.)

    def test_dark_fabric_edge_is_not_mistaken_for_shaded_skin(self):
        colours=np.array([[51,51,51],[95,106,114],[78,81,96],[120,55,18],
                          [60,69,108],[123,146,178],[72,95,136]],dtype='f')
        confidence=dl._skin(colours,np.array([176,193,225],'f'))
        np.testing.assert_array_equal(confidence[:4],np.zeros(4))
        # The deepest sample is only 40% of the reference luminance. It must
        # receive partial support rather than full-strength illumination.
        self.assertGreater(confidence[4],.50)
        self.assertLess(confidence[4],.80)
        self.assertTrue((confidence[5:]>.90).all())

    def test_subject_relative_tone_on_darker_skin(self):
        warm=np.tile([55.,79.,108.],(66,1))
        tone=dl._tone([warm,warm+4.])
        self.assertIsNotNone(tone)
        self.assertGreater(dl._skin(warm[:1]*.75,tone)[0],.85)
        self.assertEqual(dl._skin(np.array([[45.,47.,51.]]),tone)[0],0.)

    def test_angular_support_does_not_copy_a_single_observation(self):
        points=np.zeros((3,3))
        evidence,n=dl._camera_light(points,points,np.array([[0,1,2]]),
                                    np.arange(3),{}, {},np.array([120.,145.,183.]))
        self.assertEqual(n,0)
        np.testing.assert_array_equal(evidence,np.zeros(3))

    def test_lift_preserves_chroma_and_fine_contrast(self):
        src=np.array([[80,104,130],[83,107,133],[130,151,180],[90,110,140],
                      [210,240,254]],dtype='f')
        dest,lift=dl._correct(src,np.array([90,90,165,95,99.]),
                              np.full(len(src),170.),np.array([1.,1.,1.,0.,1.]))
        delta=dest-src
        self.assertGreater(lift[0],0)
        self.assertLessEqual(lift[0],42)
        np.testing.assert_array_equal(delta[:,0],delta[:,1])
        np.testing.assert_array_equal(delta[:,1],delta[:,2])
        np.testing.assert_array_equal(dest[1]-dest[0],src[1]-src[0])
        np.testing.assert_array_equal(dest[2:4],src[2:4])
        self.assertEqual(dest[-1,-1],255)

    def test_joint_relative_extent_and_holdouts(self):
        anchors=np.array([[-100.,192.,0.],[100.,192.,0.]])
        points=np.array([[105,226,25],[-105,226,25],[0,255,80],[49,292,51],
                         [0,73,65],[320,198,0],[65,725,40],[80,400,11],
                         [0,221,-81],[105,226,25]],float)
        allowed=np.ones(len(points),bool)
        allowed[-1]=False
        weights=dl._zones(points,anchors,allowed)
        self.assertTrue((weights[:4]>.85).all())
        np.testing.assert_array_equal(weights[4:],np.zeros(6))

    def test_neighbour_estimate_stays_on_same_surface(self):
        # Two unconnected patches at identical coordinates.
        points=np.tile(np.eye(3),(2,1))
        faces=np.arange(6).reshape(2,3)
        mask=np.ones(6,bool)
        tone=np.array([140.,170.,194.])
        levels=np.array([170.,165.,177.,195.,194.,192.])
        a=dl._field(points,faces,mask,levels,tone,np.zeros(6))
        levels[3:]=115.
        b=dl._field(points,faces,mask,levels,tone,np.zeros(6))
        np.testing.assert_allclose(a[:3],b[:3])
        self.assertGreater(abs(float(a[-1]-b[-1])),1.)

    def test_neutral_atlas_is_byte_identical_if_no_reliable_skin(self):
        coords=np.array([[0.,1.,0.],[.1,.78,.07],[.11,.76,.06],[.09,.73,.08],[0.,0.,0.]])
        groups={n:np.zeros(5,bool) for n in ('head','left_hand','right_hand',
                                               'left_forearm','right_forearm')}
        groups['skin_exterior']=np.ones(5,bool)
        model=SimpleNamespace(groups=groups,tri=np.array([[1,2,3]]))
        uv=np.array([[0.,0.],[.2,.2],[.6,.2],[.45,.7],[0.,0.]])
        atlas=cv2.imencode('.png',np.full((44,44,3),64,np.uint8))[1].tobytes()
        class Ref(dict):
            def __enter__(self):return self
            def __exit__(self,*args):return False
        ref=Ref(joint_names=np.array(['right_arm','left_arm']),joint_regressor=np.eye(2,5))
        with patch.object(dl.np,'load',return_value=ref):
            result,report=dl.apply(model,coords,coords,{}, {},uv,model.tri,atlas)
        self.assertFalse(report['applied'])
        self.assertEqual(result,atlas)
