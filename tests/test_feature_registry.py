import unittest, tempfile, json, threading, shutil
from http.client import HTTPConnection
from pathlib import Path
import feature_registry as fr
import studio,local_session

def setup_dev(root):
    (root/'tmp').mkdir(exist_ok=True)
    git=root/'metadata'/'worktrees'/'dev'
    git.mkdir(parents=True)
    (git/'HEAD').write_text('ref: refs/heads/dev\n',encoding='utf8')
    (git/'gitdir').write_text(str(root/'.git'),encoding='utf8')
    (root/'.git').write_text('gitdir: '+str(git),encoding='utf8')
    (root/'tmp/developer-features.enabled').write_bytes(b'local-dev-only\n')
    shutil.copyfile(studio.BASE/'feature-registry.json',root/'feature-registry.json')
    return fr.Registry(root)

class Features(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.store=setup_dev(self.root)
    def test_old_hair_layout_gets_disabled_optics_without_rewriting_settings(self):
        rows = self.store.snapshot()['features']
        old = [r for r in rows if r['id'] != 'hairOptics']
        old_lab = [dict(r, state='lab', on=False) if r['id'] in ('hairAtelier','keepAppliedHair') else r for r in old]
        original = json.dumps(dict(features=old, previous=old_lab, serial=1))
        self.store.local.write_text(original, encoding='utf8')
        upgraded = self.store.snapshot()
        for name, source in [('features',old), ('previous',old_lab)]:
            self.assertEqual(upgraded[name][:-1], source)
            self.assertEqual(upgraded[name][-1], dict(id='hairOptics', state='lab', place='hair', on=False))
        self.assertEqual(self.store.local.read_text('utf8'), original)
        self.assertRaises(ValueError, fr.validate, old)

    def test_rollback_and_release(self):
        orig=self.store.snapshot()
        def save(view,rows):
            return self.store.change(dict(action='save',revision=view['revision'],features=rows))
        changed=[dict(r,state='dev') if r['id']=='photoDepth' else r for r in orig['features']]
        update=save(orig,changed)
        self.assertEqual(fr.Registry(self.root).snapshot(),update)
        self.assertEqual(update['previous'],orig['features'])
        self.assertRaises(fr.Conflict,save,orig,changed)
        result=self.store.change(dict(action='release',revision=update['revision'],features=changed))
        self.assertEqual(next(r for r in result['features'] if r['id']=='photoDepth')['state'],'off')
        self.assertNotIn('previous',result)
        self.assertEqual(save(update,update['previous'])['features'],orig['features'])
    def test_invalid_and_revoked(self):
        data=self.store.snapshot()
        for change in ({'id':'foo'},{'place':'../../foo'},{'state':'x'}, {'on':1},{'path':'file'}):
            rows=[dict(r,**change) if i==0 else r for i,r in enumerate(data['features'])]
            self.assertRaises(ValueError,fr.validate,rows)
        for key in ('region','hairAtelier','adaptiveRig'):
            rows=[dict(r,state='off',on=False) if r['id']==key else r for r in data['features']]
            self.assertRaises(ValueError,fr.validate,rows)
        self.assertFalse(self.store.local.exists())
        (self.root/'metadata/worktrees/dev/HEAD').write_text('ref: refs/heads/main')
        self.assertFalse(self.store.editable())
        self.assertRaises(PermissionError,self.store.change,dict(action='save',revision=data['revision'],features=data['features']))
    def test_disabled_execution_paths(self):
        data=self.store.snapshot()
        disabled=[dict(row,state='off',on=False) for row in data['features']]
        self.store.change(dict(action='save',revision=data['revision'],features=disabled))
        for path in ('history/delete','region/id/save','bust-topology/id','atlas-v5/id/preview'):
            self.assertFalse(self.store.permits('/api/'+path,{}))
        for name in ('Defer-Ears','Hair-V10','Atlas-Prefit','Limb-Preset','Axilla-Guard','Human-Delight','Photo-Depth'):
            self.assertFalse(self.store.permits('/api/jobs',{'X-Studio-'+name:'1'}))
        self.assertTrue(self.store.permits('/api/jobs',{}))
        self.assertTrue(self.store.permits('/api/export/body/glb',{}))
        self.assertFalse(self.store.permits('/api/rig/job/model/preview',{'X-Tensora-Rig':'2.7.4'}))
        for tool in ('delight','limbs'):
            self.assertFalse(self.store.permits('/api/finish/job/save',{},tool=tool))

    def test_authenticated_round_trip(self):
        app=studio.LocalApp(0)
        self.addCleanup(app.server_close)
        app.features=self.store
        thread=threading.Thread(target=app.serve_forever,daemon=True)
        thread.start()
        self.addCleanup(thread.join,3)
        self.addCleanup(app.shutdown)
        def request(path='/api/feature-manager',data=None,**headers):
            c=HTTPConnection('127.0.0.1',app.server_port,timeout=4)
            try:
                c.request('POST' if data is not None else 'GET',path,data,headers)
                r=c.getresponse()
                return r.status,r.getheader('Set-Cookie'),r.read()
            finally:c.close()
        self.assertEqual(request()[0],403)
        code,cookie,raw=request('/connect/',local_session.make_ticket(app.tickets.master,app.instance),Origin=app.origin,**{'Content-Type':'text/plain'})
        self.assertEqual(code,200)
        h={'X-Studio-Key':json.loads(raw)['requestKey'],'Cookie':cookie.split(';')[0],'Content-Type':'application/json','Origin':app.origin}
        code,_,raw=request(**h)
        self.assertEqual(code,200)
        data=json.loads(raw)
        rows=data['features']
        next(r for r in rows if r['id']=='photoDepth').update(state='stable',on=True)
        body=json.dumps(dict(features=rows,action='save',revision=data['revision'])).encode()
        for extra in [{'X-GNM-Client':'1'},{'Cookie':'invalid'},{'X-Studio-Key':'wrong'},{'Origin':'http://localhost:1'}]:
            self.assertEqual(request(data=body,**{**h,**extra})[0],403)
        self.assertEqual(request(data=body,**h)[0],200)
        self.assertEqual(request(data=body,**h)[0],409)
        self.assertEqual(json.loads(request(**h)[2])['features'],rows)
        self.assertIn(b'studio-features',request('/',**h)[2])
        (self.root/'tmp/developer-features.enabled').unlink()
        self.assertEqual(request(**h)[0],404)
        self.assertEqual(request(data=body,**h)[0],404)
        self.assertEqual(request('/developer/feature-manager.js',**h)[0],404)
        self.assertNotEqual(self.store.snapshot()['features'],rows)
