"""Source-thumbnail regressions, with generated images and no actual job files."""
import base64
import io
import unittest
from unittest.mock import patch

from PIL import Image
import review


class ReviewSourceTests(unittest.TestCase):
    def setUp(self):
        self.rec=dict(id='1'*32,mode='body',combined=True,side=False,views=list(range(1,8)),headViews=[0,2,4,6])
        self.names=['front.png',*[f'view{i}.png' for i in range(1,8)],*[f'head{i}.png' for i in (0,2,4,6)]]
        self.colors={name:(15+i*16,50,220-i*14) for i,name in enumerate(self.names)}
        self.calls=[]
        self.patch=patch.object(review.pipe,'file_for',side_effect=self.image_file)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def image_file(self,key,name):
        self.calls.append(name)
        if name not in self.colors:return None
        buf=io.BytesIO()
        Image.new('RGB',(192,192),self.colors[name]).save(buf,format='PNG')
        buf.seek(0)
        return buf

    def test_combined_contains_all_twelve_in_canonical_order(self):
        data=review.source_sheet(self.rec)
        self.assertEqual(self.calls,self.names)
        self.assertLessEqual(len(data),6*1024*1024)
        with Image.open(io.BytesIO(base64.b64decode(data))) as im:
            self.assertEqual(im.format,'JPEG')
            self.assertEqual(im.size,(1792,1344))
            for i,name in enumerate(self.names):
                pixel=im.getpixel((i%4*448+224,i//4*448+224))
                self.assertTrue(all(abs(a-b)<6 for a,b in zip(pixel,self.colors[name])),name)

    def test_missing_head_fails_closed(self):
        del self.colors['head4.png']
        with self.assertRaises(review.pipe.InputError):review.source_sheet(self.rec)

    def test_legacy_views_unchanged(self):
        for extra,expected in [({'mode':'face','views':[2,4]},['front.png','view2.png','view4.png']),({'mode':'body','views':[2]},['front.png','view2.png']),({'mode':'face','portrait':True,'views':[2,4]},['front.png','view2.png','view4.png'])]:
            self.calls.clear()
            review.source_sheet(dict(id=self.rec['id'],side=False,**extra))
            self.assertEqual(self.calls,expected)

    def test_unchecked_consent_does_not_load_or_expose_source(self):
        # Exercise the actual grant and bridge paths; mock only model digest, record,
        # and already-approved rendered inputs. The source generator stays real.
        g=review.Review(clock=lambda:1000)
        who=b'synthetic-client'
        code=g.bridge(who,'request',{})['code']
        with patch.object(review,'record',return_value=self.rec),patch.object(review,'digest',return_value='synthetic-hash'),patch.object(review,'decode_image',return_value='rendered'):
            g.web('grant',dict(id=self.rec['id'],code=code,sources=False,images=dict(clay='a',texture='b',wire='c')))
            self.assertEqual(self.calls,['model.glb','model.glb'])
            status=g.bridge(who,'status',{})
            self.assertNotIn('source',status['available'])
            with self.assertRaises(review.pipe.InputError):g.bridge(who,'view',dict(reviewId=status['reviewId'],kind='source'))
            g.web('revoke',{})
            self.calls.clear()
            code=g.bridge(who,'request',{})['code']
            g.web('grant',dict(id=self.rec['id'],code=code,sources=True,images=dict(clay='a',texture='b',wire='c')))
            self.assertEqual(self.calls,['model.glb',*self.names,'model.glb'])
            status=g.bridge(who,'status',{})
            sheet=g.bridge(who,'view',dict(reviewId=status['reviewId'],kind='source'))
            self.assertEqual(sheet['mimeType'],'image/jpeg')
            self.assertIn('Body 8 + Head 4',sheet['label'])

if __name__=='__main__':unittest.main()
