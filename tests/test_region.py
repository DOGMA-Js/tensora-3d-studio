"""Regression checks for texture copies of pre-report sculpt revisions."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import pipeline
from engine import region


class ReportInheritance(unittest.TestCase):
    def setUp(self):
        work=self.enterContext(tempfile.TemporaryDirectory())
        root=Path(work).resolve()
        records={}
        self.enterContext(patch.multiple(pipeline,ROOT=root,JOBS=root/'jobs',records=records))
        self.sources=[]
        for i in range(3):
            key=str(i+1)*32
            folder=root/'jobs'/key
            (folder/'head').mkdir(parents=True)
            (folder/'front.png').write_bytes(b'body photo')
            (folder/'head'/'front.png').write_bytes(b'face photo')
            (folder/'model.glb').write_bytes(bytes([i]))
            r=dict(id=key,status='done',mode='body',combined=True,identity=100,auto=True)
            if i:
                r['editOf']=self.sources[-1].name
                (folder/'base.glb').write_bytes(bytes([i-1]))
            else:
                (folder/'auto-report.json').write_text('{}')
                (folder/'body-views.json').write_text('{}')
            records[key]=r
            self.sources.append(folder)
        self.record=r

    def resolve(self):
        return pipeline._generation_source(self.sources[-1],self.record)

    def test_recovers_only_through_matching_photo_and_mesh_chain(self):
        self.assertEqual(self.resolve(),self.sources[0])
        for name in ['front.png','head/front.png','base.glb']:
            target=self.sources[1]/name
            old=target.read_bytes()
            target.write_bytes(b'changed')
            with self.assertRaises(pipeline.InputError):self.resolve()
            target.write_bytes(old)
        with pipeline.revision_workspace() as tmp:
            pipeline.stage_inputs(tmp,self.record)
            self.assertTrue((tmp/'body-views.json').is_file())
            self.assertEqual((tmp/'head/front.png').read_bytes(),b'face photo')
        self.assertFalse(tmp.parent.exists())
        self.assertFalse((self.sources[-1]/'body-views.json').exists())

    def test_missing_invalid_and_cyclic_parent(self):
        for parent in ('7'*32,'../not-a-job',None):
            self.record['editOf']=parent
            with self.assertRaises(pipeline.InputError):self.resolve()
        self.record['editOf']=self.record['id']
        (self.sources[-1]/'base.glb').write_bytes((self.sources[-1]/'model.glb').read_bytes())
        with self.assertRaisesRegex(pipeline.InputError,'순환'):self.resolve()

    def test_never_bypass_a_broken_completion_or_a_missing_new_marker(self):
        marker=self.sources[-1]/'completion.json'
        marker.write_text('{}')
        with self.assertRaises(pipeline.InputError):self.resolve()
        marker.unlink()
        self.record['revisionEvidence']=1
        with self.assertRaises(pipeline.InputError):self.resolve()

    def test_failed_staging_is_removed(self):
        with self.assertRaises(ValueError):
            with pipeline.revision_workspace() as tmp:
                (tmp/'partial').write_bytes(b'not complete')
                raise ValueError('failed write')
        self.assertFalse(tmp.parent.exists())


class RegionTests(unittest.TestCase):
    def test_shared_uv_owner_is_excluded(self):
        s=object.__new__(region.Surface)
        s.height_px=s.width_px=64;s.image=np.zeros((64,64,3),np.uint8)
        s.coords=np.array([[[5,6],[54,6],[6,55]],[[10,10],[30,10],[10,30]]],dtype='f')
        s.extra=[np.array([[[12,32],[19,32],[12,42]]],dtype='f')]
        s.faces=np.arange(6).reshape(2,3);s.valid=np.ones(2,bool)
        s.lo=s.coords.min(1);s.hi=s.coords.max(1)
        s.v=s.template=s.norm=np.ones((6,3),'f')
        y,x,*_=s.sample({'faces':[0]});pixels=set(zip(y,x))
        self.assertIn((9,8),pixels)
        self.assertNotIn((15,15),pixels)
        self.assertNotIn((34,14),pixels)
        for invalid in ([-1],[True],[2],['1'],[]):
            with self.assertRaises(ValueError):s.sample({'faces':invalid})

    def test_mask_and_source_never_accept_paths(self):
        with self.assertRaises(ValueError):region.unpack_image('../head/front.png')
        with self.assertRaises(ValueError):region.vector([0,0,float('inf')],3)
        with self.assertRaises(ValueError):region.safe_percent({'strength':102},'strength',0)
