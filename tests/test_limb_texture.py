"""Offline contracts for the baked, native-topology hand and foot presets."""
import unittest
from unittest.mock import Mock

import numpy as np

from engine.limb_texture import LimbPresets, _colour_field, _load, _sculpt


class PresetTests(unittest.TestCase):
    def test_only_four_named_assets(self):
        for part,style in [('body','female'),('feet','../male'),('hands','custom')]:
            with self.assertRaises(ValueError):
                _load(part,style)

    def test_layout_and_domains(self):
        previous=set()
        for part in ('hands','feet'):
            a,b=(_load(part,style) for style in ('male','female'))
            self.assertEqual(set(a),set(b))
            self.assertTrue(np.array_equal(a['ids'],b['ids']))
            self.assertTrue(np.max(a['ids'])<37105)
            self.assertFalse(np.array_equal(a['delta'],b['delta']))
            for preset in (a,b):
                self.assertTrue(np.isfinite(preset['delta']).all())
                self.assertEqual(preset['delta'].shape,(len(preset['ids']),3))
                self.assertLess(np.linalg.norm(preset['delta'],axis=1).max(),.009)
            for side in 'LR':
                ids=a[side+'index']
                self.assertTrue(np.array_equal(ids,b[side+'index']))
                self.assertTrue(np.all(ids[1:]>ids[:-1]) and ids.max()<2048**2)
                self.assertTrue(np.max(a[side+'anchor'])<37105)
                self.assertTrue(previous.isdisjoint(ids.tolist()))
                previous.update(ids.tolist())
                self.assertEqual(a[side+'rgba'].shape,(len(ids),4))
                self.assertFalse(np.array_equal(a[side+'rgba'],b[side+'rgba']))

    def test_tone_matches_each_anchor_only_within_selected_uv_region(self):
        detail=LimbPresets('female','photo',False)
        atlas=np.full((2048,2048,3),98,'uint8')
        samples=np.full((37105,3),85,'f')
        hands=detail.maps['hands']
        samples[hands['Lanchor']]=[154,171,206]
        detail.paint(atlas,samples)
        a=atlas.reshape(-1,3)
        left,right=(a[hands[key+'index']] for key in 'LR')
        self.assertGreater(left.mean(),right.mean()+40)
        for side in 'LR':
            self.assertTrue((a[_load('feet','male')[side+'index']]==98).all())

    def test_colour_field_follows_local_skin_and_mirrors_without_outlier_bleed(self):
        theta=np.arange(36)*np.pi/18
        ring=np.column_stack([np.full(36,370.),184.+9.*np.sin(theta),-15.+13.*np.cos(theta)])
        points=np.vstack([ring,[424.,177.,-20.],[491.,165.,-16.]])
        anchor=np.arange(36)
        tone=np.array([121.,154.,186.])
        colours=tone+np.cos(theta)[:,None]*9
        colours[2]=[0,0,255]
        delta=_colour_field('hands',points,anchor,colours,tone)
        self.assertTrue(np.isfinite(delta).all())
        self.assertGreater(delta[0,1]-delta[18,1],6.)
        self.assertGreater(delta[-1,2]-delta[-1,1],9.)
        np.testing.assert_allclose(delta,_colour_field('hands',points*[-1,1,1],anchor,colours,tone))

    def test_reuses_detail_but_not_tone_across_characters_and_limbs(self):
        layer=LimbPresets('female','male',False)
        samples=np.full((37105,3),np.nan,'f')
        atlas=np.empty((2048,2048,3),'uint8')
        colours=[[37,53,78],[99,130,181],[160,181,220],[215,232,255]]
        for _ in range(2):
            atlas[:]=0
            for (part,data),pair in zip(layer.maps.items(),(colours[:2],colours[2:])):
                for side,colour in zip('LR',pair):
                    ids=data[side+'index']
                    # The camera observes blue cloth at the wrist or no
                    # valid ankle. Both have usable skin in the baked atlas.
                    if part=='hands':
                        samples[data[side+'anchor']]=[165,50,18]
                    atlas.reshape(-1,3)[ids]=colour
            layer.paint(atlas,samples)
            for data,pair in zip(layer.maps.values(),(colours[:2],colours[2:])):
                for side,colour in zip('LR',pair):
                    a=data[side+'rgba'][:,3]
                    result=atlas.reshape(-1,3)[data[side+'index']]
                    core=result[a==255]
                    np.testing.assert_allclose(np.median(core,0),colour,atol=1)
                    np.testing.assert_allclose(np.median(result[a<120],0),colour,atol=2)
                    self.assertGreater(float(core.std(0).min()),1.)
            colours.reverse()

    def test_uv_seam_or_clothing_cannot_override_the_local_body_tone(self):
        layer=LimbPresets('photo','female',False)
        data=layer.maps['feet']
        atlas=np.full((2048,2048,3),255,'uint8')
        raw=np.full((37105,3),np.nan,'f')
        raw[data['Lanchor']]=[105,140,180]
        raw[data['Lanchor'][:165]]=[191,74,23]
        atlas.reshape(-1,3)[data['Lindex']]=[184,204,241]
        def locate(ids):
            # All donated texels here belong to a different native region.
            return np.arange(len(ids)),np.full((len(ids),3),-1),None
        layer.paint(atlas,raw,locate=locate)
        pixels=atlas.reshape(-1,3)
        core=data['Lindex'][data['Lrgba'][:,3]==255]
        np.testing.assert_allclose(np.median(pixels[core],0),[105,140,180],atol=1)
        self.assertTrue((pixels[data['Rindex']]==255).all())

    def test_gradient_respects_patch_alpha_and_unmapped_texels(self):
        layer=LimbPresets('photo','photo',False)
        ring=np.tile([75.,910.,-16.],(14,1))
        p=np.vstack([ring,[75.,984.,90.]])
        samples=np.full_like(p,155.)
        layer.maps['feet']={k+name:value for k in 'LR' for name,value in {
            'anchor':np.arange(14),'index':np.arange(3)+(0 if k=='L' else 3),
            'rgba':np.array([[128,128,128,255],[128,128,128,0],[128,128,128,255]])
        }.items()}
        def locate(idx):
            return np.array([0,1]),np.full((2,3),14),np.full((2,3),1./3.)
        atlas=np.full((2048,2048,3),155,'uint8')
        layer.paint(atlas,samples,points=p,locate=locate,gradient=100)
        rgb=atlas[0,:6]
        self.assertGreater(int(rgb[0,2]),int(rgb[0,1])+8)
        self.assertTrue((rgb[[1,2,4,5]]==155).all())

    def test_original_and_texture_only_retain_photo_geometry(self):
        tri=np.array([[0,1,2]])
        base=np.eye(3)
        for style in ('photo','male','female'):
            detail=LimbPresets(style,style,False)
            photo=Mock()
            photo.shape.return_value=base
            self.assertIs(detail.shape(base,tri,photo),base)
            photo.shape.assert_called_once_with(base,tri)
            self.assertEqual(detail.info['strength'],{})

    def test_clamps_offsets_before_original_floor_moves(self):
        v=np.array([[0.,0.,0.],[.02,.01,0.],[0.,.02,0.]])
        after,f=_sculpt(v,np.array([[0,1,2]]),np.array([0,1]),
                        np.array([[0.,.002,0.],[.001,0.,0.]]))
        self.assertEqual(f,1.)
        self.assertEqual(after[:,1].min(),v[:,1].min())
        self.assertNotEqual(after[1,0],v[1,0])

    def test_rejects_folds_and_nonfinite_deltas(self):
        v=np.array([[0.,0.,0.],[.001,0.,0.],[0.,.002,0.]])
        tri=np.array([[0,1,2]])
        after,f=_sculpt(v,tri,np.array([1]),np.array([[-.008,0.,0.]]))
        self.assertEqual(f,0.)
        self.assertIs(after,v)
        with self.assertRaises(ValueError):
            _sculpt(v,tri,np.array([1]),np.array([[np.nan,0.,0.]]))
