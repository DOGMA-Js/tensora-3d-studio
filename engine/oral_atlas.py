"""Recolour only the independent GNM mouth lining, including old photo bakes."""
import cv2
import numpy as np


def _footprint(triangles, lo, hi):
    """Texels with nonzero bilinear weight anywhere inside a triangle.

    Intersect each pixel's open +/-1 support square with the triangle. Besides
    X and Y, the only separating axes to test are the three edge normals.
    """
    mask = np.zeros(tuple((hi - lo + 1)[::-1]), bool)
    start = np.maximum(np.floor(triangles.min(1)).astype(int), lo)
    end = np.minimum(np.ceil(triangles.max(1)).astype(int), hi)
    edges = np.roll(triangles, -1, axis=1) - triangles
    normals = edges[:, :, ::-1] * [1., -1.]
    proj = triangles @ normals.transpose(0, 2, 1)
    radius = np.abs(normals).sum(2)
    lower, upper = proj.min(1) - radius, proj.max(1) + radius
    for i, ((x, y), (r, b)) in enumerate(zip(start, end)):
        if x > r or y > b:
            continue
        yy, xx = np.ogrid[y:b+1, x:r+1]
        dot = xx[..., None] * normals[i, :, 0] + yy[..., None] * normals[i, :, 1]
        use = ((lower[i] < dot) & (dot < upper[i])) | (radius[i] == 0)
        mask[y-lo[1]:b-lo[1]+1, x-lo[0]:r-lo[0]+1] |= use.all(2)
    return mask


def paint(atlas, triangle_uv_px, wall_faces, *, bgr=True):
    """Return True only when texels changed. Coordinates name pixel centres."""
    uv = np.asarray(triangle_uv_px, dtype=float)
    walls = np.asarray(wall_faces, dtype=bool)
    if (atlas.dtype != np.uint8 or atlas.ndim != 3 or atlas.shape[2] != 3
            or walls.ndim != 1 or uv.shape != (len(walls), 3, 2) or not walls.any()
            or not np.isfinite(uv).all() or (uv < -.5).any()
            or (uv > np.array(atlas.shape[1::-1]) - .5).any()):
        return False
    lining = uv[walls]
    lo = np.floor(lining.min((0, 1))).astype(int)
    hi = np.ceil(lining.max((0, 1))).astype(int)
    # Leave wrapped, collapsed or disconnected charts alone.
    if (lo < 1).any() or (hi >= np.array(atlas.shape[1::-1]) - 1).any() or (hi <= lo).any():
        return False
    mask = _footprint(lining, lo, hi)
    if cv2.connectedComponents(mask.astype('uint8'))[0] != 2:
        return False
    other = uv[~walls]
    near = ((other.max(1) > lo - 1) & (other.min(1) < hi + 1)).all(1)
    if near.any() and (_footprint(other[near], lo, hi) & mask).any():
        return False

    # The lower edge of the unwrapped lining follows the lip opening. Fall
    # off from that curved rim into shadow, independent of pose or photograph.
    y, x = np.nonzero(mask)
    rim = mask.shape[0] - 1 - mask[::-1].argmax(0)
    depth = (rim[x] - y) / (hi[1] - lo[1])
    rgb = np.rint([109., 48., 47.] - depth[:, None] * [87., 40., 35.]).astype('uint8')
    colours = rgb[:, ::-1] if bgr else rgb
    pixels = (y + lo[1], x + lo[0])
    if np.array_equal(atlas[pixels], colours):
        return False
    atlas[pixels] = colours
    return True


def repair_pack(pack, maps, groups):
    """Repair an embedded Studio PNG, preserving all accessor data and UVs."""
    doc = pack.doc
    skipped = dict(applied=False)
    if 'mouth_sock' not in groups or doc.get('extensionsUsed'):
        return skipped
    charts = {}
    for mesh in doc['meshes']:
        for prim in mesh['primitives']:
            mat = doc['materials'][prim['material']]
            colour = mat.get('pbrMetallicRoughness', {}).get('baseColorTexture')
            if not colour:
                continue
            if colour.get('texCoord', 0) or colour.get('extensions') or prim.get('mode', 4) != 4:
                return skipped
            index = doc['textures'][colour['index']]['source']
            image = doc['images'][index]
            attrs = prim['attributes']
            a = doc['accessors'][attrs['TEXCOORD_0']]
            view = doc['bufferViews'][a['bufferView']]
            if (a['type'] != 'VEC2' or a['componentType'] != 5126 or 'sparse' in a
                    or view.get('byteStride') or image.get('mimeType') != 'image/png'):
                return skipped
            offset = view.get('byteOffset', 0) + a.get('byteOffset', 0)
            uv = np.frombuffer(pack.data, '<f4', 2 * a['count'], offset).reshape(-1, 2)
            faces = pack.read(prim['indices']).reshape(-1, 3)
            native = maps[attrs['POSITION']][faces]
            wall = groups['mouth_sock'][native].any(1)
            charts.setdefault(image['bufferView'], []).append((index, uv[faces], wall))
            del uv  # Do not hold a view onto the bytearray while resizing its PNG.

    targets = [(v, parts) for v, parts in charts.items() if any(w.any() for _, _, w in parts)]
    if len(targets) != 1:
        return skipped
    block, parts = targets[0]
    view = doc['bufferViews'][block]
    start = view.get('byteOffset', 0)
    atlas = cv2.imdecode(np.frombuffer(pack.data, 'uint8', view['byteLength'], start),
                         cv2.IMREAD_UNCHANGED)
    if atlas is None:
        return skipped
    coords = np.concatenate([uv for _, uv, _ in parts]) * np.array(atlas.shape[1::-1]) - .5
    walls = np.concatenate([w for _, _, w in parts])
    if not paint(atlas, coords, walls):
        return skipped
    ok, png = cv2.imencode('.png', atlas, [cv2.IMWRITE_PNG_COMPRESSION, 3])
    if not ok:
        raise ValueError('Oral atlas PNG encoding failed')
    if __package__:
        from .rig import replace_image
    else:
        from rig import replace_image
    replace_image(pack, parts[0][0], png.tobytes())
    return dict(applied=True, faces=int(walls.sum()))
