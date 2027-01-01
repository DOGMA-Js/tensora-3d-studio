"""Portrait Studio: solve on the neutral T head, export native GNM Head topology."""
from pathlib import Path
import json
import sys

# Standalone worker: keep the original head solvers local and share only
# Studio's runtime, model loading, cache and export utilities.
if __name__ == '__main__':
    sys.path.insert(1, str(Path(__file__).resolve().parents[1]))

import cv2
import numpy as np
from PIL import Image

import body
import body_views
import face
from combined import portrait, progress
from face_texture import HEAD, packed_glb
from portrait_surface import bake_ears


def fit_shape(head):
    """Solve directly on the native GNM Head mesh without full-body T-pose dilution."""
    from portrait_surface import apply_shape_native
    base = head.vertices.astype(float)
    result, report = apply_shape_native(head, base)
    if not np.isfinite(result).all():
        raise face.InputError('얼굴 정점 위치를 확인할 수 없습니다.')
    return result.astype('f'), report


def texture(head, uv, skin):
    template, groups, faces, _ = head.surface
    surface = faces[skin]
    coords = uv[skin].copy()
    coords[:, :, 1] = 1 - coords[:, :, 1]
    native = np.arange(len(template))
    weights, neck, fill = head.head_sources(native, groups['skin'])
    if getattr(head, 'pending_ears', None):
        from ear_projection import underlay
        underlay(head, weights, neck, fill)
    attrs, images = [], []
    for slot in head.slots:
        index = slot // 2
        image, points, _ = head.cameras[index]
        attrs.append(np.column_stack((points, weights[:, index])).astype('f'))
        images.append(image)
    from profile_color import append_crown_detail
    append_crown_detail(head, native, attrs, images)
    from nostril_texture import bake_nose
    chart = coords * body_views.SIZE - .5
    atlas = body_views.bake(chart, surface, attrs, images, fill.astype('f'))
    from front_color import bake_front
    bake_front(head, atlas, chart, surface)
    bake_nose(head, atlas, chart, surface)
    tiles = []
    if head.detail:
        # Retain the seam UVs for independent profile tiles and their visible frontal rims.
        pairs, inv = np.unique(np.column_stack((surface.ravel(), coords.reshape(-1, 2))),
                               axis=0, return_inverse=True)
        src, packed, remap, atlas, tiles = bake_ears(
            head, pairs[:, 0].astype(int), pairs[:, 1:], inv.reshape(surface.shape),
            atlas, native_head=True)
        if not np.array_equal(src[remap], surface):
            raise ValueError('귀 텍스처 정점 대응을 확인해 주세요.')
        uv[skin] = packed[remap]
        uv[skin, :, 1] = 1 - uv[skin, :, 1]
    info = dict(slots=head.slots, scores=head.scores, coverage=head.coverage,
                weightSum=weights.sum(0).round(2).tolist(), earTiles=tiles,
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
    progress(52, 'T자 기준 두상에 정면과 측면 형상 맞추기')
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
    from neck_pose import correct_neck
    vertices, shape['neckPose'] = correct_neck(head, vertices)
    if head.percent or head.detail:
        head.align_cameras(vertices)
    progress(73, '얼굴과 목의 텍스처 합성')
    options = json.loads((job/'portrait.json').read_text('utf8'))
    if options.get('textureMode') == 'project':
        from body_portrait import Portrait, _texture_optics
        head.texture_optics = _texture_optics(options)
        head.active_vertices = vertices
        head = Portrait._texture_portrait(head)
    if options.get('deferEars') is True:
        from ear_projection import identify
        identify(head, job, 'face', vertices, faces, groups)
    image, info = texture(head, uv, skin)
    if getattr(head, 'pending_ears', None):
        info['pendingEars'] = head.pending_ears
    if getattr(head, 'texture_optics', None):
        cm, fov = head.texture_optics
        info['textureProjection'] = dict(distanceCm=cm/10., horizontalFovDeg=fov)
    projection = inner_projection(head, np.unique(faces[~skin]))
    write_info(job, 'portrait-report.json', dict(portraitShape=shape, head=info))

    def pack(v):
        return packed_glb(v, faces, uv, groups, body.normals(v, faces), skin, eyes, cornea,
                          image, projection=projection, profile_luma=getattr(head, 'profile_luma', None))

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
    if len(shape.get('face', {}).get('sideViewsUsed', ())) == 2:
        note += '양쪽 측면의 GNM 추적점과 사진 윤곽을 함께 반영했습니다. '
    elif head.percent or head.detail:
        note += f'{selected:02}번 측면을 기준으로 좌우를 맞췄습니다. ' if selected else '측면 형상은 추정값입니다. '
    if len(head.slots) < 4:
        note += '보이지 않는 부분은 주변 피부색으로 채웠습니다. '
    if head.detail:
        note += '귀는 양쪽 측면 사진으로 각각 채웠습니다.'
    write_info(job, 'stats.json', dict(vertices=len(vertices), triangles=len(faces), textured=True, note=note.strip()))
    progress(99, '얼굴 메시 생성 완료')


if __name__ == '__main__':
    sys.addaudithook(face.offline)
    try:
        run(Path(sys.argv[1]).resolve(strict=True))
    except (face.InputError, ValueError) as exc:
        msg = str(exc)
        print('ERROR', msg if any('가' <= c <= '힣' for c in msg) else '사진의 방향과 구도를 확인해 주세요.', flush=True)
        print(type(exc).__name__, file=sys.stderr)
        sys.exit(2)
