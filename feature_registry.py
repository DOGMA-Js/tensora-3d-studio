"""Studio feature policy. Only the opted-in linked dev worktree can change its local overlay."""
import hashlib
import html
import json
import os
from pathlib import Path
import tempfile
import threading

LOCK = threading.RLock()


def spec(name, places, group, version='', needs='', *, action=False, native=False):
    return dict(name=name, places=places.split(), group=group, version=version,
                needs=needs, action=action, native=native)


CATALOG = {
    'earTrace': spec('귀 윤곽 추정', 'generation', 'head', native=True),
    'autoEars': spec('뾰족귀 자동 복원', 'generation', 'head', native=True),
    'axillaGuard': spec('겨드랑이 음영 분리', 'generation', 'body', native=True),
    'atlas': spec('체형 조형', 'sculpt', 'sculpt', 'V5', action=True, native=True),
    'limbs': spec('손발 프리셋', 'sculpt', 'sculpt', 'V2', native=True),
    'region': spec('부분 텍스처 보정', 'sculpt', 'sculpt', action=True, native=True),
    'humanDelight': spec('인체 디라이팅', 'sculpt', 'sculpt', native=True),
    'guide': spec('좌우 대칭 가이드', 'sculpt', 'sculpt', native=True),
    'light': spec('텍스처 조명 비교', 'viewer', 'workspace', native=True),
    'hairV10': spec('헤어 물리 생성', 'generation general', 'head', 'V10'),
    'hairAtelier': spec('헤어 편집', 'hair general', 'head', '5.2'),
    'hairOptics': spec('모발 다발과 잔머리 표현', 'hair', 'head', '', 'hairAtelier', native=True),
    'keepAppliedHair': spec('적용한 헤어 유지', 'hair general', 'head', '', 'hairAtelier'),
    'cameraDistance': spec('촬영 거리 보정', 'generation general', 'head', native=True),
    'textureProjection': spec('텍스처 투영', 'generation general', 'head', native=True),
    'viewShape': spec('얼굴 입체 복원', 'generation general', 'head', native=True),
    'photoBlend': spec('사진 경계 보정', 'generation general', 'head', native=True),
    'neckTilt': spec('목 기울기 보정', 'generation general', 'head', native=True),
    'clearCornea': spec('각막 표현 개선', 'generation general', 'head', native=True),
    'photoDepth': spec('다중 시점 깊이 추정', 'generation general', 'body'),
    'refitA12F': spec('체형별 리그 자동 맞춤', 'rig', 'body', '', 'adaptiveRig', native=True),
    'nativeA12F': spec('기준 체형 비교', 'rig', 'body', '', 'adaptiveRig', native=True),
    'adaptiveRig': spec('체형 맞춤 리그', 'rig general', 'body', '2.7.4'),
    'rigDirectManipulation': spec('리그 직접 드래그', 'rig general', 'body'),
    'rigLinkedMotion': spec('팔·머리 관절 연동', 'rig general', 'body'),
    'rigPointEditor': spec('관절 정밀 조절', 'rig general', 'body'),
    'rigExtendedPicking': spec('전체 관절 선택', 'rig general', 'body', '', 'adaptiveRig'),
    'bustTopo': spec('가슴 보강 토폴로지 복원', 'export generation general', 'mesh', 'V4'),
    'photoFit': spec('사진 맞춤', 'sculpt general', 'sculpt'),
    'continuousRegionPaint': spec('부분 텍스처 연속 보정', 'sculpt general', 'sculpt', '', 'region'),
    'historyDelete': spec('작업 기록 삭제', 'history general', 'history'),
    'stableRigLoading': spec('리깅 중 모델 유지', 'rig general', 'history'),
    'floatingPanels': spec('도구 팝업', 'general', 'workspace'),
    'exportFolder': spec('저장 폴더 직접 선택', 'export general', 'workspace'),
}


def validate(rows, *, release=False):
    if type(rows) is not list or len(rows) != len(CATALOG):
        raise ValueError('기능 목록이 변경됐습니다. 창을 다시 열어 주세요.')
    seen = {}
    for row in rows:
        if type(row) is not dict or row.keys() != {'id', 'state', 'place', 'on'}:
            raise ValueError('기능 설정 형식을 확인해 주세요.')
        key = row['id']
        if type(key) is not str or key not in CATALOG or key in seen:
            raise ValueError('등록되지 않았거나 중복된 기능입니다.')
        seen[key] = row
        meta = CATALOG[key]
        state = row['state']
        if state not in ('stable', 'lab', 'off', 'dev') or (release and state == 'dev'):
            raise ValueError('출시 설정에는 개발 중 기능을 넣을 수 없습니다.')
        if row['place'] not in meta['places'] or type(row['on']) is not bool:
            raise ValueError(meta['name'] + ' 배치와 기본값을 확인해 주세요.')
        if (state == 'off' and row['on']) or (state == 'stable' and meta['action'] and not row['on']):
            raise ValueError(meta['name'] + ' 상태와 기본값이 맞지 않습니다.')
    for key, row in seen.items():
        parent = CATALOG[key]['needs']
        if not parent or row['state'] == 'off':
            continue
        rank = {'stable': 3, 'lab': 2, 'dev': 1, 'off': 0}
        if rank[row['state']] > rank[seen[parent]['state']]:
            raise ValueError(CATALOG[key]['name'] + '에 필요한 ' + CATALOG[parent]['name'] + ' 상태를 먼저 변경하세요.')
        if key == 'keepAppliedHair' and row['on'] and not seen[parent]['on']:
            raise ValueError('헤어 유지를 기본으로 켜려면 헤어 편집도 기본으로 켜세요.')
    return rows


def release_data(rows):
    clean = [dict(r, state='off', on=False) if r['state']=='dev' else r for r in validate(rows)]
    return {'schema': 1, 'features': validate(clean, release=True)}


def plain(p, directory=False):
    try:
        return not p.is_symlink() and not getattr(p, 'is_junction', lambda: False)() and (
            p.is_dir() if directory else p.is_file() and p.stat().st_nlink == 1)
    except OSError:
        return False


def opted_in(root):
    # Branch and reverse registration are checked again on every read/write.
    try:
        flag = root/'tmp'/'developer-features.enabled'
        link = root/'.git'
        if not (plain(root/'tmp', True) and plain(flag) and plain(link)):
            return False
        if flag.read_bytes() != b'local-dev-only\n':
            return False
        text = link.read_text('utf8').strip()
        if not text.startswith('gitdir: '):
            return False
        gitdir = (root/text[8:]).resolve(strict=True)
        return (gitdir.parent.name == 'worktrees' and plain(gitdir/'HEAD') and
                (gitdir/'HEAD').read_text('utf8').strip() == 'ref: refs/heads/dev' and
                plain(gitdir/'gitdir') and Path((gitdir/'gitdir').read_text('utf8').strip()).resolve() == link.resolve())
    except (ValueError, RuntimeError, OSError):
        return False


class Conflict(Exception):
    pass


class Registry:
    def __init__(self, root, *, local=True):
        self.root = root
        self.local = root/'tmp'/'studio-features.json'
        base = root/'feature-registry.json'
        if not plain(base):
            raise ValueError('기능 설정 파일을 확인해 주세요.')
        data = json.loads(base.read_text('utf8'))
        if data['schema'] != 1:
            raise ValueError('지원하지 않는 기능 설정 형식입니다.')
        self.base = validate(data['features'], release=True)
        self.dev = local and opted_in(root)

    def editable(self):
        return self.dev and opted_in(self.root)

    def _read(self):
        if not self.editable() or not os.path.lexists(self.local):
            return self.base, None, 0
        if not plain(self.local) or self.local.stat().st_size > 65536:
            raise ValueError('개발 설정 파일을 확인해 주세요.')
        data = json.loads(self.local.read_text('utf8'))
        # Extend the current and rollback layouts without changing saved settings.
        def upgrade(rows):
            if type(rows) is list and all(type(r) is dict for r in rows):
                # These controls now belong to generation itself. The retired
                # switches stay registered for recognizing older requests.
                portrait = {r['id']: r for r in self.base if r['id'] in
                            ('cameraDistance', 'textureProjection', 'viewShape', 'photoBlend', 'neckTilt', 'clearCornea')}
                rows = [dict(portrait.get(r['id'], r)) if isinstance(r.get('id'), str) else r for r in rows]
                rows.extend(dict(r) for key, r in portrait.items() if not any(row.get('id') == key for row in rows))
                for key in ('hairOptics','nativeA12F','refitA12F'):
                    if any(r.get('id')==key for r in rows):
                        continue
                    spec=CATALOG[key]
                    parent=next((r for r in rows if r.get('id')==spec['needs']),{})
                    state=parent.get('state')
                    rows=rows+[dict(id=key,state=state if state in ('off','dev') else 'lab',
                                   place=spec['places'][0],on=False)]
            return validate(rows)
        return upgrade(data['features']), upgrade(data['previous']), int(data['serial'])

    def snapshot(self):
        with LOCK:
            rows, previous, serial = self._read()
            version = hashlib.sha256(json.dumps([serial, rows, self.base], sort_keys=True).encode()).hexdigest()
            return dict(revision=version, features=rows, previous=previous, catalog=CATALOG)

    def permits(self, path, headers, *, tool=None):
        # Ignore unrelated requests. Existing saved models and ordinary exports stay readable.
        required = set()
        if path == '/api/rig/native-a12':
            required.update(('refitA12F' if 'X-Tensora-Refit' in headers else 'nativeA12F','adaptiveRig'))
        for prefix, key in [('/api/atlas-v5/', 'atlas'), ('/api/bust-topology/', 'bustTopo'),
                            ('/api/region/', 'region'), ('/api/history/delete', 'historyDelete')]:
            if path.startswith(prefix):
                required.add(key)
        if 'X-Tensora-Refit' in headers:
            required.update(('refitA12F','adaptiveRig'))
        if 'X-Tensora-Rig' in headers:
            required.add('adaptiveRig')
        if 'X-Studio-Choose-Folder' in headers:
            required.add('exportFolder')
        if tool is not None:
            required.add('humanDelight' if tool == 'delight' else 'limbs')
        if path == '/api/jobs':
            for key, name in [('autoEars', 'Defer-Ears'), ('hairV10', 'Hair-V10'),
                              ('atlas', 'Atlas-Prefit'), ('limbs', 'Limb-Preset'),
                              ('axillaGuard', 'Axilla-Guard'), ('humanDelight', 'Human-Delight'),
                              ('photoDepth', 'Photo-Depth'),
                              ('cameraDistance', 'Distance'),
                              ('textureProjection', 'Texture-Projection'),
                              ('viewShape', 'View-Shape'),
                              ('photoBlend', 'Photo-Blend'),
                              ('neckTilt', 'Neck-Tilt'),
                              ('clearCornea', 'Clear-Cornea')]:
                if headers.get('X-Studio-'+name, '0') != '0':
                    required.add(key)
        if not required:
            return True
        with LOCK:
            rows, _, _ = self._read()
            return not any(row['state']=='off' and row['id'] in required for row in rows)

    def inject(self, page):
        data = self.snapshot()
        rows = [dict(r, **{k: CATALOG[r['id']][k] for k in ('native', 'group', 'name', 'version')})
                for r in data['features']]
        info = {'features': rows, 'editor': self.editable(), 'revision': data['revision']}
        tag = '<meta name="studio-features" content="' + html.escape(json.dumps(info, separators=(',', ':'))) + '">'
        return page.replace(b'<head>', b'<head>'+tag.encode(), 1)

    def change(self, data):
        if type(data) is not dict or data.keys() != {'revision', 'action', 'features'}:
            raise ValueError('기능 관리 요청을 확인해 주세요.')
        if data['action'] not in ('save','release'):
            raise ValueError('알 수 없는 요청입니다.')
        with LOCK:
            if not self.editable():
                raise PermissionError
            current = self.snapshot()
            if data['revision'] != current['revision']:
                raise Conflict
            rows = validate(data['features'])
            if data['action'] == 'release':
                if rows != current['features']:
                    raise Conflict
                return release_data(rows)
            if rows == current['features']:
                return current
            _, _, serial = self._read()
            record = dict(features=rows, previous=current['features'], serial=serial+1)
            with tempfile.NamedTemporaryFile(dir=self.local.parent, delete=False) as tmp:
                path = Path(tmp.name)
                tmp.write(json.dumps(record, ensure_ascii=False).encode())
                tmp.flush()
                os.fsync(tmp.fileno())
            try:
                if not self.editable():
                    raise PermissionError
                if self.snapshot()['revision'] != data['revision']:
                    raise Conflict
                os.replace(path, self.local)
            finally:
                path.unlink(missing_ok=True)
            return self.snapshot()


def manage(handler, post):
    s, headers = handler.server, handler.headers
    if not s.features.editable():
        return handler.error(404)
    if ('X-GNM-Client' in headers or len(headers.get_all('Cookie', [])) != 1 or
            len(headers.get_all('X-Studio-Key', [])) != 1 or
            headers.get_all('Origin', [] if post else [s.origin]) != [s.origin]):
        return handler.error(403)
    try:
        if not post:
            return handler.reply(200, s.features.snapshot())
        if headers.get_content_type() != 'application/json':
            return handler.error(415)
        if len(headers.get_all('Content-Length', [])) != 1:
            return handler.error(411)
        size = int(headers['Content-Length'])
        if not 0 < size <= 16384:
            return handler.error(413)
        raw = handler.rfile.read(size)
        if len(raw) != size:
            return handler.error(400)
        try:
            data = json.loads(raw.decode('utf8'))
        except (ValueError, RecursionError):
            return handler.error(400)
        return handler.reply(200, s.features.change(data))
    except Conflict:
        return handler.error(409, '다른 창에서 설정을 변경했습니다. 최신 구성을 다시 불러오세요.')
    except PermissionError:
        return handler.error(403)
    except (ValueError, KeyError, TypeError, RecursionError):
        return handler.error(422, '기능 상태, 배치와 필수 기능을 확인해 주세요.')
