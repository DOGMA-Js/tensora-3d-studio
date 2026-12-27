"""GNM v4 skull-side falloff on the ORIGINAL body, independent of pose and photos."""
import numpy as np

if __package__:
    from .runtime import BODY, head_to_body
else:
    from runtime import BODY, head_to_body


def skull_weights(mapping=None):
    """Head-order displacement weights. Never apply these to texture or body pose."""
    if mapping is None:
        mapping = head_to_body()
    with np.load(BODY, allow_pickle=False) as model:
        joints = model['joint_names'].tolist()
        ids = [joints.index(name) for name in ('head', 'left_eye', 'right_eye')]
        skull = model['skinning_weights'][ids].sum(axis=0, dtype=np.float64)
        quads = model['quads']
        pos = model['template_vertex_positions'].astype(float)
        mirror = model['mirror_indices']

    # At v4's midline the last fixed sample lies at the cervicomental bend.
    # The first chin and parotid landmarks have head influence > .945.
    # Only diffuse INSIDE this band, keeping throat and nape exactly fixed.
    alpha = np.clip((skull - .62) / (.94 - .62), 0., 1.)
    band = (alpha > 0.) & (alpha < 1.)
    a, b = quads.ravel(), quads[:, [1, 2, 3, 0]].ravel()
    keep = band[a]
    a, b = a[keep], b[keep]
    inv = 1. / np.maximum(np.linalg.norm(pos[a] - pos[b], axis=1), 1.e-6)
    degree = np.bincount(a, inv, minlength=len(alpha))[band]
    for _ in range(16):
        total = np.bincount(a, inv * alpha[b], minlength=len(alpha))
        alpha[band] = .5 * (alpha[band] + total[band] / degree)
    alpha = .5 * (alpha[mapping] + alpha[mirror[mapping]])
    return alpha * alpha * (3. - 2. * alpha)
