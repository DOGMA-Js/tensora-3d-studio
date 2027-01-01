"""Local Studio V5. Refit once per input, always evaluate from the unchanged native mesh."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

_VIEWS = {0: 'front.png', 1: 'view1.png', 2: 'view2.png', 6: 'view6.png', 7: 'view7.png'}
_ACTIONS = ('preview', 'save', 'glb', 'obj', 'rig')


def _settings(raw, action, atlas):
    def pairs(seq):
        obj = dict(seq)
        if len(obj) != len(seq):
            raise ValueError('repeated key')
        return obj
    data = json.loads(raw.decode('utf-8'), object_pairs_hook=pairs)
    if not isinstance(data, dict):
        raise ValueError('fields')
    rev = data.pop('revision', None)
    if action != 'preview' or rev is not None:
        if not isinstance(rev, str) or not re.fullmatch('[a-f0-9]{64}', rev):
            raise ValueError('missing source revision')
    from .atlas_v5_brush import validate
    strokes = validate(data.pop('strokes', []))
    from .sculpt_detail import BODY_ONLY, validate as validate_manual
    body_values = data.pop('bodyValues', {})
    if type(body_values) is not dict or any(key not in BODY_ONLY for key in body_values):
        raise ValueError('bodyValues')
    if body_values:
        validate_manual(dict(values=body_values, strokes=[]), 'body')
    settings = atlas.normalize(data)
    if body_values:
        settings['bodyValues'] = body_values
    if strokes:
        settings['strokes'] = strokes
    return settings, rev


def _snapshot(pipe, key):
    """Call under pipe.LOCK. Include photos so edits cannot silently reuse an old solve."""
    if pipe.active:
        raise pipe.Busy('현재 생성이 끝난 뒤 V5를 열어 주세요.')
    record = pipe.records.get(key)
    if (not record or record.get('id') != key or record.get('mode') != 'body'
            or record.get('status') != 'done' or record.get('portrait')):
        raise pipe.InputError('완료된 전신 또는 전신+얼굴 작업을 선택해 주세요.')
    model = pipe.file_for(key, 'model.glb')
    if not model:
        raise pipe.InputError('원본 GLB를 확인해 주세요.')
    paths = {'model.glb': model}
    for name in _VIEWS.values():
        photo = pipe.file_for(key, name)
        if photo:
            paths[name] = photo
    if 'view2.png' not in paths:
        side = pipe.file_for(key, 'side.png')
        if side:
            paths['view2.png'] = side
    source_hash = pipe._file_hash(model)
    h = hashlib.sha256(('AtlasV5/' + key + '/' + source_hash).encode('ascii'))
    if record.get('atlasPrefit'):
        h.update(b'/prefitted')
    for name, path in paths.items():
        if name != 'model.glb':
            h.update(name.encode('ascii'))
            h.update(pipe._file_hash(path).encode('ascii'))
    direct = (record.get('editInfo') or {}).get('atlasV5')
    if direct:
        expected = direct.get('restHash')
        rest = pipe._checked_file(model.parent / ('atlas-rest.bin' if expected else 'base.glb'))
        digest = pipe._file_hash(rest)
        if expected and digest != expected:
            raise pipe.InputError('작업 파일이 생성 기록과 다릅니다. 원본을 확인해 주세요.')
        paths['rest'] = rest
        h.update(b'/rest/' + digest.encode('ascii'))
        if direct.get('skipFit'):
            h.update(b'/skipFit')
    elif record.get('atlasV5'):
        h.update(b'/inherited')
    return record.copy(), paths, source_hash, h.hexdigest()


def _fit(server, paths, revision, atlas, output, *, prefitted=False):
    # The server's sculpt lock protects this one-entry cache. Do not retain photo objects.
    cached = getattr(server, '_atlas_v5_fit', None)
    if cached is not None and cached[0] == revision:
        return cached[1]
    from .body import Photo, PhotoError
    views = {}
    for slot, name in _VIEWS.items():
        if not prefitted and name in paths:
            try:
                views[slot] = Photo(paths[name], slot in (2, 6), view=slot)
            except PhotoError:
                continue
    display, faces, src, pos = output.load(paths['model.glb'].parent, with_mapping=True)
    base = output.read_rest(paths['rest'], display) if 'rest' in paths else display
    basis = atlas.prepare(base, faces, views)
    result = (base, faces, src, pos, basis, output.motion_map(base, faces, src, basis), display)
    server._atlas_v5_fit = revision, result
    return result


def _save(pipe, key, record, source_hash, revision, settings, report, vertices, output, base, skip_fit):
    if not pipe._local(pipe.JOBS, directory=True) or shutil.disk_usage(pipe.JOBS).free < 512 * 1024**2:
        raise pipe.Busy('V5 사본을 저장하려면 작업 경로와 512MB 이상의 여유 공간을 확인해 주세요.')
    number = record.get('editInfo', {}).get('revision', 0)
    number = number + 1 if type(number) is int and 0 <= number < 1000000 else 1
    with pipe.revision_workspace() as tmp:
        root = Path(tmp)
        folder = root / 'copy'
        def write_atlas(staged):
            # Work from the exact bytes stage_revision verified, not a live job path.
            native = root / 'source'
            native.mkdir()
            shutil.copyfile(staged / 'base.glb', native / 'model.glb')
            for ext in ('obj', 'glb'):
                output.save(native, staged / ('model.' + ext), vertices, ext)
            info = dict(version=5, source=revision, settings=settings, report=report, skipFit=skip_fit)
            if (record.get('editInfo') or {}).get('atlasV5'):
                rest = staged / 'atlas-rest.bin'
                output.write_rest(rest, base, vertices)
                info['restHash'] = pipe._file_hash(rest)
            return {'atlasV5': info}
        new, _ = pipe.stage_revision(folder, record, {}, number, source_hash, atlas_writer=write_atlas)
        with pipe.LOCK:
            if _snapshot(pipe, key)[3] != revision:
                raise pipe.Busy('원본이 변경되었습니다. V5를 다시 열어 주세요.')
            dest = pipe.JOBS / new['id']
            if os.path.lexists(dest) or new['id'] in pipe.records or not pipe._local(pipe.JOBS, directory=True):
                raise pipe.Busy('작업 경로를 확인해 주세요.')
            folder.rename(dest)
            pipe.records[new['id']] = new
    return new


def route(handler, pipe, key, action, length):
    # studio.Handler.auth already checked the local host, session cookie and request key.
    server, h = handler.server, handler.headers
    if ('X-GNM-Client' in h or h.get_all('Origin') != [server.origin]
            or len(h.get_all('X-Studio-Key', [])) != 1 or len(h.get_all('Cookie', [])) != 1
            or h.get_all('X-Studio-Atlas-V5') != ['1']):
        return handler.error(403)
    if action not in _ACTIONS or not pipe.VALID_ID.fullmatch(key):
        return handler.error(404)
    if h.get_content_type() != 'application/json':
        return handler.error(415)
    # 32 drag gestures with at most 12 quantized surface samples each.
    if not 0 < length <= 24576:
        return handler.error(413)
    from . import atlas_v5 as atlas, atlas_v5_export as output
    raw = handler.rfile.read(length)
    if len(raw) != length:
        return handler.error(400)
    try:
        settings, requested = _settings(raw, action, atlas)
    except (ValueError, TypeError, OverflowError, RecursionError):
        return handler.error(422, 'V5 조절값과 원본 버전을 확인해 주세요.')
    # A previous response may have reached the UI just before its lock was released.
    if not server.sculpt_lock.acquire(timeout=.12):
        return handler.error(409, '조형을 처리하고 있습니다. 잠시 후 다시 시도해 주세요.')
    try:
        with pipe.LOCK:
            record, paths, digest, revision = _snapshot(pipe, key)
            if requested is not None and requested != revision:
                return handler.error(409, '원본이 변경되었습니다. V5를 다시 열어 주세요.')
        # The generated mesh is the neutral shape. Never solve its photos twice.
        prefit = record.get('atlasPrefit')
        # An intervening non-V5 edit is already baked into the selected mesh.
        # Never replay an ancestor's brush strokes on that mesh.
        direct = (record.get('editInfo') or {}).get('atlasV5')
        inherited = bool(record.get('atlasV5') and not direct)
        skip_fit = bool(prefit or inherited or (direct and direct.get('skipFit')))
        base, faces, src, pos, basis, motion, display = _fit(
            server, paths, revision, atlas, output, prefitted=skip_fit)
        static = settings.copy()
        strokes = static.pop('strokes', [])
        body_values = static.pop('bodyValues', {})
        vertices, report = atlas.apply(base, faces, basis, static, edit_original=True)
        brush_strokes = strokes if static['strength'] > 0 else []
        if brush_strokes or body_values:
            from .atlas_v5_brush import sculpt
            vertices, report = sculpt(atlas, base, vertices, basis, static, report,
                                      brush_strokes, body_values=body_values)
        if prefit:
            report['prefit'] = prefit
        if action == 'preview':
            payload = output.preview(display, vertices, faces, src, pos)
            payload['changed'] = bool(payload['ids'])
            # Constant for the revision. Do not resend on each slider tick.
            if requested is None:
                payload['regionMap'] = output.region_map(base, src, basis)
            with pipe.LOCK:
                if _snapshot(pipe, key)[3] != revision:
                    return handler.error(409, '원본이 변경되었습니다. V5를 다시 열어 주세요.')
            return handler.reply(200, dict(payload, **motion, report=report, settings=settings, revision=revision))
        if report['moved']:
            try:
                atlas.verify_output(vertices, faces, basis, reference=base if body_values else None)
            except ValueError as exc:
                raise pipe.InputError('메시가 겹쳐 저장할 수 없습니다. 크기나 적용 강도를 낮춘 후 다시 시도해 주세요.') from exc
        if action == 'save':
            result = _save(pipe, key, record, digest, revision, settings, report, vertices, output, base, skip_fit)
            return handler.reply(201, result)
        with TemporaryDirectory(prefix='tensora-atlas-v5-') as tmp:
            folder = Path(tmp)
            with pipe.LOCK:
                if _snapshot(pipe, key)[3] != revision:
                    return handler.error(409)
                shutil.copyfile(paths['model.glb'], folder / 'model.glb')
                if action != 'rig' and (record.get('surfaceStats') or record.get('hairV10Stats')):
                    for ext in ('glb', 'obj'):
                        asset = pipe.display_file(key, 'model.' + ext)
                        shutil.copyfile(pipe._checked_file(asset), folder / ('display.' + ext))
            dest = folder / ('atlas-v5.obj' if action == 'obj' else 'atlas-v5.glb')
            output.save(folder, dest, vertices, action, toes=bool(record.get('surfaceStats')))
            with pipe.LOCK:
                if _snapshot(pipe, key)[3] != revision:
                    return handler.error(409)
            return handler.file(dest)
    except (pipe.InputError, pipe.Busy):
        raise
    except (ValueError, IndexError, KeyError, ArithmeticError, FileNotFoundError) as exc:
        raise pipe.InputError('V5에 필요한 GNM 원본 메시와 데이터, 변형 범위를 확인해 주세요.') from exc
    finally:
        server.sculpt_lock.release()
