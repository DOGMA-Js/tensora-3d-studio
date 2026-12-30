"""Use an isolated job tree and a loopback-only, ephemeral Studio session."""
import http.client
import json
import os
from pathlib import Path
import socket
import tempfile
import threading
import time
import unittest
from unittest import mock

import local_session
import pipeline as pipe
import studio


class HistoryDeletion(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        self.jobs=self.root/'jobs'
        self.jobs.mkdir()
        self.trash=self.jobs/'.history-trash'
        patch=mock.patch.multiple(pipe,ROOT=self.root,JOBS=self.jobs,SAMPLES=self.root/'samples',
                                  active=None,records={})
        patch.start()
        self.addCleanup(patch.stop)
        self.ids=[str(i)*32 for i in (1,2,3)]
        for i,key in enumerate(self.ids):
            (self.jobs/key).mkdir()
            (self.jobs/key/'front.png').write_bytes(key.encode())
            pipe.persist(dict(id=key,mode='face',created=i,status='failed'))
        pipe.restore()

    def start(self):
        with mock.patch.object(studio,'build_id',return_value='test'), \
                mock.patch.object(studio,'app_version',return_value='test'):
            app=self.app=studio.LocalApp(0)
        thread=threading.Thread(target=app.serve_forever,kwargs={'poll_interval':.01},daemon=True)
        thread.start()
        def close():
            app.shutdown()
            thread.join(3)
            app.server_close()
            self.assertFalse(thread.is_alive())
            with socket.socket() as sock:
                self.assertNotEqual(sock.connect_ex(('127.0.0.1',app.server_port)),0)
            print('released',app.server_port,flush=True)
        self.addCleanup(close)
        print('history fixture',self.root,'pid',os.getpid(),'port',app.server_port,flush=True)
        ticket=local_session.make_ticket(app.tickets.master,app.instance)
        status,head,body=self.request('/connect/',ticket,{'Origin':app.origin,'Content-Type':'text/plain'})
        self.assertEqual(status,200)
        self.headers={'Origin':app.origin,'Cookie':head['Set-Cookie'].split(';',1)[0],
                      'X-Studio-Key':json.loads(body)['requestKey'],'X-Studio-History-Delete':'1',
                      'Content-Type':'application/json'}

    def request(self,path,body,headers,method='POST'):
        conn=http.client.HTTPConnection('127.0.0.1',self.app.server_port,timeout=5)
        try:
            conn.request(method,path,body,headers)
            response=conn.getresponse()
            return response.status,dict(response.getheaders()),response.read()
        finally:conn.close()

    def delete(self,keys,**headers):
        return self.request('/api/history/delete',json.dumps(keys),{**self.headers,**headers})[0]

    def intact(self):
        self.assertEqual(set(pipe.records),set(self.ids))
        for key in self.ids:self.assertEqual((self.jobs/key/'front.png').read_bytes(),key.encode())

    def test_local_session_and_explicit_selection(self):
        self.start()
        for header,bad in [('Origin','https://else.invalid'),('Cookie',''),('X-Studio-Key','expired'),
                           ('X-GNM-Client','external'),('X-Studio-History-Delete','0'),('Sec-Fetch-Site','cross-site')]:
            with self.subTest(header=header):
                self.assertEqual(self.delete(self.ids,**{header:bad}),403)
        for name in ('Origin','Cookie','X-Studio-Key','X-Studio-History-Delete'):
            headers=self.headers.copy()
            del headers[name]
            self.assertEqual(self.request('/api/history/delete','[]',headers)[0],403)
        for name in ('Origin','Cookie','X-Studio-Key','X-Studio-History-Delete'):
            # http.client transmits different casing as separate header fields.
            self.assertEqual(self.delete(self.ids,**{name.lower():self.headers[name]}),403)
        self.assertEqual(self.request('/api/history/delete',None,self.headers,'GET')[0],405)
        self.assertEqual(self.delete(self.ids,**{'Content-Type':'text/plain'}),415)
        self.assertEqual(self.request('/api/history/delete','[',self.headers)[0],400)
        for bad in ([],{},None,'all',[False],['body'],['face'],['../jobs'],['F'*32],
                    [{'id':self.ids[0]}],self.ids+['4'*32],self.ids+self.ids):
            self.assertEqual(self.delete(bad),422)
        self.intact()
        first=self.ids[0]
        self.assertEqual(self.delete([first]),200)
        self.assertEqual(self.delete([first]),422)
        self.assertEqual(self.request('/api/file/'+first+'/front.png',None,self.headers,'GET')[0],404)
        self.assertEqual(self.delete(self.ids[1:]),200)
        pipe.restore()
        self.assertEqual(pipe.snapshot()['jobs'],[])
        self.assertEqual(len(list(self.trash.iterdir())),2)
        for key in self.ids:
            self.assertEqual(next(self.trash.glob('*/'+key+'/front.png')).read_bytes(),key.encode())

    def test_generation_edits_grants_and_competing_writes(self):
        self.start()
        with mock.patch.object(pipe,'active',self.ids[0]):
            self.assertEqual(self.delete(self.ids[1:]),409)
        with mock.patch.dict(pipe.records[self.ids[-1]],status='running',cancelled=True):
            self.assertEqual(self.delete(self.ids),409)
        with self.app.sculpt_lock:self.assertEqual(self.delete(self.ids),409)
        with mock.patch.object(self.app.review,'grant',{'until':time.monotonic()+60}):
            self.assertEqual(self.delete(self.ids),409)
        self.assertTrue(self.app.begin_post())
        try:self.assertEqual(self.delete(self.ids),409)
        finally:self.app.end_post()
        self.intact()

    def test_rejects_linked_and_replaced_content(self):
        base=self.jobs/self.ids[-1]
        marker=self.root/'outside.txt'
        marker.write_bytes(b'preserve')
        (base/'nested').mkdir()
        link=base/'nested'/'alias'
        os.link(marker,link)
        with self.assertRaises(pipe.InputError):pipe.delete_history(self.ids)
        self.intact()
        self.assertEqual(marker.read_bytes(),b'preserve')
        link.unlink()
        with mock.patch.object(pipe,'JOBS',self.root):
            with self.assertRaises(pipe.InputError):pipe.delete_history(self.ids)
        (base/'state.json').write_text(json.dumps(pipe.records[self.ids[0]]))
        with self.assertRaises(pipe.InputError):pipe.delete_history(self.ids)
        self.intact()

    def test_legacy_copy_requires_parent_until_independent(self):
        parent,child,other=self.ids
        pipe.records[child].update(editOf=parent,auto=True)
        pipe.persist(pipe.records[child])
        with self.assertRaises(pipe.Busy):pipe.delete_history([other,parent])
        self.intact()
        (self.jobs/child/'auto-report.json').write_text('{}')
        pipe.delete_history([other,parent])
        pipe.records.clear()
        pipe.restore()
        self.assertEqual(list(pipe.records),[child])

    def test_chain_checks_the_leafs_reports_and_allows_selecting_the_chain(self):
        original,middle,leaf=self.ids
        pipe.records[middle].update(editOf=original,auto=True)
        pipe.records[leaf].update(editOf=middle,auto=True,portrait=True,identity=100)
        for key in (middle,leaf):pipe.persist(pipe.records[key])
        (self.jobs/middle/'auto-report.json').write_text('{}')
        (self.jobs/original/'portrait-report.json').write_text('{}')
        with self.assertRaises(pipe.Busy):pipe.delete_history([original])
        self.intact()
        pipe.delete_history(self.ids)
        self.assertEqual(pipe.records,{})

    def test_failed_commit_and_competing_deletes(self):
        rename=Path.rename
        def fail_commit(source,target):
            if source.suffix=='.pending':raise PermissionError('test only')
            return rename(source,target)
        with mock.patch.object(Path,'rename',fail_commit),self.assertRaises(pipe.InputError):
            pipe.delete_history(self.ids)
        self.intact()
        self.assertEqual(list(self.trash.iterdir()),[])
        gate=threading.Barrier(2)
        outcomes=[]
        def attempt():
            gate.wait(timeout=5)
            try:pipe.delete_history(self.ids)
            except pipe.InputError:outcomes.append('conflict')
            else:outcomes.append('committed')
        workers=[threading.Thread(target=attempt) for _ in range(2)]
        for worker in workers:worker.start()
        for worker in workers:worker.join(10)
        self.assertCountEqual(outcomes,['committed','conflict'])
        self.assertEqual(len(list(self.trash.iterdir())),1)
        self.assertEqual(pipe.records,{})

    def test_rollback_and_restart_after_interruption(self):
        rename=Path.rename
        def fail(source,target):
            if source==self.jobs/self.ids[1]:raise PermissionError('test only')
            return rename(source,target)
        with mock.patch.object(Path,'rename',fail),self.assertRaises(pipe.InputError):
            pipe.delete_history(self.ids)
        self.intact()
        pending=self.trash/('a'*32+'.pending')
        pending.mkdir()
        for key in self.ids[:2]:(self.jobs/key).rename(pending/key)
        pipe.records.clear()
        pipe.restore()
        self.intact()
        self.assertFalse(pending.exists())
        pipe.delete_history(self.ids)
        pipe.restore()
        self.assertEqual(pipe.records,{})

