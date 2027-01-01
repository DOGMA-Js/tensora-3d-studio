"""TENSORA 3D Studio by CHIEFLEE. Standard-library localhost app, no remote APIs or CDNs."""
import hashlib
import tempfile
from contextlib import contextmanager
import os, sys, time, json, secrets, threading, socket, re, subprocess, shutil, argparse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from http.client import HTTPConnection, HTTPException
from http.cookies import CookieError, SimpleCookie
from pathlib import Path
from urllib.parse import urlsplit
import pipeline as pipe
from engine import export_folder
import review
import local_session
import feature_registry
from launcher_app import startup

BASE=pipe.ROOT
STATIC=BASE/'static'
WELCOME_ASSETS=frozenset(('docs/landing.css','docs/landing.js','static/mark.svg',
    'static/files/Manrope.woff2','static/files/Manrope-LICENSE','docs/media/clean-expressions.mp4'))
# The launcher and local service must identify the same release.
TAG='TENSORA-3D-Studio/1.2.0'
EXAMPLE_C_SHA256='224781e1890ca2dc5a354e825f96ef8f4ef385868c2b7ede6ec3b0d4a4ac3b26'
MIME={'.js':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.woff2':'font/woff2','.svg':'image/svg+xml','.jpg':'image/jpeg','.png':'image/png','.glb':'model/gltf-binary','.obj':'application/octet-stream','.ico':'image/x-icon'}
types='Content-Type'
PHOTO_LAB_HEADERS={
    'X-Studio-View-Shape':'view_shape',
    'X-Studio-Photo-Blend':'photo_blend',
    'X-Studio-Neck-Tilt':'neck_tilt',
    'X-Studio-Clear-Cornea':'clear_cornea',
}
EXPORTS=BASE/'exports'

def prepare_local_dirs():
    for name in ('tmp','logs','jobs','exports'):
        local=BASE/name
        if os.path.lexists(local) and not pipe.plain_local(local,directory=True):
            raise SystemExit(f'Invalid local directory: {name}')
        local.mkdir(exist_ok=True)

def mcp_config(port):
    """Build the local stdio settings on demand. Never take a path from the request."""
    entry = BASE / 'mcp' / 'server.mjs'
    if not pipe.plain_local(entry):
        return None
    # An explicit override supports portable runtimes and GUI clients without PATH.
    # Do not run discovery commands or inspect another application's settings.
    command = 'node'
    override = os.environ.get('GNM_NODE')
    if override:
        node = Path(override)
        if not node.is_absolute() or node.as_posix().startswith('//') or not node.is_file():
            return None
        command = str(node)
    else:
        binary = 'node.exe' if os.name == 'nt' else 'node'
        for directory in os.get_exec_path():
            folder = Path(directory)
            if not folder.is_absolute() or folder == BASE or folder.as_posix().startswith('//'):
                continue
            node = folder / binary
            if node.is_file() and os.access(node, os.X_OK):
                command = str(node)
                break
    return {'mcpServers': {'gnm-studio': {
        'command': command, 'args': [entry.as_posix()],
        'env': {'GNM_STUDIO_PORT': str(port)}
    }}}

def reveal_exports():
    if os.name=='nt':
        os.startfile(str(EXPORTS))
    else:
        subprocess.Popen(['open' if sys.platform=='darwin' else 'xdg-open',str(EXPORTS)],
                         stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)

def atomic_copy(src,dest,expected):
    """Publish a verified export only after the entire file is on disk."""
    with tempfile.NamedTemporaryFile(dir=dest.parent,delete=False) as fp:
        temp=Path(fp.name)
        try:
            with src.open("rb") as reader:shutil.copyfileobj(reader,fp,131072)
            fp.flush()
            os.fsync(fp.fileno())
        except BaseException:
            fp.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        with temp.open("rb") as reader:
            if hashlib.file_digest(reader,"sha256").hexdigest()!=expected:
                raise pipe.InputError("저장 중 원본이 변경되었습니다.")
        if os.name=="nt":os.rename(temp,dest)
        else:os.link(temp,dest)
    finally:
        temp.unlink(missing_ok=True)

def deliver(key,ext,open_folder=False,folder=None):
    baseline=ext=='base'
    if baseline:ext='glb'
    src=pipe.display_file(key,'base.glb' if baseline else 'model.'+ext)
    if not src:return None
    digest=hashlib.file_digest
    def sha(f):
        with f.open('rb') as fp:return digest(fp,'sha256').hexdigest()
    with pipe.LOCK:
        if key in ('face','body'):mode=key;prefix='Sample'
        else:
            r=pipe.records[key]
            mode='Combined' if r.get('combined') else r['mode'];prefix=time.strftime('%Y%m%d-%H%M%S',time.localtime(r['created']))+'-'+key[:6]
        if folder is None:
            EXPORTS.mkdir(exist_ok=True)
            if not pipe.plain_local(EXPORTS,directory=True):raise pipe.InputError('내보내기 폴더 위치를 확인해 주세요.')
            out=EXPORTS
        else:
            out=export_folder.checked(folder)
        regular=pipe.plain_local if folder is None else export_folder.regular
        fingerprint=sha(src)
        name='GNM-'+mode.title()+'-'+prefix+('-Base-' if baseline else '-')+fingerprint[:8]+'.'+ext
        dest=out/name
        if dest.parent!=out or (os.path.lexists(dest) and not regular(dest)):raise pipe.InputError('내보내기 경로가 변경되었습니다.')
        if open_folder:
            if not dest.is_file():raise pipe.InputError('먼저 파일을 저장하세요.')
            reveal_exports()
        else:
            if not dest.exists():
                atomic_copy(src,dest,fingerprint)
            if not regular(dest) or sha(dest)!=fingerprint:raise pipe.InputError('같은 이름의 다른 파일이 있습니다. 내보내기 폴더를 확인해 주세요.')
        return {'file':name,'path':'exports/'+name,'bytes':dest.stat().st_size}

class LocalApp(ThreadingHTTPServer):
    reveal_exports=staticmethod(reveal_exports)
    allow_reuse_address=False
    daemon_threads=True
    def server_bind(self):
        if hasattr(socket,'SO_EXCLUSIVEADDRUSE'):self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()
    def __init__(self,port):
        super().__init__(('127.0.0.1',port),Handler)
        self.host=f'127.0.0.1:{self.server_port}';self.origin='http://'+self.host
        self.key=secrets.token_urlsafe(32)
        self.cookie=secrets.token_urlsafe(32)
        self.name='gnm_'+str(self.server_port)
        self.slots=threading.BoundedSemaphore(2)
        self.instance=secrets.token_hex(16)
        self.features=feature_registry.Registry(BASE)
        self.version=app_version()
        self.build=build_id()[:8]
        self.review=review.Review()
        self.tickets=local_session.Tickets(self.instance)
        self.sculpt_lock=threading.Lock()
        self._life_lock=threading.Lock()
        self._shutdown_started=False
        self.stop_reason='interrupted'
        self._closing=False
        self._posts=0
        self.destinations=export_folder.Destinations()
    def begin_post(self):
        with self._life_lock:
            if self._closing:return False
            self._posts+=1
            return True
    def end_post(self):
        with self._life_lock:self._posts-=1
    def _busy_work(self):
        if self.sculpt_lock.locked():return True
        # The POST counter covers in-flight uploads, rig exports and MCP edits.
        import rig_service
        if rig_service.lock.locked():return True
        with pipe.LOCK:
            if pipe.active:return True
        with self.review.lock:
            return bool(self.review.grant and self.review.grant.get('working'))
    def reserve_shutdown(self):
        with self._life_lock:
            if self._closing or self._posts or self._busy_work():return False
            self._closing=True
            return True
    def release_shutdown(self):
        with self._life_lock:
            if not self._shutdown_started:self._closing=False
    def request_shutdown(self,reason):
        with self._life_lock:
            if not self._closing or self._shutdown_started:return
            self._shutdown_started=True
            self.stop_reason=reason
        threading.Thread(target=self.shutdown,daemon=True).start()
    def service_actions(self):
        # Browser pagehide/heartbeat cannot distinguish closure from hidden
        # tabs, suspension and sleep. Only explicit Stop/Apply may shut down.
        self.review.expire()
    def get_request(self):
        s,a=super().get_request()
        s.settimeout(30)
        return s,a

class Handler(BaseHTTPRequestHandler):
    server_version='TENSORA 3D Studio'
    sys_version=''
    def log_message(self,*args):pass
    def headers_for(self,status,content,length,extra=None):
        self.send_response(status)
        self.send_header('Content-Type',content)
        self.send_header('Content-Length',str(length))
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Cache-Control','private, max-age=3600' if content=='font/woff2' else 'no-store')
        self.send_header('Permissions-Policy','camera=(), microphone=(), geolocation=()')
        media="media-src 'self'; " if self.path=='/welcome/' else ''
        self.send_header('Content-Security-Policy',media+"default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; font-src 'self'; connect-src 'self' blob:; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'; worker-src 'self' blob:")
        for k,v in (extra or {}).items():self.send_header(k,v)
        self.end_headers()
    def reply(self,status,obj,content='application/json; charset=utf-8',extra=None):
        buf=obj if isinstance(obj,bytes) else json.dumps(obj,ensure_ascii=False).encode('utf8')
        self.headers_for(status,content,len(buf),extra)
        self.wfile.write(buf)
    def error(self,status,msg="요청을 처리할 수 없습니다."):self.reply(status,{'error':msg})
    def file(self,path):
        # Only the two explicit model download routes below can set this
        # destination. Other file responses are always read-only streams.
        folder=getattr(self,'model_folder',None)
        if folder is not None and self.path.startswith(('/api/atlas-v5/','/api/bust-topology/')):
            folder=export_folder.checked(folder)
            with path.open('rb') as fp:
                digest=hashlib.file_digest(fp,'sha256').hexdigest()
            key=self.path.split('/')[3][:8]
            kind='topology-v4' if self.path.startswith('/api/bust-topology/') else 'Atlas-V5-'+self.path.split('/')[-1]
            name=f'TENSORA-{key}-{kind}-{digest[:8]}{path.suffix}'
            dest=folder/name
            if not os.path.lexists(dest):atomic_copy(path,dest,digest)
            if not export_folder.regular(dest):raise pipe.InputError('내보내기 경로가 변경되었습니다.')
            with dest.open('rb') as fp:
                if hashlib.file_digest(fp,'sha256').hexdigest()!=digest:raise pipe.InputError('같은 이름의 다른 파일이 있습니다.')
            result=dict(file=name,bytes=dest.stat().st_size)
            return self.reply(200,self.server.destinations.receipt(folder,result))
        if path and path.is_file() and path.suffix in MIME:
            with path.open('rb') as f:
                self.headers_for(200,MIME[path.suffix],os.fstat(f.fileno()).st_size)
                shutil.copyfileobj(f,self.wfile,131072)
        else:self.error(404)
    def welcome(self,name):
        # Reuse only the site's first section. Never expose a directory or issue a session here.
        if not name:
            page=BASE/'index.html'
            if not pipe.plain_local(page):return self.error(404)
            html=page.read_text('utf-8')
            # Only the local welcome page opts out. The published site is independent.
            html=html.replace('<html lang="en">','<html lang="en" translate="no" class="notranslate">',1)
            html=html.replace('<head>','<head><meta name="google" content="notranslate">',1)
            html=re.sub(r'<!-- web-only -->.*?<!-- /web-only -->','',html,flags=re.S)
            html=html.replace('<body id="top">','<body id="top" data-welcome>')
            html=html.replace('<a class="button" href="#install"><span data-ko="Windows 설치 안내">Windows setup</span>',
                              '<a class="button" href="/"><span data-ko="Studio 시작">Open Studio</span>')
            return self.reply(200,html.encode('utf-8'),'text/html; charset=utf-8')
        if name not in WELCOME_ASSETS:return self.error(404)
        path=BASE/name
        if not pipe.plain_local(path):return self.error(404)
        if name.endswith('-LICENSE'):return self.reply(200,path.read_bytes(),'text/plain; charset=utf-8')
        if path.suffix!='.mp4':return self.file(path)
        with path.open('rb') as stream:
            size=os.fstat(stream.fileno()).st_size
            start,end,status=0,size-1,200
            headers={'Accept-Ranges':'bytes'}
            requested=self.headers.get('Range')
            if requested:
                match=re.fullmatch(r'bytes=([0-9]{0,18})-([0-9]{0,18})',requested)
                if match and any(match.groups()):
                    left,right=match.groups()
                    start=int(left) if left else max(0,size-int(right))
                    end=min(int(right),size-1) if left and right else size-1
                else:start=size
                if start>end:return self.reply(416,b'','video/mp4',{'Content-Range':f'bytes */{size}'})
                headers['Content-Range']=f'bytes {start}-{end}/{size}'
                status=206
            remaining=end-start+1
            self.headers_for(status,'video/mp4',remaining,headers)
            stream.seek(start)
            while remaining:
                chunk=stream.read(min(131072,remaining))
                if not chunk:break
                self.wfile.write(chunk)
                remaining-=len(chunk)
    def session_cookie(self):
        try:
            cookies=SimpleCookie()
            if len(self.headers.get_all('Cookie',[]))!=1:return False
            cookies.load(self.headers.get('Cookie',''))
            return self.server.name in cookies and secrets.compare_digest(
                cookies[self.server.name].value.encode(),self.server.cookie.encode())
        except (CookieError,ValueError,KeyError):return False
    def connection_page(self):
        page=(
            '<!doctype html><html lang="ko" translate="no" class="notranslate"><meta charset="utf-8"><meta name="google" content="notranslate"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>TENSORA 3D Studio</title><h1>TENSORA 3D Studio</h1>'
            '<p id="connect-message">시작 파일로 스튜디오를 열어 주세요. / Open Studio using its launcher.</p>'
            '<script src="/static/connect.js" defer></script></html>')
        return self.reply(200,page.encode('utf-8'),'text/html; charset=utf-8')
    def auth(self,post):
        s=self.server;h=self.headers
        if h.get_all('Host')!=[s.host]:return False
        if h.get('Origin',None if post else s.origin)!=s.origin:return False
        if h.get('Sec-Fetch-Site','same-origin') not in ('same-origin','none'):return False
        if self.path.startswith('/api/'):
            if not self.session_cookie():return False
            if not secrets.compare_digest(h.get('X-Studio-Key','').encode(),s.key.encode()):return False
        return True
    def sculpt(self,key,action,n):
        """Only the local UI can preview a completed job or save a new revision."""
        from engine import mesh_edit
        s=self.server
        if ('X-GNM-Client' in self.headers or self.headers.get_all('Origin',[s.origin])!=[s.origin]
                or len(self.headers.get_all('Cookie',[]))!=1 or len(self.headers.get_all('X-Studio-Key',[]))!=1):
            return self.error(403)
        if action!='catalog':
            if not 0<n<=98304:return self.error(413)
            if self.headers.get_content_type()!='application/json':return self.error(415)
            raw=self.rfile.read(n)
            if len(raw)!=n:return self.error(400)
            try:changes=json.loads(raw.decode('utf8'))
            except (ValueError,RecursionError):return self.error(400)
        if not s.sculpt_lock.acquire(False):raise pipe.Busy('조형을 처리하고 있습니다. 잠시 후 다시 시도해 주세요.')
        try:
            with pipe.LOCK:
                if pipe.active:raise pipe.Busy('생성이 끝난 뒤 조형해 주세요.')
                record=(pipe.demos() if key in ('face','body') else pipe.records).get(key)
                source=pipe.file_for(key,'model.glb')
                if not record or record.get('status')!='done' or not source:return self.error(404)
                record=record.copy()
            if action=='catalog':
                from engine.sculpt_detail import catalog
                return self.reply(200,catalog(source,record['mode']))
            from engine import photo_hull
            if action=='guide':
                if changes=={}:
                    guide=photo_hull.get(source,record['mode'],trace_ears=bool(record.get('pendingEars')))
                elif set(changes)=={'traceEars'} and changes['traceEars'] is True:
                    guide=photo_hull.get(source,record['mode'],trace_ears=True)
                else:return self.error(422)
                if not guide.views:return self.error(422,'사진에서 외곽을 찾지 못했습니다.')
                return self.reply(200,guide.payload())
            try:mesh_edit.validate_manual(changes,record['mode'])
            except ValueError:return self.error(422,'이 모델의 조형 항목과 범위를 확인해 주세요.')
            digest=review.digest(source)
            guided_values=mesh_edit.split_guided(changes)[1]
            if record.get('pendingEars') and any(k.startswith('guideEar') for k in guided_values) and not changes.get('traceEars'):
                return self.error(422,'귀 윤곽을 다시 확인한 뒤 저장해 주세요.')
            guided=bool(guided_values)
            def version():
                if not guided:return digest
                stamp=photo_hull.fingerprint(source.parent,record['mode'])
                return hashlib.sha256((digest+stamp).encode()).hexdigest()
            expected=version()
            if action=='preview':
                detail=record.get('surfaceStats')
                hair=record.get('hairV10Stats')
                options={'detail_key':detail['positionKey']} if detail else {}
                if hair:
                    options['hair_preview']=(pipe._checked_file(source.with_name('hair-model.glb')),hair['positionKey'])
                data=mesh_edit.manual_preview(source,record['mode'],changes,**options)
                return self.reply(200,data,'application/octet-stream',{'X-Studio-Source':expected})
            if self.headers.get_all('X-Studio-Source')!=[expected]:
                return self.error(409,'원본이 변경되었습니다. 작업 기록에서 다시 열어 주세요.')
            if not pipe._local(pipe.JOBS,directory=True):return self.error(409)
            if shutil.disk_usage(pipe.JOBS).free<512*1024**2:
                return self.error(409,'사본을 저장하려면 512MB 이상의 여유 공간이 필요합니다.')
            previous=record.get('editInfo',{}).get('revision',0)
            revision=previous+1 if type(previous) is int and 0<=previous<1000000 else 1
            with pipe.revision_workspace() as tmp:
                folder=Path(tmp)/'copy'
                new,_=pipe.stage_revision(folder,record,changes,revision,digest,manual=True)
                if guided and (expected!=version() or photo_hull.fingerprint(folder,record['mode'])!=photo_hull.fingerprint(source.parent,record['mode'])):
                    raise pipe.Busy('원본 사진이 변경되었습니다. 작업 기록에서 다시 열어 주세요.')
                with pipe.LOCK:
                    current=pipe.file_for(key,'model.glb')
                    if pipe.active or not current or review.digest(current)!=digest:
                        raise pipe.Busy('원본이 변경되었습니다. 작업 기록에서 다시 열어 주세요.')
                    dest=pipe.JOBS/new['id']
                    if not pipe._local(pipe.JOBS,directory=True) or os.path.lexists(dest) or new['id'] in pipe.records:
                        return self.error(409)
                    folder.rename(dest)
                    pipe.records[new['id']]=new
            return self.reply(201,new)
        except (pipe.Busy,pipe.InputError):raise
        except (ValueError,KeyError,IndexError,FileNotFoundError) as exc:
            raise pipe.InputError('메시와 로컬 GNM 모델을 확인하거나 조절 폭을 줄여 주세요.') from exc
        finally:s.sculpt_lock.release()
    def handle_route(self,post=False):
        s=self.server;u=self.path
        self.model_folder=None
        if review.route(self,post):return
        if not self.auth(post):return self.error(403,"이 창에서 연결할 수 없습니다. 스튜디오를 다시 열어 주세요.")
        if self.headers.get("Transfer-Encoding"):return self.error(400)
        if post and not s.features.permits(u,self.headers):
            return self.error(409,'사용할 수 없는 기능입니다. 설정을 확인하고 작업을 저장한 뒤 다시 열어 주세요.')
        if u=='/api/feature-manager':
            return feature_registry.manage(self,post)
        if u=='/developer/feature-manager.js':
            if post or not self.session_cookie() or not s.features.editable():return self.error(404)
            module=BASE/'tools'/'feature-manager.js'
            if not pipe.plain_local(module):return self.error(404)
            return self.reply(200,module.read_bytes(),MIME['.js'])
        if u=='/connect/':
            if not post:return self.connection_page()
            h=self.headers
            if (h.get_all('Origin')!=[s.origin] or 'X-GNM-Client' in h
                    or h.get_content_type()!='text/plain'
                    or len(h.get_all('Content-Length',[]))!=1):
                return self.error(403)
            n=h.get('Content-Length','')
            if not re.fullmatch(r'[0-9]{1,3}',n) or not 0<int(n)<=128:return self.error(400)
            body=self.rfile.read(int(n))
            try:ticket=body.decode('ascii')
            except UnicodeError:return self.error(403)
            if len(body)!=int(n) or not s.tickets.consume(ticket):return self.error(403)
            # Cookies are host scoped, not port scoped. Do not reissue the
            # request key from a cookie-only GET; only this one-use exchange
            # can deliver it, and the browser retains it in its current tab.
            return self.reply(200,{'ok':True,'requestKey':s.key},extra={
                'Set-Cookie':f'{s.name}={s.cookie}; HttpOnly; SameSite=Strict; Path=/'})
        blender=re.fullmatch(r'/api/blender/(status|choose|reset)',u)
        if blender:
            if not post:return self.error(405)
            h=self.headers
            if ('X-GNM-Client' in h or h.get_all('Origin')!=[s.origin]
                    or len(h.get_all('X-Studio-Key',[]))!=1 or len(h.get_all('Cookie',[]))!=1):
                return self.error(403)
            if h.get_all('Content-Length')!=['0']:return self.error(400)
            from engine import blender_path, studio_look
            return self.reply(200,blender_path.configure(blender[1],studio_look.installation))
        if u=='/api/history/delete':
            if not post:return self.error(405)
            h=self.headers
            if ('X-GNM-Client' in h or h.get_all('Origin')!=[s.origin]
                    or len(h.get_all('X-Studio-Key',[]))!=1 or len(h.get_all('Cookie',[]))!=1
                    or h.get_all('X-Studio-History-Delete')!=['1']):
                return self.error(403)
            if h.get_all('Content-Type')!=['application/json']:return self.error(415)
            if len(h.get_all('Content-Length',[]))!=1:return self.error(411)
            size=h['Content-Length']
            if not re.fullmatch('[0-9]{1,7}',size) or not 0<int(size)<=1048576:return self.error(413)
            body=self.rfile.read(int(size))
            if len(body)!=int(size):return self.error(400)
            try:keys=json.loads(body.decode('utf-8'))
            except (ValueError,RecursionError):return self.error(400)
            # No uploads, revisions, exports, grant changes or shutdown may
            # enter between the last safety check and the directory moves.
            with s._life_lock:
                if s._closing or s._posts!=1 or s._busy_work():
                    raise pipe.Busy('진행 중인 작업이 끝나면 다시 시도해 주세요.')
                with s.review.lock:
                    s.review.expire()
                    if s.review.grant:
                        raise pipe.Busy('기존 검수 연결을 해제한 뒤 다시 시도해 주세요.')
                    result=pipe.delete_history(keys)
            return self.reply(200,result)
        if u=='/api/mcp-config':
            if not post:return self.error(405)
            if ('X-GNM-Client' in self.headers or self.headers.get_all('Origin')!=[s.origin]
                    or len(self.headers.get_all('X-Studio-Key',[]))!=1
                    or len(self.headers.get_all('Cookie',[]))!=1):
                return self.error(403)
            if self.headers.get_all('Content-Length')!=['0']:return self.error(400)
            config=mcp_config(s.server_port)
            if not config:return self.error(409)
            return self.reply(200,config)
        if post:
            if len(self.headers.get_all('Content-Length',[]))!=1:return self.error(411)
            try:n=int(self.headers.get('Content-Length'))
            except ValueError:return self.error(400)
            combined=u=='/api/jobs' and self.headers.get('X-Studio-Mode')=='combined'
            if n<0 or n>(12 if combined else 4)*pipe.LIMIT:return self.error(413,"한 장에 16MB까지 사용할 수 있습니다.")
            reveal_folder=re.fullmatch(r'/api/export-folder/([a-f0-9]{32})',u)
            if reveal_folder or 'X-Studio-Choose-Folder' in self.headers:
                h=self.headers
                if ('X-GNM-Client' in h or h.get_all('Origin')!=[s.origin]
                        or len(h.get_all('Cookie',[]))!=1 or len(h.get_all('X-Studio-Key',[]))!=1):
                    return self.error(403)
                if reveal_folder:
                    if n:return self.error(400)
                    s.destinations.reveal(reveal_folder[1])
                    return self.reply(200,{'ok':True})
                if h.get_all('X-Studio-Choose-Folder')!=['1']:return self.error(400)
                allowed=re.fullmatch(r'/api/(?:export/(?:face|body|[a-f0-9]{32})/(?:glb|obj|base)|'
                    r'rig/(?:face|body|[a-f0-9]{32})/(?:model|base)/(?:export|blend)|'
                    r'atlas-v5/[a-f0-9]{32}/(?:glb|obj|rig)|bust-topology/[a-f0-9]{32})',u)
                if not allowed or n>65536 or (n and u.startswith(('/api/export/','/api/bust-topology/'))):
                    return self.error(400)
                if os.name=='nt':
                    self.model_folder=s.destinations.choose()
                    if self.model_folder is None:
                        if n:self.rfile.read(n)
                        return self.reply(200,{'cancelled':True})
            if u=='/api/jobs':
                if self.headers.get_content_type()!='application/octet-stream':return self.error(415)
                if any(len(self.headers.get_all(k,[]))>1 for k in
                       ('X-Studio-Mode','X-Studio-Defer-Ears','X-Studio-Hair-V10','X-Studio-Hair-Style','X-Studio-Hair-Parting','X-Studio-Hair-Color','X-Studio-Hair-Quality','X-Studio-Auto','X-Studio-Skin-Fill','X-Studio-Photo-Preset','X-Studio-Skin-Gradient','X-Studio-Chest','X-Studio-Axilla-Guard','X-Studio-Human-Delight','X-Studio-Photo-Depth','X-Studio-Atlas-Prefit','X-Studio-Hand-Texture','X-Studio-Foot-Texture','X-Studio-Limb-Shape','X-Studio-Limb-Preset','X-Studio-Identity','X-Studio-Ears','X-Studio-Profile','X-Studio-Distance','X-Studio-Head-Pitch','X-Studio-Head-Offset','X-Studio-Texture-Projection','X-Front-Size','X-Studio-Views','X-Studio-Settings','X-Studio-Source-Job','X-Studio-Reuse',*PHOTO_LAB_HEADERS)):
                    return self.error(400)
                mode=self.headers.get('X-Studio-Mode','')
                portrait=mode=='portrait'
                hold=self.headers.get('X-Studio-Defer-Ears','0')
                if hold not in ('0','1','auto') or ('X-Studio-Defer-Ears' in self.headers and not (combined or portrait)):
                    return self.error(400,'귀 텍스처 대기 설정을 확인해 주세요.')
                hair_v10=self.headers.get('X-Studio-Hair-V10','0')
                hair_opts=('X-Studio-Hair-Style','X-Studio-Hair-Parting','X-Studio-Hair-Color','X-Studio-Hair-Quality')
                hair_style=self.headers.get('X-Studio-Hair-Style','bob')
                hair_parting=self.headers.get('X-Studio-Hair-Parting','part50')
                hair_color=self.headers.get('X-Studio-Hair-Color','brown')
                hair_quality=self.headers.get('X-Studio-Hair-Quality','standard')
                if (hair_v10 not in ('0','1')
                        or ('X-Studio-Hair-V10' in self.headers and not (combined or portrait))
                        or (hair_v10!='1' and any(k in self.headers for k in hair_opts))
                        or hair_style not in ('straight','bob','layered','equal30')
                        or hair_parting not in ('part50','part60-left','part60-right')
                        or hair_color not in ('brown','black','blonde')
                        or hair_quality not in ('standard','high','ultra')):
                    return self.error(400,'헤어 V10 설정을 확인해 주세요.')
                if not combined and ('X-Studio-Head-Pitch' in self.headers or 'X-Studio-Head-Offset' in self.headers):
                    return self.error(400,'고개 각도와 머리 앞뒤 위치는 전신+얼굴에서만 설정할 수 있습니다.')
                pitch=self.headers.get('X-Studio-Head-Pitch','0')
                offset=self.headers.get('X-Studio-Head-Offset','0')
                if not all(re.fullmatch(r'[+-]?(?:0|[1-9][0-9]?)',v) for v in (pitch,offset)):
                    return self.error(400,'고개 각도와 머리 앞뒤 위치는 정수로 설정해 주세요.')
                head_pitch,head_offset=int(pitch),int(offset)
                projection=self.headers.get('X-Studio-Texture-Projection')
                try:
                    pipe.check_head_controls(mode,head_pitch,head_offset)
                    pipe.texture_options(mode,projection)
                except pipe.InputError as e:return self.error(400,str(e))
                flag=self.headers.get('X-Studio-Auto','0')
                if flag not in ('0','1'):return self.error(400)
                auto=flag=='1'
                # Reject stale UI requests instead of silently creating a different result.
                if any(k in self.headers for k in ('X-Studio-Local-Chest','X-Studio-Bust-Six',
                                                    'X-Studio-Photo-Curves','X-Studio-Chest-Contour')):
                    return self.error(400,'지원하지 않는 실험 설정입니다.')
                prefit=self.headers.get('X-Studio-Atlas-Prefit','0')
                if 'X-Studio-Atlas-Prefit' in self.headers and (prefit!='1' or not combined or not auto
                        or 'X-GNM-Client' in self.headers or self.headers.get_all('Origin')!=[s.origin]):
                    return self.error(400,'Shape Atlas V5는 전신+얼굴 자동 보정에서만 사용할 수 있습니다.')
                depth=self.headers.get('X-Studio-Photo-Depth','0')
                if depth not in ('0','1') or ('X-Studio-Photo-Depth' in self.headers and not (combined and auto)):
                    return self.error(400,'다중 시점 깊이 추정은 전신+얼굴 자동 보정에서만 사용할 수 있습니다.')
                delight=self.headers.get('X-Studio-Human-Delight','0')
                if delight not in ('0','1') or (not combined and 'X-Studio-Human-Delight' in self.headers):
                    return self.error(400,'인체 디라이팅 설정을 확인해 주세요.')
                guard=self.headers.get('X-Studio-Axilla-Guard','0')
                if guard not in ('0','1') or ('X-Studio-Axilla-Guard' in self.headers and not (combined and auto)):
                    return self.error(400,'상체 실험은 전신+얼굴 자동 보정에서만 사용할 수 있습니다.')
                preset=self.headers.get('X-Studio-Photo-Preset','0')
                gradient=self.headers.get('X-Studio-Skin-Gradient','0')
                if (not re.fullmatch('[0-7]',preset) or (not combined and preset!='0' and not (portrait and preset=='4'))
                        or not re.fullmatch('0|[1-9][0-9]?|100',gradient) or (preset=='0' and gradient!='0')):
                    return self.error(400,'프리셋 텍스처 설정을 확인해 주세요.')
                fill=self.headers.get('X-Studio-Skin-Fill','0')
                if fill not in ('0','1') or (fill=='1' and mode=='face') or (portrait and 'X-Studio-Skin-Fill' in self.headers):
                    return self.error(400,'전신 피부 채우기 설정을 확인해 주세요.')
                styles=('X-Studio-Hand-Texture','X-Studio-Foot-Texture')
                hand,foot=(self.headers.get(k,'photo') for k in styles)
                sculpt=self.headers.get('X-Studio-Limb-Shape','0')
                preset_id=self.headers.get('X-Studio-Limb-Preset')
                chosen=hand!='photo' or foot!='photo'
                if (sculpt not in ('0','1') or
                        (preset_id is not None and (not combined or preset_id!='sculpt-v2' or not chosen)) or
                        (chosen and preset_id is None) or
                        (not combined and any(k in self.headers for k in (*styles,'X-Studio-Limb-Shape')))
                        or any(v not in ('photo','male','female') for v in (hand,foot))):
                    return self.error(400,'손발 텍스처 설정을 확인해 주세요.')
                chest=self.headers.get('X-Studio-Chest')
                if chest is not None:
                    if mode not in ('body','combined') or not re.fullmatch(r'0|[1-9][0-9]?|100',chest):
                        return self.error(400,'전신의 가슴 입체 보정률은 0~100 사이의 정수로 설정해 주세요.')
                    chest=int(chest)
                identity=self.headers.get('X-Studio-Identity','100' if portrait else '0')
                ears=self.headers.get('X-Studio-Ears','0')
                profile=self.headers.get('X-Studio-Profile')
                if profile is not None and (not (combined or portrait) or profile not in pipe.PROFILE_SIDES):
                    return self.error(400,'얼굴 형상 기준 측면을 확인해 주세요.')
                if (not re.fullmatch(r'0|[1-9][0-9]?|100',identity) or ears not in ('0','1')
                        or (not (combined or portrait) and ('X-Studio-Identity' in self.headers or 'X-Studio-Ears' in self.headers))):
                    return self.error(400,'얼굴 형상 반영률과 귀 설정을 확인해 주세요.')
                distance=self.headers.get('X-Studio-Distance')
                if distance is not None:
                    if not (combined or portrait) or not re.fullmatch(r'[1-9][0-9]{1,3}',distance):
                        return self.error(400,'촬영 거리는 20~1000cm 사이로 설정해 주세요.')
                    distance=int(distance)
                    if not pipe.CAMERA_RANGE[0]<=distance<=pipe.CAMERA_RANGE[1]:
                        return self.error(400,'촬영 거리는 20~1000cm 사이로 설정해 주세요.')
                photo_lab={}
                for header,key in PHOTO_LAB_HEADERS.items():
                    if header not in self.headers:continue
                    enabled=self.headers[header]
                    if (enabled not in ('0','1')
                            or not (portrait or (mode=='body' and key=='clear_cornea'))):
                        return self.error(400,'사진 복원 실험 설정을 확인해 주세요.')
                    photo_lab[key]=enabled=='1'
                source_job=self.headers.get('X-Studio-Source-Job')
                reuse_raw=self.headers.get('X-Studio-Reuse')
                if (source_job is None) != (reuse_raw is None):
                    return self.error(400,'재사용할 기존 작업 정보를 확인해 주세요.')
                reuse_parts=None
                if source_job is not None:
                    if source_job not in ('face','body') and not pipe.VALID_ID.fullmatch(source_job):
                        return self.error(400,'재사용할 원본 작업을 확인할 수 없습니다.')
                    reuse_parts=[v.strip() for v in reuse_raw.split(',')]
                    if not any(reuse_parts) or any(v and v not in pipe.REUSE_PNG_SLOTS for v in reuse_parts):
                        return self.error(400,'재사용할 사진 슬롯을 확인해 주세요.')
                try:cut=int(self.headers.get('X-Front-Size',''))
                except ValueError:return self.error(400)
                front_reused=bool(reuse_parts and reuse_parts[0])
                if mode not in ('face','body','combined','portrait'):
                    return self.error(400,"사진 크기나 유형을 확인해 주세요.")
                if front_reused:
                    if cut!=0:return self.error(400,"사진 크기나 유형을 확인해 주세요.")
                elif not 0<cut<=min(n,pipe.LIMIT):
                    return self.error(400,"사진 크기나 유형을 확인해 주세요.")
                if mode!='face' and 'X-Studio-Settings' in self.headers:
                    return self.error(400,"이 방식에서는 이전 얼굴 가중치 설정을 사용하지 않습니다.")
                sizes=[];cfg=None;reuse_map={}
                if front_reused:reuse_map['front']=reuse_parts[0]
                if 'X-Studio-Views' in self.headers:
                    parts=self.headers['X-Studio-Views'].split(',')
                    expected=11 if combined else 3 if portrait else 7
                    if len(parts)!=expected or not all(re.fullmatch('[0-9]{1,8}',v.strip()) for v in parts):
                        return self.error(400,'방향별 입력을 확인해 주세요.')
                    sizes=[int(v) for v in parts]
                    if reuse_parts is not None:
                        if len(reuse_parts)!=1+expected:
                            return self.error(400,'재사용할 사진 슬롯을 확인해 주세요.')
                        for idx,slot_name in enumerate(reuse_parts[1:]):
                            if slot_name:
                                if sizes[idx]!=0:return self.error(400,'재사용할 사진 슬롯을 확인해 주세요.')
                                reuse_map[f'v{idx}']=slot_name
                    if (combined and not all(sizes[i]>0 or f'v{i}' in reuse_map for i in range(expected))) or max(sizes)>pipe.LIMIT or sum(sizes)!=n-cut:
                        return self.error(400)
                    if mode=='face':
                        try:cfg=pipe.check_settings(json.loads(self.headers['X-Studio-Settings'] or '{}'))
                        except (ValueError,RecursionError):return self.error(400,'방향별 가중치 범위를 확인해 주세요.')
                else:
                    if reuse_parts is not None:
                        if mode=='body' and len(reuse_parts)==2:
                            if reuse_parts[1]:
                                if n-cut!=0:return self.error(400,'재사용할 사진 슬롯을 확인해 주세요.')
                                reuse_map['side']=reuse_parts[1]
                        elif len(reuse_parts)!=1:
                            return self.error(400,'재사용할 사진 슬롯을 확인해 주세요.')
                    if combined or n-cut>(pipe.LIMIT if mode=='body' else 0):
                        return self.error(400,"사진 크기나 유형을 확인해 주세요.")
                if portrait:
                    sizes=sizes or [0,0,0]
                    has_left=bool(sizes[0]) or ('v0' in reuse_map)
                    has_right=bool(sizes[2]) or ('v2' in reuse_map)
                    if profile=='2' and not has_left or profile=='6' and not has_right:
                        return self.error(400,'선택한 기준 측면 사진을 넣어 주세요.')
                    if ears=='1' and not (has_left and has_right):
                        return self.error(400,'귀 정밀 보정에는 양쪽 측면 사진이 필요합니다.')
                if not s.slots.acquire(blocking=False):return self.error(429)
                try:
                    a=self.rfile.read(cut);b=self.rfile.read(n-cut)
                    if len(a)+len(b)!=n:return self.error(400)
                    if sizes:
                        views=[];start=0
                        for size in sizes:
                            views.append(b[start:start+size])
                            start+=size
                        return self.reply(202,pipe.create(mode,a,b'',views,cfg,auto=auto,skin_fill=fill=='1',photo_preset=int(preset),skin_gradient=int(gradient),
                                                        head_pitch=head_pitch,head_offset=head_offset,texture_projection=projection,defer_ears=hold=='1',auto_ears=hold=='auto',
                                                        hair_v10=hair_v10=='1',hair_style=hair_style,hair_parting=hair_parting,hair_color=hair_color,
                                                        hair_quality=hair_quality,hair_build=s.build if hair_v10=='1' else None,
                                                        identity=int(identity),ear_detail=ears=='1',profile_side=profile,chest=chest,distance=distance,
                                                        hand_texture=hand,foot_texture=foot,limb_shape=sculpt=='1',
                                                        limb_build=s.build if preset_id else None,
                                                        axilla_guard=guard=='1',
                                                        chest_lab_build=s.build if guard=='1' else None,
                                                        human_delight=delight=='1',delight_build=s.build if delight=='1' else None,
                                                        atlas_prefit=prefit=='1',atlas_build=s.build if prefit=='1' else None,
                                                        photo_depth=depth=='1',depth_build=s.build if depth=='1' else None,
                                                        reuse_job=source_job,reuse_slots=reuse_map or None,
                                                        **photo_lab))
                    return self.reply(202,pipe.create(mode,a,b,auto=auto,skin_fill=fill=='1',chest=chest,distance=distance,photo_preset=int(preset),skin_gradient=int(gradient),
                                                    reuse_job=source_job,reuse_slots=reuse_map or None,
                                                    **photo_lab))
                finally:s.slots.release()
            finish=re.fullmatch(r'/api/finish/([a-f0-9]{32})/(preview|save)',u)
            if finish:
                from engine import finish_tools
                return finish_tools.route(self,pipe,finish[1],finish[2],n)
            atlas=re.fullmatch(r'/api/atlas-v5/([a-f0-9]{32})/(preview|glb|obj|rig|save)',u)
            if atlas:
                from engine import atlas_v5_service
                return atlas_v5_service.route(self,pipe,atlas[1],atlas[2],n)
            topology=re.fullmatch(r'/api/bust-topology/([a-f0-9]{32})',u)
            if topology:
                from engine.bust_service import export_copy
                return export_copy(self,pipe,topology[1],n)
            region_match=re.fullmatch(r'/api/region/([a-f0-9]{32})/(catalog|preview|save)',u)
            if region_match:
                from engine import region
                return region.route(self,region_match[1],region_match[2],n)
            sculpt=re.fullmatch(r'/api/sculpt/(face|body|[a-f0-9]{32})/(guide|preview|save)',u)
            if sculpt:return self.sculpt(sculpt[1],sculpt[2],n)
            if u=='/api/rig/native-a12':
                h=self.headers
                if ('X-GNM-Client' in h or h.get_all('Origin')!=[s.origin] or
                        len(h.get_all('X-Studio-Key',[]))!=1 or len(h.get_all('Cookie',[]))!=1):
                    return self.error(403)
                if h.get_all('X-Tensora-Rig')!=['2.7.4'] or h.get_all('X-Tensora-A12')!=['F']:
                    return self.error(400)
                if n>768 or h.get_content_type()!='application/json':return self.error(400)
                import rig_service
                return rig_service.native_a12(self,self.rfile.read(n))
            rig=re.fullmatch(r'/api/rig/(face|body|[a-f0-9]{32})/(model|base)/(preview|export|reveal|blend)',u)
            if rig:
                if rig[3]=='blend':
                    if ('X-GNM-Client' in self.headers or self.headers.get_all('Origin')!=[s.origin]
                            or len(self.headers.get_all('X-Studio-Key',[]))!=1
                            or len(self.headers.get_all('Cookie',[]))!=1):
                        return self.error(403)
                    levels=self.headers.get_all('X-Studio-Relief',[])
                    if len(levels)!=1 or not re.fullmatch(r'0|[1-9][0-9]?|100',levels[0]):
                        return self.error(400)
                if n>65536:return self.error(413)
                if n and self.headers.get_content_type()!='application/json':return self.error(415)
                data=self.rfile.read(n)
                if len(data)!=n:return self.error(400)
                import rig_service
                return rig_service.package(self,rig[1],rig[2],rig[3],data)
            rig_state=re.fullmatch(r'/api/rig-state/([a-f0-9]{32})/(model|base)',u)
            if rig_state:
                if n>65536:return self.error(413)
                if n and self.headers.get_content_type()!='application/json':return self.error(415)
                raw=self.rfile.read(n)
                if len(raw)!=n:return self.error(400)
                key,variant=rig_state[1],rig_state[2]
                with pipe.LOCK:
                    rec=pipe.records.get(key)
                    if not rec or rec.get('status')!='done':return self.error(404)
                base_dir=pipe.JOBS/key
                if not pipe._local(base_dir,directory=True):return self.error(404)
                target=base_dir/f'rig-state-{variant}.json'
                if os.path.lexists(target) and not pipe._local(target):return self.error(400)
                try:data=json.loads(raw.decode('utf-8')) if raw else {'clear':True}
                except (ValueError,RecursionError):return self.error(400)
                if not isinstance(data,dict):return self.error(400)
                if data.get('clear') is True:
                    target.unlink(missing_ok=True)
                    return self.reply(200,{'ok':True,'cleared':True})
                clean=_clean_rig_state(data)
                if clean is None:return self.error(400,'포즈 또는 표정 값이 잘못되었습니다.')
                tmp=base_dir/('rig-state-'+secrets.token_hex(8)+'.tmp')
                with tmp.open('x',encoding='utf-8') as fh:
                    json.dump(clean,fh,ensure_ascii=False)
                tmp.replace(target)
                return self.reply(200,{'ok':True})
            cancel=re.fullmatch(r'/api/jobs/([a-f0-9]{32})/cancel',u)
            if cancel and not n:
                pipe.cancel(cancel[1]);return self.reply(200,{'ok':True})
            save=re.fullmatch(r'/api/(export|reveal)/(face|body|[a-f0-9]{32})/(glb|obj|base)',u)
            if save and not n:
                result=deliver(save[2],save[3],save[1]=='reveal',self.model_folder)
                if result:return self.reply(200,s.destinations.receipt(self.model_folder,result))
                return self.error(404)
            if n==0 and u=='/api/studio-look/kit':
                from engine.studio_look import deliver_tools
                return self.reply(200,deliver_tools())
            if n==0 and re.fullmatch(r'/api/reveal-look/TENSORA-(?:Studio-Look-[a-f0-9]{12}\.zip|(?:Face|Body)-Look-(?:face|body|[a-f0-9]{8})-(?:model|base)-[a-f0-9]{12}\.blend)',u):
                if not pipe.plain_local(EXPORTS/u.rsplit('/',1)[-1]):return self.error(404)
                self.server.reveal_exports()
                return self.reply(200,{'ok':True})
            if u in ('/api/update/check','/api/update/apply'):
                if ('X-GNM-Client' in self.headers or self.headers.get_all('Origin')!=[s.origin]
                        or len(self.headers.get_all('X-Studio-Key',[]))!=1
                        or len(self.headers.get_all('Cookie',[]))!=1):
                    return self.error(403)
                if n!=0:return self.error(400)
                if not s.slots.acquire(blocking=False):return self.error(429)
                try:
                    from launcher_app import updater as app_updater
                    if u=='/api/update/check':
                        info=app_updater.check_for_update(base_dir=BASE,timeout=5.0)
                        rel=info.get('release') or {}
                        rel_url=str(rel.get('url') or '')
                        if not rel_url.startswith('https://'):rel_url=''
                        notes=app_updater.summarize_notes(str(rel.get('notes') or ''),limit=400) if rel else ''
                        return self.reply(200,{
                            'status':info.get('status','error'),
                            'current_version':info.get('current_version') or app_updater.get_current_version(BASE),
                            'latest_version':info.get('latest_version'),
                            'latest_tag':info.get('latest_tag'),
                            'update_available':bool(info.get('update_available')),
                            'can_apply':bool(info.get('can_apply')),
                            'release_url':rel_url,
                            'notes':notes,
                            'error':info.get('error'),
                        })
                    info=app_updater.check_for_update(base_dir=BASE,timeout=5.0)
                    if info.get('status')!='update_available' or not info.get('can_apply'):
                        return self.error(409,'적용할 수 있는 새 버전이 없습니다.')
                    if not s.reserve_shutdown():
                        raise pipe.Busy('생성·리깅·AI 검수 편집 등 진행 중인 작업이 끝난 뒤 업데이트해 주세요.')
                    try:_spawn_apply_updater(s.server_port)
                    except BaseException:
                        s.release_shutdown()
                        raise
                    try:self.reply(202,{'ok':True,'target_version':info.get('latest_version')})
                    finally:s.request_shutdown('approved-update')
                    return
                finally:s.slots.release()
            if u=='/api/bye' and n==0:
                # Older open tabs may still send this. Never stop on pagehide.
                return self.reply(200,{'ok':True})
            if u=='/api/exit' and n==0:
                if not s.reserve_shutdown():
                    raise pipe.Busy('생성·리깅·AI 검수 편집 등 진행 중인 작업이 끝난 뒤 종료해 주세요.')
                try:self.reply(200,{'ok':True})
                finally:s.request_shutdown('stop-button')
                return
            return self.error(404)
        catalog=re.fullmatch(r'/api/sculpt/(face|body|[a-f0-9]{32})/catalog',u)
        if catalog:return self.sculpt(catalog[1],'catalog',0)
        if u.startswith('/welcome/'):
            return self.welcome(u[len('/welcome/'):])
        if u=='/':
            if not self.session_cookie():return self.connection_page()
            if not pipe.plain_local(STATIC/'index.html'):return self.error(404)
            html=s.features.inject((STATIC/'index.html').read_bytes())
            return self.reply(200,html,'text/html; charset=utf-8')
        if u=='/health':return self.reply(200,{'service':TAG,'instance':s.instance})
        if u=='/api/ping':
            return self.reply(200,{'ok':True})
        if u=='/api/state':
            snap=pipe.snapshot()
            snap['version']=s.version
            snap['build']=s.build
            return self.reply(200,snap)
        if u=='/api/head-prompt.md':
            source=BASE/'docs'/'head-prompt.ko.md'
            if not pipe.plain_local(source) or not 0<source.stat().st_size<=65536:
                return self.error(404)
            return self.reply(200,source.read_bytes(),'text/markdown; charset=utf-8',
                              {'Content-Disposition':'attachment; filename="head-prompt.ko.md"'})
        if u=='/api/example-c.zip':
            archive=BASE/'docs'/'media'/'example-c'/'photos.zip'
            if not pipe.plain_local(archive) or archive.stat().st_size>16*1024*1024:
                return self.error(404)
            data=archive.read_bytes()
            if hashlib.sha256(data).hexdigest()!=EXAMPLE_C_SHA256:return self.error(404)
            return self.reply(200,data,'application/zip')
        if u=='/api/expression-motion':
            from engine.expression_motion import preview
            return self.reply(200,preview())
        motion=re.fullmatch(r'/api/body-motion/(catalog|bundle|rw[0-9]{3})',u)
        if motion:
            if 'X-GNM-Client' in self.headers or len(self.headers.get_all('X-Studio-Key',[]))!=1:
                return self.error(403)
            library=BASE/'presets'/'body-motion'
            listing=library/'catalog.json'
            if not pipe.plain_local(listing) or not 0<listing.stat().st_size<=1024*1024:
                return self.error(404)
            catalog=listing.read_bytes()
            if motion[1]=='catalog':
                return self.reply(200,catalog)
            manifest=json.loads(catalog)['hashes']
            batch=motion[1]=='bundle'
            if batch and not 0<len(manifest)<=1000:return self.error(409)
            names=sorted(manifest) if batch else [motion[1]]
            chunks=[]
            size=0
            for name in names:
                if not re.fullmatch('rw[0-9]{3}',name):return self.error(409)
                digest=manifest.get(name)
                source=library/(name+'.bin')
                if not digest or not pipe.plain_local(source) or not 0<source.stat().st_size<=16*1024*1024:
                    return self.error(404)
                data=source.read_bytes()
                if hashlib.sha256(data).hexdigest()!=digest:
                    return self.error(409,'모션 파일이 바뀌었습니다. 설치 파일을 확인해 주세요.')
                size+=len(data)
                if size>128*1024*1024:return self.error(413)
                if batch:chunks.extend((name.encode('ascii'),len(data).to_bytes(4,'little'),bytes.fromhex(digest)))
                chunks.append(data)
            return self.reply(200,b''.join(chunks),'application/octet-stream')
        if u=='/api/expressions':
            source=BASE/'presets'/'expressions.json'
            if not pipe.plain_local(source) or source.stat().st_size>131072:return self.error(404)
            return self.reply(200,source.read_bytes())
        rig_state_get=re.fullmatch(r'/api/rig-state/([a-f0-9]{32})/(model|base)',u)
        if rig_state_get:
            key,variant=rig_state_get[1],rig_state_get[2]
            with pipe.LOCK:
                rec=pipe.records.get(key)
                if not rec or rec.get('status')!='done':return self.error(404)
            target=pipe.JOBS/key/f'rig-state-{variant}.json'
            if not pipe._local(target) or target.stat().st_size>65536:
                return self.reply(200,{'state':None})
            try:
                loaded=_clean_rig_state(json.loads(target.read_text(encoding='utf-8')))
            except (OSError,ValueError):loaded=None
            return self.reply(200,{'state':loaded})
        one=re.fullmatch(r'/api/jobs/([a-f0-9]{32})',u)
        if one:
            with pipe.LOCK:r=pipe.records.get(one[1],{}).copy()
            return self.reply(200,r) if r else self.error(404)
        f=re.fullmatch(r'/api/file/(face|body|[a-f0-9]{32})/(front\.png|side\.png|view[1-7]\.png|head[0246]\.png|base\.glb|model\.glb|model\.obj)',u)
        if f:return self.file(pipe.display_file(f[1],f[2]))
        if re.fullmatch(r'/static/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_.-]+\.(?:js|css|svg|woff2|jpg|png|ico)',u):
            item=BASE/u[1:]
            if pipe.plain_local(item):return self.file(item)
        self.error(404)
    def route(self,post=False):
        tracked=post and self.path not in ('/api/exit','/api/update/apply')
        if tracked and not self.server.begin_post():return self.error(409,'실행기를 종료하는 중입니다.')
        try:
            try:self.handle_route(post)
            except (ConnectionResetError,ConnectionAbortedError,TimeoutError,BrokenPipeError):pass
            except pipe.InputError as e:self.error(422,str(e))
            except pipe.Busy as e:self.error(409,str(e))
            except Exception as e:
                print(time.strftime('%H:%M:%S'),type(e).__name__,flush=True)
                self.error(500,"로컬 파일을 처리할 수 없습니다. 저장 공간과 실행 환경을 확인해 주세요.")
        finally:
            if tracked:self.server.end_post()
    def do_GET(self):self.route()
    def do_POST(self):self.route(True)
    def do_OPTIONS(self):self.error(403)

def _spawn_apply_updater(port):
    """Run updater.py --apply --yes after studio.lock releases, then relaunch Studio."""
    script_path=BASE/'launcher_app'/'updater.py'
    studio_path=BASE/'studio.py'
    log_path=BASE/'logs'/'updater.log'
    if not (pipe.plain_local(script_path) and pipe.plain_local(studio_path)):
        raise pipe.InputError('업데이터 파일을 확인할 수 없습니다.')
    if os.path.lexists(log_path) and not pipe.plain_local(log_path):
        raise pipe.InputError('업데이트 로그 경로를 확인할 수 없습니다.')
    helper=(
        "import subprocess,sys,time\n"
        "from pathlib import Path\n"
        "base=Path(sys.argv[1]); port=sys.argv[2]\n"
        "sys.path.insert(0,str(base))\n"
        "from launcher_app import updater\n"
        "deadline=time.monotonic()+15.0\n"
        "while time.monotonic()<deadline and updater.is_studio_running(base):\n"
        "    time.sleep(0.2)\n"
        "subprocess.run([sys.executable,'-B',str(base/'launcher_app'/'updater.py'),"
        "'--base-dir',str(base),'--apply','--yes'],cwd=str(base),check=False)\n"
        "subprocess.Popen([sys.executable,'-B',str(base/'studio.py'),'--port',port,'--open'],cwd=str(base))\n"
    )
    opts=({'creationflags':subprocess.CREATE_NO_WINDOW|getattr(subprocess,'DETACHED_PROCESS',0)}
          if os.name=='nt' else {'start_new_session':True})
    with log_path.open('ab') as log:
        subprocess.Popen([sys.executable,'-B','-c',helper,str(BASE),str(port)],cwd=BASE,
                         stdin=subprocess.DEVNULL,stdout=log,stderr=log,**opts)


def _clean_rig_state(data):
    """Validate and sanitize saved per-job rig pose/expression UI state."""
    if not isinstance(data,dict):return None
    angles=data.get('angles')
    weights=data.get('weights')
    if (not isinstance(angles,list) or not (1<=len(angles)<=256)
            or not isinstance(weights,list) or not (1<=len(weights)<=2048)):
        return None
    clean_angles=[]
    for row in angles:
        if not isinstance(row,list) or len(row)!=3:return None
        vals=[]
        for v in row:
            if type(v) not in (int,float) or not (-360<=v<=360):return None
            vals.append(float(v))
        clean_angles.append(vals)
    clean_weights=[]
    for v in weights:
        if type(v) not in (int,float) or not (-4<=v<=4):return None
        clean_weights.append(float(v))
    preset=data.get('preset','neutral')
    if not isinstance(preset,str) or len(preset)>40 or not re.fullmatch(r'[A-Za-z0-9_-]+',preset):
        preset='neutral'
    strength=data.get('strength',100)
    if type(strength) not in (int,float) or not (0<=strength<=100):
        strength=100
    motion=data.get('motion','')
    if not isinstance(motion,str) or len(motion)>32 or (motion and not re.fullmatch(r'[A-Za-z0-9_-]+',motion)):
        motion=''
    result=dict(angles=clean_angles,weights=clean_weights,preset=preset,strength=int(round(strength)),motion=motion)
    if 'a13' in data:
        settings=data['a13']
        if (len(angles)!=64 or not isinstance(settings,dict)
                or settings.get('mode') not in ('linked','isolated','muscle')
                or type(settings.get('axis')) is not int or not 0<=settings['axis']<=2):
            return None
        result['a13']=dict(mode=settings['mode'],axis=settings['axis'])
    return result


def app_version():
    ver_file=BASE/'VERSION'
    if pipe.plain_local(ver_file):
        try:
            text=ver_file.read_text(encoding='utf-8').strip()
            if re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?',text):
                return text
        except OSError:pass
    return TAG.split('/',1)[-1]


def build_id():
    # Include the shipped UI and engine, never the work history or user paths.
    fingerprint=hashlib.sha256()
    inputs=[BASE/'feature-registry.json',BASE/'tools'/'feature-manager.js',BASE/'engine'/'atlas_v5.npz',BASE/'engine'/'bust_topology.npz',BASE/'engine'/'bust_anchor.npz']+list(BASE.glob("*.py"))+[BASE/"presets"/name for name in ("expressions.json","demo-motion.json")]
    inputs.extend(sorted((BASE/'presets'/'limbs').glob('*.npz')))
    inputs.extend(sorted((BASE/'presets'/'hair').glob('*.npz')))
    inputs.extend(sorted((BASE/'presets'/'skin').glob('*.png')))
    # The motion catalog includes a digest for every clip.
    inputs.append(BASE/'presets'/'body-motion'/'catalog.json')
    inputs.extend((BASE/'index.html',BASE/'docs/landing.css',BASE/'docs/landing.js'))
    for root,extensions in (("static",(".js",".css",".html")),("engine",(".py",)),("integrations",(".py",".shader",".cs",".md"))):
        inputs.extend(p for p in (BASE/root).rglob("*") if p.suffix in extensions)
    for p in sorted(inputs):
        if not pipe.plain_local(p):raise SystemExit("A Studio source file is missing or linked.")
        fingerprint.update(p.relative_to(BASE).as_posix().encode())
        fingerprint.update(hashlib.sha256(p.read_bytes()).digest())
    return fingerprint.hexdigest()

@contextmanager
def installation_owner():
    """Acquire before restore, so another port cannot interrupt an active job."""
    path=BASE/"tmp"/"studio.lock"
    if os.path.lexists(path) and not pipe.plain_local(path):
        raise SystemExit("Invalid Studio lock file.")
    with path.open("a+b") as lock:
        lock.seek(0)
        try:
            if os.name=="nt":
                import msvcrt
                msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:
            raise SystemExit("Studio is already running in this folder.") from exc
        yield

def _read_running_marker():
    state=BASE/"tmp"/"running.json"
    if not pipe.plain_local(state):return None
    try:
        marker=json.loads(state.read_text(encoding="utf-8"))
        return marker if isinstance(marker,dict) else None
    except (OSError,ValueError):return None

def _health_matches(port,instance,*,exact=True):
    if not isinstance(port,int) or not (1<=port<=65535) or not isinstance(instance,str) or not instance:
        return False
    conn=HTTPConnection('127.0.0.1',port,timeout=1)
    try:
        conn.request("GET","/health")
        response=conn.getresponse()
        if response.status!=200:return False
        data=json.loads(response.read(512))
        service=data.get("service")
        return (service==TAG if exact else isinstance(service,str) and service.startswith('TENSORA-3D-Studio/')) and data.get("instance")==instance
    except (OSError,ValueError,AttributeError,KeyError,HTTPException):return False
    finally:conn.close()

def ready(port):
    # This public marker only identifies a process. Session authorization is separate.
    marker=_read_running_marker()
    if not marker or marker.get("port")!=port or marker.get("build")!=build_id():return False
    return _health_matches(port,marker.get("instance"))

def serve(port):
    with installation_owner(), LocalApp(port) as app:
        pipe.restore()
        state=BASE/"tmp"/"running.json"
        capability=BASE/"tmp"/"launcher-session.bin"
        for path in (state,capability):
            if os.path.lexists(path) and not pipe.plain_local(path):
                raise SystemExit("Invalid Studio runtime file.")
        local_session.write_master(capability,app.tickets.master)
        try:
            with tempfile.NamedTemporaryFile(dir=state.parent,mode="w",encoding="utf-8",delete=False) as f:
                json.dump(dict(instance=app.instance,port=app.server_port,build=build_id(),pid=os.getpid()),f)
            Path(f.name).replace(state)
            print(time.strftime('%Y-%m-%d %H:%M:%S'),'TENSORA 3D Studio ready',app.origin,'pid',os.getpid(),flush=True)
            app.serve_forever(poll_interval=.1)
        except KeyboardInterrupt:pass
        finally:
            print(time.strftime('%Y-%m-%d %H:%M:%S'),'TENSORA 3D Studio stopped',app.stop_reason,flush=True)
            state.unlink(missing_ok=True)
            capability.unlink(missing_ok=True)
            if pipe.active:
                try:pipe.cancel(pipe.active)
                except pipe.Busy:pass

def open_window(url):
    # Only use known installed browser paths, never a program from the ZIP or PATH.
    if sys.platform=='win32':
        folders=('ProgramFiles','ProgramFiles(x86)','LOCALAPPDATA')
        browsers=('Aside/Application/Aside.exe','Microsoft/Edge/Application/msedge.exe',
                  'Google/Chrome/Application/chrome.exe')
        for relative in browsers:
            for name in folders:
                root=os.environ.get(name)
                if not root or not Path(root).is_absolute():continue
                exe=Path(root)/relative
                if not exe.is_file():continue
                try:
                    # Chromium may hand the window to an existing process and exit.
                    process=subprocess.Popen([str(exe),'--app='+url],cwd=exe.parent,
                        stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                    if process.wait(timeout=0.6)==0:return True
                except subprocess.TimeoutExpired:
                    return True
                except OSError:
                    continue
    import webbrowser
    return webbrowser.open(url)

def _launcher_master():
    capability=BASE/'tmp'/'launcher-session.bin'
    if not pipe.plain_local(capability):raise startup.LaunchError('session')
    try:return local_session.read_master(capability)
    except (OSError,ValueError):raise startup.LaunchError('session') from None

def _restart_previous(marker,port,confirm):
    # A running.json file is not authorization. Bind a normal launcher ticket
    # to this exact instance, then use the same cooperative Stop as the UI.
    instance=marker.get('instance')
    if (marker.get('port')!=port or not isinstance(instance,str)
            or not re.fullmatch('[0-9a-f]{32}',instance)
            or not _health_matches(port,instance)):
        raise startup.LaunchError('other')
    master=_launcher_master()
    if not confirm(port):return False
    origin=f'http://127.0.0.1:{port}'
    def post(path,body,headers):
        if _read_running_marker()!=marker or not _health_matches(port,instance):
            raise startup.LaunchError('changed')
        conn=HTTPConnection('127.0.0.1',port,timeout=5)
        try:
            conn.request('POST',path,body,{'Origin':origin,**headers})
            response=conn.getresponse()
            if response.status==409:raise startup.LaunchError('busy')
            if response.status!=200:raise startup.LaunchError('session')
            return json.loads(response.read(2048)),response.getheader('Set-Cookie','')
        except (OSError,HTTPException,ValueError):
            raise startup.LaunchError('stop') from None
        finally:conn.close()
    data,cookie=post('/connect/',local_session.make_ticket(master,instance),{'Content-Type':'text/plain'})
    token=data.get('requestKey') if isinstance(data,dict) else None
    cookie=cookie.split(';',1)[0]
    if (not isinstance(token,str) or not re.fullmatch(r'[A-Za-z0-9_-]{43}',token)
            or not re.fullmatch('gnm_'+str(port)+r'=[A-Za-z0-9_-]{43}',cookie)):
        raise startup.LaunchError('session')
    result,_=post('/api/exit',b'',{'Cookie':cookie,'X-Studio-Key':token})
    if not isinstance(result,dict) or result.get('ok') is not True:raise startup.LaunchError('stop')
    deadline=time.monotonic()+12
    while time.monotonic()<deadline:
        current=_read_running_marker()
        if current and current!=marker:raise startup.LaunchError('changed')
        if not current and not _health_matches(port,instance):
            try:
                with installation_owner():return True
            except SystemExit:pass
        time.sleep(.12)
    raise startup.LaunchError('stop')

def _occupied(port):
    try:
        with socket.create_connection(('127.0.0.1',port),timeout=.5):return True
    except OSError:return False

def launch(port,*,confirm_restart=None):
    if not ready(port):
        marker=_read_running_marker()
        if marker and _health_matches(marker.get('port'),marker.get('instance'),exact=False):
            if confirm_restart is None:
                raise SystemExit('An existing Studio is still running. Finish work, then use Stop server in that window before restarting. No process was killed.')
            if not _restart_previous(marker,port,confirm_restart):return False
        if _occupied(port):raise startup.LaunchError('port')
        log_path=BASE/'logs/server.log'
        if os.path.lexists(log_path) and not pipe.plain_local(log_path):
            raise SystemExit('Invalid log path.')
        with log_path.open('ab') as log:
            proc=subprocess.Popen([sys.executable,'-B',str(BASE/'studio.py'),'--port',str(port)],cwd=BASE,
               stdout=log,stderr=log,stdin=subprocess.DEVNULL,**({'creationflags':subprocess.CREATE_NO_WINDOW} if os.name=='nt' else {'start_new_session':True}))
        # Full validation of saved results may take longer on a large history.
        # Do not kill a slow but otherwise healthy startup.
        deadline=time.monotonic()+120
        while time.monotonic()<deadline:
            if ready(port):break
            if proc.poll() is not None:break
            time.sleep(.25)
        if not ready(port):
            if proc.poll() is None:raise startup.LaunchError('timeout')
            raise startup.LaunchError('port' if _occupied(port) else 'server')
    marker=_read_running_marker()
    if not marker or marker.get('port')!=port:raise startup.LaunchError('changed')
    master=_launcher_master()
    ticket=local_session.make_ticket(master,marker['instance'])
    # A fragment travels only to the browser and is removed before the
    # one-use ticket exchange. Never print it or write it to a log.
    url='http://127.0.0.1:'+str(port)+'/connect/#'+ticket
    if not open_window(url):raise startup.LaunchError('browser')
    return True

def open_studio(port):
    try:
        prepare_local_dirs()
        return 0 if launch(port,confirm_restart=startup.confirm_restart) else 75
    except startup.LaunchError as exc:
        reason=exc.reason
    except (OSError,SystemExit):
        reason='files'
    except Exception:
        reason='server'
    return startup.report(BASE,port,reason,pipe.plain_local)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int,default=18462)
    parser.add_argument('--open',action='store_true')
    args=parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error('Use a port between 1 and 65535.')
    if args.open:raise SystemExit(open_studio(args.port))
    prepare_local_dirs()
    serve(args.port)
