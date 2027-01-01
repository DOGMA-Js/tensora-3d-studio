"""TENSORA 3D Studio by CHIEFLEE. Standard-library localhost app, no remote APIs or CDNs."""
import hashlib
import tempfile
from contextlib import contextmanager
import os, sys, time, json, secrets, threading, socket, re, subprocess, shutil, argparse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from http.client import HTTPConnection, HTTPException
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import urlsplit
import pipeline as pipe
import review

BASE=pipe.ROOT
STATIC=BASE/'static'
WELCOME_ASSETS=frozenset(('docs/landing.css','docs/landing.js','static/mark.svg',
    'static/files/Manrope.woff2','static/files/Manrope-LICENSE','docs/media/clean-expressions.mp4'))
# The launcher and local service must identify the same release.
TAG='TENSORA-3D-Studio/1.0.1'
EXAMPLE_C_SHA256='224781e1890ca2dc5a354e825f96ef8f4ef385868c2b7ede6ec3b0d4a4ac3b26'
MIME={'.js':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.woff2':'font/woff2','.svg':'image/svg+xml','.jpg':'image/jpeg','.png':'image/png','.glb':'model/gltf-binary','.obj':'application/octet-stream','.ico':'image/x-icon'}
types='Content-Type'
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

def deliver(key,ext,open_folder=False):
    baseline=ext=='base'
    if baseline:ext='glb'
    src=pipe.file_for(key,'base.glb' if baseline else 'model.'+ext)
    if not src:return None
    digest=hashlib.file_digest
    def sha(f):
        with f.open('rb') as fp:return digest(fp,'sha256').hexdigest()
    with pipe.LOCK:
        if key in ('face','body'):mode=key;prefix='Sample'
        else:
            r=pipe.records[key]
            mode='Combined' if r.get('combined') else r['mode'];prefix=time.strftime('%Y%m%d-%H%M%S',time.localtime(r['created']))+'-'+key[:6]
        EXPORTS.mkdir(exist_ok=True)
        if not pipe.plain_local(EXPORTS,directory=True):raise pipe.InputError('내보내기 폴더 위치를 확인해 주세요.')
        fingerprint=sha(src)
        name='GNM-'+mode.title()+'-'+prefix+('-Base-' if baseline else '-')+fingerprint[:8]+'.'+ext
        dest=EXPORTS/name
        if dest.parent!=EXPORTS or (os.path.lexists(dest) and not pipe.plain_local(dest)):raise pipe.InputError('내보내기 경로가 변경되었습니다.')
        if open_folder:
            if not dest.is_file():raise pipe.InputError('먼저 파일을 저장하세요.')
            reveal_exports()
        else:
            if not dest.exists():
                atomic_copy(src,dest,fingerprint)
            if not pipe.plain_local(dest) or sha(dest)!=fingerprint:raise pipe.InputError('같은 이름의 다른 파일이 있습니다. 내보내기 폴더를 확인해 주세요.')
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
        self.version=app_version()
        self.build=build_id()[:8]
        self.review=review.Review()
        self._life_lock=threading.Lock()
        self._shutdown_started=False
        self._app_seen=False
        self._last_seen=time.monotonic()
        self._bye_at=None
    def touch(self,app_client=False):
        with self._life_lock:
            now=time.monotonic()
            self._last_seen=now
            if app_client:
                self._app_seen=True
                self._bye_at=None
    def mark_bye(self):
        with self._life_lock:
            if self._app_seen:
                self._bye_at=time.monotonic()
    def _busy_work(self):
        try:
            import rig_service
            if rig_service.lock.locked():return True
        except Exception:pass
        with pipe.LOCK:
            return bool(pipe.active)
    def request_shutdown(self):
        with self._life_lock:
            if self._shutdown_started:return
            self._shutdown_started=True
        threading.Thread(target=self.shutdown,daemon=True).start()
    def service_actions(self):
        self.review.expire()
        should_stop=False
        with self._life_lock:
            if not self._shutdown_started and self._app_seen:
                now=time.monotonic()
                if self._bye_at is not None and now-self._bye_at>=8.0:
                    should_stop=True
        if should_stop and not self._busy_work():
            self.request_shutdown()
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
    def auth(self,post):
        s=self.server;h=self.headers
        if h.get_all('Host')!=[s.host]:return False
        if h.get('Origin',None if post else s.origin)!=s.origin:return False
        if h.get('Sec-Fetch-Site','same-origin') not in ('same-origin','none'):return False
        if self.path.startswith('/api/'):
            c=SimpleCookie();c.load(h.get('Cookie',''))
            if s.name not in c or not secrets.compare_digest(c[s.name].value.encode(),s.cookie.encode()):return False
            if not secrets.compare_digest(h.get('X-Studio-Key','').encode(),s.key.encode()):return False
        return True
    def handle_route(self,post=False):
        s=self.server;u=self.path
        if review.route(self,post):
            if u.startswith('/api/review/'):s.touch(True)
            return
        if not self.auth(post):return self.error(403,"이 창에서 연결할 수 없습니다. 스튜디오를 다시 열어 주세요.")
        if u.startswith('/api/') and u not in ('/api/bye','/api/exit'):
            s.touch(True)
        if self.headers.get("Transfer-Encoding"):return self.error(400)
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
            if u=='/api/jobs':
                if self.headers.get_content_type()!='application/octet-stream':return self.error(415)
                if any(len(self.headers.get_all(k,[]))>1 for k in
                       ('X-Studio-Mode','X-Studio-Auto','X-Studio-Skin-Fill','X-Studio-Chest','X-Studio-Identity','X-Studio-Ears','X-Studio-Profile','X-Studio-Distance','X-Front-Size','X-Studio-Views','X-Studio-Settings','X-Studio-Source-Job','X-Studio-Reuse')):
                    return self.error(400)
                mode=self.headers.get('X-Studio-Mode','')
                portrait=mode=='portrait'
                flag=self.headers.get('X-Studio-Auto','0')
                if flag not in ('0','1'):return self.error(400)
                auto=flag=='1'
                fill=self.headers.get('X-Studio-Skin-Fill','0')
                if fill not in ('0','1') or (fill=='1' and mode=='face') or (portrait and 'X-Studio-Skin-Fill' in self.headers):
                    return self.error(400,'전신 피부 채우기 설정을 확인해 주세요.')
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
                        return self.reply(202,pipe.create(mode,a,b'',views,cfg,auto=auto,skin_fill=fill=='1',
                                                        identity=int(identity),ear_detail=ears=='1',profile_side=profile,chest=chest,distance=distance,
                                                        reuse_job=source_job,reuse_slots=reuse_map or None))
                    return self.reply(202,pipe.create(mode,a,b,auto=auto,skin_fill=fill=='1',chest=chest,distance=distance,
                                                    reuse_job=source_job,reuse_slots=reuse_map or None))
                finally:s.slots.release()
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
            eye_tex=re.fullmatch(r'/api/eye/([a-f0-9]{32})/texture(/clear)?',u)
            if eye_tex:
                jid,is_clear=eye_tex[1],bool(eye_tex[2])
                with pipe.LOCK:
                    rec=pipe.records.get(jid)
                    if not rec or rec.get('status')!='done' or rec.get('mode')!='face':
                        return self.error(404,'Complete a face mesh job before uploading a custom eye texture.')
                job_dir=pipe.JOBS/jid
                if not pipe._local(job_dir,directory=True):return self.error(404)
                tex_p=job_dir/'custom-eye-texture.png'
                if is_clear:
                    if n>4096:return self.error(413)
                    if n:self.rfile.read(n)
                    if pipe._local(tex_p):tex_p.unlink()
                    return self.reply(200,{'ok':True,'hasCustomTexture':False})
                if n<=0 or n>16*1024*1024:return self.error(413 if n>16*1024*1024 else 400)
                ctype=self.headers.get_content_type()
                if ctype not in ('image/png','image/jpeg','image/webp','application/octet-stream'):
                    return self.error(415,'Upload a PNG, JPG, or WebP eye texture.')
                raw_img=self.rfile.read(n)
                if len(raw_img)!=n:return self.error(400)
                try:
                    import io as _io
                    from PIL import Image as _Img
                    with _Img.open(_io.BytesIO(raw_img)) as im:
                        im.load()
                        w,h=im.size
                        if w<64 or h<64 or w>8192 or h>8192:
                            return self.error(422,'Eye texture must be between 64x64 and 8192x8192 pixels.')
                        rgb_im=im.convert('RGB')
                        tmp_p=job_dir/'.custom-eye-texture.png.tmp'
                        rgb_im.save(tmp_p,format='PNG')
                        tmp_p.replace(tex_p)
                except Exception:
                    return self.error(422,'Invalid image file. Upload a valid PNG, JPG, or WebP eye texture.')
                layout='dual_eye' if (w/max(h,1))>=1.45 else 'single_eye'
                return self.reply(200,{'ok':True,'hasCustomTexture':True,'width':w,'height':h,'layout':layout})
            eye_ep=re.fullmatch(r'/api/eye/([a-f0-9]{32})/(refine|revert|config)',u)
            if eye_ep:
                if n>32768:return self.error(413)
                if n and self.headers.get_content_type()!='application/json':return self.error(415)
                raw_body=self.rfile.read(n) if n else b''
                if len(raw_body)!=n:return self.error(400)
                try:
                    payload=json.loads(raw_body.decode('utf-8')) if raw_body else {}
                    if not isinstance(payload,dict):return self.error(400)
                except (ValueError,RecursionError):return self.error(400)
                jid,action=eye_ep[1],eye_ep[2]
                with pipe.LOCK:
                    rec=pipe.records.get(jid)
                    if not rec or rec.get('status')!='done' or rec.get('mode')!='face':
                        return self.error(404,'얼굴 메시 작업이 완료된 후 눈 정밀 보정을 사용할 수 있습니다.')
                    if pipe.active:return self.error(409,'다른 메시 생성 작업이 진행 중입니다.')
                job_dir=pipe.JOBS/jid
                if not pipe._local(job_dir,directory=True):return self.error(404)
                from engine import eye_pipeline
                if action=='config':
                    cfg=eye_pipeline.EyeRefinementConfig.from_dict(payload)
                    (job_dir/'eye-config.json').write_text(json.dumps(cfg.to_dict(),indent=2),encoding='utf-8')
                    with pipe.LOCK:
                        if jid in pipe.records:
                            pipe.records[jid]['eyeConfig']=cfg.to_dict()
                            pipe.persist(pipe.records[jid])
                    return self.reply(200,{'ok':True,'config':cfg.to_dict()})
                if not s.slots.acquire(blocking=False):return self.error(429)
                try:
                    if action=='revert':
                        res=eye_pipeline.revert_job_eyes(job_dir)
                        with pipe.LOCK:
                            if jid in pipe.records:
                                pipe.records[jid]['eyeRefined']=False
                                pipe.records[jid]['eyeReport']=None
                                pipe.persist(pipe.records[jid])
                        return self.reply(200,res)
                    rep=eye_pipeline.refine_job_eyes(job_dir,payload)
                    with pipe.LOCK:
                        if jid in pipe.records:
                            pipe.records[jid]['eyeRefined']=True
                            pipe.records[jid]['eyeConfig']=rep['config']
                            pipe.records[jid]['eyeReport']=rep
                            pipe.persist(pipe.records[jid])
                    return self.reply(200,rep)
                finally:s.slots.release()
            cancel=re.fullmatch(r'/api/jobs/([a-f0-9]{32})/cancel',u)
            if cancel and not n:
                pipe.cancel(cancel[1]);return self.reply(200,{'ok':True})
            save=re.fullmatch(r'/api/(export|reveal)/(face|body|[a-f0-9]{32})/(glb|obj|base)',u)
            if save and not n:
                result=deliver(save[2],save[3],save[1]=='reveal')
                if result:return self.reply(200,result)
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
                    import rig_service
                    if rig_service.lock.locked():raise pipe.Busy('리깅 작업이 끝난 뒤 업데이트해 주세요.')
                    with pipe.LOCK:
                        if pipe.active:raise pipe.Busy('생성 중인 작업을 마치거나 취소한 후 업데이트해 주세요.')
                    info=app_updater.check_for_update(base_dir=BASE,timeout=5.0)
                    if info.get('status')!='update_available' or not info.get('can_apply'):
                        return self.error(409,'적용할 수 있는 새 버전이 없습니다.')
                    _spawn_apply_updater(s.server_port)
                    self.reply(202,{'ok':True,'target_version':info.get('latest_version')})
                    s.request_shutdown()
                    return
                finally:s.slots.release()
            if u=='/api/bye' and n==0:
                s.mark_bye()
                return self.reply(200,{'ok':True})
            if u=='/api/exit' and n==0:
                import rig_service
                if rig_service.lock.locked():raise pipe.Busy('리깅 작업이 끝난 뒤 종료해 주세요.')
                with pipe.LOCK:
                    if pipe.active:raise pipe.Busy("생성 중인 작업을 마치거나 취소한 후 종료해 주세요.")
                    self.reply(200,{'ok':True})
                    s.request_shutdown()
                return
            return self.error(404)
        if u.startswith('/welcome/'):
            s.touch(False)
            return self.welcome(u[len('/welcome/'):])
        if u=='/':
            if not pipe.plain_local(STATIC/'index.html'):return self.error(404)
            s.touch(True)
            html=(STATIC/'index.html').read_bytes().replace(b'{{STUDIO_KEY}}',s.key.encode())
            return self.reply(200,html,'text/html; charset=utf-8',{'Set-Cookie':f'{s.name}={s.cookie}; HttpOnly; SameSite=Strict; Path=/'})
        if u=='/health':return self.reply(200,{'service':TAG,'instance':s.instance})
        if u=='/api/ping':
            s.touch(True)
            return self.reply(200,{'ok':True})
        if u=='/api/state':
            s.touch(True)
            snap=pipe.snapshot()
            snap['version']=s.version
            snap['build']=s.build
            return self.reply(200,snap)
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
        eye_tex_get=re.fullmatch(r'/api/eye/([a-f0-9]{32})/texture',u)
        if eye_tex_get:
            jid=eye_tex_get[1]
            with pipe.LOCK:rec=pipe.records.get(jid)
            if not rec or rec.get('status')!='done':return self.error(404)
            tex_p=pipe.JOBS/jid/'custom-eye-texture.png'
            if not pipe._local(tex_p):return self.error(404)
            return self.file(tex_p)
        eye_get=re.fullmatch(r'/api/eye/([a-f0-9]{32})/state',u)
        if eye_get:
            jid=eye_get[1]
            with pipe.LOCK:rec=pipe.records.get(jid)
            if not rec or rec.get('status')!='done':return self.error(404)
            job_dir=pipe.JOBS/jid
            cfg_p=job_dir/'eye-config.json';rep_p=job_dir/'eye-report.json';bef_p=job_dir/'eye-before.glb';tex_p=job_dir/'custom-eye-texture.png'
            cfg=json.loads(cfg_p.read_text('utf-8')) if pipe._local(cfg_p) else None
            rep=json.loads(rep_p.read_text('utf-8')) if pipe._local(rep_p) else None
            return self.reply(200,{'applied':bool(rep and rep.get('applied')),'hasBefore':pipe._local(bef_p),'hasCustomTexture':pipe._local(tex_p),'config':cfg,'report':rep})
        one=re.fullmatch(r'/api/jobs/([a-f0-9]{32})',u)
        if one:
            with pipe.LOCK:r=pipe.records.get(one[1],{}).copy()
            return self.reply(200,r) if r else self.error(404)
        f=re.fullmatch(r'/api/file/(face|body|[a-f0-9]{32})/(front\.png|side\.png|view[1-7]\.png|head[0246]\.png|base\.glb|eye-before\.glb|model\.glb|model\.obj)',u)
        if f:return self.file(pipe.file_for(f[1],f[2]))
        if re.fullmatch(r'/static/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_.-]+\.(?:js|css|svg|woff2|jpg|png|ico)',u):
            item=BASE/u[1:]
            if pipe.plain_local(item):return self.file(item)
        self.error(404)
    def route(self,post=False):
        try:self.handle_route(post)
        except (ConnectionResetError,ConnectionAbortedError,TimeoutError,BrokenPipeError):pass
        except pipe.InputError as e:self.error(422,str(e))
        except pipe.Busy as e:self.error(409,str(e))
        except Exception as e:
            print(time.strftime('%H:%M:%S'),type(e).__name__,flush=True)
            self.error(500,"로컬 파일을 처리할 수 없습니다. 저장 공간과 실행 환경을 확인해 주세요.")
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
    return dict(angles=clean_angles,weights=clean_weights,preset=preset,strength=int(round(strength)),motion=motion)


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
    inputs=list(BASE.glob("*.py"))+[BASE/"presets"/name for name in ("expressions.json","demo-motion.json")]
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

def _health_matches(port,instance):
    if not isinstance(port,int) or not (1<=port<=65535) or not isinstance(instance,str) or not instance:
        return False
    conn=HTTPConnection('127.0.0.1',port,timeout=1)
    try:
        conn.request("GET","/health")
        response=conn.getresponse()
        if response.status!=200:return False
        data=json.loads(response.read(512))
        return data.get("service")==TAG and data.get("instance")==instance
    except (OSError,ValueError,AttributeError,KeyError,HTTPException):return False
    finally:conn.close()

def _stop_stale_studio(marker):
    """Stop an outdated background Studio server belonging to this exact folder."""
    if not marker:return False
    pid=marker.get("pid")
    if type(pid) is not int or pid<=0 or pid==os.getpid():return False
    if not _health_matches(marker.get("port"),marker.get("instance")):return False
    if os.name=='nt':
        try:
            ps=str(Path(os.environ.get('SYSTEMROOT',r'C:\Windows'))/'System32/WindowsPowerShell/v1.0/powershell.exe')
            check=subprocess.run(
                [ps,'-NoLogo','-NoProfile','-NonInteractive','-Command',
                 f"$p=Get-CimInstance Win32_Process -Filter 'ProcessId={pid}' -ErrorAction SilentlyContinue; "
                 "if ($p -and $p.CommandLine -like '*studio.py*') { exit 0 } else { exit 1 }"],
                timeout=5,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
            if check.returncode!=0:return False
            subprocess.run([str(Path(os.environ['SYSTEMROOT'])/'System32/taskkill.exe'),'/T','/F','/PID',str(pid)],
                timeout=10,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
        except (OSError,subprocess.TimeoutExpired):return False
    else:
        try:os.kill(pid,15)
        except OSError:return False
    deadline=time.monotonic()+5.0
    while time.monotonic()<deadline:
        if not _health_matches(marker.get("port"),marker.get("instance")):
            (BASE/"tmp"/"running.json").unlink(missing_ok=True)
            return True
        time.sleep(0.1)
    return False

def ready(port):
    # This public marker only identifies a process. Session authorization is separate.
    marker=_read_running_marker()
    if not marker or marker.get("port")!=port or marker.get("build")!=build_id():return False
    return _health_matches(port,marker.get("instance"))

def serve(port):
    with installation_owner(), LocalApp(port) as app:
        pipe.restore()
        state=BASE/"tmp"/"running.json"
        if os.path.lexists(state) and not pipe.plain_local(state):
            raise SystemExit("Invalid Studio runtime file.")
        with tempfile.NamedTemporaryFile(dir=state.parent,mode="w",encoding="utf-8",delete=False) as f:
            json.dump(dict(instance=app.instance,port=app.server_port,build=build_id(),pid=os.getpid()),f)
        Path(f.name).replace(state)
        try:
            print('TENSORA 3D Studio by CHIEFLEE ready',app.origin,flush=True)
            app.serve_forever(poll_interval=.1)
        except KeyboardInterrupt:pass
        finally:
            state.unlink(missing_ok=True)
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

def launch(port):
    url='http://127.0.0.1:'+str(port)+'/welcome/'
    if not ready(port):
        marker=_read_running_marker()
        if marker and (marker.get("build")!=build_id() or marker.get("port")!=port):
            _stop_stale_studio(marker)
        log_path=BASE/'logs/server.log'
        if os.path.lexists(log_path) and not pipe.plain_local(log_path):
            raise SystemExit('Invalid log path.')
        with log_path.open('ab') as log:
            proc=subprocess.Popen([sys.executable,'-B',str(BASE/'studio.py'),'--port',str(port)],cwd=BASE,
               stdout=log,stderr=log,stdin=subprocess.DEVNULL,**({'creationflags':subprocess.CREATE_NO_WINDOW} if os.name=='nt' else {'start_new_session':True}))
        for _ in range(120):
            if ready(port):break
            if proc.poll() is not None:break
            time.sleep(.1)
        if not ready(port):raise SystemExit('Local port unavailable. See logs/server.log')
    if not open_window(url):
        print('Open '+url+' in a WebGL 2 browser.')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int,default=18462)
    parser.add_argument('--open',action='store_true')
    args=parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error('Use a port between 1 and 65535.')
    prepare_local_dirs()
    if args.open:launch(args.port)
    else:serve(args.port)
