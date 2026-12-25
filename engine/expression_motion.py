"""Shared face/body expression library. Only weights, never source images or audio."""
import base64
from functools import lru_cache
import json

import numpy as np

import pipeline as pipe


EYES = ('neutral', 'squint', 'wink_left', 'surprise', 'frown', 'blink')
MOUTHS = ('smile', 'wide_smile', 'smirk', 'pucker', 'frown')
PICKS = (1, 5, 17, 24, 32, 41, 48, 57)
MODES = ('pulse', 'library', 'demo', 'speech')
PULSE = (0., .55, 1.25, 2.)


def read(name):
    path = pipe.ROOT / 'presets' / name
    if not pipe.plain_local(path) or path.stat().st_size > 512 * 1024:
        raise pipe.InputError('표정 모션 파일을 확인해 주세요.')
    return json.loads(path.read_bytes())


def demo_frames(source):
    """Reproduce the expression layer of the 15 s example C timeline at 60 Hz."""
    basis = {int(k): np.asarray(v, dtype=float) for k, v in source['basis'].items()}
    time = np.arange(901) / 60.
    local = time - .08
    frames = np.zeros((len(time), 383))

    def ramp(a, b, c, d, clock=local):
        def ease(start, stop):
            x = np.clip((clock - start) / (stop - start), 0, 1)
            return x**3 * (x * (x * 6 - 15) + 10)
        return ease(a, b) * (1 - ease(c, d))

    smile = ramp(.37, 1.51, 1.85, 2.76)
    frown = ramp(4.06, 4.73, 5.24, 5.98)
    pout = ramp(5.69, 6.32, 6.77, 7.32)
    wink = ramp(7.63, 7.86, 8.08, 8.52)
    grin = ramp(7.18, 7.82, 8.35, 9.32)
    end = ramp(12.52, 13.49, 13.96, 14.88)
    blink = sum(ramp(b-.095, b, b+.021, b+.158)
                for b in np.array([.28, 2.27, 3.92, 5.58, 7.01, 9.15, 12.46, 14.48]) + .044)
    amounts = {
        5: .76*smile + .46*grin + .54*end, 10: .19*smile + .18*end,
        0: 1.30*ramp(2.54, 2.99, 3.39, 4.28), 11: .81*frown,
        6: .155*frown + .10*wink, 15: .21*frown + .12*grin,
        12: .87*pout, 9: .2*pout, 20: .995*wink + 1.002*blink, 21: 1.002*blink,
    }
    for k, values in amounts.items():
        factor = source['blink'][k-20] if k in (20, 21) else 1.
        frames += (np.where(values < 1e-5, 0, values) * factor)[:, None] * basis[k]
    speech = np.stack([basis[i] for i in range(22, 77)])
    pos = np.clip((time-9.98)*24, 0, 54)
    envelope = ramp(9.53, 9.98, 12.14, 12.51, time)
    for idx in (np.floor(pos).astype(int), np.floor(pos).astype(int)+1):
        weight = (1-abs(pos-idx))*envelope
        frames += np.where(weight < 1e-5, 0, weight)[:, None]*speech[np.minimum(idx, 54)]
    return {'demo': (60, frames.astype('<f4')), 'speech': (24, speech.astype('<f4'))}


@lru_cache(maxsize=1)
def library():
    source = read('demo-motion.json')
    base = read('expressions.json')
    presets = {r['id']: r['weights'] for r in base['presets']}
    combos = []
    for eye in EYES:
        for mouth in MOUTHS:
            for level in (40, 70, 100):
                i = len(combos)+1
                values = presets.get(eye, [0.]*200)[:200] + presets[mouth][200:350] + [0.]*33
                combos.append(dict(id=f'E{i:02}', eye=eye, mouth=mouth, level=level, pick=i in PICKS,
                                   risk=eye in ('wink_left', 'blink') and level == 100,
                                   weights=[w*level/100 for w in values]))
    tracks = demo_frames(source)
    for arr in [np.array(list(presets.values())), *(f for _, f in tracks.values())]:
        if arr.shape[1] != 383 or not np.isfinite(arr).all() or np.max(abs(arr)) > 4:
            raise pipe.InputError('표정 모션 파일을 확인해 주세요.')
    bank = {**presets, **{r['id']: r['weights'] for r in combos if r['pick']}}
    return base['channels'], bank, combos, tracks, source['credit']


@lru_cache(maxsize=1)
def preview():
    channels, bank, combos, tracks, _ = library()
    return json.dumps(dict(channels=channels, combos=combos, bank=list(bank), pulse=PULSE,
        tracks={k: dict(fps=fps, frames=base64.b64encode(a.tobytes()).decode('ascii'))
                for k, (fps, a) in tracks.items()}), separators=(',', ':')).encode()


def clips(mode, weights):
    _, bank, _, tracks, _ = library()
    if mode in tracks:
        fps, frames = tracks[mode]
        yield mode, np.arange(len(frames))/fps, frames
    else:
        selected = bank if mode == 'library' else {'expression': weights[:383]}
        for name, values in selected.items():
            yield name, PULSE, np.outer([0, 1, 1, 0], values)


def append(doc, mode):
    """Append glTF animation accessors after compaction. One sampler per clip, shared across parts."""
    channels, _, _, tracks, credit = library()
    meshes = doc['meshes']
    weights = meshes[0]['weights']
    nodes = [i for i, node in enumerate(doc['nodes']) if 'mesh' in node]
    if not nodes or any(m['extras']['targetNames'][:383] != channels or m['weights'] != weights
                        for m in meshes):
        raise pipe.InputError('표정 채널 순서를 확인해 주세요.')
    buf = doc['buffers'][0]
    data = bytearray()

    def accessor(values, **extra):
        a = np.asarray(values, dtype='<f4')
        doc['bufferViews'].append(dict(buffer=0, byteOffset=buf['byteLength']+len(data), byteLength=a.nbytes))
        doc['accessors'].append(dict(bufferView=len(doc['bufferViews'])-1, componentType=5126,
                                     count=a.size, type='SCALAR', **extra))
        data.extend(a.tobytes())
        return len(doc['accessors'])-1

    doc['animations'] = []
    for name, times, frames in clips(mode, weights):
        values = np.tile(np.asarray(weights, dtype='<f4'), (len(times), 1))
        values[:, :383] = frames
        start = accessor(times, min=[0.], max=[float(np.float32(times[-1]))])
        output = accessor(values)
        doc['animations'].append(dict(name='TENSORA_'+name,
            samplers=[dict(input=start, output=output, interpolation='LINEAR')],
            channels=[dict(sampler=0, target=dict(node=i, path='weights')) for i in nodes]))
    buf['byteLength'] += len(data)
    if mode in tracks:
        doc['asset']['extras']['motionCredit'] = credit
    return data
