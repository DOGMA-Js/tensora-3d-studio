"""Depth, cervical and edge shading for the reserved Studio oral texture strip."""
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components


def fill(template, groups, tri, src, pixels, strip):
    """BGR strip. UVs are pixel coordinates relative to the strip corner."""
    teeth, gums, tongue = (groups[k] for k in ('teeth', 'gums', 'tongue'))
    front = template[teeth, 2].max()
    depth = (front-template[src, 2])/max(np.ptp(template[teeth, 2]), 1.e-6)
    column = np.arange(512)
    t = np.clip((column-62.)/178., 0., 1.)[:, None]
    t = t*t*(3.-2.*t)
    colors = (1.-t)*[72., 69., 130.]+t*[200., 215., 222.]
    colors[352:] = [70., 68., 139.]
    shade = .35+.65*np.exp(-3.6*np.clip((np.arange(192)-24.)/144., 0., 1.))
    strip[:] = np.rint(shade[:, None, None]*colors[None]).astype(np.uint8)

    # The two arches have disconnected enamel components. Smoothly darken
    # their edges and roots without altering silhouette or vertex positions.
    f = tri[teeth[tri].all(1)]
    edges = csr_matrix((np.ones(f.size), (f.ravel(), f[:, [1, 2, 0]].ravel())),
                       shape=(len(teeth), len(teeth)))
    labels = connected_components(edges, directed=False)[1]
    occlusion = np.zeros(len(teeth))
    for obj in np.unique(labels[teeth]):
        tooth = labels == obj
        p = template[tooth]
        if len(p) < 4:
            continue
        local = (p-p.min(0))/np.maximum(1.e-8, np.ptp(p, 0))
        lateral = np.abs(local[:, 0]*2.-1.)
        root = local[:, 1] if groups['upper_teeth_and_gums'][tooth].any() else 1.-local[:, 1]
        occlusion[tooth] = .01+.095*lateral**3+.125*root**3+.046*(1.-root)**8
    for mask, center in ((gums, 64), (teeth, 276), (tongue, 432)):
        keep = mask[src]
        pixels[keep, 0] = center+.5
        pixels[keep, 1] = 24.5+144.*np.clip(depth[keep]+occlusion[src[keep]], 0., 1.)


def upgrade(pack, maps, groups, template, tri):
    """Upgrade only a positively identified legacy Studio strip in a rig copy."""
    import cv2
    doc = pack.doc
    if doc.get('extensionsUsed'):
        return False
    for mesh in doc['meshes']:
        for prim in mesh['primitives']:
            attrs = prim['attributes']
            ids = maps[attrs['POSITION']]
            teeth = groups['teeth'][ids]
            if not teeth.any() or 'TEXCOORD_0' not in attrs:
                continue
            material = doc['materials'][prim['material']]['pbrMetallicRoughness']
            texture = material.get('baseColorTexture')
            if not texture or texture.get('texCoord', 0) or texture.get('extensions'):
                continue
            index = doc['textures'][texture['index']]['source']
            image = doc['images'][index]
            if image.get('mimeType') != 'image/png':
                continue
            item = doc['accessors'][attrs['TEXCOORD_0']]
            uv_view = doc['bufferViews'][item['bufferView']]
            if (item['componentType'] != 5126 or item['type'] != 'VEC2'
                    or uv_view.get('byteStride') or 'sparse' in item):
                continue
            view = doc['bufferViews'][image['bufferView']]
            raw = np.frombuffer(pack.data, 'u1', view['byteLength'], view.get('byteOffset', 0))
            atlas = cv2.imdecode(raw, cv2.IMREAD_UNCHANGED)
            del raw
            if atlas is None or atlas.ndim != 3 or atlas.shape[2] != 3 or atlas.dtype != np.uint8:
                return False
            offset = uv_view.get('byteOffset', 0)+item.get('byteOffset', 0)
            uv = np.frombuffer(pack.data, '<f4', len(ids)*2, offset).reshape(-1, 2).copy()
            size = np.array(atlas.shape[1::-1])
            pixels = uv*size
            origin = np.rint(pixels[teeth].min(0)-[276.5, 24.5]).astype(int)
            x, y = origin
            if x < 0 or y < 0 or (origin+[512, 192] > size).any():
                return False
            tile = atlas[y:y+192, x:x+512]
            if not np.array_equal(tile[0, [64, 276, 432]],
                                  [[66, 67, 142], [201, 215, 223], [75, 76, 155]]):
                return False
            pixels -= origin
            oral = (groups['gums'] | groups['teeth'] | groups['tongue'])[ids]
            # GNM tags the cervical seam as both tooth and gum. The
            # original strip assigns enamel last at these shared vertices.
            for mask, center in ((groups['gums'][ids] & ~teeth, 64),
                                 (teeth, 276), (groups['tongue'][ids], 432)):
                if not np.allclose(pixels[mask, 0], center+.5, atol=.001):
                    return False
            fill(template, groups, tri, ids, pixels, tile)
            uv[oral] = (pixels[oral]+origin)/size
            ok, png = cv2.imencode('.png', atlas, [cv2.IMWRITE_PNG_COMPRESSION, 3])
            if not ok:
                raise ValueError('Oral strip encoding failed')
            pack.data[offset:offset+uv.nbytes] = uv.tobytes()
            if 'min' in item:
                item.update(min=uv.min(0).tolist(), max=uv.max(0).tolist())
            if __package__:
                from .rig import replace_image
            else:
                from rig import replace_image
            replace_image(pack, index, png.tobytes())
            return True
    return False
