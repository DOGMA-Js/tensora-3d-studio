"""Bridge TENSORA Rig V2.7.4 to Studio's axis-neutral skin and morph arrays."""
import numpy as np
from scipy.spatial.transform import Rotation
from .tensora_rig.gnm_loader import load_gnm_v4
from .tensora_rig.pipeline import build_rig
from .runtime import BODY


def fit(vertices, ref):
    gnm = load_gnm_v4(BODY)
    rig, rules = build_rig(gnm, vertices.astype(np.float64))
    stats = rig.validate()
    if (rig.version_tag != 'V2.7.4' or rig.num_joints != 108 or len(rules) != 20
            or rig.joint_names[:64] != ref['joint_names'].tolist()
            or not np.array_equal(rig.joint_parents[:64], ref['joint_parent_indices'])
            or not np.isfinite(rig.joint_positions).all() or stats['verts_gt_8_infl']
            or stats['min_weight'] < 0 or stats['max_weight_sum_dev'] > 1e-6):
        raise ValueError('Invalid adaptive rig')
    index = rig.name_to_index()
    def channels(items):
        return [[int(axis), float(ref), float(power), float(cap), sign, np.asarray(vec).tolist()]
                for axis,ref,power,cap,sign,vec in items or []]
    helpers = []
    for i in range(88,108):
        rule = rules[rig.joint_names[i]]
        helpers.append(dict(driver=index[rule.driver_name], mult=list(rule.rot_mult_xyz),
                            negative=rule.rot_mult_neg_xyz, slide=channels(rule.slide_channels),
                            coupled=channels(rule.coupled_rot_channels)))
    parents = rig.joint_parents
    if np.any(parents[64:] < 0) or np.any(parents[64:] >= 64):
        raise ValueError('Unexpected helper hierarchy')
    # Studio poses use identity bind rotations. Store the anatomical frames
    # separately for driver evaluation and change basis exactly once.
    info = dict(version=rig.version_tag, bind=rig.joint_positions.tolist(),
                frames=Rotation.from_matrix(rig.joint_orientations).as_quat().tolist(),
                helpers=helpers)
    return rig, info


def bind_for_shape(info, parents, delta):
    bind = np.array(info['bind'])
    bind[:64] += delta
    bind[64:] += delta[np.asarray(parents[64:])]
    return bind
