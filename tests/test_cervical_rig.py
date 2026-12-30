"""Automated Cervical Anatomy, Geodesic Skinning, DQS/LBS Hybrid, SCM/Trapezius/Submandibular
Soft-Tissue Deformation, Pose Stress Grid, and GLB Export Tests (Sections 1-16)."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine import cervical_rig, rig, rig_delivery  # noqa: E402
from engine.runtime import BODY, HEAD  # noqa: E402


class TestCervicalAnatomyAndRigging(unittest.TestCase):
    """Verify cervical pivots, geodesic weights, DQS volume preservation, SCM, limits, and GLB export."""

    @classmethod
    def setUpClass(cls):
        with np.load(HEAD, allow_pickle=False) as d:
            cls.v_head = d["template_vertex_positions"].astype(np.float64)
            cls.t_head = d["triangles"].astype(np.int32)
            cls.g_head = {n: d["vertex_groups"][i] > 0.5 for i, n in enumerate(d["vertex_group_names"].tolist())}
            cls.jn_head = d["joint_names"].tolist()
            cls.jp_head = d["template_joint_positions"].astype(np.float64)
            cls.w_head = d["skinning_weights"].astype(np.float64)
            cls.eb_head = d["expression_basis"].astype(np.float64)
        cls.csys_head = cervical_rig.build_cervical_rig_system(
            cls.v_head, cls.t_head, cls.g_head, cls.jn_head, cls.jp_head, cls.w_head, "face"
        )

    def test_anatomical_pivots_and_geodesic_weight_invariants(self):
        anat = self.csys_head["anatomy"]
        skin = self.csys_head["skin_weights"]
        # 1. C0-C1/C1-C2 pivot sits anatomically between mastoids/ears (> 225 mm, NOT down at 209.9 mm under jaw!)
        self.assertGreater(anat.c1_pivot_m[1] * 1000.0, 225.0)
        self.assertLess(anat.c1_pivot_m[2] * 1000.0, 16.0)
        # 2. Exact weight normalization (sum = 1.0) and <= 4 non-zero weights on face
        self.assertTrue(np.allclose(skin.sum(axis=0), 1.0, atol=1e-5))
        self.assertLessEqual(int((skin > 1e-5).sum(axis=0).max()), 4)
        # 3. Rigid skull/face/jaw & stable shoulders invariants
        skull_skin = anat.rigid_skull_mask & self.g_head["skin"]
        self.assertTrue(np.allclose(skin[anat.head_joint_idx, skull_skin], 1.0, atol=1e-5))
        self.assertTrue(np.allclose(skin[anat.head_joint_idx, anat.stable_shoulder_mask], 0.0, atol=1e-5))

    def test_stress_grid_beats_lbs_candy_wrapper_and_preserves_face_and_shoulders(self):
        """Test 0, +-15, +-30, +-45, +-60, +-75 deg yaw + flexion + extension + lateral + combined poses."""
        anat = self.csys_head["anatomy"]
        poses = [
            (0, 0, 0),
            (0, 15, 0), (0, -15, 0),
            (0, 30, 0), (0, -30, 0),
            (0, 45, 0), (0, -45, 0),
            (0, 60, 0), (0, -60, 0),
            (0, 75, 0), (0, -75, 0),
            (50, 0, 0), (-55, 0, 0),
            (0, 0, 38), (0, 0, -38),
            (38, 50, 0), (-40, -50, 0), (0, 48, 28),
        ]
        for p, y, r in poses:
            vd = cervical_rig.evaluate_cervical_pose(self.v_head, self.csys_head, self.jp_head, p, y, r)
            if p == 0 and y == 0 and r == 0:
                # Neutral mesh MUST remain strictly unchanged!
                self.assertTrue(np.allclose(vd, self.v_head, atol=1e-6))
                continue
            qw, tw = cervical_rig.solve_cervical_fk(
                anat, self.jp_head, self.csys_head["helper_pivots_m"], p, y, r, num_base_joints=4
            )
            m = cervical_rig.measure_cervical_pose_quality(
                self.v_head, vd, self.t_head, anat, qw[anat.head_joint_idx], tw[anat.head_joint_idx]
            )
            # Zero unintended facial deformation & zero shoulder drag!
            self.assertLess(m["facial_rigidity_error_mm"], 0.01, f"Pose {(p,y,r)} distorted face: {m}")
            self.assertLess(m["shoulder_drag_mm"], 0.01, f"Pose {(p,y,r)} dragged shoulders: {m}")
            # Cross-sectional neck area stays healthy (native baseline collapsed -24.8% at 75 deg!)
            self.assertGreater(m["min_slice_area_pct"], -8.0, f"Pose {(p,y,r)} collapsed neck area: {m}")

    def test_contralateral_scm_activation_and_anatomical_limits(self):
        anat = self.csys_head["anatomy"]
        # Left rotation (+65 yaw) activates CONTRALATERAL RIGHT SCM outward prominence cleanly over left SCM!
        d_yl = self.csys_head["corrective_deltas_m"]["cervicalYawLeft"]
        n0 = cervical_rig._vertex_normals(self.v_head, self.t_head)
        r_scm_idx = anat.scm_right_mask > 0.5
        l_scm_idx = anat.scm_left_mask > 0.5
        r_out = float(np.sum(d_yl[r_scm_idx] * n0[r_scm_idx], axis=1).mean())
        l_out = float(np.sum(d_yl[l_scm_idx] * n0[l_scm_idx], axis=1).mean())
        self.assertGreater(r_out, l_out + 0.00015, f"Right SCM should bulge outward on left yaw: R={r_out*1000:.2f}mm vs L={l_out*1000:.2f}mm")

        # Anatomical limits clamp extreme arbitrary angles (Section 11)
        p, y, r = cervical_rig.clamp_cervical_angles(120.0, 160.0, 90.0)
        self.assertLessEqual(abs(y), 75.01)
        self.assertLessEqual(p, 55.01)
        self.assertLessEqual(abs(r), 40.01)
        # RBF weights vanish strictly at neutral!
        w0 = cervical_rig.evaluate_cervical_rbf_weights(0.0, 0.0, 0.0)
        self.assertTrue(np.allclose(w0, 0.0))

    def test_body_mode_generalization_and_facial_expression_compatibility(self):
        # Verify full-body (37,105 verts, 88+3=91 deform joints) builds & evaluates cleanly!
        with np.load(BODY, allow_pickle=False) as db:
            vb = db["template_vertex_positions"].astype(np.float64)
            tb = db["triangles"].astype(np.int32)
            gb = {n: db["vertex_groups"][i] > 0.5 for i, n in enumerate(db["vertex_group_names"].tolist())}
            jnb = db["joint_names"].tolist()
            jpb = db["template_joint_positions"].astype(np.float64)
            wb = db["deformation_rig/skinning_weights"].astype(np.float64)
        csys_b = cervical_rig.build_cervical_rig_system(vb, tb, gb, jnb, jpb, wb, "body")
        self.assertEqual(csys_b["skin_weights"].shape, (91, 37105))
        vb_rot = cervical_rig.evaluate_cervical_pose(vb, csys_b, jpb, 0.0, 60.0, 0.0)
        self.assertTrue(np.isfinite(vb_rot).all())

        # Facial expression compatibility: smile + jaw open + head rotation 60 deg!
        pdata = json.loads((ROOT / "presets" / "expressions.json").read_text("utf-8"))
        smile_w = next(p["weights"] for p in pdata["presets"] if p["id"] == "smile")
        expr_d = np.tensordot(np.asarray(smile_w, dtype=np.float64), self.eb_head, axes=(0, 0))
        v_combo = cervical_rig.evaluate_cervical_pose(
            self.v_head, self.csys_head, self.jp_head, 20.0, 55.0, 0.0, expression_delta_m=expr_d
        )
        self.assertTrue(np.isfinite(v_combo).all())

    def test_rigged_glb_export_preserves_cervical_helpers_and_portable_morphs(self):
        import os
        env = os.environ.get("TENSORA_TEST_FACE_GLB")
        src_glb = Path(env) if env and Path(env).is_file() else None
        if src_glb is None and (ROOT / "jobs").is_dir():
            for d in sorted((ROOT / "jobs").iterdir()):
                glb = d / "model.glb"
                st = d / "state.json"
                if d.is_dir() and glb.is_file() and st.is_file():
                    try:
                        info = json.loads(st.read_text("utf-8"))
                    except (OSError, ValueError):
                        continue
                    if info.get("mode") == "face" and info.get("status") == "done" and not info.get("eyeRefined"):
                        src_glb = glb
                        break
        if src_glb is None:
            self.skipTest("Set TENSORA_TEST_FACE_GLB or generate a Studio face job to run this test")
        with tempfile.TemporaryDirectory() as td:
            out_glb = Path(td) / "cervical_rig.glb"
            rig.build(src_glb, out_glb, "face", include_cervical_morphs=True)
            with out_glb.open("rb") as fp:
                doc, origin = rig_delivery.read_header(fp)
                gnm = doc["extras"]["gnm"]
                self.assertIn("cervical", gnm)
                # 4 control joints + 3 cervical helper joints = 7 joints!
                self.assertEqual(len(doc["skins"][0]["joints"]), 7)
                tnames = doc["meshes"][0]["extras"]["targetNames"]
                self.assertEqual(len(tnames), 636 + 12)
                self.assertIn("cervicalYawLeft", tnames)
                self.assertIn("cervicalYawRightFlex", tnames)
                # Portable GLB round-trip survives stripping private Studio buffers!
                p_bytes = b"".join(rig_delivery.portable_chunks(fp, copy.deepcopy(doc), origin, None))
                jlen = struct.unpack_from("<I", p_bytes, 12)[0]
                pdoc = json.loads(p_bytes[20 : 20 + jlen])
                self.assertEqual(len(pdoc["skins"][0]["joints"]), 7)
                self.assertEqual(len(pdoc["meshes"][0]["extras"]["targetNames"]), 636 + 12)


if __name__ == "__main__":
    unittest.main()

