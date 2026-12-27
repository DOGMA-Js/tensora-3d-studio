"""Regression tests for launcher ticket gating and intentional-only shutdown."""
import http.client
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest import mock

import local_session
import studio
import pipeline as pipe


class TicketTests(unittest.TestCase):
    def test_startup_error_dialog_and_log_omit_exceptions(self):
        with tempfile.TemporaryDirectory() as d, \
             mock.patch.object(studio,'prepare_local_dirs'), \
             mock.patch.object(studio,'BASE',Path(d)), \
             mock.patch.object(pipe,'ROOT',Path(d)), \
             mock.patch.object(studio,'launch',side_effect=OSError('private-token-example')), \
             mock.patch.object(studio.startup,'_dialog',return_value=1) as dialog:
            (Path(d)/'logs').mkdir()
            self.assertEqual(studio.open_studio(18584),74)
            dialog.assert_called_once()
            message=dialog.call_args.args[0]
            log=(Path(d)/'logs'/'launcher-error.log').read_text('utf8')
            for text in (message,log):
                self.assertIn('18584',text)
                self.assertIn('files',text)
                self.assertNotIn('private-token-example',text)

    def test_restart_denial_keeps_the_server_running(self):
        marker={'port':18584,'instance':'a'*32,'build':'old','pid':42}
        with mock.patch.object(studio,'prepare_local_dirs'), \
             mock.patch.object(studio,'ready',return_value=False), \
             mock.patch.object(studio,'_read_running_marker',return_value=marker), \
             mock.patch.object(studio,'_health_matches',return_value=True), \
             mock.patch.object(studio,'_launcher_master',return_value=b'test'), \
             mock.patch.object(studio.startup,'_dialog',return_value=7) as box, \
             mock.patch.object(studio,'HTTPConnection') as conn, \
             mock.patch.object(studio.subprocess,'Popen') as spawn:
            self.assertEqual(studio.open_studio(18584),75)
            box.assert_called_once()
            self.assertTrue(box.call_args.args[1]&0x100)
            conn.assert_not_called()
            spawn.assert_not_called()

    def test_restart_refuses_another_instance_or_port(self):
        marker={'port':18584,'instance':'a'*32,'build':'old','pid':42}
        with mock.patch.object(studio,'_read_running_marker',return_value=dict(marker,instance='b'*32)), \
             mock.patch.object(studio,'_health_matches',return_value=True), \
             mock.patch.object(studio,'_launcher_master',return_value=b'test'), \
             mock.patch.object(studio,'HTTPConnection') as conn:
            for port,reason in ((18583,'other'),(18584,'changed')):
                with self.assertRaises(studio.startup.LaunchError) as exc:
                    studio._restart_previous(marker,port,lambda _:True)
                self.assertEqual(exc.exception.reason,reason)
            conn.assert_not_called()

    def test_exit_needs_a_valid_session_and_an_idle_server(self):
        with studio.LocalApp(0) as app:
            worker=threading.Thread(target=app.serve_forever,args=(.02,),daemon=True)
            worker.start()
            marker=dict(port=app.server_port,instance=app.instance,pid=os.getpid(),build='old')
            try:
                with mock.patch.object(studio,'_read_running_marker',return_value=marker):
                    for master,reason in ((os.urandom(32),'session'),(app.tickets.master,'busy')):
                        with mock.patch.object(studio,'_launcher_master',return_value=master), \
                             mock.patch.object(pipe,'active','active-job'), \
                             self.assertRaises(studio.startup.LaunchError) as err:
                            studio._restart_previous(marker,app.server_port,lambda _:True)
                        self.assertEqual(err.exception.reason,reason)
                        self.assertFalse(app._closing)
                        self.assertTrue(worker.is_alive())
            finally:
                app.shutdown()
                worker.join(2)

    def test_single_use_instance_bound_and_expiry(self):
        master=bytes(range(32))
        now=[1000]
        tickets=local_session.Tickets('fake-instance',master,clock=lambda:now[0])
        ticket=local_session.make_ticket(master,'fake-instance',now=1000)
        self.assertFalse(local_session.Tickets('different-instance',master,clock=lambda:now[0]).consume(ticket))
        self.assertFalse(tickets.consume(ticket[:-1] + ('0' if ticket[-1]!='0' else '1')))
        self.assertTrue(tickets.consume(ticket))
        self.assertFalse(tickets.consume(ticket))
        expired=local_session.make_ticket(master,'fake-instance',now=1000)
        now[0]=1121
        self.assertFalse(tickets.consume(expired))

    def test_private_master_file_roundtrip(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'test-session.bin'
            master=bytes(range(32))
            local_session.write_master(path,master)
            self.assertEqual(local_session.read_master(path),master)
            if os.name=='nt':
                self.assertNotEqual(path.read_bytes(),master)
            else:
                self.assertEqual(path.stat().st_mode & 0o777,0o600)
                path.chmod(0o644)
                with self.assertRaises(OSError):
                    local_session.read_master(path)

    def test_stale_live_instance_is_not_killed_or_replaced(self):
        marker={'instance':'old','port':18462,'build':'old','pid':42}
        with mock.patch.object(studio,'ready',return_value=False), \
                mock.patch.object(studio,'_read_running_marker',return_value=marker), \
                mock.patch.object(studio,'_health_matches',return_value=True), \
                mock.patch.object(studio.subprocess,'Popen') as spawn:
            with self.assertRaisesRegex(SystemExit,'No process was killed'):
                studio.launch(18462)
            spawn.assert_not_called()

    def test_update_installs_lock_and_session_code_but_preserves_runtime(self):
        import zipfile
        from launcher_app import updater
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            base=root/'install'
            base.mkdir()
            (base/'tmp').mkdir()
            private=base/'tmp'/'launcher-session.bin'
            private.write_bytes(b'synthetic-private-runtime')
            archive=root/'test.zip'
            with zipfile.ZipFile(archive,'w') as z:
                z.writestr('studio.py','# synthetic update')
                z.writestr('local_session.py','# synthetic session code')
                z.writestr('static/connect.js','// synthetic bootstrap')
                z.writestr('constraints-win-cp312.txt','example==1.0')
                z.writestr('package-lock.json','{}')
                z.writestr('tmp/launcher-session.bin',b'must-not-overwrite')
            result=updater.apply_update_safely(archive,base,new_version='1.0.2')
            self.assertTrue(result.applied)
            self.assertEqual(private.read_bytes(),b'synthetic-private-runtime')
            for name in ('local_session.py','static/connect.js','constraints-win-cp312.txt','package-lock.json'):
                self.assertIn(name,result.updated_files)
            self.assertIn('tmp/launcher-session.bin',result.skipped_protected)

    def test_launcher_uses_fragment_and_does_not_print_secret(self):
        tickets=local_session.Tickets('mock-instance')
        marker={'instance':'mock-instance','port':18462,'build':'test'}
        with mock.patch.object(studio,'ready',return_value=True), \
                mock.patch.object(studio,'_read_running_marker',return_value=marker), \
                mock.patch.object(pipe,'plain_local',return_value=True), \
                mock.patch.object(local_session,'read_master',return_value=tickets.master), \
                mock.patch.object(studio,'open_window',return_value=True) as open_, \
                mock.patch('builtins.print') as printer:
            studio.launch(18462)
            url=open_.call_args.args[0]
            route,token=url.split('#',1)
            self.assertEqual(route,'http://127.0.0.1:18462/connect/')
            self.assertTrue(tickets.consume(token))
            printer.assert_not_called()


class LocalHTTPTests(unittest.TestCase):
    """Loopback only, ephemeral port, synthetic jobs and HTML; no model files."""
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        root=Path(self.folder.name)
        (root/'index.html').write_text('<!doctype html><title>Synthetic studio</title>')
        for patch in (mock.patch.object(studio,'STATIC',root),
                      mock.patch.object(studio,'app_version',return_value='test'),
                      mock.patch.object(studio,'build_id',return_value='test-build'),
                      mock.patch.object(pipe,'plain_local',return_value=True),
                      mock.patch.object(pipe,'snapshot',return_value={'jobs':[],'demos':{}}),
                      mock.patch.object(pipe,'active',None)):
            patch.start()
            self.addCleanup(patch.stop)
        self.server=studio.LocalApp(0)
        self.thread=threading.Thread(target=self.server.serve_forever,
                                     kwargs={'poll_interval':.01},daemon=True)
        self.thread.start()
        self.addCleanup(self.close_server)
        self.cookie=None
        self.key=None

    def close_server(self):
        self.server.shutdown()
        self.thread.join(3)
        self.server.server_close()

    def request(self,method,path,body=None,headers=None):
        conn=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=3)
        try:
            conn.request(method,path,body,headers or {})
            response=conn.getresponse()
            return response.status,dict(response.getheaders()),response.read()
        finally:
            conn.close()

    def login(self):
        ticket=local_session.make_ticket(self.server.tickets.master,self.server.instance)
        headers={'Origin':self.server.origin,'Content-Type':'text/plain'}
        status,response,body=self.request('POST','/connect/',ticket,headers)
        self.assertEqual(status,200)
        self.assertIn('HttpOnly; SameSite=Strict; Path=/',response['Set-Cookie'])
        self.cookie=response['Set-Cookie'].split(';',1)[0]
        self.key=json.loads(body)['requestKey']
        self.assertEqual(self.key,self.server.key)
        return ticket

    def auth_headers(self):
        return {'Origin':self.server.origin,'Cookie':self.cookie,
                'X-Studio-Key':self.key}

    def test_combined_head_controls_are_scoped_and_bounded(self):
        self.login()
        path='/api/jobs'
        data=b'Z'*12
        headers={**self.auth_headers(),'Content-Type':'application/octet-stream',
                 'X-Studio-Mode':'combined','X-Studio-Views':','.join(['1']*11),
                 'X-Front-Size':'1','X-Studio-Ears':'1','X-Studio-Identity':'100',
                 'X-Studio-Head-Pitch':'4','X-Studio-Head-Offset':'-6'}
        with mock.patch.object(pipe,'create',return_value={'ok':True}) as create:
            for name,bad in [('X-Studio-Head-Pitch','-7'),('X-Studio-Head-Pitch','9'),
                             ('X-Studio-Head-Offset','16'),('X-Studio-Head-Offset','-16'),
                             ('X-Studio-Head-Offset','0.5'),('X-Studio-Head-Pitch','1.0')]:
                self.assertEqual(self.request('POST',path,data,{**headers,name:bad})[0],400)
            portrait={**headers,'X-Studio-Mode':'portrait','X-Studio-Views':'1,1,1'}
            self.assertEqual(self.request('POST',path,data[:4],portrait)[0],400)
            self.assertEqual(self.request('POST',path,data,{**headers,'X-Studio-Key':'expired'})[0],403)
            self.assertEqual(self.request('POST',path,data,{**headers,'Origin':'https://example.invalid'})[0],403)
            create.assert_not_called()
            self.assertEqual(self.request('POST',path,data,headers)[0],202)
            self.assertEqual(create.call_args.kwargs['head_pitch'],4)
            self.assertEqual(create.call_args.kwargs['head_offset'],-6)
            del portrait['X-Studio-Head-Pitch'],portrait['X-Studio-Head-Offset']
            self.assertEqual(self.request('POST',path,data[:4],portrait)[0],202)
            self.assertEqual(create.call_args.kwargs['head_pitch'],0)
            self.assertEqual(create.call_args.kwargs['head_offset'],0)

    def test_head_prompt_requires_session_and_serves_only_packaged_text(self):
        route='/api/head-prompt.md'
        self.assertEqual(self.request('GET',route)[0],403)
        self.login()
        headers=self.auth_headers()
        for name,value in [('X-Studio-Key','invalid'),('Cookie',''),('Origin','http://invalid.local')]:
            self.assertEqual(self.request('GET',route,headers={**headers,name:value})[0],403)
        status,response,data=self.request('GET',route,headers=headers)
        self.assertEqual(status,200)
        self.assertTrue(response['Content-Type'].startswith('text/markdown'))
        self.assertEqual(data,(studio.BASE/'docs'/'head-prompt.ko.md').read_bytes())
        self.assertEqual(self.request('GET',route+'?file=other.md',headers=headers)[0],404)
        self.assertEqual(self.request('GET','/docs/head-prompt.ko.md')[0],404)
        with mock.patch.object(pipe,'plain_local',return_value=False):
            self.assertEqual(self.request('GET',route,headers=headers)[0],404)

    def test_native_loopback_cannot_issue_own_session(self):
        status,headers,body=self.request('GET','/')
        self.assertEqual(status,200)
        self.assertNotIn('Set-Cookie',headers)
        self.assertNotIn(self.server.key.encode(),body)
        self.assertEqual(self.request('GET','/api/state')[0],403)
        self.assertEqual(self.request('GET','/health')[0],200)
        forged=local_session.make_ticket(b'x'*32,self.server.instance)
        self.assertEqual(self.request('POST','/connect/',forged,
                         {'Origin':self.server.origin,'Content-Type':'text/plain'})[0],403)

    def test_real_ticket_cookie_and_csrf(self):
        real=local_session.make_ticket(self.server.tickets.master,self.server.instance)
        self.assertEqual(self.request('POST','/connect/',real,
                         {'Origin':'https://invalid.example','Content-Type':'text/plain'})[0],403)
        ticket=self.login()
        self.assertEqual(self.request('POST','/connect/',ticket,
                         {'Origin':self.server.origin,'Content-Type':'text/plain'})[0],403)
        status,_,body=self.request('GET','/',headers={'Cookie':self.cookie})
        self.assertEqual(status,200)
        # A cookie leaked to a different localhost port is not sufficient
        # to fetch this request key. It was issued only by the launcher ticket.
        self.assertNotIn(self.server.key.encode(),body)
        self.assertEqual(self.request('GET','/api/state',headers=self.auth_headers())[0],200)
        self.assertEqual(self.request('GET','/api/state',headers={'Cookie':self.cookie})[0],403)
        other_port='http://127.0.0.1:'+str(18468 if self.server.server_port!=18468 else 18462)
        leaked={'Cookie':self.cookie,'Origin':other_port,'Sec-Fetch-Site':'same-site'}
        self.assertEqual(self.request('GET','/',headers=leaked)[0],403)
        self.assertEqual(self.request('GET','/api/state',headers=leaked)[0],403)
        # Even if only a host cookie reached another local native process, an
        # originless native GET cannot reissue the API key.
        self.assertNotIn(self.key.encode(),self.request('GET','/',headers={'Cookie':self.cookie})[2])

    def test_close_and_resume_do_not_stop_server(self):
        self.login()
        self.assertEqual(self.request('POST','/api/bye','',self.auth_headers())[0],200)
        # Simulate service actions long after pagehide; no timer remains to
        # confuse an inactive/suspended second browser window with closure.
        for _ in range(3):
            self.server.service_actions()
        self.assertFalse(self.server._shutdown_started)
        self.assertEqual(self.request('GET','/health')[0],200)
        self.assertEqual(self.request('GET','/api/state',headers=self.auth_headers())[0],200)

    def test_stop_waits_for_fitting_and_in_flight_posts(self):
        self.login()
        with mock.patch.object(pipe,'active','synthetic-job'):
            self.assertEqual(self.request('POST','/api/exit','',self.auth_headers())[0],409)
        self.assertTrue(self.server.begin_post())
        try:
            self.assertEqual(self.request('POST','/api/exit','',self.auth_headers())[0],409)
        finally:
            self.server.end_post()
        self.assertFalse(self.server._shutdown_started)

    def test_stop_waits_for_review_edit(self):
        self.login()
        with self.server.review.lock:
            self.server.review.grant={'working':True,'until':time.monotonic()+60}
        try:
            self.assertEqual(self.request('POST','/api/exit','',self.auth_headers())[0],409)
        finally:
            with self.server.review.lock:self.server.review.grant=None
        self.assertFalse(self.server._shutdown_started)

    def test_explicit_stop_ends_server_and_rejects_new_work(self):
        self.login()
        self.assertEqual(self.request('POST','/api/exit','',self.auth_headers())[0],200)
        self.thread.join(3)
        self.assertFalse(self.thread.is_alive())
        self.assertTrue(self.server._shutdown_started)
        self.assertEqual(self.server.stop_reason,'stop-button')
        self.assertFalse(self.server.begin_post())


if __name__=='__main__':
    unittest.main()
