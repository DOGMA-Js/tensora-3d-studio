from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple
import numpy as np


@dataclass
class PoseSpec:
    name: str
    category: str       # "basic", "upper", "lower", "compound", "single_region"
    region: str         # anatomical region tag (1..12 or "full_body")
    rotations_deg: Dict[str, Tuple[float, float, float]]
    description: str


def get_region_test_poses() -> List[PoseSpec]:
    """
    Focused single-region and adjacent-region test poses covering all 12 body regions (Section 7 & 17).
    All signs verified directly via local-axis displacement probes on Model 08's bone-aligned frames:
      - Spine/Neck/Head: +Y forward flex/nod, -Y extend, +X side-bend right, +Z axial yaw
      - Arms/Shoulders/Elbows/Wrists (L&R mirrored identically):
          +X lower/adduct, -X raise/abduct, +Y flex forward, -Y extend backward, +Z axial twist
      - Legs/Knees/Feet (L&R mirrored identically):
          +X abduct outward, -X adduct inward, -Y hip flex forward, +Y knee flex back,
          +Y foot plantarflex, -Y foot dorsiflex, +Z axial twist
      - Fingers: +Y flex/curl inward
    """
    return [
        # 7-1 Head & Neck
        PoseSpec("r01_neck_head_nod", "upper", "01_head_neck",
                 {"neck": (0.0, 22.0, 0.0), "head": (0.0, 18.0, 0.0)},
                 "Neck+head forward flexion (40 deg total)"),
        PoseSpec("r01_neck_head_extend", "upper", "01_head_neck",
                 {"neck": (0.0, -18.0, 0.0), "head": (0.0, -15.0, 0.0)},
                 "Neck+head backward extension (-33 deg)"),
        PoseSpec("r01_neck_head_yaw", "upper", "01_head_neck",
                 {"neck": (0.0, 0.0, 25.0), "head": (0.0, 0.0, 35.0)},
                 "Neck+head left yaw rotation (60 deg)"),
        PoseSpec("r01_neck_head_tilt", "upper", "01_head_neck",
                 {"neck": (18.0, 0.0, 0.0), "head": (12.0, 0.0, 0.0)},
                 "Neck+head lateral tilt (30 deg)"),

        # 7-2 Spine & Ribcage
        PoseSpec("r02_spine_flex_fwd", "upper", "02_spine_ribcage",
                 {"spine_1": (0.0, 15.0, 0.0), "spine_2": (0.0, 18.0, 0.0), "spine_3": (0.0, 15.0, 0.0)},
                 "Torso forward bend (48 deg distributed)"),
        PoseSpec("r02_spine_twist", "upper", "02_spine_ribcage",
                 {"spine_1": (0.0, 0.0, 14.0), "spine_2": (0.0, 0.0, 18.0), "spine_3": (0.0, 0.0, 16.0)},
                 "Torso axial twist (48 deg distributed)"),
        PoseSpec("r02_spine_side_bend", "upper", "02_spine_ribcage",
                 {"spine_1": (10.0, 0.0, 0.0), "spine_2": (12.0, 0.0, 0.0), "spine_3": (10.0, 0.0, 0.0)},
                 "Torso lateral bend (32 deg distributed)"),

        # 7-3 Clavicle, Scapula & Shoulder + 7-4 Chest/Soft Tissue
        PoseSpec("r03_arms_down_a_pose", "basic", "03_shoulder_axilla",
                 {"left_shoulder": (5.0, 0.0, 0.0), "right_shoulder": (5.0, 0.0, 0.0),
                  "left_arm": (42.0, 0.0, 0.0), "right_arm": (42.0, 0.0, 0.0)},
                 "A-pose (arms lowered 47 deg)"),
        PoseSpec("r03_arms_down_sides", "basic", "03_shoulder_axilla",
                 {"left_shoulder": (8.0, 0.0, 0.0), "right_shoulder": (8.0, 0.0, 0.0),
                  "left_arm": (68.0, 0.0, 0.0), "right_arm": (68.0, 0.0, 0.0)},
                 "Arms down at sides (76 deg total adduction)"),
        PoseSpec("r03_arms_raise_overhead", "upper", "03_shoulder_axilla",
                 {"left_shoulder": (-18.0, 0.0, 0.0), "right_shoulder": (-18.0, 0.0, 0.0),
                  "left_arm": (-55.0, 0.0, -35.0), "right_arm": (-55.0, 0.0, -35.0)},
                 "Arms raised high overhead (73 deg + external rotation)"),
        PoseSpec("r03_arms_reach_forward", "upper", "03_shoulder_axilla",
                 {"left_shoulder": (0.0, 12.0, 0.0), "right_shoulder": (0.0, 12.0, 0.0),
                  "left_arm": (15.0, 72.0, 0.0), "right_arm": (15.0, 72.0, 0.0)},
                 "Arms reaching forward (protraction + horizontal flexion)"),
        PoseSpec("r03_shoulder_twist", "upper", "03_shoulder_axilla",
                 {"left_arm": (35.0, 0.0, 55.0), "right_arm": (35.0, 0.0, -55.0)},
                 "Upper arm axial internal/external rotation (+/-55 deg)"),

        # 7-5 Elbow & Upper Arm
        PoseSpec("r05_elbow_flex_110", "upper", "05_elbow_upper_arm",
                 {"left_arm": (35.0, 0.0, 0.0), "right_arm": (35.0, 0.0, 0.0),
                  "left_elbow": (0.0, 110.0, 0.0), "right_elbow": (0.0, 110.0, 0.0)},
                 "Bilateral elbow flexion 110 deg"),

        # 7-6 Forearm & Wrist
        PoseSpec("r06_forearm_pronation_wrist", "upper", "06_forearm_wrist",
                 {"left_arm": (35.0, 0.0, 0.0), "right_arm": (35.0, 0.0, 0.0),
                  "left_elbow": (0.0, 60.0, 0.0), "right_elbow": (0.0, 60.0, 0.0),
                  "left_hand": (35.0, 15.0, 75.0), "right_hand": (-35.0, 15.0, -75.0)},
                 "Forearm pronation/supination (+/-75 deg) + wrist flexion/extension (+/-35 deg)"),

        # 7-7 Palm & Fingers (anatomical MCP/PIP/DIP flexion toward palm; thumb opposition)
        PoseSpec("r07_hands_fist", "upper", "07_hand_fingers",
                 {
                     **{f"{s}_hand_{f}_{k}": (0.0, a, 0.0)
                        for s in ("left", "right")
                        for f in ("index", "middle", "ring", "pinky")
                        for k, a in ((1, 62.0), (2, 72.0), (3, 45.0))},
                     "left_hand_thumb_1": (-12.0, 28.0, 0.0), "left_hand_thumb_2": (0.0, 32.0, 0.0), "left_hand_thumb_3": (0.0, 38.0, 0.0),
                     "right_hand_thumb_1": (-12.0, 28.0, 0.0), "right_hand_thumb_2": (0.0, 32.0, 0.0), "right_hand_thumb_3": (0.0, 38.0, 0.0),
                 },
                 "Bilateral closed fist (all finger + thumb phalanges)"),

        # 7-8 Pelvis & 7-9 Hip & Buttocks (proper mirrored L/R leg compensation for pelvis tilt/yaw!)
        PoseSpec("r08_pelvis_tilt_rot", "lower", "08_pelvis_hip",
                 {"hips": (8.0, 12.0, 15.0),
                  "spine_1": (-4.0, -6.0, -7.5), "spine_2": (-4.0, -6.0, -7.5),
                  "left_leg": (-8.0, -12.0, 15.0), "right_leg": (8.0, -12.0, -15.0)},
                 "Independent pelvis tilt/rotation with compensated torso & legs"),
        PoseSpec("r09_hip_abduct_35", "lower", "09_hip_buttocks",
                 {"left_leg": (35.0, 0.0, 0.0), "right_leg": (35.0, 0.0, 0.0)},
                 "Bilateral hip abduction 35 deg"),
        PoseSpec("r09_hip_flex_sit_90", "lower", "09_hip_buttocks",
                 {"left_leg": (8.0, -88.0, 0.0), "right_leg": (8.0, -88.0, 0.0),
                  "left_knee": (0.0, 88.0, 0.0), "right_knee": (0.0, 88.0, 0.0),
                  "left_arm": (58.0, 12.0, 0.0), "right_arm": (58.0, 12.0, 0.0),
                  "left_elbow": (0.0, 55.0, 0.0), "right_elbow": (0.0, 55.0, 0.0)},
                 "Seated chair pose (hips -88 deg, knees +88 deg)"),
        PoseSpec("r09_one_knee_raise", "lower", "09_hip_buttocks",
                 {"left_leg": (6.0, -95.0, 0.0), "left_knee": (0.0, 105.0, 0.0),
                  "right_leg": (4.0, 5.0, 0.0),
                  "left_arm": (50.0, 0.0, 0.0), "right_arm": (50.0, 0.0, 0.0)},
                 "Single left knee raise (hip -95 deg, knee 105 deg)"),

        # 7-10 Thigh & Knee
        PoseSpec("r10_knee_deep_squat", "lower", "10_thigh_knee",
                 {"spine_1": (0.0, 14.0, 0.0), "spine_2": (0.0, 10.0, 0.0),
                  "left_leg": (16.0, -105.0, -10.0), "right_leg": (16.0, -105.0, -10.0),
                  "left_knee": (0.0, 120.0, 0.0), "right_knee": (0.0, 120.0, 0.0),
                  "left_foot": (0.0, -22.0, 0.0), "right_foot": (0.0, -22.0, 0.0),
                  "left_arm": (35.0, 45.0, 0.0), "right_arm": (35.0, 45.0, 0.0)},
                 "Deep crouch / squat (hip -105 deg, knee 120 deg, ankle dorsiflex -22 deg)"),

        # 7-11 Calf & Ankle + 7-12 Sole & Toes
        PoseSpec("r11_ankle_tiptoe", "lower", "11_calf_ankle_foot",
                 {"left_foot": (0.0, 38.0, 0.0), "right_foot": (0.0, 38.0, 0.0),
                  "left_toe_base": (0.0, -35.0, 0.0), "right_toe_base": (0.0, -35.0, 0.0)},
                 "Standing on tiptoes (ankle plantarflex +38 deg, toe dorsiflex -35 deg)"),
        PoseSpec("r11_ankle_dorsi_invert", "lower", "11_calf_ankle_foot",
                 {"left_foot": (15.0, -24.0, 0.0), "right_foot": (-15.0, -24.0, 0.0)},
                 "Ankle dorsiflexion -24 deg with inversion/eversion (+/-15 deg)"),
    ]


def get_compound_fullbody_poses() -> List[PoseSpec]:
    """Full-body compound poses from Section 14 (basic, upper, lower, compound)."""
    return [
        PoseSpec("c01_natural_stand", "basic", "full_body",
                 {"left_shoulder": (5.0, 0.0, 0.0), "right_shoulder": (5.0, 0.0, 0.0),
                  "left_arm": (64.0, 6.0, -8.0), "right_arm": (64.0, 6.0, -8.0),
                  "left_elbow": (0.0, 14.0, 0.0), "right_elbow": (0.0, 14.0, 0.0),
                  "left_leg": (3.0, -2.0, 0.0), "right_leg": (3.0, -2.0, 0.0),
                  "left_knee": (0.0, 4.0, 0.0), "right_knee": (0.0, 4.0, 0.0)},
                 "Natural relaxed standing pose"),
        PoseSpec("c02_walk_stride", "lower", "full_body",
                 {"spine_1": (0.0, 4.0, -6.0), "spine_2": (0.0, 3.0, -6.0), "spine_3": (0.0, 2.0, -5.0),
                  "left_arm": (60.0, -22.0, 0.0), "left_elbow": (0.0, 22.0, 0.0),
                  "right_arm": (58.0, 28.0, 0.0), "right_elbow": (0.0, 35.0, 0.0),
                  "left_leg": (4.0, -32.0, 0.0), "left_knee": (0.0, 12.0, 0.0), "left_foot": (0.0, -8.0, 0.0),
                  "right_leg": (4.0, 22.0, 0.0), "right_knee": (0.0, 32.0, 0.0), "right_foot": (0.0, 24.0, 0.0),
                  "right_toe_base": (0.0, -22.0, 0.0)},
                 "Natural walking stride (contralateral arm/leg swing + push-off toe bend)"),
        PoseSpec("c03_run_stride", "lower", "full_body",
                 {"spine_1": (0.0, 8.0, -10.0), "spine_2": (0.0, 6.0, -8.0),
                  "left_arm": (55.0, -35.0, 0.0), "left_elbow": (0.0, 85.0, 0.0),
                  "right_arm": (52.0, 42.0, 0.0), "right_elbow": (0.0, 92.0, 0.0),
                  "left_leg": (6.0, -55.0, 0.0), "left_knee": (0.0, 65.0, 0.0), "left_foot": (0.0, -10.0, 0.0),
                  "right_leg": (4.0, 28.0, 0.0), "right_knee": (0.0, 55.0, 0.0), "right_foot": (0.0, 28.0, 0.0)},
                 "Running stride"),
        PoseSpec("c04_arms_crossed", "upper", "full_body",
                 {"left_shoulder": (4.0, 12.0, 0.0), "right_shoulder": (4.0, 12.0, 0.0),
                  "left_arm": (52.0, 38.0, 20.0), "right_arm": (58.0, 34.0, 20.0),
                  "left_elbow": (0.0, 98.0, 0.0), "right_elbow": (0.0, 102.0, 0.0)},
                 "Arms folded/crossed in front of chest"),
        PoseSpec("c05_hands_behind_head", "upper", "full_body",
                 {"left_shoulder": (-15.0, -8.0, 0.0), "right_shoulder": (-15.0, -8.0, 0.0),
                  "left_arm": (-48.0, 18.0, -40.0), "right_arm": (-48.0, 18.0, -40.0),
                  "left_elbow": (0.0, 118.0, 0.0), "right_elbow": (0.0, 118.0, 0.0)},
                 "Both hands raised behind head"),
        PoseSpec("c06_sit_bend_forward", "compound", "full_body",
                 {"spine_1": (0.0, 14.0, 0.0), "spine_2": (0.0, 16.0, 0.0), "spine_3": (0.0, 12.0, 0.0),
                  "neck": (0.0, -12.0, 0.0),
                  "left_leg": (14.0, -88.0, 0.0), "right_leg": (14.0, -88.0, 0.0),
                  "left_knee": (0.0, 90.0, 0.0), "right_knee": (0.0, 90.0, 0.0),
                  "left_arm": (48.0, 42.0, 0.0), "right_arm": (48.0, 42.0, 0.0),
                  "left_elbow": (0.0, 35.0, 0.0), "right_elbow": (0.0, 35.0, 0.0)},
                 "Seated while leaning torso forward"),
        PoseSpec("c07_reach_pickup", "compound", "full_body",
                 {"spine_1": (0.0, 18.0, 10.0), "spine_2": (0.0, 20.0, 12.0), "spine_3": (0.0, 15.0, 10.0),
                  "left_leg": (12.0, -55.0, 0.0), "right_leg": (12.0, -40.0, 0.0),
                  "left_knee": (0.0, 62.0, 0.0), "right_knee": (0.0, 48.0, 0.0),
                  "right_arm": (42.0, 68.0, 0.0), "right_elbow": (0.0, 25.0, 0.0),
                  "left_arm": (60.0, -12.0, 0.0), "left_elbow": (0.0, 20.0, 0.0)},
                 "Bending and reaching down to pick up an object"),
        PoseSpec("c08_one_leg_balance_twist", "compound", "full_body",
                 {"spine_1": (0.0, 0.0, 12.0), "spine_2": (0.0, 0.0, 15.0), "spine_3": (0.0, 0.0, 14.0),
                  "neck": (0.0, 0.0, -18.0),
                  "left_arm": (22.0, 25.0, 0.0), "right_arm": (22.0, -18.0, 0.0),
                  "left_leg": (10.0, -72.0, 0.0), "left_knee": (0.0, 82.0, 0.0),
                  "right_leg": (2.0, 0.0, 0.0), "right_knee": (0.0, 5.0, 0.0)},
                 "One-leg balance with simultaneous arm & torso rotation"),
        PoseSpec("c09_legs_crossed_sit", "lower", "full_body",
                 {"left_leg": (10.0, -82.0, 0.0), "left_knee": (0.0, 84.0, 0.0),
                  "right_leg": (-8.0, -96.0, -18.0), "right_knee": (0.0, 96.0, 0.0),
                  "left_arm": (62.0, 10.0, 0.0), "right_arm": (62.0, 10.0, 0.0)},
                 "Seated with right leg crossed over left"),
    ]


def measure_rest_arm_posture(rig: Any, side: str = "left") -> Tuple[float, float, float]:
    """
    Measure a rig's exact rest upper-limb posture from its bind skeleton (body- & rest-pose-adaptive):
      1. rest_elev_deg:        coronal elevation angle of humerus from straight-down (-Y) in degrees
                               (~44.3 deg on GNM A-pose, ~90.0 deg on T-pose).
      2. rest_elbow_flex_deg:  built-in anterior flexion bend of the rest forearm vs humerus along local
                               elbow flexion axis (+Y) in degrees (~17.2 deg on GNM A-pose, ~3 deg on straight T-pose).
      3. rest_forearm_pron_deg: signed rest forearm pronation(+)/supination(-) angle between radial/thumb
                               axis and anterior elbow cubital plane in degrees (~ -15.9 deg supinated on GNM A-pose).
                               Applying `hand_z = +rest_forearm_pron_deg` brings the forearm to exact 0.0 deg neutral!
    """
    from .kinematics import resolve_local_rotations

    sgn = +1.0 if side == "left" else -1.0
    idx = rig.name_to_index()
    p_a = rig.joint_positions[idx[f"{side}_arm"]]
    p_e = rig.joint_positions[idx[f"{side}_elbow"]]
    p_h = rig.joint_positions[idx[f"{side}_hand"]]

    u_hum = p_e - p_a
    u_hum = u_hum / (np.linalg.norm(u_hum) + 1e-12)
    u_fa = p_h - p_e
    u_fa = u_fa / (np.linalg.norm(u_fa) + 1e-12)
    rest_elev_deg = 90.0 - float(np.degrees(np.arctan2(-u_hum[1], max(u_hum[0] * sgn, 1e-6))))

    # Measure anterior cubital flexion direction via +30 deg local Y elbow test
    _, mk_e = resolve_local_rotations(rig, {f"{side}_elbow": (0.0, 30.0, 0.0)})
    d_elb = mk_e[idx[f"{side}_hand"], :3, 3] - p_h
    u_cub = d_elb - np.dot(d_elb, u_fa) * u_fa
    u_cub = u_cub / (np.linalg.norm(u_cub) + 1e-12)

    # Signed rest elbow bend along the cubital flexion plane (positive = pre-flexed forward)
    u_cub_h = d_elb - np.dot(d_elb, u_hum) * u_hum
    u_cub_h = u_cub_h / (np.linalg.norm(u_cub_h) + 1e-12)
    rest_elbow_flex_deg = float(np.degrees(np.arctan2(np.dot(u_fa, u_cub_h), np.dot(u_fa, u_hum))))

    # Signed forearm pronation(+)/supination(-) relative to anterior cubital plane
    if f"{side}_hand_index_1" in idx and f"{side}_hand_pinky_1" in idx:
        u_rad = rig.joint_positions[idx[f"{side}_hand_index_1"]] - rig.joint_positions[idx[f"{side}_hand_pinky_1"]]
        u_rad = u_rad - np.dot(u_rad, u_fa) * u_fa
        u_rad = u_rad / (np.linalg.norm(u_rad) + 1e-12)
        sin_a = float(np.dot(np.cross(u_cub, u_rad), u_fa) * sgn)
        cos_a = float(np.dot(u_cub, u_rad))
        rest_forearm_pron_deg = float(np.degrees(np.arctan2(sin_a, cos_a)))
    else:
        rest_forearm_pron_deg = -15.9

    return rest_elev_deg, rest_elbow_flex_deg, rest_forearm_pron_deg


def build_scapulohumeral_overhead_pose(
    target_elev_deg: float,
    rest_elev_deg: float = 44.3,
    plane: str = "abduction",
    external_rot_max_deg: Optional[float] = None,
    protract_ratio: float = 0.18,
    post_tilt_ratio: float = 0.08,
    sc_max_elev_deg: float = 35.0,
    neutralize_forearm: bool = True,
    straighten_elbow: bool = True,
    rest_elbow_flex_deg: Optional[float] = None,
    rest_forearm_pron_deg: Optional[float] = None,
    rig: Optional[Any] = None,
    sides: Tuple[str, ...] = ("left", "right"),
) -> Dict[str, Tuple[float, float, float]]:
    """
    Build a textbook anatomical Scapulohumeral Rhythm elevation pose (Inman 1944 / Ludewig 2009 / Neumann)
    supporting BOTH:
      - `plane="abduction"` (Shoulder Abduction, coronal plane 0 -> 180 deg):
          * Continuous 2:1 ST rhythm (SC clavicle <= 35 deg + AC S4 scapula 25 deg = 60 deg ST)
          * True anatomical humeral EXTERNAL rotation (+Z intrinsic, ramping smoothly 0 -> +82 deg):
            At 90 deg: thumbs UP (+Y), palms FORWARD (+Z); at 180 deg: thumbs INWARD (-X), palms FORWARD (+Z)
          * True anatomical NEUTRAL forearm (0 deg pron/sup via smooth radius elbow_twist_1..3 -> hand)
          * Straight anatomical elbow (neutralizing GNM's 17.2 deg pre-flexed rest bend so arms rise parallel)
      - `plane="flexion"` (Shoulder Flexion, sagittal plane 0 -> 180 deg):
          * Continuous 2:1 ST rhythm + physiological forward scapular protraction (peaking ~18-20 deg at 90 deg)
          * True anatomical humeral EXTERNAL rotation (+Z intrinsic via minimum-twist swing + external rot 0 -> +112 deg,
            preventing Codman's paradox 180 deg upper-arm corkscrew while keeping textbook alignment):
            At 90 deg: thumbs UP (+Y), palms INWARD (-X); at 135..180 deg: thumbs BACK-INWARD, palms INWARD
          * True anatomical NEUTRAL forearm (0 deg pron/sup) + straight anatomical elbow

    Note on 365-motion compatibility:
      Explicit poses & external Studio motions supply both `shoulder` and `arm` directly and are
      evaluated verbatim with zero hand-trajectory or bone-length drift.
    """
    from scipy.spatial.transform import Rotation

    if rig is not None:
        m_elev, m_elb, m_pron = measure_rest_arm_posture(rig, side=sides[0])
        rest_elev_deg = m_elev
        if rest_elbow_flex_deg is None:
            rest_elbow_flex_deg = m_elb
        if rest_forearm_pron_deg is None:
            rest_forearm_pron_deg = m_pron
    else:
        if rest_elbow_flex_deg is None:
            # GNM A-pose has ~17.2 deg rest bend; straight T-pose scans ~3 deg
            a_bl = float(np.clip((80.0 - float(rest_elev_deg)) / 35.0, 0.0, 1.0))
            rest_elbow_flex_deg = 17.2 * a_bl + 3.0 * (1.0 - a_bl)
        if rest_forearm_pron_deg is None:
            a_bl = float(np.clip((80.0 - float(rest_elev_deg)) / 35.0, 0.0, 1.0))
            rest_forearm_pron_deg = -15.9 * a_bl + 9.0 * (1.0 - a_bl)

    elev = float(np.clip(target_elev_deg, 0.0, 180.0))
    # Smoothly engage elbow extension & neutral forearm over 0 -> 45 deg so rest stays exact 0
    posture_t = float(np.clip(elev / 45.0, 0.0, 1.0))
    elb_y = -float(rest_elbow_flex_deg) * posture_t if straighten_elbow else 0.0
    hand_z = +float(rest_forearm_pron_deg) * posture_t if neutralize_forearm else 0.0

    pose: Dict[str, Tuple[float, float, float]] = {}

    if plane == "flexion":
        ext_max = 112.0 if external_rot_max_deg is None else float(external_rot_max_deg)
        t = float(np.clip(elev / 180.0, 0.0, 1.0))
        st_deg = float(sc_max_elev_deg) * t
        # Physiological forward scapular protraction peaks at mid-flexion (90 deg) and blends into overhead glide
        sh_y = 20.0 * float(np.sin(np.deg2rad(elev))) + 0.24 * st_deg * t
        sh_rot = (round(-st_deg, 4), round(sh_y, 4), round(post_tilt_ratio * st_deg, 4))
        R_sh_loc = Rotation.from_euler("xyz", sh_rot, degrees=True).as_matrix()

        if rig is not None:
            idx_r = rig.name_to_index()
            R_lsh_rest = rig.joint_orientations[idx_r["left_shoulder"]]
            R_la_rest = rig.joint_orientations[idx_r["left_arm"]]
        else:
            # Canonical GNM v4.0 left shoulder & arm rest frames adapted to rest_elev_deg
            R_lsh_rest = np.array([
                [-0.118, -0.053, -0.992],
                [-0.002, -0.999, +0.053],
                [-0.993, +0.008, +0.118],
            ], dtype=np.float64)
            u_r, _, vt_r = np.linalg.svd(R_lsh_rest)
            R_lsh_rest = u_r @ vt_r
            R_la_44 = np.array([
                [-0.110, -0.709, -0.697],
                [-0.033, -0.698, +0.715],
                [-0.993, +0.101, +0.053],
            ], dtype=np.float64)
            u_a, _, vt_a = np.linalg.svd(R_la_44)
            R_la_44 = u_a @ vt_a
            R_la_rest = R_la_44 @ Rotation.from_rotvec(np.deg2rad([44.35 - float(rest_elev_deg), 0.0, 0.0])).as_matrix()

        R_sh_w = R_lsh_rest @ R_sh_loc
        R_arm_zero_w = R_sh_w @ (R_lsh_rest.T @ R_la_rest)
        u_cur = -R_arm_zero_w[:, 2]
        # Natural slight lateral clearance around anterior ribcage at mid-flexion, pure vertical at 180 deg
        lat = 0.16 * float(np.sin(np.deg2rad(elev)))
        u_tgt = np.array([lat, -np.cos(np.deg2rad(elev)), np.sin(np.deg2rad(elev))], dtype=np.float64)
        u_tgt = u_tgt / (np.linalg.norm(u_tgt) + 1e-12)
        ax = np.cross(u_cur, u_tgt)
        an = float(np.arccos(np.clip(np.dot(u_cur, u_tgt), -1.0, 1.0)))
        if np.linalg.norm(ax) > 1e-8:
            R_sw_w = Rotation.from_rotvec((ax / np.linalg.norm(ax)) * an).as_matrix()
        else:
            R_sw_w = np.eye(3)
        R_pure_loc = R_arm_zero_w.T @ R_sw_w @ R_arm_zero_w
        # Smooth anatomical external rotation (+Z intrinsic): ~72 deg at 90 (thumb UP, palm IN), ~112 deg at 180
        ext_rot = ext_max * (0.62 * float(np.sin(np.deg2rad(elev * 0.5))) + 0.38 * (t ** 1.15))
        R_arm = R_pure_loc @ Rotation.from_rotvec(np.deg2rad([0.0, 0.0, +ext_rot])).as_matrix()
        arm_rot = tuple(round(float(a), 4) for a in Rotation.from_matrix(R_arm).as_euler("xyz", degrees=True))
    else:
        # Coronal Shoulder Abduction (0 -> 180 deg) with single continuous 2:1 SC+AC rhythm
        ext_max = 82.0 if external_rot_max_deg is None else float(external_rot_max_deg)
        du = float(elev) - float(rest_elev_deg)
        full_span = max(180.0 - float(rest_elev_deg), 1.0)
        if du > 0.0:
            st_share = min(1.0 / 3.0, float(sc_max_elev_deg) / full_span)
            st_deg = du * st_share
            gh_deg = du * (1.0 - st_share)
        else:
            st_deg = 0.0
            gh_deg = du
        # Concave external rotation ramp: 0 at 0 deg -> ~73 deg at 90 deg (thumb UP, palm FWD) -> +82 deg at 135..180 deg
        ext_t = float(np.clip(elev / 135.0, 0.0, 1.0))
        ext_t = ext_t * (2.0 - ext_t)
        ext_rot = +ext_max * ext_t

        sh_rot = (round(-st_deg, 4), round(protract_ratio * st_deg, 4), round(post_tilt_ratio * st_deg, 4))
        R_arm = (
            Rotation.from_rotvec(np.deg2rad([-gh_deg, 0.0, 0.0])).as_matrix()
            @ Rotation.from_rotvec(np.deg2rad([0.0, 0.0, ext_rot])).as_matrix()
        )
        arm_rot = tuple(round(float(a), 4) for a in Rotation.from_matrix(R_arm).as_euler("xyz", degrees=True))

    for side in sides:
        pose[f"{side}_shoulder"] = sh_rot
        pose[f"{side}_arm"] = arm_rot
        if abs(elb_y) > 1e-4:
            pose[f"{side}_elbow"] = (0.0, round(elb_y, 4), 0.0)
        if abs(hand_z) > 1e-4:
            pose[f"{side}_hand"] = (0.0, 0.0, round(hand_z, 4))
    return pose


def _relaxed_stand_fingers() -> Dict[str, Tuple[float, float, float]]:
    """Soft natural relaxed finger curvature with naturally aligned thumb for standing poses."""
    d: Dict[str, Tuple[float, float, float]] = {}
    for s in ("left", "right"):
        for f, sc in (("index", 0.70), ("middle", 0.90), ("ring", 1.10), ("pinky", 1.25)):
            d[f"{s}_hand_{f}_1"] = (0.0, round(9.0 * sc, 2), 0.0)
            d[f"{s}_hand_{f}_2"] = (0.0, round(13.0 * sc, 2), 0.0)
            d[f"{s}_hand_{f}_3"] = (0.0, round(7.0 * sc, 2), 0.0)
        # Align thumb gently along the front of the index finger (no inward splay into thigh)
        d[f"{s}_hand_thumb_1"] = (6.0, -14.0, 0.0)
        d[f"{s}_hand_thumb_2"] = (0.0, 6.0, 0.0)
    return d


def _build_stand_clearance_masks(rig: Any, V_rest: np.ndarray, gnm: Any) -> Dict[str, Any]:
    """Partition exterior skin vertices into body/pelvis/thigh vs upper-arm/forearm/hand/leg masks."""
    skin_ext = gnm.vg_mask("skin_exterior")
    names = list(rig.joint_names)
    W = rig.weights if rig.weights.shape[0] == len(V_rest) else rig.weights.T  # (N, J)

    def _wsum(pred) -> np.ndarray:
        cols = [i for i, n in enumerate(names) if pred(n)]
        if not cols:
            return np.zeros(len(V_rest), dtype=np.float64)
        return W[:, cols].sum(axis=1)

    is_arm_or_head = _wsum(
        lambda n: any(
            tok in n
            for tok in (
                "_arm", "_elbow", "_forearm", "_hand", "_wrist",
                "_deltoid", "_shoulder", "_clavicle", "_scapula",
                "head", "neck", "jaw", "eye", "tongue", "teeth",
            )
        )
    )
    is_foot = _wsum(lambda n: ("_foot" in n or "_toe" in n))

    idx = {n: i for i, n in enumerate(rig.joint_names)}
    y_arm = 0.5 * (rig.joint_positions[idx["left_arm"], 1] + rig.joint_positions[idx["right_arm"], 1])
    y_leg = 0.5 * (rig.joint_positions[idx["left_leg"], 1] + rig.joint_positions[idx["right_leg"], 1])
    y_knee = 0.5 * (rig.joint_positions[idx["left_knee"], 1] + rig.joint_positions[idx["right_knee"], 1])

    body_mask = (
        skin_ext
        & (is_arm_or_head < 0.45)
        & (is_foot < 0.50)
        & (V_rest[:, 1] <= y_arm - 0.08)
        & (V_rest[:, 1] >= y_knee - 0.05)
    )

    # Detect anatomical crotch height in rest pose (lowest midline body vertex above knee)
    mid_body = body_mask & (np.abs(V_rest[:, 0]) < 0.015) & (V_rest[:, 1] > y_knee + 0.05)
    y_crotch = float(np.min(V_rest[mid_body, 1])) if np.any(mid_body) else float(y_leg - 0.06)

    masks: Dict[str, Any] = {
        "body": body_mask,
        "y_crotch": y_crotch,
        "y_arm": float(y_arm),
        "y_leg": float(y_leg),
        "y_knee": float(y_knee),
    }

    for side, s_sign in (("left", 1.0), ("right", -1.0)):
        x_arm = float(rig.joint_positions[idx[f"{side}_arm"], 0])
        x_elb = float(rig.joint_positions[idx[f"{side}_elbow"], 0])
        w_uarm = _wsum(lambda n, s=side: n.startswith(f"{s}_arm"))
        w_farm = _wsum(
            lambda n, s=side: (n.startswith(f"{s}_elbow") or n.startswith(f"{s}_forearm"))
            and ("_hand" not in n)
        )
        w_hand = _wsum(lambda n, s=side: n.startswith(f"{s}_hand"))
        w_leg = _wsum(
            lambda n, s=side: any(
                n.startswith(f"{s}_{k}")
                for k in ("leg", "knee", "foot", "toe", "thigh", "calf", "shin", "patella", "popliteal")
            )
        )

        # Distal half of upper arm (elbow/waist level)
        uarm_distal_thresh = abs(x_arm) + 0.45 * abs(x_elb - x_arm)
        masks[f"{side}_uarm_distal"] = skin_ext & (w_uarm >= 0.50) & (s_sign * V_rest[:, 0] >= uarm_distal_thresh)
        masks[f"{side}_forearm"] = skin_ext & (w_farm >= 0.50)
        masks[f"{side}_hand"] = skin_ext & (w_hand >= 0.50)
        # Inner-leg collision check mask: below crotch down to sole
        masks[f"{side}_leg"] = skin_ext & (w_leg >= 0.50) & (V_rest[:, 1] < y_crotch - 0.035)

    # Shoulder vs hip width ratio (for natural stance auto-tuning)
    sh_half_w = 0.5 * (
        abs(float(rig.joint_positions[idx["left_arm"], 0]))
        + abs(float(rig.joint_positions[idx["right_arm"], 0]))
    )
    hip_band = body_mask & (V_rest[:, 1] >= y_crotch - 0.04) & (V_rest[:, 1] <= y_leg + 0.08)
    hip_half_w = float(np.percentile(np.abs(V_rest[hip_band, 0]), 99.0)) if np.any(hip_band) else sh_half_w
    masks["sh_half_w"] = sh_half_w
    masks["hip_half_w"] = hip_half_w
    return masks


def _signed_radial_clearance_side(
    P_body: np.ndarray,
    P_limb: np.ndarray,
    s_sign: float,
    y_crotch: float,
    n_sectors: int = 36,
    slice_half_h: float = 0.016,
) -> Tuple[float, int, float]:
    """
    Exact polar horizontal cross-section signed radial clearance of limb vertices
    against torso/pelvis/thigh surface at matching height y and azimuth angle theta.

    Returns:
      (min_clearance_m, piercing_vert_count, max_penetration_m)
      - min_clearance_m < 0 means inside body (piercing); > 0 means clean gap outside body.
    """
    if len(P_limb) == 0 or len(P_body) == 0:
        return (0.10, 0, 0.0)

    # Bin limb vertices into 12 mm vertical bands for fast vectorized slice lookup
    bin_h = 0.012
    limb_bins = np.floor(P_limb[:, 1] / bin_h).astype(np.int32)
    uniq_bins = np.unique(limb_bins)

    d_all = np.full(len(P_limb), 0.10, dtype=np.float64)
    sec_width = 2.0 * np.pi / float(n_sectors)

    for b in uniq_bins:
        l_idx = np.where(limb_bins == b)[0]
        y_center = (b + 0.5) * bin_h
        q_slice = P_body[np.abs(P_body[:, 1] - y_center) <= slice_half_h]
        if len(q_slice) < 8:
            continue

        if y_center >= y_crotch:
            # Pelvis / waist cross-section: center on sagittal midline
            q_side = q_slice[s_sign * q_slice[:, 0] >= -0.02]
            if len(q_side) < 6:
                continue
            cx = 0.0
            cz = float(np.mean(q_side[:, 2]))
        else:
            # Individual thigh cross-section: center on this side's thigh centroid
            q_side = q_slice[s_sign * q_slice[:, 0] > 0.002]
            if len(q_side) < 6:
                continue
            cx = float(np.mean(q_side[:, 0]))
            cz = float(np.mean(q_side[:, 2]))

        q_dx = s_sign * (q_side[:, 0] - cx)
        q_dz = q_side[:, 2] - cz
        q_r = np.hypot(q_dx, q_dz)
        q_th = np.arctan2(q_dz, q_dx)
        q_sec = np.floor((q_th + np.pi) / sec_width).astype(np.int32) % n_sectors

        r_sec = np.full(n_sectors, -1.0, dtype=np.float64)
        np.maximum.at(r_sec, q_sec, q_r)

        # Conservative ±1 sector neighborhood envelope (prevents sparse-triangle dents)
        r_env = np.maximum(r_sec, np.maximum(np.roll(r_sec, 1), np.roll(r_sec, -1)))

        pl = P_limb[l_idx]
        p_dx = s_sign * (pl[:, 0] - cx)
        p_dz = pl[:, 2] - cz
        p_r = np.hypot(p_dx, p_dz)
        p_th = np.arctan2(p_dz, p_dx)
        p_sec = np.floor((p_th + np.pi) / sec_width).astype(np.int32) % n_sectors

        r_ref = r_env[p_sec]
        valid = r_ref > 0.0
        if np.any(valid):
            d_local = np.full(len(l_idx), 0.10, dtype=np.float64)
            d_local[valid] = p_r[valid] - r_ref[valid]
            d_all[l_idx] = d_local

    min_clear = float(np.min(d_all))
    piercing = int(np.sum(d_all < 0.0))
    max_pen = float(-min_clear) if min_clear < 0.0 else 0.0
    return (min_clear, piercing, max_pen)


def measure_stand_clearance(
    V_posed: np.ndarray,
    rig: Any,
    V_rest: np.ndarray,
    gnm: Any,
    masks: Optional[Dict[str, Any]] = None,
) -> Dict[str, float]:
    """
    Evaluate standing pose geometric clearance across both Left and Right sides:
      - distal upper-arm / elbow vs waist/ribcage
      - forearm vs hip/pelvis
      - hand & fingers vs hip/pelvis/thigh
      - inner legs vs sagittal midline (inner-thigh/calf/ankle gap)
    """
    if masks is None:
        masks = _build_stand_clearance_masks(rig, V_rest, gnm)

    P_body = V_posed[masks["body"]]
    # Re-estimate posed crotch height from posed midline body vertices
    mid_posed = (np.abs(P_body[:, 0]) < 0.015) & (P_body[:, 1] > masks["y_knee"] + 0.05)
    y_crotch = float(np.min(P_body[mid_posed, 1])) if np.any(mid_posed) else masks["y_crotch"]

    out: Dict[str, float] = {}
    worst_uarm = 1.0
    worst_farm = 1.0
    worst_hand = 1.0
    total_farm_pierce = 0
    total_hand_pierce = 0
    total_uarm_pierce = 0

    for side, s_sign in (("left", 1.0), ("right", -1.0)):
        c_u, p_u, _ = _signed_radial_clearance_side(P_body, V_posed[masks[f"{side}_uarm_distal"]], s_sign, y_crotch)
        c_f, p_f, _ = _signed_radial_clearance_side(P_body, V_posed[masks[f"{side}_forearm"]], s_sign, y_crotch)
        c_h, p_h, _ = _signed_radial_clearance_side(P_body, V_posed[masks[f"{side}_hand"]], s_sign, y_crotch)
        worst_uarm = min(worst_uarm, c_u)
        worst_farm = min(worst_farm, c_f)
        worst_hand = min(worst_hand, c_h)
        total_uarm_pierce += p_u
        total_farm_pierce += p_f
        total_hand_pierce += p_h
        out[f"{side}_uarm_clear_mm"] = round(c_u * 1000.0, 2)
        out[f"{side}_forearm_clear_mm"] = round(c_f * 1000.0, 2)
        out[f"{side}_hand_clear_mm"] = round(c_h * 1000.0, 2)

    # Inner leg midline clearance (positive = clean gap to x=0 plane; <0 = legs crossing!)
    l_leg_min_x = float(np.min(V_posed[masks["left_leg"], 0]))
    r_leg_min_x = float(np.min(-V_posed[masks["right_leg"], 0]))
    leg_mid_clear = min(l_leg_min_x, r_leg_min_x)
    leg_pierce = int(np.sum(V_posed[masks["left_leg"], 0] < 0.0) + np.sum(-V_posed[masks["right_leg"], 0] < 0.0))

    out.update({
        "uarm_clear_mm": round(worst_uarm * 1000.0, 2),
        "forearm_clear_mm": round(worst_farm * 1000.0, 2),
        "hand_clear_mm": round(worst_hand * 1000.0, 2),
        "min_limb_clear_mm": round(min(worst_uarm, worst_farm, worst_hand) * 1000.0, 2),
        "uarm_pierce_verts": int(total_uarm_pierce),
        "forearm_pierce_verts": int(total_farm_pierce),
        "hand_pierce_verts": int(total_hand_pierce),
        "total_limb_pierce_verts": int(total_uarm_pierce + total_farm_pierce + total_hand_pierce),
        "leg_midline_clear_mm": round(leg_mid_clear * 1000.0, 2),
        "leg_pierce_verts": int(leg_pierce),
    })
    return out


def compute_adaptive_natural_stand_pose(
    rig: Any,
    V_rest: np.ndarray,
    gnm: Any,
    rules: Optional[Dict[str, Any]] = None,
    is_female: Optional[bool] = None,
    target_hand_clear_mm: float = 6.0,
    target_forearm_clear_mm: float = 2.5,
    target_elbow_clear_mm: float = 0.0,
) -> Tuple[Dict[str, Tuple[float, float, float]], Dict[str, float]]:
    """
    Body-adaptive natural relaxed standing ("차렷 / relaxed standing") pose solver.

    Automatically adapts to each subject's actual shoulder-width, waist, hip/pelvis contour,
    and thigh thickness using fast LBS forward kinematics so that:
      1. Legs form a graceful close standing stance with floor-compensated feet and ZERO
         inner-thigh / calf / ankle collision.
      2. Upper arms hug the lateral ribcage cleanly (flush armpit contact, natural scapular
         protraction — never pushed out into an A-pose).
      3. Forearms follow a subtle anatomical carrying angle (cubitus valgus, elbow_X < 0)
         skimming cleanly outside the outer hip/trochanter contour, with palms facing inward
         toward the thighs and softly curved wrists/fingers clearing the outer thighs cleanly
         with ZERO pelvis/hip/thigh piercing.

    Returns:
      (pose_rotations_deg, metrics_report)
    """
    from .kinematics import build_bind_matrices, resolve_local_rotations, lbs_deform
    from .anatomical_corrective import evaluate_corrective_transforms

    masks = _build_stand_clearance_masks(rig, V_rest, gnm)
    hip_to_sh = masks["hip_half_w"] / max(masks["sh_half_w"], 1e-4)
    if is_female is None:
        is_female = bool(hip_to_sh >= 1.06)

    _, IBM, _ = build_bind_matrices(rig)
    fingers = _relaxed_stand_fingers()

    def _eval_pose(pose: Dict[str, Tuple[float, float, float]]) -> np.ndarray:
        if rules is not None:
            ru, tu = evaluate_corrective_transforms(pose, rules)
            M_world, _ = resolve_local_rotations(rig, ru, local_translations_m=tu)
        else:
            M_world, _ = resolve_local_rotations(rig, pose)
        return lbs_deform(V_rest, rig, M_world, IBM=IBM, max_influences=8)

    # ── Stage 1: Graceful close standing legs (sweep leg_X inward until target midline gap) ──
    # Females match the narrow close-feet reference stance (~4 mm/side -> ~8 mm bilateral);
    # athletic males keep a balanced comfortable stance (~12 mm/side -> ~24 mm bilateral).
    target_leg_mid_mm = 4.0 if is_female else 12.0
    leg_z = -4.0 if is_female else -5.0
    leg_y = -1.5
    knee_y = 3.0

    best_leg_x = 0.0
    for cand_lx in np.arange(1.0, -5.75, -0.5):
        cand_lx = float(round(cand_lx, 2))
        foot_x = round(-0.75 * cand_lx, 2)
        test_leg_pose = {
            "left_leg": (cand_lx, leg_y, leg_z),
            "right_leg": (cand_lx, leg_y, leg_z),
            "left_knee": (0.0, knee_y, 0.0),
            "right_knee": (0.0, knee_y, 0.0),
            "left_foot": (foot_x, -1.5, 0.0),
            "right_foot": (foot_x, -1.5, 0.0),
        }
        Vp = _eval_pose(test_leg_pose)
        l_min_x = float(np.min(Vp[masks["left_leg"], 0])) * 1000.0
        r_min_x = float(np.min(-Vp[masks["right_leg"], 0])) * 1000.0
        mid_mm = min(l_min_x, r_min_x)
        if mid_mm >= target_leg_mid_mm:
            best_leg_x = cand_lx
        else:
            break

    foot_x = round(-0.75 * best_leg_x, 2)

    # ── Stage 2: Flush upper arm + sleek carrying-angle forearm + inward-facing palm ──
    # Auto-detect rest arm elevation (0 deg = T-pose, ~45.6 deg = GNM A-pose) so solver works on BOTH!
    idx_p = {n: i for i, n in enumerate(rig.joint_names)}
    u_la_p = rig.joint_positions[idx_p["left_elbow"]] - rig.joint_positions[idx_p["left_arm"]]
    rest_down_deg = float(np.degrees(np.arctan2(-u_la_p[1], max(u_la_p[0], 1e-6))))
    sh_x = (9.5 if is_female else 9.0) * max(1.0 - rest_down_deg / 80.0, 0.45)
    sh_y = 9.5 if is_female else 9.0
    arm_x = (76.5 if is_female else 76.0) - rest_down_deg
    arm_y = 2.5
    arm_z = -4.0
    elbow_x = -3.0 if is_female else -2.0
    elbow_y = 13.0 if is_female else 12.0
    elbow_z = 5.0
    hand_x = 6.5
    hand_y = 2.5
    hand_z = 11.0

    def _assemble(ax, ay, az, ex, ey, ez, hx) -> Dict[str, Tuple[float, float, float]]:
        return {
            "left_shoulder": (sh_x, sh_y, 0.0),
            "right_shoulder": (sh_x, sh_y, 0.0),
            "left_arm": (round(ax, 2), round(ay, 2), round(az, 2)),
            "right_arm": (round(ax, 2), round(ay, 2), round(az, 2)),
            "left_elbow": (round(ex, 2), round(ey, 2), round(ez, 2)),
            "right_elbow": (round(ex, 2), round(ey, 2), round(ez, 2)),
            "left_hand": (round(hx, 2), hand_y, hand_z),
            "right_hand": (round(hx, 2), hand_y, hand_z),
            "left_leg": (best_leg_x, leg_y, leg_z),
            "right_leg": (best_leg_x, leg_y, leg_z),
            "left_knee": (0.0, knee_y, 0.0),
            "right_knee": (0.0, knee_y, 0.0),
            "left_foot": (foot_x, -1.5, 0.0),
            "right_foot": (foot_x, -1.5, 0.0),
            **fingers,
        }

    pose = _assemble(arm_x, arm_y, arm_z, elbow_x, elbow_y, elbow_z, hand_x)
    Vp = _eval_pose(pose)
    m = measure_stand_clearance(Vp, rig, V_rest, gnm, masks)

    # Phase 2A: If broad-shouldered / narrow-hip subject already has excess gap (>16 mm),
    # gently relax upper arm closer to torso so arms hang naturally flush at sides.
    if m["forearm_clear_mm"] > 16.0 and m["hand_clear_mm"] > 18.0:
        for _ in range(10):
            cand_ax = min(79.5, arm_x + 0.6)
            cand_ex = min(-1.0, elbow_x + 0.3)
            cand_pose = _assemble(cand_ax, arm_y, arm_z, cand_ex, elbow_y, elbow_z, hand_x)
            cand_m = measure_stand_clearance(_eval_pose(cand_pose), rig, V_rest, gnm, masks)
            if (
                cand_m["forearm_clear_mm"] >= target_forearm_clear_mm + 2.5
                and cand_m["hand_clear_mm"] >= target_hand_clear_mm + 2.5
            ):
                arm_x, elbow_x, pose, m = cand_ax, cand_ex, cand_pose, cand_m
            else:
                break

    # Phase 2B: Iteratively clear FOREARM & HAND against pelvis/hip/thigh (NEVER force air gap
    # on upper arm against ribcage, preserving flush armpit & natural vertical arm silhouette!).
    max_valgus = -9.5 if is_female else -5.0
    min_arm_x = 65.5
    iters = 0
    for iters in range(1, 32):
        need_farm = m["forearm_clear_mm"] < target_forearm_clear_mm
        need_hand = m["hand_clear_mm"] < target_hand_clear_mm
        if not (need_farm or need_hand):
            break

        if need_farm:
            # Prefer anatomical carrying angle (elbow_X) first so upper arm stays flush against ribs
            if elbow_x > max_valgus:
                elbow_x = max(max_valgus, elbow_x - 0.55)
                arm_x = max(min_arm_x, arm_x - 0.40)
            else:
                arm_x = max(min_arm_x, arm_x - 0.55)
            arm_y = min(5.5, arm_y + 0.16)
            elbow_y = min(16.5, elbow_y + 0.18)

        if need_hand:
            if not need_farm and m["forearm_clear_mm"] >= target_forearm_clear_mm + 2.0 and hand_x > 2.5:
                # Forearm is already clear; only wrist/fingertips dipped too far inward
                hand_x = max(2.0, hand_x - 0.8)
            else:
                if elbow_x > max_valgus:
                    elbow_x = max(max_valgus, elbow_x - 0.55)
                    arm_x = max(min_arm_x, arm_x - 0.25)
                else:
                    arm_x = max(min_arm_x, arm_x - 0.55)
                arm_y = min(5.5, arm_y + 0.12)
                elbow_y = min(16.5, elbow_y + 0.15)

        pose = _assemble(arm_x, arm_y, arm_z, elbow_x, elbow_y, elbow_z, hand_x)
        Vp = _eval_pose(pose)
        m = measure_stand_clearance(Vp, rig, V_rest, gnm, masks)

    # Phase 2C: Sleek outer-thigh wrist contour follow — if hand ended up >14 mm outside thigh
    # (e.g., wide-hip subject whose thigh tapers below the hip), gently curve wrist inward
    # along the thigh contour while preserving >= target_hand_clear_mm + 2 mm clearance!
    for _ in range(10):
        if m["hand_clear_mm"] <= 14.0 or hand_x >= 14.0:
            break
        cand_hx = min(14.0, hand_x + 1.0)
        cand_pose = _assemble(arm_x, arm_y, arm_z, elbow_x, elbow_y, elbow_z, cand_hx)
        cand_m = measure_stand_clearance(_eval_pose(cand_pose), rig, V_rest, gnm, masks)
        if cand_m["hand_clear_mm"] >= target_hand_clear_mm + 2.0 and cand_m["forearm_clear_mm"] >= target_forearm_clear_mm - 0.2:
            hand_x, pose, m = cand_hx, cand_pose, cand_m
        else:
            break

    m.update({
        "is_female_profile": float(1.0 if is_female else 0.0),
        "hip_to_shoulder_ratio": round(hip_to_sh, 3),
        "solved_arm_x": round(arm_x, 2),
        "solved_arm_y": round(arm_y, 2),
        "solved_arm_z": round(arm_z, 2),
        "solved_elbow_x": round(elbow_x, 2),
        "solved_elbow_y": round(elbow_y, 2),
        "solved_elbow_z": round(elbow_z, 2),
        "solved_hand_x": round(hand_x, 2),
        "solved_hand_z": round(hand_z, 2),
        "solved_leg_x": round(best_leg_x, 2),
        "solved_foot_x": round(foot_x, 2),
        "solver_iters": int(iters),
    })
    return pose, m


def build_shoulder_a4_pose(rig, elevation_deg, plane="abduction", forearm="neutral"):
    """Bilateral shoulder inspection pose. Input angles are control targets.

    Use the original A-3 lift path. Change rotation of the radius/hand through
    the three existing forearm twist drivers, separately from humeral rotation.
    """
    if plane not in ("abduction", "flexion") or not 0.0 <= elevation_deg <= 180.0:
        raise ValueError("Use abduction or flexion and a target of 0 to 180 degrees")
    # In the native local frame, +Z takes the thumb toward supination.
    angles = {"pronation": -65., "neutral": 0., "supination": 65.}
    if forearm not in angles:
        raise ValueError("Use pronation, neutral or supination")
    pose = build_scapulohumeral_overhead_pose(elevation_deg, plane=plane, rig=rig)
    neutral = measure_rest_arm_posture(rig, side="left")[2]
    for side in ("right", "left"):
        pose[side + "_hand"] = (0., 0., round(neutral + angles[forearm], 4))
    return pose
