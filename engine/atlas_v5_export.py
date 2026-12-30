"""Transfer V5 edits in native GNM order to local Studio copies only."""
from tempfile import TemporaryDirectory
from pathlib import Path

import numpy as np

from . import rig
from .runtime import BODY


def _read(folder, name='model.glb'):
    pack = rig.Pack(folder / name)
    with np.load(BODY, allow_pickle=False) as ref:
        groups = dict(zip(ref['vertex_group_names'], ref['vertex_groups'] > .5))
        base, maps = rig.correspondence(pack, 'body', ref, groups)
        faces = ref['triangles']
    rig.require(len(maps) == 1)
    position, src = next(iter(maps.items()))
    return pack, base, faces, src, position


def load(folder, with_mapping=False):
    """Read the calibration mesh, never a remeshed or hair-augmented display copy."""
    _, base, faces, src, position = _read(folder)
    return (base, faces, src, position) if with_mapping else (base, faces)


# Revisions keep base.glb as the immediate predecessor for comparison.
# For deeper edits, keep just the original coordinates of changed vertices.
_REST = np.dtype([('id', '<u4'), ('point', '<f4', (3,))])


def write_rest(path, base, vertices):
    ids = np.flatnonzero(np.any(base != np.asarray(vertices, dtype='<f4'), axis=1))
    rows = np.empty(len(ids), dtype=_REST)
    rows['id'], rows['point'] = ids, base[ids]
    with path.open('xb') as stream:
        stream.write(rows.tobytes())


def read_rest(path, display):
    if path.name == 'base.glb':
        # Original single-generation V5 jobs already contain their input mesh.
        _, base, _, _, _ = _read(path.parent, path.name)
        return base
    rig.require(path.name == 'atlas-rest.bin' and path.stat().st_size <= len(display)*_REST.itemsize)
    rows = np.frombuffer(path.read_bytes(), dtype=_REST)
    ids = rows['id']
    rig.require(np.all(ids < len(display)) and np.all(ids[1:] > ids[:-1])
                and np.isfinite(rows['point']).all())
    base = display.copy()
    base[ids] = rows['point']
    return base


def _changed(base, vertices, faces, src):
    # Round before testing for changes so the preview and exported GLB agree.
    new = np.asarray(vertices, dtype='<f4')
    rig.require(new.shape == base.shape and np.isfinite(new).all())
    changed = np.any(new != base, axis=1)
    affected = np.zeros(len(base), bool)
    affected[faces[changed[faces].any(1)]] = True
    ids = np.flatnonzero(affected[src])
    # Include the entire normal fan of all neighbours. Duplicate only after
    # averaging, so a vertex on a UV seam has one common normal.
    fan = faces[affected[faces].any(1)]
    a, b, c = new[fan].astype(float).transpose(1, 0, 2)
    area = np.cross(b-a, c-a)
    normal = np.zeros_like(base, dtype=float)
    for col in fan.T:
        np.add.at(normal, col, area)
    normal = normal[src[ids]]
    lengths = np.linalg.norm(normal, axis=1)
    rig.require(np.all(lengths > 1.e-14))
    return new, ids, (normal / lengths[:, None]).astype('<f4')


def preview(base, vertices, faces, src, position_id):
    """Sparse original-relative positions and absolute unit normals for the viewer."""
    new, ids, normals = _changed(base, vertices, faces, src)
    delta = new[src[ids]] - base[src[ids]]
    return dict(positionId=int(position_id), ids=ids.tolist(),
                delta=delta.ravel().tolist(), normals=normals.ravel().tolist())


def region_map(base, src, basis):
    """Map the three wall controls to the displayed GLB, including split UV seams."""
    # Both supports are smoothed from the same directional fields. Use one
    # scale per control so the wider falloff is comparable to the narrow one.
    weights = np.linalg.norm(basis['wall'], axis=-1)
    peak = np.maximum(weights.max(axis=(0, 2), keepdims=True), 1.e-12)
    levels = np.rint(weights * (255. / peak)).astype(np.uint8)
    lookup = np.full(len(base), -1, dtype=np.int32)
    lookup[basis['ids']] = np.arange(levels.shape[2])
    rows = np.flatnonzero(lookup[src] >= 0)
    local = lookup[src[rows]]
    keep = levels[:, :, local].any(axis=(0, 1))
    rows, local = rows[keep], local[keep]
    narrow, broad = levels[:, :, local].transpose(0, 2, 1)
    return dict(ids=rows.tolist(), narrow=narrow.ravel().tolist(), broad=broad.ravel().tolist())


def motion_map(base, faces, src, basis):
    """Mobility in GLB order and a welded normal fan in native order."""
    mobility = np.zeros(len(base), dtype=float)
    mobility[basis['ids']] = np.clip(basis['coreMask'], 0., 1.)
    live = mobility > 0
    fan = np.zeros(len(base), dtype=bool)
    fan[faces[live[faces].any(axis=1)]] = True
    triangles = faces[fan[faces].any(axis=1)]
    selected = np.zeros(len(base), dtype=bool)
    selected[triangles] = True
    rows = np.flatnonzero(selected[src])
    native = src[rows]
    return dict(motionIds=rows.tolist(), motionNative=native.tolist(),
                motionTriangles=triangles.ravel().tolist(), motion=mobility[native].round(6).tolist())


def _write_pack(pack, dest, base, new, src, position, ids, normals):
    # Display layers may have additional primitives for toes and hair. The
    # native POSITION accessor is shared by all original body materials.
    attrs = pack.doc['meshes'][0]['primitives'][0]['attributes']
    rig.require(attrs['POSITION'] == position)
    for name, values in (('POSITION', new[src[ids]]), ('NORMAL', normals)):
        acc = pack.doc['accessors'][attrs[name]]
        view = pack.doc['bufferViews'][acc['bufferView']]
        rig.require(acc['componentType'] == 5126 and acc['type'] == 'VEC3'
                    and acc['count'] == len(src) and not view.get('byteStride'))
        offset = view.get('byteOffset', 0) + acc.get('byteOffset', 0)
        buf = np.frombuffer(pack.data, '<f4', 3*len(src), offset).reshape(-1, 3)
        if name == 'POSITION':
            rig.require(np.array_equal(buf[ids], base[src[ids]]))
        buf[ids] = values
        if name == 'POSITION':
            acc.update(min=buf.min(0).tolist(), max=buf.max(0).tolist())
    pack.save(dest)


def _write_obj(folder, dest, base, new, faces, toes):
    display = folder / 'display.obj'
    with dest.open('x', encoding='ascii', newline='\n') as out:
        if not display.exists():
            out.write('# TENSORA Shape Atlas V5 body, Y up, metres\n')
            np.savetxt(out, new, fmt='v %.9g %.9g %.9g')
            np.savetxt(out, faces+1, fmt='f %d %d %d')
            return
        changed = np.flatnonzero(np.any(base != new, axis=1))
        rows = changed
        if toes:
            # forefoot.write_surfaces compacts surviving native IDs in sorted
            # order, followed by the new vertices. Hair is appended after that.
            from . import forefoot
            model = forefoot.surface(base)
            kept = np.delete(faces, forefoot.template()['remove'], axis=0)
            used = np.unique(np.r_[kept.ravel(), model['native'][model['tri']].ravel()])
            rows = np.searchsorted(used, changed)
            rig.require(np.array_equal(used[rows], changed))
        replace = dict(zip(rows, changed))
        vertex = 0
        with display.open(encoding='utf-8-sig') as source:
            for line in source:
                if line.startswith('v '):
                    i = replace.pop(vertex, None)
                    if i is not None:
                        prev = np.asarray(line.split()[1:], dtype=float)
                        rig.require(prev.shape == (3,) and np.allclose(prev, base[i], rtol=0, atol=1.e-6))
                        line = 'v %.9g %.9g %.9g\n' % tuple(new[i])
                    vertex += 1
                out.write(line)
        rig.require(not replace)


def save(folder, dest, vertices, kind, *, toes=False):
    """Write one new file from a snapshot. Never write into an existing job."""
    rig.require(kind in ('obj', 'glb', 'rig'))
    pack, base, faces, src, position = _read(folder)
    new, ids, normals = _changed(base, vertices, faces, src)
    if kind == 'obj':
        _write_obj(folder, dest, base, new, faces, toes)
    elif kind == 'glb':
        display = folder / 'display.glb'
        if display.exists():
            pack = rig.Pack(display)
        _write_pack(pack, dest, base, new, src, position, ids, normals)
    else:
        # Rig fitting needs the native mesh and portrait frame. Studio adds
        # optional toes at rig time and strips private editing buffers last.
        from . import rig_delivery
        with TemporaryDirectory(dir=dest.parent) as temp:
            static, internal = Path(temp)/'model.glb', Path(temp)/'rig.glb'
            _write_pack(pack, static, base, new, src, position, ids, normals)
            rig.build(static, internal, 'body', toes=toes)
            with internal.open('rb') as fp, dest.open('xb') as output:
                doc, origin = rig_delivery.read_header(fp)
                output.writelines(rig_delivery.portable_chunks(fp, doc, origin, None))
