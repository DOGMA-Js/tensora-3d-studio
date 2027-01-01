"""Portrait Studio: solve the neutral GNM Head identity from the photos, export its native topology."""
from pathlib import Path
import json
import sys

# Servers started before the 1.2 update still launch engine/portrait.py.
# Resolve the native worker before importing any same-named engine modules.
if __name__ == '__main__':
    import runpy
    worker = Path(__file__).resolve().parent / 'native_head' / 'portrait.py'
    sys.path.insert(0, str(worker.parent))
    runpy.run_path(str(worker), run_name='__main__')
    raise SystemExit(0)

import cv2
import numpy as np
from PIL import Image

import body
import body_views
import face
from combined import portrait, progress
from face_texture import HEAD, packed_glb
from portrait_surface import bake_ears


def _merge_identity(native, proposed, template, groups, faces, strength):
    """Keep the native scalp, ear attachments, jaw and neck exactly fixed."""
    from body_views import ramp
    from skull_guard import check_band
    from identity import _protect
    x, y, z = template.T
    mask = (ramp(y, .204, .233) * ramp(y, .335, .301) *
            ramp(abs(x), .062, .040) * ramp(z, .043, .078))
    # Keep both sides of thin contact surfaces together. Interpolating the
    # inner eye, teeth and mouth independently creates new intersections.
    from scipy.spatial import cKDTree
    contact = (~groups['skin_exterior'] | groups['upper_lip'] |
               groups['lower_lip'] | groups['ears'])
    clearance = cKDTree(native[contact]).query(native)[0]
    mask *= ramp(clearance, .004, .016)
    mask[contact] = 0.
    delta = (proposed-template)*strength - (native-template)
    # Limit disagreement between the two neutral fits. Both are absolute
    # estimates of the same identity, not two additive displacements.
    length = np.linalg.norm(delta, axis=1)
    gain = mask * np.minimum(.35, .002*strength/np.maximum(length, 1.e-10))
    fixed = gain == 0.
    def pin(points):
        points[fixed] = native[fixed]
    patch = (~fixed[faces]).any(1)
    for fraction in (1., .5, .25, .125):
        trial = native + delta * (fraction*gain[:, None])
        try:
            count, minimum = _protect(template, trial, faces, enforce=pin)
        except ValueError:
            continue
        shift = np.linalg.norm(trial-native, axis=1)
        if (np.isfinite(trial).all() and shift.max() <= .002*strength+1.e-8
                and not shift[fixed].any()):
            guard = check_band(native*1000., trial*1000., faces, patch)
            if guard is None:
                continue
            return trial, dict(applied=True, fraction=fraction, maxMm=float(shift.max()*1000), surfaceGuard=guard,
                               protectedTriangles=count, minProjectedAreaRatio=minimum)
    return native, dict(applied=False, reason='surface-guard')


def fit_shape(head):
    from body_portrait_surface import apply_shape_native
    template, groups, faces, _ = head.surface
    if not head.percent:
        # No identity transfer at zero. Preserve optional ear-only editing.
        if not head.detail:
            return template.copy(), dict(percent=0, earDetail=False)
        from identity import _protect
        neutral = body.Body()
        t_pose = neutral.vertices(np.zeros_like(neutral.prior))
        solved, report = head.shape(neutral, t_pose)
        base = template.astype(float)
        result = base + (solved[head.mapping] - t_pose[head.mapping]).astype(float)
        fixed, minimum = _protect(base, result, faces)
        report['nativeGuard'] = dict(protectedTriangles=fixed, minProjectedAreaRatio=minimum)
        return result.astype('f'), report
    result, report = apply_shape_native(head, head.vertices)
    if head.multi_shape:
        result, report['profileIdentity'] = _merge_identity(
            result, head.neutral(), template.astype(float), groups, faces, head.percent/100.)
        report['profileIdentity']['selected'] = head.selection['selected']
    return result.astype('f'), report


def texture(head, uv, skin):
    template, groups, faces, _ = head.surface
    surface = faces[skin]
    coords = uv[skin].copy()
    coords[:, :, 1] = 1 - coords[:, :, 1]
    native = np.arange(len(template))
    weights, neck, fill = head.head_sources(native, groups['skin'])
    if getattr(head,'pending_ears',None):
        from ear_projection import underlay
        underlay(head,weights,neck,fill)
    attrs, images = [], []
    for slot in head.slots:
        index = slot // 2
        image, points, _ = head.cameras[index]
        attrs.append(np.column_stack((points, weights[:, index])).astype('f'))
        images.append(image)
    crown = head.crown(weights)
    atlas = body_views.bake(coords * body_views.SIZE - .5, surface, attrs, images, fill.astype('f'), underlay=crown,
                          measure=crown.adapt if crown and crown.gradient else None)
    tiles = []
    if head.detail:
        # Keep distinct UVs at the seam. There is one photographic source per
        # ear even when a single profile determines both ears' geometry.
        pairs, inv = np.unique(np.column_stack((surface.ravel(), coords.reshape(-1, 2))),
                               axis=0, return_inverse=True)
        src, packed, remap, atlas, tiles = bake_ears(
            head, pairs[:, 0].astype(int), pairs[:, 1:], inv.reshape(surface.shape),
            atlas, native_head=True)
        if not np.array_equal(src[remap], surface):
            raise ValueError('귀 텍스처 정점 대응을 확인해 주세요.')
        uv[skin] = packed[remap]
        uv[skin, :, 1] = 1 - uv[skin, :, 1]
    info = dict(slots=head.slots, scores=head.scores, coverage=head.coverage, crownVertices=crown.count if crown else 0,
                weightSum=weights.sum(0).round(2).tolist(), earTiles=tiles,crownTransfer=crown.report if crown and crown.gradient else None,
                headSize=body_views.SIZE, atlas=list(atlas.shape[1::-1]))
    return Image.fromarray(cv2.cvtColor(atlas, cv2.COLOR_BGR2RGB)), info


def inner_projection(head, internal):
    # Eyes retain photo detail. Hidden oral surfaces use the same calibrated
    # palette as the full-body export, away from the lips in the source.
    pts = head.pt[internal]
    lo = np.maximum(np.floor(pts.min(0)).astype(int) - 10, 0)
    hi = np.minimum(np.ceil(pts.max(0)).astype(int) + 11, head.front.shape[1::-1])
    if (hi <= lo).any() or (pts < lo).any() or (pts >= hi).any():
        raise face.InputError('정면에서 눈과 입이 모두 보이도록 촬영해 주세요.')
    patch = head.front[lo[1]:hi[1], lo[0]:hi[0]]
    template, groups, _, _ = head.surface
    h, w = patch.shape[:2]
    atlas = cv2.copyMakeBorder(patch, 0, 224, 0, max(0, 512-w), cv2.BORDER_REPLICATE)
    origin = np.array([0, h + 32])
    coords = head.pt - lo + .5 - origin
    body_views.oral_strip(template, groups, np.arange(len(template)), coords,
                          atlas[h+32:h+224, :512])
    coords = (coords + origin) / atlas.shape[1::-1]
    coords[:, 1] = 1 - coords[:, 1]
    return Image.fromarray(cv2.cvtColor(atlas, cv2.COLOR_BGR2RGB)), coords


def write_info(job, name, data):
    (job / name).write_text(json.dumps(data, ensure_ascii=False, allow_nan=False), encoding='utf8')


def run(job):
    if job.parent != face.ROOT / 'jobs' or not job.is_dir():
        raise face.InputError('작업 경로를 확인해 주세요.')
    for name in ('front.png', 'view2.png', 'view4.png', 'view6.png', 'portrait.json', 'fit'):
        p = job / name
        if p.is_symlink() or p.resolve().parent != job:
            raise face.InputError('입력 사진 경로를 확인해 주세요.')
    head = portrait(job, standalone=True)
    template, groups, faces, _ = head.surface
    progress(52, '두상에 얼굴 사진 맞추기')
    vertices, shape = fit_shape(head)
    with np.load(HEAD, allow_pickle=False) as ref:
        uv, quads = ref['triangle_uvs'].copy(), ref['quads']
    skin, eyes, cornea = [groups[k][faces].all(1) for k in ('skin', 'eye_interiors', 'eye_exteriors')]
    automatic = (job / 'auto.json').is_file()
    if automatic:
        from face_auto import correct, unchanged
        progress(68, '목과 턱, 귀의 접힘 검사')
        uncorrected = vertices.copy()
        try:
            updated, report = correct(job, vertices, faces, quads, groups, template)
            if report['applied']:
                vertices = updated
        except (ValueError, ArithmeticError, IndexError, np.linalg.LinAlgError) as exc:
            print('접힘 검사 보류', type(exc).__name__, file=sys.stderr)
            report = unchanged('안전 검사를 통과하지 못해 기존 형상을 유지했습니다.')
        write_info(job, 'auto-report.json', report)
    if head.percent:
        from body_portrait import Portrait as NativePortrait
        from neck_pose import correct_neck
        # One guarded posture pass, never stack the profile's raw nod on it.
        vertices, shape['neckPose'] = correct_neck(head, vertices, rim_only='neckTilt' not in head.lab)
        tracking = shape['face']['tracking']
        ids = tracking['vertexIds']
        tracking['movedMm'] = (1000.*np.linalg.norm(vertices[ids]-head.vertices[ids], axis=1)).round(5).tolist()
        NativePortrait.align_cameras(head, vertices)
        if head.detail:
            from portrait_surface import profile_border
            head.ear_border = profile_border(head)
    progress(73, '얼굴과 목의 텍스처 합성')
    options = json.loads((job/'portrait.json').read_text('utf8'))
    from body_portrait import Portrait as TexturePortrait, _texture_optics
    optics = _texture_optics(options)
    if optics is not None:
        head.texture_optics = optics
        head.active_vertices = vertices
        head = TexturePortrait._texture_portrait(head)
        if head.detail:
            from portrait_surface import profile_border
            head.ear_border = profile_border(head)
    if options.get('deferEars') is True:
        from ear_projection import identify
        identify(head,job,'face',vertices,faces,groups)
    image, info = texture(head, uv, skin)
    if optics is not None:
        info['textureProjection'] = dict(distanceCm=optics[0]/10., horizontalFovDeg=optics[1])
    if getattr(head,'pending_ears',None):
        info['pendingEars']=head.pending_ears
    projection = inner_projection(head, np.unique(faces[~skin]))
    write_info(job, 'portrait-report.json', dict(portraitShape=shape, head=info))

    def pack(v):
        return packed_glb(v, faces, uv, groups, body.normals(v, faces), skin, eyes, cornea,
                          image, projection=projection, clear_cornea='clearCornea' in head.lab)

    if automatic:
        (job / 'base.glb').write_bytes(pack(uncorrected))
    elif head.percent or head.detail:
        (job / 'base.glb').write_bytes(pack(template))

    progress(96, '얼굴 전용 GLB와 OBJ 저장')
    (job / 'model.glb').write_bytes(pack(vertices))
    with (job / 'model.obj').open('w', encoding='ascii', newline='\n') as stream:
        stream.write('# TENSORA 3D Studio by CHIEFLEE - head, Y up, metres\n')
        np.savetxt(stream, vertices, fmt='v %.8f %.8f %.8f')
        np.savetxt(stream, faces + 1, fmt='f %d %d %d')
    selected = shape.get('profile', {}).get('selected')
    note = f'얼굴 {len(head.slots)}방향 · 형상 {head.percent}%. '
    if head.percent or head.detail:
        note += f'{selected:02}번 측면을 기준으로 좌우를 맞췄습니다. ' if selected else '측면 형상은 추정값입니다. '
    if len(head.slots) < 4:
        note += '보이지 않는 부분은 주변 피부색으로 채웠습니다. '
    if head.detail:
        note += '귀는 양쪽 측면 사진으로 각각 채웠습니다.'
    write_info(job, 'stats.json', dict(vertices=len(vertices), triangles=len(faces), textured=True, note=note.strip()))
    progress(99, '얼굴 메시 생성 완료')
