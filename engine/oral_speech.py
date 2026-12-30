"""Oral Anatomy, TMJ Jaw Kinematics, Orbicularis Oris, 15-Viseme Articulation,
Arc-Length Lip Contact, Multi-Structure Collision Solver, 6-DOF Tongue Controls,
and Context-Dependent Coarticulation for Tensora-3D native Google GNM meshes.

Preserves:
- Exact 17,821-vertex native GNM head topology & 383 expression / 253 identity indices
- Character-specific lip proportions, Cupid's bow, philtrum, mouth width, and profile projection
- Zero upper-teeth drift (strictly skull-attached) & rigid lower-teeth mandibular motion
- Full compatibility with facial emotions, eye/eyelid refinement, cervical rotation, and rigged GLB export.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image
from scipy.sparse import coo_matrix, csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

from .runtime import HEAD

# ---------------------------------------------------------------------------
# Constants: 15-Class Viseme Library, Jaw & Tongue Controls, Oral Materials
# ---------------------------------------------------------------------------

VISEME_NAMES: tuple[str, ...] = (
    "sil",    # Silence / rest
    "MBP",    # Bilabial closure (complete lip contact < 0.1 mm!)
    "FV",     # Labiodental contact (lower lip against upper incisors)
    "TH",     # Interdental fricative (tongue tip between/at incisors)
    "TDNL",   # Alveolar stop/nasal/lateral (tongue tip to alveolar ridge)
    "KG",     # Velar stop (posterior tongue body elevation)
    "SZ",     # Alveolar sibilant (narrow dental/lip slit)
    "SHCHJ",  # Postalveolar affricate/fricative (funneled lip protrusion)
    "R",      # Retroflex / approximant (mild lip rounding + tongue retraction)
    "A",      # Open low vowel (jaw open + natural upper/lower incisor framing)
    "E",      # Mid front unrounded vowel (gentle lateral stretch + moderate jaw)
    "I",      # High front unrounded vowel (wider commissure stretch + narrow jaw)
    "O",      # Mid back rounded vowel (oval lip rounding + protrusion + jaw)
    "U",      # High back rounded vowel (tight pursed rounding + protrusion)
    "WQ",     # Labial-velar glide (deep tight pursing + forward protrusion)
)

JAW_CONTROL_NAMES: tuple[str, ...] = (
    "oralJawOpen",
    "oralJawForward",
    "oralJawLeft",
    "oralJawRight",
)

TONGUE_CONTROL_NAMES: tuple[str, ...] = (
    "oralTongueTipUp",
    "oralTongueProtrude",
    "oralTongueRetract",
    "oralTongueBodyUp",
    "oralTongueLeft",
    "oralTongueRight",
)

COMMISSURE_CONTROL_NAMES: tuple[str, ...] = (
    "oralCommissureLeft",
    "oralCommissureRight",
)

ORAL_MORPH_NAMES: tuple[str, ...] = (
    JAW_CONTROL_NAMES
    + TONGUE_CONTROL_NAMES
    + COMMISSURE_CONTROL_NAMES
    + tuple(f"viseme_{v}" for v in VISEME_NAMES if v != "sil")
)

# Physically plausible oral PBR material specifications (Section 9 — zero self-illumination!)
ORAL_MATERIAL_SPECS: dict[str, dict[str, Any]] = {
    "enamel": {
        "baseColorFactor": [0.87, 0.84, 0.78, 1.0],
        "roughnessFactor": 0.14,
        "metallicFactor": 0.0,
        "ior": 1.62,
        "coatWeight": 0.65,
        "coatRoughness": 0.05,
        "subsurfaceWeight": 0.16,
        "emissiveFactor": [0.0, 0.0, 0.0],
    },
    "gingiva": {
        "baseColorFactor": [0.72, 0.37, 0.36, 1.0],
        "roughnessFactor": 0.32,
        "metallicFactor": 0.0,
        "coatWeight": 0.55,
        "coatRoughness": 0.12,
        "subsurfaceWeight": 0.35,
        "emissiveFactor": [0.0, 0.0, 0.0],
    },
    "tongue": {
        "baseColorFactor": [0.68, 0.31, 0.32, 1.0],
        "roughnessFactor": 0.42,
        "metallicFactor": 0.0,
        "coatWeight": 0.45,
        "coatRoughness": 0.18,
        "subsurfaceWeight": 0.38,
        "emissiveFactor": [0.0, 0.0, 0.0],
    },
    "mucosa": {
        "baseColorFactor": [0.58, 0.24, 0.25, 1.0],
        "roughnessFactor": 0.28,
        "metallicFactor": 0.0,
        "coatWeight": 0.60,
        "coatRoughness": 0.10,
        "subsurfaceWeight": 0.25,
        "emissiveFactor": [0.0, 0.0, 0.0],
    },
}


# ---------------------------------------------------------------------------
# 1. Existing Oral Geometry Audit & Anatomical Landmarks
# ---------------------------------------------------------------------------

@dataclass
class OralAnatomyData:
    """Stable GNM oral vertex correspondence, lip curves, TMJ pivot, and influence fields."""
    tmj_pivot_m: np.ndarray               # (3,) anatomical temporomandibular joint pivot
    mouth_center_m: np.ndarray            # (3,) resting oral commissure midline center
    commissure_left_vid: int
    commissure_right_vid: int
    mouth_width_m: float
    upper_lip_thickness_m: float
    lower_lip_thickness_m: float
    upper_inner_curve: np.ndarray         # (Ku,) ordered vertex indices right -> left along upper inner lip
    lower_inner_curve: np.ndarray         # (Kl,) ordered vertex indices right -> left along lower inner lip
    upper_curve_s: np.ndarray             # (Ku,) normalized arc length in [0, 1]
    lower_curve_s: np.ndarray             # (Kl,) normalized arc length in [0, 1]
    upper_incisor_edge_m: np.ndarray      # (3,) front-bottom edge of upper central incisors
    lower_incisor_edge_m: np.ndarray      # (3,) front-top edge of lower central incisors
    palate_roof_y_m: float
    jaw_influence: np.ndarray             # (N,) smooth [0..1] mandibular weight (1.0 on lower teeth, 0.0 on upper!)
    upper_lip_mask: np.ndarray            # (N,) smooth [0..1] upper lip mobile mask
    lower_lip_mask: np.ndarray            # (N,) smooth [0..1] lower lip mobile mask
    orbicularis_mask: np.ndarray          # (N,) smooth [0..1] perioral sphincter mask
    commissure_left_mask: np.ndarray      # (N,) smooth [0..1] left mouth corner mask
    commissure_right_mask: np.ndarray     # (N,) smooth [0..1] right mouth corner mask
    upper_teeth_mask: np.ndarray          # (N,) bool
    lower_teeth_mask: np.ndarray          # (N,) bool
    tongue_mask: np.ndarray               # (N,) bool
    palate_mask: np.ndarray               # (N,) bool superior mouth_sock roof
    inner_cheek_mask: np.ndarray          # (N,) bool lateral buccal mouth_sock walls
    audit_report: dict[str, Any]


def _build_skin_graph(v: np.ndarray, tris: np.ndarray) -> tuple[csr_matrix, csr_matrix, np.ndarray]:
    n = len(v)
    edges = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]], axis=0)
    all_e = np.concatenate([edges, edges[:, [1, 0]]], axis=0)
    lens = np.maximum(np.linalg.norm(v[all_e[:, 0]] - v[all_e[:, 1]], axis=1), 1e-6)
    gd = coo_matrix((lens, (all_e[:, 0], all_e[:, 1])), shape=(n, n)).tocsr()
    ga = coo_matrix((np.ones(len(all_e), dtype=np.float64), (all_e[:, 0], all_e[:, 1])), shape=(n, n)).tocsr()
    ga.data[:] = 1.0
    deg = np.maximum(np.asarray(ga.sum(axis=1)).ravel(), 1.0)
    return gd, ga, deg


def _extract_ordered_lip_boundary(
    v: np.ndarray,
    tris: np.ndarray,
    lip_mask: np.ndarray,
    opp_mask: np.ndarray,
    mouth_sock_mask: np.ndarray,
    is_upper: bool,
) -> tuple[np.ndarray, np.ndarray]:
    """Extract ordered inner lip contact margin from right commissure (-X) to left commissure (+X)."""
    # Boundary vertices of this lip that sit closest to the opposing lip or oral opening
    lip_ids = np.flatnonzero(lip_mask)
    opp_ids = np.flatnonzero(opp_mask)
    # Touching vertices via shared triangles with opposing lip or mouth_sock
    adj_set = set()
    touch_tris = tris[lip_mask[tris].any(1) & (opp_mask[tris].any(1) | mouth_sock_mask[tris].any(1))]
    for t in touch_tris:
        for vid in t:
            if lip_mask[vid]:
                adj_set.add(int(vid))

    cand = np.array(sorted(adj_set), dtype=np.int32)
    if len(cand) < 12:
        cand = lip_ids

    # Among candidate vertices at each X bin, select the true occlusal contact edge
    # (lowest Y for upper lip, highest Y for lower lip, front-most among inner mucosa)
    xs = v[cand, 0]
    x_min, x_max = float(xs.min()), float(xs.max())
    n_bins = 27
    edges_x = np.linspace(x_min - 1e-4, x_max + 1e-4, n_bins + 1)
    chosen: list[int] = []
    seen: set[int] = set()
    for b in range(n_bins):
        in_b = cand[(xs >= edges_x[b]) & (xs < edges_x[b + 1])]
        if not len(in_b):
            continue
        # Score by proximity to opposing lip + occlusal vertical extremum
        d_opp = np.linalg.norm(v[in_b][:, None, :] - v[opp_ids][None, :, :], axis=2).min(axis=1)
        y_score = v[in_b, 1] if is_upper else -v[in_b, 1]
        # Prefer anterior occlusal contact strip (not deep back of mouth_sock)
        z_pen = np.maximum(0.0, (float(v[in_b, 2].max()) - v[in_b, 2]) - 0.005) * 1.5
        best_i = int(in_b[int(np.argmin(d_opp + 0.35 * (y_score - y_score.min()) + z_pen))])
        if best_i not in seen:
            seen.add(best_i)
            chosen.append(best_i)

    arr = np.array(chosen, dtype=np.int32)
    order = np.argsort(v[arr, 0])  # monotonic right (-X) -> left (+X)
    arr = arr[order]
    pts = v[arr]
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    s = np.concatenate([[0.0], np.cumsum(seg)])
    s = s / max(float(s[-1]), 1e-8)
    return arr, s


def audit_and_extract_oral_anatomy(
    vertices_m: np.ndarray,
    head_npz: Path | None = None,
) -> OralAnatomyData:
    """Audit all native GNM oral structures & extract stable correspondence, TMJ pivot, and masks (Section 1 & 2)."""
    with np.load(Path(head_npz or HEAD), allow_pickle=False) as ref:
        tris = ref["triangles"].astype(np.int32)
        gnames = ref["vertex_group_names"].tolist()
        vg = {n: ref["vertex_groups"][i] > 0.5 for i, n in enumerate(gnames)}

    v = np.asarray(vertices_m, dtype=np.float64)
    n = len(v)
    skin = vg["skin"]
    up_lip = vg["upper_lip"]
    lo_lip = vg["lower_lip"]
    up_reg = vg["upper_lip_region"]
    lo_reg = vg["lower_lip_region"]
    chin = vg["chin_region"]
    up_teeth = vg["upper_teeth_and_gums"]
    lo_teeth = vg["lower_teeth_and_gums"]
    teeth = vg["teeth"]
    gums = vg["gums"]
    tongue = vg["tongue"]
    msock = vg["mouth_sock"]
    ears = vg["ears"]

    # 1. Anatomical TMJ Pivot (just anterior to tragus / external acoustic meatus)
    ear_pts = v[ears]
    mid_x = 0.5 * float(v[ears & vg["left"], 0].mean() + v[ears & vg["right"], 0].mean())
    ear_y_min, ear_y_max = float(ear_pts[:, 1].min()), float(ear_pts[:, 1].max())
    ear_z_max = float(ear_pts[:, 2].max())
    tmj_pivot = np.array([
        mid_x,
        ear_y_min + 0.24 * (ear_y_max - ear_y_min),
        ear_z_max + 0.008,
    ], dtype=np.float64)

    # 2. Lip contact curves & commissure landmarks
    up_curve, up_s = _extract_ordered_lip_boundary(v, tris, up_lip, lo_lip, msock, is_upper=True)
    lo_curve, lo_s = _extract_ordered_lip_boundary(v, tris, lo_lip, up_lip, msock, is_upper=False)

    lip_all = np.flatnonzero(up_lip | lo_lip)
    comm_l = int(lip_all[int(np.argmax(v[lip_all, 0]))])
    comm_r = int(lip_all[int(np.argmin(v[lip_all, 0]))])
    mouth_width = float(v[comm_l, 0] - v[comm_r, 0])
    mouth_center = 0.5 * (v[up_curve].mean(axis=0) + v[lo_curve].mean(axis=0))

    up_thick = float(v[up_lip, 1].max() - v[up_curve, 1].mean())
    lo_thick = float(v[lo_curve, 1].mean() - v[lo_lip, 1].min())

    # 3. Dental & palate landmarks
    up_t_front = np.flatnonzero(up_teeth & teeth & (np.abs(v[:, 0] - mid_x) < 0.012))
    lo_t_front = np.flatnonzero(lo_teeth & teeth & (np.abs(v[:, 0] - mid_x) < 0.012))
    up_incisor = np.array([
        mid_x,
        float(v[up_t_front, 1].min()) if len(up_t_front) else float(mouth_center[1] + 0.002),
        float(v[up_t_front, 2].max()) if len(up_t_front) else float(mouth_center[2] - 0.008),
    ], dtype=np.float64)
    lo_incisor = np.array([
        mid_x,
        float(v[lo_t_front, 1].max()) if len(lo_t_front) else float(mouth_center[1] - 0.003),
        float(v[lo_t_front, 2].max()) if len(lo_t_front) else float(mouth_center[2] - 0.010),
    ], dtype=np.float64)

    ms_pts = v[msock]
    palate_y = float(np.percentile(ms_pts[:, 1], 88))
    palate_mask = msock & (v[:, 1] >= mouth_center[1] + 0.004) & (np.abs(v[:, 0] - mid_x) < 0.028)
    inner_cheek_mask = msock & (np.abs(v[:, 0] - mid_x) >= 0.022)

    # 4. Smooth Geodesic Mandibular Influence Field (Section 2: smooth jaw/chin/cheek, continuous commissures!)
    # Strictly block geodesic leakage across the OPEN lip fissure between commissures (|x| < 0.41 * width),
    # while KEEPING commissure-corner edges connected so upper & lower lips hinge continuously at the corners!
    skin_tri_mask = skin[tris].all(1)
    st = tris[skin_tri_mask]
    inner_x = np.abs(v[st, 0].mean(1) - mid_x) < (mouth_width * 0.40)
    cross_fissure = inner_x & ((up_lip[st].any(1) & lo_lip[st].any(1)) | (up_reg[st].any(1) & lo_reg[st].any(1)))
    gd, ga, deg = _build_skin_graph(v, st[~cross_fissure])

    # Identify commissure corner seam vertices (upper_lip touching lower_lip near |x| >= 0.40 * width)
    corner_tris = st[up_lip[st].any(1) & lo_lip[st].any(1)]
    corner_vids = np.zeros(n, dtype=bool)
    if len(corner_tris):
        corner_vids[corner_tris.ravel()] = True

    # Mandible core seeds: chin_region + central lower_lip (strictly excluding commissure corners!)
    jaw_core = chin | (lo_lip & (~corner_vids) & (np.abs(v[:, 0] - mid_x) < mouth_width * 0.36))
    # Rigid skull anchor seeds: central upper_lip, upper_lip_region (outside corners), nose, forehead, eyes, ears, lower neck!
    chin_y_min = float(v[chin, 1].min())
    skull_anchor = (
        (up_lip & (~corner_vids) & (np.abs(v[:, 0] - mid_x) < mouth_width * 0.36))
        | (up_reg & (~corner_vids) & (~lo_lip) & (v[:, 1] > mouth_center[1] + 0.004))
        | vg["nose_region"] | vg["forehead_region"] | vg["ears"]
        | vg["left_orbital_region"] | vg["right_orbital_region"]
        | vg["left_zygomatic_region"] | vg["right_zygomatic_region"]
        | (skin & (v[:, 1] < chin_y_min - 0.042))  # smoothly fade out before mid-neck (cervical compatibility!)
    )
    skull_anchor &= ~jaw_core

    d_jaw = dijkstra(gd, directed=False, indices=np.flatnonzero(jaw_core), min_only=True)
    d_sk = dijkstra(gd, directed=False, indices=np.flatnonzero(skull_anchor), min_only=True)
    jaw_w = np.zeros(n, dtype=np.float64)
    finite = np.isfinite(d_jaw) & np.isfinite(d_sk) & ((d_jaw + d_sk) > 1e-8)
    jaw_w[finite] = d_sk[finite] / (d_jaw[finite] + d_sk[finite])
    jaw_w[jaw_core] = 1.0
    jaw_w[skull_anchor] = 0.0
    # Smooth harmonic relaxation (26 passes) on transition skin & commissure hinges (silky jawline/submental profile!)
    pin_j = jaw_core | skull_anchor | (~skin)
    for _ in range(26):
        sm = (ga @ jaw_w) / deg
        jaw_w = np.where(pin_j, jaw_w, 0.24 * jaw_w + 0.76 * sm)
    jaw_w = np.clip(jaw_w, 0.0, 1.0)
    # Non-skin oral assignments (CRITICAL: NEVER overwrite skin & mouth_sock inner-lip mucosa with a low ramp
    # or it stretches up behind the lower lip like a curtain! Keep lower inner lip at 1.0 and upper at 0.0!)
    jaw_w[lo_teeth] = 1.0    # lower teeth & gums follow mandible 100% RIGIDLY!
    jaw_w[up_teeth] = 0.0    # upper teeth & gums stay 100% ATTACHED TO SKULL!
    jaw_w[vg["eyes"]] = 0.0
    jaw_w[tongue] = 0.94     # tongue stays grounded naturally on the mandibular sublingual floor!
    # Interior-only mouth_sock (not skin) smoothly follows jaw from palate (0.0) to oral floor (1.0),
    # while lower inner-lip mucosa (mouth_sock & y < mouth_center_y) follows the lower lip 100%!
    ms_interior = msock & (~skin)
    if np.any(ms_interior):
        ms_t = np.clip((mouth_center[1] + 0.002 - v[ms_interior, 1]) / 0.012, 0.0, 1.0)
        jaw_w[ms_interior] = ms_t
    ms_lo_lip = msock & skin & (v[:, 1] < mouth_center[1] - 0.001) & (~corner_vids)
    ms_up_lip = msock & skin & (v[:, 1] > mouth_center[1] + 0.002) & (~corner_vids)
    jaw_w[ms_lo_lip] = np.maximum(jaw_w[ms_lo_lip], 0.98)
    jaw_w[ms_up_lip] = np.minimum(jaw_w[ms_up_lip], 0.02)
    # Re-relax transition vertices (4 passes) so inner mucosa & vermilion move as one cohesive thick lip!
    pin_j2 = jaw_core | skull_anchor | ms_lo_lip | ms_up_lip | (~skin)
    for _ in range(4):
        sm = (ga @ jaw_w) / deg
        jaw_w = np.where(pin_j2, jaw_w, 0.35 * jaw_w + 0.65 * sm)
    jaw_w = np.clip(jaw_w, 0.0, 1.0)
    jaw_w[lo_teeth] = 1.0
    jaw_w[up_teeth] = 0.0

    # 5. Geodesic Lip & Orbicularis Oris & Commissure Masks (smooth corner hinge, zero central cross-fissure leak!)
    up_seed = (up_lip | ms_up_lip) & (~corner_vids) & (np.abs(v[:, 0] - mid_x) < mouth_width * 0.42)
    lo_seed = (lo_lip | ms_lo_lip) & (~corner_vids) & (np.abs(v[:, 0] - mid_x) < mouth_width * 0.42)
    d_ul = dijkstra(gd, directed=False, indices=np.flatnonzero(up_seed), min_only=True)
    d_ll = dijkstra(gd, directed=False, indices=np.flatnonzero(lo_seed), min_only=True)
    sig_lip = max(0.013, mouth_width * 0.28)
    up_lip_m = np.where(np.isfinite(d_ul), np.exp(-0.5 * (d_ul / sig_lip) ** 2), 0.0)
    lo_lip_m = np.where(np.isfinite(d_ll), np.exp(-0.5 * (d_ll / sig_lip) ** 2), 0.0)
    # Smoothly zero cross-lip bleed strictly on central opposing lip (keep corners blended continuously!)
    up_lip_m[lo_seed] = 0.0
    lo_lip_m[up_seed] = 0.0
    # Smooth 4 passes at commissure corners so upper/lower lip masks never step across a 0.16 mm edge!
    pin_ul = up_seed | lo_seed | (~skin)
    for _ in range(4):
        up_lip_m = np.where(pin_ul, up_lip_m, 0.4 * up_lip_m + 0.6 * ((ga @ up_lip_m) / deg))
        lo_lip_m = np.where(pin_ul, lo_lip_m, 0.4 * lo_lip_m + 0.6 * ((ga @ lo_lip_m) / deg))
    # Preserve nose tip/bridge above philtrum
    up_lip_m[vg["nose_region"]] *= 0.12
    orb_m = np.clip(np.maximum(up_lip_m, lo_lip_m), 0.0, 1.0)
    orb_m[~skin] = 0.0

    # Independent Left & Right Mouth Corner (Commissure) Masks
    d_cl = np.linalg.norm(v - v[comm_l][None, :], axis=1)
    d_cr = np.linalg.norm(v - v[comm_r][None, :], axis=1)
    sig_c = max(0.011, mouth_width * 0.22)
    comm_l_m = np.where(skin | msock, np.exp(-0.5 * (d_cl / sig_c) ** 2), 0.0)
    comm_r_m = np.where(skin | msock, np.exp(-0.5 * (d_cr / sig_c) ** 2), 0.0)

    # Neutral closed lip separation check
    lo_y_at_u = np.interp(up_s, lo_s, v[lo_curve, 1])
    rest_lip_sep_mm = float(np.median(np.abs(v[up_curve, 1] - lo_y_at_u)) * 1000.0)

    audit = {
        "structures_present": {
            "upper_lip": int(up_lip.sum()),
            "lower_lip": int(lo_lip.sum()),
            "upper_teeth_and_gums": int(up_teeth.sum()),
            "lower_teeth_and_gums": int(lo_teeth.sum()),
            "tongue": int(tongue.sum()),
            "mouth_sock_cavity": int(msock.sum()),
            "palate_roof": int(palate_mask.sum()),
            "inner_cheek_lining": int(inner_cheek_mask.sum()),
            "native_jaw_joint_present": False,  # Driven via TMJ kinematic field + 150 lower_face channels!
            "native_tongue_pca_channels": 32,
        },
        "character_proportions_mm": {
            "mouth_width_mm": round(mouth_width * 1000.0, 2),
            "upper_lip_thickness_mm": round(up_thick * 1000.0, 2),
            "lower_lip_thickness_mm": round(lo_thick * 1000.0, 2),
            "tmj_pivot_mm": np.round(tmj_pivot * 1000.0, 2).tolist(),
            "rest_lip_separation_mm": round(rest_lip_sep_mm, 3),
        },
    }

    return OralAnatomyData(
        tmj_pivot_m=tmj_pivot,
        mouth_center_m=mouth_center,
        commissure_left_vid=comm_l,
        commissure_right_vid=comm_r,
        mouth_width_m=mouth_width,
        upper_lip_thickness_m=up_thick,
        lower_lip_thickness_m=lo_thick,
        upper_inner_curve=up_curve,
        lower_inner_curve=lo_curve,
        upper_curve_s=up_s,
        lower_curve_s=lo_s,
        upper_incisor_edge_m=up_incisor,
        lower_incisor_edge_m=lo_incisor,
        palate_roof_y_m=palate_y,
        jaw_influence=jaw_w,
        upper_lip_mask=up_lip_m,
        lower_lip_mask=lo_lip_m,
        orbicularis_mask=orb_m,
        commissure_left_mask=comm_l_m,
        commissure_right_mask=comm_r_m,
        upper_teeth_mask=up_teeth,
        lower_teeth_mask=lo_teeth,
        tongue_mask=tongue,
        palate_mask=palate_mask,
        inner_cheek_mask=inner_cheek_mask,
        audit_report=audit,
    )


def clean_oral_skin_texture(
    skin_img: Image.Image,
    head_npz: Path | None = None,
    *,
    strength: float = 0.85,
    skin_tri_uvs_gltf: np.ndarray | None = None,
) -> tuple[Image.Image, dict[str, Any]]:
    """Remove baked photographic teeth or dark mouth-opening shadows inside the inner lip seam
    on the facial skin texture while preserving vermilion lip color and Cupid's bow (Section 1)."""
    s = float(np.clip(strength, 0.0, 1.0))
    if s <= 1e-4:
        return skin_img.copy(), {"cleaned_pixels": 0, "strength": 0.0}

    with np.load(Path(head_npz or HEAD), allow_pickle=False) as ref:
        tris = ref["triangles"]
        tuvs = ref["triangle_uvs"]
        gnames = ref["vertex_group_names"].tolist()
        vg = {n: ref["vertex_groups"][i] > 0.5 for i, n in enumerate(gnames)}

    rgb = np.asarray(skin_img.convert("RGB"), dtype=np.uint8)
    h, w = rgb.shape[:2]
    skin_f = vg["skin"][tris].all(1)
    skin_tris = tris[skin_f]
    if skin_tri_uvs_gltf is not None and len(skin_tri_uvs_gltf) == len(skin_tris):
        uv_skin = skin_tri_uvs_gltf
        is_gltf = True
    else:
        uv_skin = tuvs[skin_f]
        is_gltf = False

    # Identify strictly the inner lip-seam triangles touching mouth_sock or upper/lower lip junction
    seam_tri = (vg["upper_lip"][skin_tris].any(1) & vg["lower_lip"][skin_tris].any(1)) | (
        (vg["upper_lip"][skin_tris].any(1) | vg["lower_lip"][skin_tris].any(1)) & vg["mouth_sock"][skin_tris].any(1)
    )
    lip_tri = vg["upper_lip"][skin_tris].any(1) | vg["lower_lip"][skin_tris].any(1)

    seam_mask = np.zeros((h, w), dtype=np.uint8)
    lip_mask = np.zeros((h, w), dtype=np.uint8)
    for mask_arr, sel in ((seam_mask, seam_tri), (lip_mask, lip_tri)):
        for tuv in uv_skin[sel]:
            vy = tuv[:, 1] * h if is_gltf else (1.0 - tuv[:, 1]) * h
            pts = np.stack([tuv[:, 0] * w, vy], axis=1)
            cv2.fillConvexPoly(mask_arr, np.round(pts).astype(np.int32), 255)

    out = rgb.astype(np.float32)
    cleaned = 0
    if seam_mask.any() and lip_mask.any():
        k_s = max(5, int(round(w * 0.005)) | 1)
        band = cv2.dilate(seam_mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k_s, k_s))) & lip_mask
        # Detect bright white baked teeth (high luma + low redness saturation) or harsh dark black slit inside seam!
        hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
        luma = 0.299 * out[:, :, 0] + 0.587 * out[:, :, 1] + 0.114 * out[:, :, 2]
        lip_ref_mask = (lip_mask > 0) & (band == 0)
        if lip_ref_mask.sum() >= 30:
            lip_luma = float(np.median(luma[lip_ref_mask]))
            baked_teeth = (band > 0) & (luma > lip_luma + 28.0) & (hsv[:, :, 1] < 62)
            baked_hole = (band > 0) & (luma < max(28.0, lip_luma * 0.35))
            art = ((baked_teeth | baked_hole).astype(np.uint8)) * 255
            if art.any():
                art = cv2.dilate(art, np.ones((3, 3), np.uint8), iterations=1)
                rep = cv2.inpaint(rgb, art, max(5, k_s), cv2.INPAINT_TELEA).astype(np.float32)
                alpha = cv2.GaussianBlur((art > 0).astype(np.float32), (0, 0), sigmaX=1.2) * s
                out = out * (1.0 - alpha[:, :, None]) + rep * alpha[:, :, None]
                cleaned = int((art > 0).sum())

    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), mode="RGB"), {"cleaned_pixels": cleaned, "strength": round(s, 3)}


# ---------------------------------------------------------------------------
# 2. TMJ Jaw Kinematics (Rotation + Condylar Forward Translation)
# ---------------------------------------------------------------------------

def evaluate_jaw_delta(
    v0: np.ndarray,
    anat: OralAnatomyData,
    *,
    jaw_open: float = 0.0,      # [0..1] -> up to 24 deg rotation + 5.5 mm forward condylar glide
    jaw_forward: float = 0.0,   # [0..1] -> up to 5.5 mm protrusion
    jaw_lateral: float = 0.0,   # [-1..+1] -> +-6.5 mm lateral slide (+left, -right)
) -> np.ndarray:
    """Compute anatomical TMJ mandibular displacement field (Section 2).

    - Lower teeth & gums rotate + translate 100% RIGIDLY (zero distortion).
    - Upper teeth & gums stay strictly 0.000 mm (skull-attached).
    - Chin, lower lip, and cheeks deform smoothly via `anat.jaw_influence`.
    """
    jo = float(np.clip(jaw_open, 0.0, 1.25))
    jf = float(np.clip(jaw_forward, -0.3, 1.2))
    jl = float(np.clip(jaw_lateral, -1.2, 1.2))
    if abs(jo) < 1e-6 and abs(jf) < 1e-6 and abs(jl) < 1e-6:
        return np.zeros_like(v0)

    # TMJ pitch rotation around horizontal X-axis through anatomical TMJ condyle (+angle opens jaw downward!)
    # With row-vector transform `rel @ Rx.T`, y' = c*y - s*z drops anterior chin (z > 0) cleanly downward (-Y)!
    ang = math.radians(24.0 * jo)
    c, s = math.cos(ang), math.sin(ang)
    Rx = np.array([[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]], dtype=np.float64)

    # Physiological anterior-inferior condylar translation along articular eminence for wider openings (>25%)
    glide = max(0.0, (jo - 0.25) / 0.75) ** 1.15
    trans = np.array([
        0.0065 * jl,
        -0.0018 * glide,
        0.0055 * jf + 0.0048 * glide,
    ], dtype=np.float64)

    p = anat.tmj_pivot_m
    v_rigid = (v0 - p[None, :]) @ Rx.T + p[None, :] + trans[None, :]
    d_rigid = v_rigid - v0

    # Apply smooth mandibular weight (1.0 on lower teeth -> exact rigid motion! 0.0 on upper teeth!)
    delta = d_rigid * anat.jaw_influence[:, None]
    delta[anat.upper_teeth_mask] = 0.0
    return delta


# ---------------------------------------------------------------------------
# 3, 7, 8. Orbicularis Oris, Mouth-Corner Commissures & 6-DOF Tongue Controls
# ---------------------------------------------------------------------------

def evaluate_orbicularis_oris_delta(
    v0: np.ndarray,
    anat: OralAnatomyData,
    *,
    compress: float = 0.0,   # vertical lip pressing + mild fullness
    protrude: float = 0.0,   # anterior +Z protrusion
    purse: float = 0.0,      # circular sphincter narrowing + forward protrusion + radial thickness!
    funnel: float = 0.0,     # flared rounding (O / SH / CH)
    roll_in: float = 0.0,    # inward vermilion tuck (M/B/P, F/V)
    stretch: float = 0.0,    # lateral commissure stretch (E / I)
    elevate_up: float = 0.0, # upper lip lift (F/V, A, teeth framing)
    depress_lo: float = 0.0, # lower lip drop
    lower_tuck: float = 0.0, # lower-lip posterior/superior roll against upper incisors (F/V)
) -> np.ndarray:
    """Localized orbicularis oris sphincter residual deformation (Section 3)."""
    delta = np.zeros_like(v0)
    mc = anat.mouth_center_m
    rel = v0 - mc[None, :]
    mw = max(anat.mouth_width_m, 0.03)
    w_orb = anat.orbicularis_mask
    w_up = anat.upper_lip_mask
    w_lo = anat.lower_lip_mask

    # Radial coordinates around oral center
    nx = rel[:, 0] / (mw * 0.52)
    ny = rel[:, 1] / max(anat.upper_lip_thickness_m + anat.lower_lip_thickness_m, 0.012)

    # 1. Purse & Funnel (anatomical 3D circular/oval orbicularis sphincter — verified from BOTH front AND 90 deg side profile!):
    #    - Strictly caps anterior +Z protrusion to realistic human range (~4.5 mm O, ~5.5 mm U, ~6.2 mm WQ)
    #    - Pins upper subnasale / philtrum base cleanly under the nose so side profile NEVER forms a duck-snout!
    #    - Pulls corners smoothly inward & drapes upper lip over incisors while preserving plush circular lip cushions!
    if abs(purse) > 1e-5 or abs(funnel) > 1e-5:
        p_amt = float(np.clip(purse + 0.50 * funnel, -0.4, 1.25))
        ax = np.abs(nx)
        dx_narrow = -rel[:, 0] * (0.29 * p_amt) * (np.clip(ax, 0.0, 1.0) ** 1.6) * np.exp(-0.5 * (ax / 1.45) ** 2) * (w_orb ** 0.72)
        # Strict vertical vermilion localization: peaks right on the red lip margins (|ny| <= 0.65),
        # fades rapidly to 0.0 at subnasale (under nose) & chin crease -> ZERO duck-beak snout in side profile!
        vermilion_y_guard = np.exp(-0.5 * (ny / 0.78) ** 2)
        fwd_bell = np.exp(-0.5 * (nx / 0.88) ** 2) * vermilion_y_guard
        dz_fwd = (0.0036 * purse + 0.0024 * funnel) * fwd_bell * (w_orb ** 1.25)
        drape_bell = np.exp(-0.5 * (nx / 0.82) ** 2) * vermilion_y_guard
        dy_up_drape = -(0.0020 * purse + 0.0014 * funnel) * drape_bell * w_up
        dy_lo_round = (0.0011 * purse + 0.0007 * funnel) * drape_bell * w_lo
        dy_evert = (0.0012 * funnel + 0.0006 * purse) * np.tanh(ny * 1.15) * drape_bell * w_orb
        corner_open = np.exp(-0.5 * ((ax - 0.62) / 0.28) ** 2)
        dy_corner_round = (0.0011 * funnel + 0.0006 * purse) * corner_open * (w_up - w_lo)
        delta[:, 0] += dx_narrow
        delta[:, 1] += dy_up_drape + dy_lo_round + dy_evert + dy_corner_round
        delta[:, 2] += dz_fwd

    # 2. Pure Protrusion (strictly localized on vermilion lip cushion, zero subnasale snout!)
    if abs(protrude) > 1e-5:
        vermilion_y_guard = np.exp(-0.5 * (ny / 0.75) ** 2)
        center_bell = np.exp(-0.5 * (nx / 0.88) ** 2) * vermilion_y_guard
        delta[:, 2] += (0.0020 * protrude) * center_bell * (w_orb ** 1.25)

    # 3. Lip Compression & Inward Roll (active M/B/P bilabial press + mentalis tone, ZERO corner pinch!)
    if abs(compress) > 1e-5 or abs(roll_in) > 1e-5:
        # Smooth bell that fades gently toward commissures so corners NEVER pinch inward!
        c_bell = np.exp(-0.5 * (nx / 0.82) ** 2)
        delta[:, 1] -= (0.0020 * compress + 0.0016 * roll_in) * c_bell * w_up
        delta[:, 1] += (0.0026 * compress + 0.0020 * roll_in) * c_bell * w_lo
        delta[:, 2] -= (0.0026 * roll_in) * c_bell * (w_up + w_lo)
        delta[:, 2] += (0.0014 * compress) * c_bell * np.clip(np.abs(ny) - 0.28, 0.0, 1.0) * w_orb
        chin_pad = np.exp(-0.5 * ((rel[:, 0] / 0.018) ** 2 + ((rel[:, 1] + 0.018) / 0.012) ** 2))
        delta[:, 1] += (0.0018 * compress) * chin_pad * anat.jaw_influence
        delta[:, 2] += (0.0010 * compress) * chin_pad * anat.jaw_influence

    # 4. Lateral Commissure Stretch (E / I) preserving plush 3D corner curvature!
    if abs(stretch) > 1e-5:
        lat_w = (anat.commissure_left_mask + anat.commissure_right_mask) * 0.78 + 0.25 * w_orb
        sgn_x = np.tanh(nx * 2.0)
        delta[:, 0] += (0.0054 * stretch) * sgn_x * lat_w
        delta[:, 2] -= (0.0020 * abs(stretch)) * (np.abs(sgn_x) ** 1.4) * lat_w
        delta[:, 1] += (0.0012 * stretch) * np.exp(-0.5 * (nx / 0.78) ** 2) * w_up
        delta[:, 1] -= (0.0012 * stretch) * np.exp(-0.5 * (nx / 0.78) ** 2) * w_lo

    # 5. Independent Upper Lip Elevation & Lower Lip Depression
    if abs(elevate_up) > 1e-5:
        cb = np.exp(-0.5 * (nx / 0.80) ** 2)
        delta[:, 1] += (0.0040 * elevate_up) * cb * w_up
        delta[:, 2] += (0.0012 * elevate_up) * cb * w_up
    if abs(depress_lo) > 1e-5:
        cb = np.exp(-0.5 * (nx / 0.84) ** 2)
        delta[:, 1] -= (0.0036 * depress_lo) * cb * w_lo
        delta[:, 2] += (0.0010 * depress_lo) * cb * w_lo

    # 6. Labiodental Lower-Lip Tuck (F/V: rolls lower lip vermilion INWARD -Z & UPWARD +Y right UNDER upper incisors!)
    if abs(lower_tuck) > 1e-5:
        cb = np.exp(-0.5 * (nx / 0.68) ** 2)
        dy_inc = float(anat.upper_incisor_edge_m[1] - anat.mouth_center_m[1]) + 0.0036
        # Roll lower lip noticeably posteriorly (-Z) beneath the upper incisal cutting edges (Human Ref Panel 2!)
        delta[:, 1] += (lower_tuck * max(0.0040, dy_inc + 0.0042)) * cb * w_lo
        delta[:, 2] -= (lower_tuck * 0.0056) * cb * w_lo
        # Keep upper lip gently framed over upper central incisors without sticking out
        delta[:, 2] += (lower_tuck * 0.0008) * cb * w_up

    # Strictly zero on teeth/gums/tongue (orbicularis oris acts on lips/perioral skin only!)
    delta[anat.upper_teeth_mask | anat.lower_teeth_mask | anat.tongue_mask] = 0.0
    return delta


def build_tongue_control_deltas(
    v0: np.ndarray,
    anat: OralAnatomyData,
) -> dict[str, np.ndarray]:
    """Build all 6 anatomical tongue controls on the native 933-vertex GNM tongue (Section 8)
    with natural median sulcus curvature and tapered tip geometry."""
    t_idx = np.flatnonzero(anat.tongue_mask)
    pts = v0[t_idx]
    z_min, z_max = float(pts[:, 2].min()), float(pts[:, 2].max())
    y_min, y_max = float(pts[:, 1].min()), float(pts[:, 1].max())
    z_span = max(z_max - z_min, 0.02)
    y_span = max(y_max - y_min, 0.01)
    # Normalized anterior progress s_z: 0 = tongue root, 1 = tongue tip
    sz = np.clip((pts[:, 2] - z_min) / z_span, 0.0, 1.0)
    sy = np.clip((pts[:, 1] - y_min) / y_span, 0.0, 1.0)
    # Subtle anatomical median sulcus (midline groove along dorsal surface!)
    sulcus = np.exp(-0.5 * ((pts[:, 0] - anat.mouth_center_m[0]) / 0.0055) ** 2) * (sy ** 1.4) * np.sin(math.pi * sz)
    tip_w = sz ** 2.0
    body_w = np.sin(math.pi * np.clip((sz - 0.15) / 0.80, 0.0, 1.0)) ** 1.2 * (sz > 0.12)
    front_w = np.clip((sz - 0.08) / 0.92, 0.0, 1.0) ** 1.15

    out: dict[str, np.ndarray] = {}
    for nm in TONGUE_CONTROL_NAMES:
        d = np.zeros_like(v0, dtype=np.float32)
        if nm == "oralTongueTipUp":
            # Elevate tapered tongue tip to alveolar ridge behind upper incisors (T/D/N/L)
            d[t_idx, 1] = (0.0085 * tip_w + 0.0022 * body_w - 0.0014 * sulcus).astype(np.float32)
            d[t_idx, 2] = (0.0038 * tip_w).astype(np.float32)
        elif nm == "oralTongueProtrude":
            # Controlled thin tapered anterior reach gently resting between incisors (TH)
            taper_y = -0.0016 * (sy - 0.45) * tip_w
            d[t_idx, 2] = (0.0102 * front_w).astype(np.float32)
            d[t_idx, 1] = (0.0012 * tip_w + taper_y - 0.0012 * sulcus).astype(np.float32)
        elif nm == "oralTongueRetract":
            # Posterior retraction & natural mandibular-floor relaxation with median sulcus (A / O / U / R)
            d[t_idx, 2] = (-0.0092 * front_w).astype(np.float32)
            d[t_idx, 1] = (-0.0048 * front_w - 0.0016 * sulcus).astype(np.float32)
        elif nm == "oralTongueBodyUp":
            # Posterior-dorsal velar elevation toward soft/hard palate (K/G, E/I) while keeping tip low!
            post_w = np.sin(math.pi * np.clip((sz - 0.05) / 0.70, 0.0, 1.0)) ** 1.4 * (sz < 0.78)
            d[t_idx, 1] = (0.0072 * post_w - 0.0032 * tip_w - 0.0012 * sulcus).astype(np.float32)
            d[t_idx, 2] = (-0.0030 * front_w).astype(np.float32)
        elif nm == "oralTongueLeft":
            d[t_idx, 0] = (0.0078 * front_w).astype(np.float32)
        elif nm == "oralTongueRight":
            d[t_idx, 0] = (-0.0078 * front_w).astype(np.float32)
        out[nm] = d
    return out


def refine_oral_vertex_colors(
    v0_m: np.ndarray,
    groups: dict[str, np.ndarray],
) -> np.ndarray:
    """Compute physically plausible non-emissive anatomical oral RGBA vertex colors (Section 9)
    with natural warm ivory enamel, coral-pink gingiva, fleshy rose-pink tongue + median sulcus,
    and realistic depth-based oral cavity ambient occlusion (dark buccal corridors & posterior molars!)."""
    v = np.asarray(v0_m, dtype=np.float64)
    n = len(v)
    rgba = np.ones((n, 4), dtype=np.float32)

    teeth = groups.get("teeth", np.zeros(n, dtype=bool))
    gums = groups.get("gums", np.zeros(n, dtype=bool))
    tongue = groups.get("tongue", np.zeros(n, dtype=bool))
    msock = groups.get("mouth_sock", np.zeros(n, dtype=bool))
    up_t = groups.get("upper_teeth_and_gums", np.zeros(n, dtype=bool))
    lo_t = groups.get("lower_teeth_and_gums", np.zeros(n, dtype=bool))

    oral_any = teeth | gums | tongue | msock
    if not np.any(oral_any):
        return rgba

    # Reference anterior dental plane Z & midline X
    t_pts = v[teeth] if np.any(teeth) else v[oral_any]
    z_front = float(np.percentile(t_pts[:, 2], 96))
    z_back = float(np.percentile(v[oral_any, 2], 8))
    mid_x = float(t_pts[:, 0].mean())
    y_mid = float(t_pts[:, 1].mean())

    # Depth factor: 0.0 at front central incisors -> 1.0 deep in posterior oral cavity / molars
    depth = np.clip((z_front - v[:, 2]) / max(z_front - z_back, 0.032), 0.0, 1.0)
    # Strong exponential buccal-corridor darkening (posterior molars recede naturally into warm dark cheek shadow!)
    lat_ao = np.clip((np.abs(v[:, 0] - mid_x) - 0.011) / 0.018, 0.0, 1.0)
    cavity_ao = np.clip(np.exp(-2.6 * (depth ** 1.15) - 2.8 * (lat_ao ** 1.45)), 0.06, 1.0)

    # 1. Teeth: natural warm translucent ivory enamel with soft upper-lip cervical shadow & dark lower-canine/molar AO!
    if np.any(teeth):
        up_sh = np.where(up_t, np.clip(1.0 - 0.48 * np.clip((v[:, 1] - y_mid) / 0.0095, 0.0, 1.0), 0.46, 1.0), 0.70)
        cerv_w = np.clip(np.abs(v[:, 1] - y_mid) / 0.011, 0.0, 1.0)
        base_r = (0.83 - 0.07 * cerv_w) * cavity_ao * up_sh
        base_g = (0.78 - 0.11 * cerv_w) * cavity_ao * up_sh
        base_b = (0.69 - 0.15 * cerv_w) * cavity_ao * up_sh
        rgba[teeth, 0] = np.clip(base_r[teeth], 0.02, 0.85)
        rgba[teeth, 1] = np.clip(base_g[teeth], 0.02, 0.80)
        rgba[teeth, 2] = np.clip(base_b[teeth], 0.02, 0.71)

    # 2. Gingiva: rich warm shadowed coral-pink mucosa (evaluated AFTER teeth so all 392 gumline collar verts are coral-pink!)
    if np.any(gums):
        gum_sh = np.where(up_t, 0.56, 0.68)
        g_ao = np.clip(cavity_ao * gum_sh, 0.05, 0.68)
        rgba[gums, 0] = (0.52 * g_ao[gums]).astype(np.float32)
        rgba[gums, 1] = (0.15 * g_ao[gums]).astype(np.float32)
        rgba[gums, 2] = (0.17 * g_ao[gums]).astype(np.float32)

    # 3. Tongue: fleshy rose-pink mucosa with darker median sulcus & deep sublingual/posterior shadow!
    if np.any(tongue):
        tp = v[tongue]
        ty_min, ty_max = float(tp[:, 1].min()), float(tp[:, 1].max())
        ty_n = np.clip((v[:, 1] - ty_min) / max(ty_max - ty_min, 0.01), 0.0, 1.0)
        sulc_ao = 1.0 - 0.16 * np.exp(-0.5 * ((v[:, 0] - mid_x) / 0.005) ** 2) * ty_n
        subling = 0.52 + 0.48 * (ty_n ** 0.75)
        t_ao = np.clip(cavity_ao * sulc_ao * subling * 0.85, 0.12, 0.85)
        rgba[tongue, 0] = (0.62 * t_ao[tongue]).astype(np.float32)
        rgba[tongue, 1] = (0.24 * t_ao[tongue]).astype(np.float32)
        rgba[tongue, 2] = (0.26 * t_ao[tongue]).astype(np.float32)

    # 4. Mouth Sock / Oral Cavity walls: deep warm shadowed burgundy-maroon interior
    if np.any(msock):
        m_ao = np.clip(0.28 * cavity_ao, 0.04, 0.34)
        rgba[msock, 0] = (0.48 * m_ao[msock]).astype(np.float32)
        rgba[msock, 1] = (0.16 * m_ao[msock]).astype(np.float32)
        rgba[msock, 2] = (0.18 * m_ao[msock]).astype(np.float32)

    return rgba


def build_commissure_corrective_deltas(
    v0: np.ndarray,
    anat: OralAnatomyData,
) -> dict[str, np.ndarray]:
    """Independent Left & Right 3D mouth-corner commissure volume/cushion correctives (Section 7)."""
    out: dict[str, np.ndarray] = {}
    for nm, side_sign, mask in (
        ("oralCommissureLeft", +1.0, anat.commissure_left_mask),
        ("oralCommissureRight", -1.0, anat.commissure_right_mask),
    ):
        d = np.zeros_like(v0, dtype=np.float32)
        # Cushion commissure smoothly forward (+Z) and slightly medially to close dark triangular corner gaps
        # while maintaining vermilion fold continuity into the modiolus/cheek!
        d[:, 2] = (0.0024 * mask).astype(np.float32)
        d[:, 0] = (-0.0012 * side_sign * mask).astype(np.float32)
        out[nm] = d
    return out


# ---------------------------------------------------------------------------
# 5 & 6. Arc-Length Lip Contact Solver + Multi-Structure Collision Solver
# ---------------------------------------------------------------------------

def measure_lip_separation_mm(v: np.ndarray, anat: OralAnatomyData) -> dict[str, float]:
    """Measure arc-length paired upper/lower lip separation along the curved occlusal line (Section 5 & 12)."""
    u_pts = v[anat.upper_inner_curve]
    l_pts = v[anat.lower_inner_curve]
    # Resample lower curve at exact normalized arc-length positions of upper curve!
    l_interp = np.stack([np.interp(anat.upper_curve_s, anat.lower_curve_s, l_pts[:, d]) for d in range(3)], axis=1)
    # Exclude extreme outermost 10% commissures which always meet
    mid = (anat.upper_curve_s >= 0.12) & (anat.upper_curve_s <= 0.88)
    sep_y = (u_pts[mid, 1] - l_interp[mid, 1]) * 1000.0
    sep_3d = np.linalg.norm((u_pts[mid] - l_interp[mid]) * 1000.0, axis=1)
    gap_y = np.maximum(0.0, sep_y)
    pen_y = np.maximum(0.0, -sep_y)
    return {
        "mean_gap_mm": round(float(gap_y.mean()), 4),
        "max_gap_mm": round(float(gap_y.max()), 4),
        "max_penetration_mm": round(float(pen_y.max()), 4),
        "mean_3d_sep_mm": round(float(sep_3d.mean()), 4),
    }


def solve_lip_contact_and_collisions(
    v0: np.ndarray,
    v_pose: np.ndarray,
    tris: np.ndarray,
    anat: OralAnatomyData,
    ga: csr_matrix,
    deg: np.ndarray,
    *,
    enforce_bilabial_closure: bool = False,
    enforce_labiodental_fv: bool = False,
    allow_interdental_th: bool = False,
) -> tuple[np.ndarray, dict[str, float]]:
    """Constrained arc-length lip-contact + 5-pair oral collision solver (Sections 5 & 6).

    Resolves:
    1. Upper lip <-> Lower lip (exact closure < 0.1 mm for M/B/P, zero interpenetration always!)
    2. Lips <-> Upper & Lower Teeth (smooth labial glide, or controlled lower-lip contact for F/V!)
    3. Tongue <-> Teeth (zero dental penetration; respects TH interdental posture)
    4. Tongue <-> Palate roof (alveolar/palatal contact without piercing palate)
    5. Inner Cheek (`mouth_sock` lateral walls) <-> Dental Arch
    """
    v = v_pose.copy()
    um = anat.upper_inner_curve
    lm = anat.lower_inner_curve
    u_s = anat.upper_curve_s
    l_s = anat.lower_curve_s

    # ---- Step 1: Arc-Length Paired Lip Contact & Anti-Crossing (Section 5) ----
    # Distribute mobility: 38% upper lip, 62% lower lip along the natural curved occlusal line!
    for _ in range(3):
        u_pts = v[um]
        l_pts = v[lm]
        l_at_u = np.stack([np.interp(u_s, l_s, l_pts[:, d]) for d in range(3)], axis=1)
        u_at_l = np.stack([np.interp(l_s, u_s, u_pts[:, d]) for d in range(3)], axis=1)

        # Fade smoothly to 0 at extreme commissure endpoints
        end_fade_u = np.sin(math.pi * np.clip(u_s, 0.0, 1.0)) ** 0.55
        end_fade_l = np.sin(math.pi * np.clip(l_s, 0.0, 1.0)) ** 0.55

        du = np.zeros_like(u_pts)
        dl = np.zeros_like(l_pts)

        if enforce_bilabial_closure:
            # Close ANY separation AND remove ANY overlap onto the natural curved meeting line (0.38/0.62 split)
            meet_u = 0.62 * u_pts + 0.38 * l_at_u
            meet_l = 0.62 * u_at_l + 0.38 * l_pts
            # Maintain exact occlusal Y & Z contact (target < 0.04 mm!)
            du[:, 1] = (meet_u[:, 1] - u_pts[:, 1]) * end_fade_u
            du[:, 2] = (meet_u[:, 2] - u_pts[:, 2]) * 0.45 * end_fade_u
            dl[:, 1] = (meet_l[:, 1] - l_pts[:, 1]) * end_fade_l
            dl[:, 2] = (meet_l[:, 2] - l_pts[:, 2]) * 0.45 * end_fade_l
        elif enforce_labiodental_fv:
            # True human F/V labiodental roll (Human Ref Panel 2!):
            # - Central lower lip (0.22..0.78) rolls INWARD (-Z by ~3 mm BEHIND the upper incisal cutting edges!)
            #   and UPWARD (+Y to softly kiss the bottom edge of upper incisors -> ZERO dark horizontal slit!).
            # - Lateral lower lip flanks close cleanly against upper lip -> 100% covers lower teeth!
            inc_y = float(v[anat.upper_teeth_mask, 1].min())
            inc_z = float(anat.upper_incisor_edge_m[2])
            central_l = np.exp(-0.5 * ((l_s - 0.5) / 0.25) ** 2)
            flank_l = np.clip(1.0 - central_l, 0.0, 1.0)
            target_ly = central_l * (inc_y + 0.00025) + flank_l * (0.62 * u_at_l[:, 1] + 0.38 * inc_y)
            target_lz = central_l * (inc_z - 0.0028) + flank_l * (0.50 * u_at_l[:, 2] + 0.50 * l_pts[:, 2])
            dl[:, 1] = (target_ly - l_pts[:, 1]) * end_fade_l
            dl[:, 2] = (target_lz - l_pts[:, 2]) * end_fade_l
            central_u = np.exp(-0.5 * ((u_s - 0.5) / 0.26) ** 2)
            flank_u = np.clip(1.0 - central_u, 0.0, 1.0)
            target_uy = central_u * u_pts[:, 1] + flank_u * (0.65 * u_pts[:, 1] + 0.35 * l_at_u[:, 1])
            du[:, 1] = (target_uy - u_pts[:, 1]) * end_fade_u
            pen_u = np.maximum(0.0, (l_at_u[:, 1] + 0.0001) - (u_pts[:, 1] + du[:, 1])) * end_fade_u
            du[:, 1] += 0.45 * pen_u
        else:
            # Non-bilabial pose: strictly prevent upper/lower lip interpenetration (u_y < l_y - 0.1 mm)
            pen_u = np.maximum(0.0, (l_at_u[:, 1] + 0.0001) - u_pts[:, 1]) * end_fade_u
            pen_l = np.maximum(0.0, l_pts[:, 1] - (u_at_l[:, 1] - 0.0001)) * end_fade_l
            du[:, 1] = 0.42 * pen_u
            dl[:, 1] = -0.58 * pen_l

        if np.any(np.abs(du) > 1e-7) or np.any(np.abs(dl) > 1e-7):
            # Propagate smoothly into upper & lower lip tissue preserving lip thickness!
            corr_u = np.zeros_like(v)
            corr_l = np.zeros_like(v)
            u_zone = np.flatnonzero(anat.upper_lip_mask > 0.05)
            l_zone = np.flatnonzero(anat.lower_lip_mask > 0.05)
            if len(u_zone):
                ni_u = np.argmin(np.abs(v[u_zone, 0:1] - u_pts[None, :, 0]), axis=1)
                corr_u[u_zone] = du[ni_u] * (anat.upper_lip_mask[u_zone] ** 0.75)[:, None]
                corr_u[um] = du
            if len(l_zone):
                ni_l = np.argmin(np.abs(v[l_zone, 0:1] - l_pts[None, :, 0]), axis=1)
                corr_l[l_zone] = dl[ni_l] * (anat.lower_lip_mask[l_zone] ** 0.75)[:, None]
                corr_l[lm] = dl
            for _s in range(3):
                sm_u = (ga @ corr_u) / deg[:, None]
                sm_l = (ga @ corr_l) / deg[:, None]
                corr_u = np.where((anat.upper_lip_mask > 0.05)[:, None], 0.55 * corr_u + 0.45 * sm_u, 0.0)
                corr_l = np.where((anat.lower_lip_mask > 0.05)[:, None], 0.55 * corr_l + 0.45 * sm_l, 0.0)
                if enforce_bilabial_closure:
                    corr_u[um] = du
                    corr_l[lm] = dl
                elif enforce_labiodental_fv:
                    corr_l[lm] = dl
            v += corr_u + corr_l

    # ---- Step 2: Exterior Lips <-> Teeth Collision + Smooth Labial Glide (Section 6) ----
    # CRITICAL FOR F/V: when `enforce_labiodental_fv=True`, check lower lip ONLY against LOWER teeth
    # (never shove the rolled-in lower lip back in front of the upper incisors!)
    teeth_ids = np.flatnonzero(anat.upper_teeth_mask | anat.lower_teeth_mask)
    teeth_pts = v[teeth_ids]
    teeth_tree = cKDTree(teeth_pts)
    lo_teeth_pts = v[anat.lower_teeth_mask]
    lo_teeth_tree = cKDTree(lo_teeth_pts)
    t_center = np.array([anat.mouth_center_m[0], float(teeth_pts[:, 1].mean()), float(teeth_pts[:, 2].min())], dtype=np.float64)

    # Check exterior labial skin only (inner mucosa/palate/mouth_sock naturally sits posterior to teeth)
    ext_lip_mask = ((anat.upper_lip_mask > 0.25) | (anat.lower_lip_mask > 0.25)) & (~anat.palate_mask) & (~anat.inner_cheek_mask) & (v0[:, 2] >= float(anat.upper_incisor_edge_m[2]) - 0.003)
    if enforce_labiodental_fv:
        # In F/V, upper lip checks all teeth; lower lip checks ONLY lower teeth so upper incisors overlap lower lip!
        ext_lip_mask &= (anat.upper_lip_mask >= anat.lower_lip_mask)
    lip_ids = np.flatnonzero(ext_lip_mask)
    lip_teeth_pen_before_mm = 0.0
    lip_teeth_pen_after_mm = 0.0
    if len(lip_ids):
        def _eval_lip_teeth_pen(v_arr: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
            d_lt, i_lt = teeth_tree.query(v_arr[lip_ids], k=1)
            nearest_t = teeth_pts[i_lt]
            rad_t = nearest_t - t_center[None, :]
            rad_t[:, 1] *= 0.20
            rad_t /= np.maximum(np.linalg.norm(rad_t, axis=1, keepdims=True), 1e-8)
            signed_lt = np.sum((v_arr[lip_ids] - nearest_t) * rad_t, axis=1)
            near_front = (d_lt < 0.005) & (v_arr[lip_ids, 2] > t_center[2] + 0.032)
            min_clear = 0.00018 if enforce_labiodental_fv else 0.00040
            pen_lt = np.maximum(0.0, min_clear - signed_lt) * near_front
            raw_pen_mm = float(np.maximum(0.0, -signed_lt[near_front]).max(initial=0.0) * 1000.0)
            return pen_lt, rad_t, raw_pen_mm

        pen_lt, rad_t, lip_teeth_pen_before_mm = _eval_lip_teeth_pen(v)
        for _lt_it in range(3):
            if float(pen_lt.max(initial=0.0)) <= 1e-6:
                break
            corr_lt = np.zeros_like(v)
            corr_lt[lip_ids] = rad_t * pen_lt[:, None]
            for _ in range(2):
                sm = (ga @ corr_lt) / deg[:, None]
                corr_lt = np.where((anat.orbicularis_mask > 0.06)[:, None], 0.65 * corr_lt + 0.35 * sm, 0.0)
            v += corr_lt
            pen_lt, rad_t, _ = _eval_lip_teeth_pen(v)
        if float(pen_lt.max(initial=0.0)) > 1e-6:
            v[lip_ids] += rad_t * pen_lt[:, None]
        _, _, lip_teeth_pen_after_mm = _eval_lip_teeth_pen(v)

    # ---- Step 3: Tongue <-> Teeth & Tongue <-> Hard Palate Collision (Section 6 & 8) ----
    t_ids = np.flatnonzero(anat.tongue_mask)
    up_t_pts = v[anat.upper_teeth_mask]
    lo_t_pts = v[anat.lower_teeth_mask]
    pal_pts = v[anat.palate_mask]
    tongue_pen_mm = 0.0
    if len(t_ids) and len(up_t_pts) and len(pal_pts):
        t_pts = v[t_ids].copy()
        pal_tree = cKDTree(pal_pts[:, [0, 2]])
        _, pi = pal_tree.query(t_pts[:, [0, 2]], k=1)
        ceil_y = pal_pts[pi, 1] - 0.0008
        over_pal = np.maximum(0.0, t_pts[:, 1] - ceil_y)
        tongue_pen_mm = max(tongue_pen_mm, float(over_pal.max(initial=0.0) * 1000.0))
        t_pts[:, 1] -= over_pal

        arch_z_max = float(anat.upper_incisor_edge_m[2]) + (0.0032 if allow_interdental_th else -0.0022)
        over_z = np.maximum(0.0, t_pts[:, 2] - arch_z_max)
        tongue_pen_mm = max(tongue_pen_mm, float(over_z.max(initial=0.0) * 1000.0))
        t_pts[:, 2] -= over_z

        arch_half_x = 0.0210 * (1.0 - 0.35 * np.clip((t_pts[:, 2] - (arch_z_max - 0.045)) / 0.045, 0.0, 1.0))
        dx_from_mid = t_pts[:, 0] - anat.mouth_center_m[0]
        over_x = np.maximum(0.0, np.abs(dx_from_mid) - arch_half_x)
        tongue_pen_mm = max(tongue_pen_mm, float(over_x.max(initial=0.0) * 1000.0))
        t_pts[:, 0] -= np.sign(dx_from_mid) * over_x

        lo_floor_y = float(np.percentile(lo_t_pts[:, 1], 10)) - 0.0015
        under_y = np.maximum(0.0, lo_floor_y - t_pts[:, 1])
        t_pts[:, 1] += under_y * 0.65
        v[t_ids] = t_pts

    # ---- Step 4: Inner Cheek (`mouth_sock` lateral walls) <-> Dental Arch Collision (iterative zero-pen!) ----
    ic_ids = np.flatnonzero(anat.inner_cheek_mask)
    cheek_pen_before_mm = 0.0
    cheek_pen_after_mm = 0.0
    if len(ic_ids):
        for _ic_it in range(6):
            ic_pts = v[ic_ids]
            d_ic, i_ic = teeth_tree.query(ic_pts, k=1)
            near_t = teeth_pts[i_ic]
            sgn_x = np.where(ic_pts[:, 0] >= anat.mouth_center_m[0], 1.0, -1.0)
            pen_ic = np.maximum(0.0, (np.abs(near_t[:, 0] - anat.mouth_center_m[0]) + 0.0014) - np.abs(ic_pts[:, 0] - anat.mouth_center_m[0])) * (d_ic < 0.008)
            p_max = float(pen_ic.max(initial=0.0) * 1000.0)
            if _ic_it == 0:
                cheek_pen_before_mm = p_max
            if p_max <= 1e-4:
                break
            v[ic_ids, 0] += sgn_x * (pen_ic + 0.0002) * (pen_ic > 0)
        d_ic2, i_ic2 = teeth_tree.query(v[ic_ids], k=1)
        near_t2 = teeth_pts[i_ic2]
        pen_ic2 = np.maximum(0.0, (np.abs(near_t2[:, 0] - anat.mouth_center_m[0]) + 0.0010) - np.abs(v[ic_ids, 0] - anat.mouth_center_m[0])) * (d_ic2 < 0.008)
        cheek_pen_after_mm = float(pen_ic2.max(initial=0.0) * 1000.0)

    # ---- Step 5: Smooth Lip Contour & Tangential Arc-Length Redistribution (BEFORE final collision locks!) ----
    # Relaxes lip-ring & commissure deltas smoothly so O/U/WQ/A/Smile+A stay round & plush (edge stretch <= 1.85!)
    lip_fair_w = np.clip(anat.orbicularis_mask * 0.80 + (anat.commissure_left_mask + anat.commissure_right_mask) * 0.72, 0.0, 0.92)
    lip_fair_w[anat.upper_teeth_mask | anat.lower_teeth_mask | anat.tongue_mask] = 0.0
    pin_fair = np.zeros(len(v), dtype=bool)
    if enforce_bilabial_closure:
        pin_fair[um] = True
        pin_fair[lm] = True
    elif enforce_labiodental_fv:
        pin_fair[lm] = True
    for _ in range(10):
        d_cur = v - v0
        d_nb = (ga @ d_cur) / deg[:, None]
        w_f = np.where(pin_fair, 0.0, 0.42 * lip_fair_w)
        v = v0 + d_cur * (1.0 - w_f[:, None]) + d_nb * w_f[:, None]

    # Extra gentle mesh-surface smoothing strictly on the lower-lip midline cushion when pursed (eliminates WQ/Frown+O midline notch!)
    if (not enforce_bilabial_closure) and (not enforce_labiodental_fv):
        mid_lo = (
            (anat.lower_lip_mask > 0.35)
            & (np.abs(v0[:, 0] - anat.mouth_center_m[0]) < 0.009)
            & (v0[:, 2] > anat.mouth_center_m[2] - 0.008)
        )
        # Check if mouth width narrowed (pursed pose like O/U/WQ/Frown+O)
        cur_w = float(v[anat.commissure_left_vid, 0] - v[anat.commissure_right_vid, 0])
        if cur_w < anat.mouth_width_m * 0.96 and np.any(mid_lo):
            w_ml = np.where(mid_lo, 0.45 * np.exp(-0.5 * ((v0[:, 0] - anat.mouth_center_m[0]) / 0.006) ** 2), 0.0)
            for _ in range(6):
                v_nb = (ga @ v) / deg[:, None]
                v = v + w_ml[:, None] * (v_nb - v)

    # Final strict zero-penetration pass for BOTH exterior lips <-> teeth AND inner cheek <-> teeth!
    if len(lip_ids):
        pen_lt, rad_t, _ = _eval_lip_teeth_pen(v)
        if float(pen_lt.max(initial=0.0)) > 1e-6:
            v[lip_ids] += rad_t * pen_lt[:, None]
        _, _, lip_teeth_pen_after_mm = _eval_lip_teeth_pen(v)

    if len(ic_ids):
        for _ic_f in range(14):
            ic_pts = v[ic_ids]
            d_ic, i_ic = teeth_tree.query(ic_pts, k=1)
            near_t = teeth_pts[i_ic]
            sgn_x = np.where(ic_pts[:, 0] >= anat.mouth_center_m[0], 1.0, -1.0)
            pen_ic = np.maximum(0.0, (np.abs(near_t[:, 0] - anat.mouth_center_m[0]) + 0.0014) - np.abs(ic_pts[:, 0] - anat.mouth_center_m[0])) * (d_ic < 0.008)
            if float(pen_ic.max(initial=0.0)) <= 1e-6:
                break
            v[ic_ids, 0] += sgn_x * (pen_ic + 0.0003) * (pen_ic > 0)
        d_ic2, i_ic2 = teeth_tree.query(v[ic_ids], k=1)
        near_t2 = teeth_pts[i_ic2]
        pen_ic2 = np.maximum(0.0, (np.abs(near_t2[:, 0] - anat.mouth_center_m[0]) + 0.0010) - np.abs(v[ic_ids, 0] - anat.mouth_center_m[0])) * (d_ic2 < 0.008)
        cheek_pen_after_mm = float(pen_ic2.max(initial=0.0) * 1000.0)

    # Re-measure residual metrics AFTER resolution!
    lip_m = measure_lip_separation_mm(v, anat)
    if enforce_labiodental_fv:
        inc_y = float(v[anat.upper_teeth_mask, 1].min())
        mid_l = (anat.lower_curve_s >= 0.35) & (anat.lower_curve_s <= 0.65)
        fv_inc_gap = float(np.maximum(0.0, inc_y - v[lm[mid_l], 1]).mean() * 1000.0)
        lip_m["labiodental_incisor_gap_mm"] = round(fv_inc_gap, 4)

    if len(t_ids) and len(pal_pts):
        t_chk = v[t_ids]
        pal_tree = cKDTree(pal_pts[:, [0, 2]])
        _, pi = pal_tree.query(t_chk[:, [0, 2]], k=1)
        res_t_pen = float(np.maximum(0.0, t_chk[:, 1] - (pal_pts[pi, 1] - 0.0005)).max(initial=0.0) * 1000.0)
    else:
        res_t_pen = 0.0

    return v, {
        **lip_m,
        "lip_teeth_pen_before_mm": round(lip_teeth_pen_before_mm, 4),
        "lip_teeth_pen_after_mm": round(lip_teeth_pen_after_mm, 4),
        "tongue_pen_before_mm": round(tongue_pen_mm, 4),
        "tongue_pen_after_mm": round(res_t_pen, 4),
        "cheek_teeth_pen_before_mm": round(cheek_pen_before_mm, 4),
        "cheek_teeth_pen_after_mm": round(cheek_pen_after_mm, 4),
    }


# ---------------------------------------------------------------------------
# 4. 15-Viseme Library Construction (Native GNM + TMJ + Orbicularis + Tongue + Contact)
# ---------------------------------------------------------------------------

# Recipe per viseme calibrated 1-to-1 against human speech macro photography!
_VISEME_RECIPES: dict[str, dict[str, Any]] = {
    "sil": dict(jaw=0.0, fwd=0.0, orb={}, tongue={}, bilabial=True),
    "MBP": dict(jaw=0.0, fwd=0.0, orb=dict(compress=0.95, roll_in=0.72), tongue={}, bilabial=True),
    "FV": dict(jaw=0.03, fwd=-0.06, orb=dict(lower_tuck=1.0, elevate_up=0.22, stretch=0.04), tongue={}, fv=True),
    "TH": dict(jaw=0.17, fwd=0.04, orb=dict(elevate_up=0.22, depress_lo=0.18, stretch=0.12), tongue=dict(oralTongueProtrude=1.08, oralTongueTipUp=0.42), th=True),
    "TDNL": dict(jaw=0.24, fwd=0.0, orb=dict(elevate_up=0.22, depress_lo=0.20, stretch=0.16), tongue=dict(oralTongueTipUp=0.92)),
    "KG": dict(jaw=0.28, fwd=-0.04, orb=dict(elevate_up=0.16, depress_lo=0.16), tongue=dict(oralTongueBodyUp=0.85, oralTongueRetract=0.65)),
    "SZ": dict(jaw=0.11, fwd=0.08, orb=dict(stretch=0.40, elevate_up=0.30, depress_lo=0.26), tongue=dict(oralTongueTipUp=0.35, oralTongueRetract=0.35)),
    "SHCHJ": dict(jaw=0.22, fwd=0.10, orb=dict(funnel=0.95, purse=0.28, protrude=0.62, elevate_up=0.14), tongue=dict(oralTongueBodyUp=0.40, oralTongueRetract=0.45)),
    "R": dict(jaw=0.24, fwd=0.06, orb=dict(purse=0.36, funnel=0.42, protrude=0.38), tongue=dict(oralTongueRetract=0.90, oralTongueTipUp=0.22)),
    "A": dict(jaw=0.50, fwd=0.0, orb=dict(elevate_up=0.20, depress_lo=0.22, stretch=0.05), tongue=dict(oralTongueRetract=0.95)),
    "E": dict(jaw=0.32, fwd=0.0, orb=dict(stretch=0.50, elevate_up=0.24, depress_lo=0.18), tongue=dict(oralTongueRetract=0.72, oralTongueBodyUp=0.25)),
    "I": dict(jaw=0.18, fwd=0.03, orb=dict(stretch=0.74, elevate_up=0.30, depress_lo=0.20), tongue=dict(oralTongueRetract=0.55, oralTongueBodyUp=0.45)),
    "O": dict(jaw=0.36, fwd=0.08, orb=dict(funnel=0.90, purse=0.72, protrude=0.72), tongue=dict(oralTongueRetract=0.95)),
    "U": dict(jaw=0.24, fwd=0.10, orb=dict(purse=0.95, funnel=0.55, protrude=0.86), tongue=dict(oralTongueRetract=0.95)),
    "WQ": dict(jaw=0.20, fwd=0.12, orb=dict(purse=0.98, funnel=0.62, protrude=0.92), tongue=dict(oralTongueRetract=0.95)),
}


def build_oral_speech_system(
    vertices_m: np.ndarray,
    head_npz: Path | None = None,
) -> dict[str, Any]:
    """Build the complete oral anatomy, TMJ jaw, 6-DOF tongue, commissure, and 15-viseme
    articulation system directly on a fitted native GNM character mesh."""
    with np.load(Path(head_npz or HEAD), allow_pickle=False) as ref:
        tris = ref["triangles"].astype(np.int32)
        gnames = ref["vertex_group_names"].tolist()
        vg = {n: ref["vertex_groups"][i] > 0.5 for i, n in enumerate(gnames)}

    v0 = np.asarray(vertices_m, dtype=np.float64)
    anat = audit_and_extract_oral_anatomy(v0, head_npz=head_npz)
    skin_tris = tris[vg["skin"][tris].all(1)]
    _, ga, deg = _build_skin_graph(v0, skin_tris)

    # 1. Jaw controls (4)
    jaw_deltas: dict[str, np.ndarray] = {
        "oralJawOpen": evaluate_jaw_delta(v0, anat, jaw_open=1.0).astype(np.float32),
        "oralJawForward": evaluate_jaw_delta(v0, anat, jaw_forward=1.0).astype(np.float32),
        "oralJawLeft": evaluate_jaw_delta(v0, anat, jaw_lateral=1.0).astype(np.float32),
        "oralJawRight": evaluate_jaw_delta(v0, anat, jaw_lateral=-1.0).astype(np.float32),
    }

    # 2. Tongue controls (6) — collision-clamped cleanly against dental arch & palate!
    raw_tongue = build_tongue_control_deltas(v0, anat)
    tongue_deltas: dict[str, np.ndarray] = {}
    for tname, td in raw_tongue.items():
        vt, _ = solve_lip_contact_and_collisions(
            v0, v0 + td, tris, anat, ga, deg, allow_interdental_th=(tname == "oralTongueProtrude")
        )
        # Keep tongue morph strictly on tongue vertices
        d_clean = np.zeros_like(v0, dtype=np.float32)
        d_clean[anat.tongue_mask] = (vt[anat.tongue_mask] - v0[anat.tongue_mask]).astype(np.float32)
        tongue_deltas[tname] = d_clean

    # 3. Independent L/R Commissure correctives (2)
    comm_deltas = build_commissure_corrective_deltas(v0, anat)

    # 4. 15-Class Viseme Library (each collision-solved & lip-contact-verified!)
    viseme_deltas: dict[str, np.ndarray] = {}
    viseme_metrics: dict[str, dict[str, float]] = {}

    for vname in VISEME_NAMES:
        rec = _VISEME_RECIPES[vname]
        d_jaw = evaluate_jaw_delta(v0, anat, jaw_open=rec["jaw"], jaw_forward=rec["fwd"])
        d_orb = evaluate_orbicularis_oris_delta(v0, anat, **rec["orb"])
        d_tng = np.zeros_like(v0)
        for tk, tw in rec["tongue"].items():
            d_tng += tw * tongue_deltas[tk]
        # Activate subtle commissure cushion automatically on wide vowels & stretches
        c_act = 0.45 * rec["jaw"] + 0.35 * rec["orb"].get("stretch", 0.0)
        d_comm = c_act * (comm_deltas["oralCommissureLeft"] + comm_deltas["oralCommissureRight"])

        v_raw = v0 + d_jaw + d_orb + d_tng + d_comm
        v_clean, met = solve_lip_contact_and_collisions(
            v0,
            v_raw,
            tris,
            anat,
            ga,
            deg,
            enforce_bilabial_closure=bool(rec.get("bilabial", False)),
            enforce_labiodental_fv=bool(rec.get("fv", False)),
            allow_interdental_th=bool(rec.get("th", False)),
        )
        # Measure dental exposure (vertical distance between upper inner lip and upper incisal edge)
        up_lip_y = float(v_clean[anat.upper_inner_curve[len(anat.upper_inner_curve) // 2], 1])
        lo_lip_y = float(v_clean[anat.lower_inner_curve[len(anat.lower_inner_curve) // 2], 1])
        inc_y = float(v_clean[anat.upper_teeth_mask, 1].min())
        upper_teeth_show_mm = max(0.0, (up_lip_y - max(lo_lip_y, inc_y)) * 1000.0)

        # Measure true lip surface edge-length distortion (excluding degenerate <0.5mm cross-fissure corner stitches)
        lip_only = (vg["upper_lip"] | vg["lower_lip"]) & (~vg["mouth_sock"])
        lip_tri_m = lip_only[tris].all(1)
        lt = tris[lip_tri_m]
        edges_l = np.concatenate([lt[:, [0, 1]], lt[:, [1, 2]], lt[:, [2, 0]]], axis=0)
        same_lip = (vg["upper_lip"][edges_l[:, 0]] & vg["upper_lip"][edges_l[:, 1]]) | (
            vg["lower_lip"][edges_l[:, 0]] & vg["lower_lip"][edges_l[:, 1]]
        )
        e0_all = np.linalg.norm(v0[edges_l[:, 0]] - v0[edges_l[:, 1]], axis=1)
        valid_e = same_lip & (e0_all >= 0.0006)
        e0 = e0_all[valid_e]
        e1 = np.linalg.norm(v_clean[edges_l[valid_e, 0]] - v_clean[edges_l[valid_e, 1]], axis=1)
        est = e1 / np.maximum(e0, 1e-8)

        delta_v = (v_clean - v0).astype(np.float32)
        # Keep upper teeth strictly immobile (0.000 mm skull lock!)
        delta_v[anat.upper_teeth_mask] = 0.0
        delta_v[np.linalg.norm(delta_v, axis=1) < 1e-5] = 0.0
        viseme_deltas[vname] = delta_v
        viseme_metrics[vname] = {
            **met,
            "upper_teeth_exposure_mm": round(upper_teeth_show_mm, 2),
            "lip_edge_stretch_min": round(float(est.min()), 3),
            "lip_edge_stretch_p95": round(float(np.percentile(est, 95)), 3),
            "lip_edge_stretch_max": round(float(est.max()), 3),
            "max_disp_mm": round(float(np.linalg.norm(delta_v, axis=1).max() * 1000.0), 2),
        }

    # Combine all exportable oral morph deltas (26 shapes total: 4 jaw + 6 tongue + 2 commissure + 14 non-sil visemes)
    all_oral_deltas: dict[str, np.ndarray] = {}
    all_oral_deltas.update(jaw_deltas)
    all_oral_deltas.update(tongue_deltas)
    all_oral_deltas.update(comm_deltas)
    for vname in VISEME_NAMES:
        if vname != "sil":
            all_oral_deltas[f"viseme_{vname}"] = viseme_deltas[vname]

    return {
        "anatomy": anat,
        "audit": anat.audit_report,
        "jaw_deltas_m": jaw_deltas,
        "tongue_deltas_m": tongue_deltas,
        "commissure_deltas_m": comm_deltas,
        "viseme_deltas_m": viseme_deltas,
        "oral_morph_deltas_m": all_oral_deltas,
        "oral_morph_names": list(ORAL_MORPH_NAMES),
        "viseme_metrics": viseme_metrics,
        "materials": ORAL_MATERIAL_SPECS,
    }


# ---------------------------------------------------------------------------
# 10. Context-Dependent Coarticulation & Emotion-Speech Conflict Resolution
# ---------------------------------------------------------------------------

# Dominance, default duration (s), and rounding flag per viseme class
_VISEME_COART_PROPS: dict[str, dict[str, Any]] = {
    "sil": {"dur": 0.14, "dom": 0.50, "round": False, "closure": False},
    "MBP": {"dur": 0.085, "dom": 1.00, "round": False, "closure": True},   # Mandatory complete bilabial closure!
    "FV": {"dur": 0.095, "dom": 0.92, "round": False, "closure": False},
    "TH": {"dur": 0.095, "dom": 0.88, "round": False, "closure": False},
    "TDNL": {"dur": 0.075, "dom": 0.65, "round": False, "closure": False},
    "KG": {"dur": 0.080, "dom": 0.58, "round": False, "closure": False},
    "SZ": {"dur": 0.100, "dom": 0.76, "round": False, "closure": False},
    "SHCHJ": {"dur": 0.110, "dom": 0.86, "round": True, "closure": False},
    "R": {"dur": 0.090, "dom": 0.72, "round": True, "closure": False},
    "A": {"dur": 0.135, "dom": 0.85, "round": False, "closure": False},
    "E": {"dur": 0.120, "dom": 0.78, "round": False, "closure": False},
    "I": {"dur": 0.115, "dom": 0.82, "round": False, "closure": False},
    "O": {"dur": 0.140, "dom": 0.90, "round": True, "closure": False},
    "U": {"dur": 0.135, "dom": 0.94, "round": True, "closure": False},
    "WQ": {"dur": 0.105, "dom": 0.96, "round": True, "closure": False},
}


def evaluate_coarticulated_sequence(
    events: list[tuple[str, float, float]],  # [(viseme_name, start_s, duration_s), ...]
    time_s: float,
) -> dict[str, float]:
    """Evaluate context-dependent coarticulated viseme weights at `time_s` (Section 10).

    Features:
    - Context-dependent dominance envelopes (non-uniform amplitude & overlap)
    - Anticipatory lip rounding: O/U/WQ/SHCHJ begin pre-rounding lips ~95 ms early during non-blocking consonants
    - Strict bilabial closure preservation: M/B/P suppresses conflicting open vowels at its apex!
    """
    weights: dict[str, float] = {v: 0.0 for v in VISEME_NAMES}
    if not events:
        weights["sil"] = 1.0
        return weights

    for idx, (vname, t0, dur) in enumerate(events):
        if vname not in _VISEME_COART_PROPS:
            continue
        props = _VISEME_COART_PROPS[vname]
        t_mid = t0 + 0.5 * dur
        # Asymmetric coarticulation window: rounded vowels anticipate earlier!
        lead = (0.115 if props["round"] else 0.055) + 0.35 * dur
        trail = (0.075 if props["round"] else 0.045) + 0.35 * dur
        dt = time_s - t_mid
        if -lead <= dt <= trail:
            span = lead if dt < 0 else trail
            u = 1.0 - abs(dt) / max(span, 1e-4)
            # Smooth raised-cosine dominance bell
            env = 0.5 * (1.0 - math.cos(math.pi * max(0.0, min(1.0, u))))
            # Bilabial closure sharpens peak so M/B/P hits full 1.0 contact cleanly!
            if props["closure"]:
                env = min(1.0, env ** 0.72 * 1.15)
            weights[vname] = max(weights[vname], float(env))

    # Mandatory bilabial closure constraint: when M/B/P is near apex (> 0.6), suppress conflicting jaw-opening vowels!
    mbp_w = weights["MBP"]
    if mbp_w > 0.35:
        suppress = max(0.0, 1.0 - 1.25 * (mbp_w - 0.20))
        for open_v in ("A", "E", "I", "O", "U", "TH", "TDNL", "KG", "SZ", "SHCHJ", "R"):
            weights[open_v] *= suppress

    # Normalize gently if multiple non-closure vowels sum > 1.05 (prevents over-additive rubber mouth!)
    non_sil_sum = sum(weights[v] for v in VISEME_NAMES if v != "sil")
    if non_sil_sum > 1.08:
        sc = 1.08 / non_sil_sum
        for v in VISEME_NAMES:
            if v != "sil":
                weights[v] *= sc
    weights["sil"] = max(0.0, 1.0 - min(1.0, non_sil_sum))
    return weights


def resolve_speech_and_emotion(
    v0: np.ndarray,
    oral_sys: dict[str, Any],
    viseme_weights: dict[str, float],
    emotion_delta_m: np.ndarray | None = None,
    head_npz: Path | None = None,
    *,
    enforce_contact: bool = True,
) -> tuple[np.ndarray, dict[str, float]]:
    """Combine active speech visemes with any GNM facial emotion (smile, frown, laugh, smirk)
    using anatomical constraints rather than naive additive vector summation (Section 10 & 12)."""
    anat: OralAnatomyData = oral_sys["anatomy"]
    v_speech = v0.copy()
    for vname, w in viseme_weights.items():
        if vname != "sil" and abs(w) > 1e-5:
            v_speech += w * oral_sys["viseme_deltas_m"][vname]

    # Gate conflicting lower-lip/mouth-aperture emotion displacement during mandatory bilabial closure (M/B/P)
    # or labiodental contact (F/V) while keeping 100% of upper-face/cheek/eye/brow emotion intact!
    if emotion_delta_m is not None:
        emo = np.asarray(emotion_delta_m, dtype=np.float64).copy()
        mbp_w = float(viseme_weights.get("MBP", 0.0))
        fv_w = float(viseme_weights.get("FV", 0.0))
        lip_lock = max(mbp_w, 0.85 * fv_w)
        if lip_lock > 0.05:
            # Attenuate conflicting vertical/anterior emotion on lip margins proportional to speech closure lock,
            # while keeping cheek squint, nasolabial folds, eyebrows, and lateral smile corners alive!
            gate = 1.0 - 0.82 * lip_lock * (anat.orbicularis_mask ** 1.1)
            emo *= gate[:, None]
            # Keep mandibular teeth controlled cleanly by speech jaw during bilabial closure
            emo[anat.lower_teeth_mask] *= (1.0 - 0.85 * lip_lock)
        v_comb = v_speech + emo
    else:
        v_comb = v_speech

    if not enforce_contact:
        return v_comb, measure_lip_separation_mm(v_comb, anat)

    with np.load(Path(head_npz or HEAD), allow_pickle=False) as ref:
        tris = ref["triangles"].astype(np.int32)
        gnames = ref["vertex_group_names"].tolist()
        skin = ref["vertex_groups"][gnames.index("skin")] > 0.5
    _, ga, deg = _build_skin_graph(v0, tris[skin[tris].all(1)])

    is_mbp = float(viseme_weights.get("MBP", 0.0)) >= 0.72
    is_fv = float(viseme_weights.get("FV", 0.0)) >= 0.65
    is_th = float(viseme_weights.get("TH", 0.0)) >= 0.50
    return solve_lip_contact_and_collisions(
        v0,
        v_comb,
        tris,
        anat,
        ga,
        deg,
        enforce_bilabial_closure=is_mbp,
        enforce_labiodental_fv=is_fv,
        allow_interdental_th=is_th,
    )
