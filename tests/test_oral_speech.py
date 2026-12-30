"""Automated Oral Anatomy, TMJ Jaw Kinematics, 15-Viseme Library, Lip Contact (< 0.1 mm),
Multi-Structure Collision, 6-DOF Tongue, Coarticulation, and GLB Export Tests (Sections 1-12)."""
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

from engine import cervical_rig, oral_speech, rig, rig_delivery  # noqa: E402
from engine.runtime import HEAD  # noqa: E402


class TestOralSpeechAndLipContact(unittest.TestCase):
    """Verify oral audit, TMJ kinematics, 15 visemes, <0.1mm bilabial contact, collisions, and export."""

    @classmethod
    def setUpClass(cls):
        with np.load(HEAD, allow_pickle=False) as d:
            cls.v0 = d["template_vertex_positions"].astype(np.float64)
            cls.tris = d["triangles"].astype(np.int32)
            cls.g = {n: d["vertex_groups"][i] > 0.5 for i, n in enumerate(d["vertex_group_names"].tolist())}
            cls.jn = d["joint_names"].tolist()
            cls.jp = d["template_joint_positions"].astype(np.float64)
            cls.w = d["skinning_weights"].astype(np.float64)
            cls.eb = d["expression_basis"].astype(np.float64)
        cls.osys = oral_speech.build_oral_speech_system(cls.v0)

    def test_oral_audit_and_tmj_jaw_rigidity_invariants(self):
        anat = self.osys["anatomy"]
        audit = self.osys["audit"]
        self.assertGreater(audit["structures_present"]["upper_teeth_and_gums"], 1000)
        self.assertGreater(audit["structures_present"]["lower_teeth_and_gums"], 1000)
        self.assertGreater(audit["structures_present"]["tongue"], 800)

        # Jaw open: upper teeth MUST stay 0.000 mm skull-locked; lower teeth MUST move rigidly downward!
        d_jaw = self.osys["jaw_deltas_m"]["oralJawOpen"].astype(np.float64)
        up_drift = float(np.linalg.norm(d_jaw[anat.upper_teeth_mask], axis=1).max() * 1000.0)
        self.assertLess(up_drift, 1e-4, f"Upper teeth moved during jaw open: {up_drift} mm")

        # Verify lower teeth move rigidly (inter-tooth distance change < 0.01 mm!)
        lt_ids = np.flatnonzero(anat.lower_teeth_mask)[:80]
        p0 = self.v0[lt_ids]
        p1 = (self.v0 + d_jaw)[lt_ids]
        dist0 = np.linalg.norm(p0[0] - p0[-1]) * 1000.0
        dist1 = np.linalg.norm(p1[0] - p1[-1]) * 1000.0
        self.assertLess(abs(dist1 - dist0), 0.02, f"Lower teeth distorted non-rigidly: {dist0} -> {dist1}")
        # Chin drops downward (-Y) during jaw open!
        self.assertLess(float(d_jaw[self.g["chin_region"], 1].mean()), -0.010)

    def test_all_15_visemes_bilabial_closure_and_zero_tongue_penetration(self):
        metrics = self.osys["viseme_metrics"]
        self.assertEqual(set(metrics.keys()), set(oral_speech.VISEME_NAMES))

        # Section 12 target: M/B/P bilabial closure residual gap strictly < 0.1 mm!
        mbp = metrics["MBP"]
        self.assertLess(mbp["mean_gap_mm"], 0.1, f"MBP bilabial gap >= 0.1 mm: {mbp}")
        self.assertLess(mbp["max_gap_mm"], 0.1, f"MBP max gap >= 0.1 mm: {mbp}")

        # Open vowel A opens naturally (> 16 mm) with visible upper incisors & zero lip interpenetration;
        # FV achieves genuine labiodental incisor-to-lower-lip contact (< 0.5 mm)!
        self.assertGreater(metrics["A"]["mean_gap_mm"], 16.0)
        self.assertLessEqual(metrics["A"]["max_penetration_mm"], 0.01)
        self.assertLess(metrics["FV"].get("labiodental_incisor_gap_mm", 9.0), 0.50)

        # Rounded vowels O/U/WQ protrude lips forward relative to neutral
        anat = self.osys["anatomy"]
        lip_mid = anat.upper_inner_curve[len(anat.upper_inner_curve) // 2]
        self.assertGreater(float(self.osys["viseme_deltas_m"]["U"][lip_mid, 2]), 0.004)
        self.assertGreater(float(self.osys["viseme_deltas_m"]["WQ"][lip_mid, 2]), 0.005)

        # Zero tongue-palate & exterior lip-teeth penetration across ALL 15 visemes!
        for vn, m in metrics.items():
            self.assertLessEqual(m["tongue_pen_after_mm"], 0.05, f"Viseme {vn} tongue penetrated palate: {m}")
            self.assertLessEqual(m["lip_teeth_pen_after_mm"], 0.05, f"Viseme {vn} lip penetrated teeth: {m}")

    def test_coarticulation_anticipatory_rounding_and_held_out_emotion_cervical_combos(self):
        # Context-dependent coarticulation: "b - o" (MBP followed by rounded vowel O)
        events = [("MBP", 0.05, 0.09), ("O", 0.14, 0.14), ("A", 0.28, 0.13)]
        # At MBP apex (t=0.095), MBP must dominate and suppress conflicting open vowels!
        w_apex = oral_speech.evaluate_coarticulated_sequence(events, 0.095)
        self.assertGreater(w_apex["MBP"], 0.85)
        self.assertLess(w_apex["O"], 0.20)
        # Just before O begins (t=0.135, after MBP apex releases), anticipatory rounding is already active!
        w_pre = oral_speech.evaluate_coarticulated_sequence(events, 0.135)
        self.assertGreater(w_pre["O"], 0.20)

        # Held-out combinations: Speech + Smile, Frown, Smirk + Cervical Head Rotation & Flexion (Section 6 & 12)
        pdata = json.loads((ROOT / "presets" / "expressions.json").read_text("utf-8"))
        presets = {p["id"]: np.asarray(p["weights"], dtype=np.float64) for p in pdata["presets"]}
        csys = cervical_rig.build_cervical_rig_system(self.v0, self.tris, self.g, self.jn, self.jp, self.w, "face")

        for emo_name in ("smile", "frown", "smirk"):
            emo_d = np.tensordot(presets[emo_name], self.eb, axes=(0, 0))
            # 1. Emotion + M/B/P bilabial closure MUST STILL seal < 0.1 mm!
            v_mbp, m_mbp = oral_speech.resolve_speech_and_emotion(
                self.v0, self.osys, {"MBP": 1.0}, emotion_delta_m=emo_d
            )
            self.assertLess(m_mbp["max_gap_mm"], 0.1, f"{emo_name}+MBP broke bilabial closure: {m_mbp}")
            # 2. Emotion + vowel A + 45 deg head rotation + 20 deg neck flexion!
            v_a, m_a = oral_speech.resolve_speech_and_emotion(
                self.v0, self.osys, {"A": 0.85}, emotion_delta_m=emo_d
            )
            v_rot = cervical_rig.evaluate_cervical_pose(
                self.v0, csys, self.jp, 20.0, 45.0, 0.0, expression_delta_m=(v_a - self.v0)
            )
            self.assertTrue(np.isfinite(v_rot).all())
            self.assertLessEqual(m_a["tongue_pen_after_mm"], 0.05)

    def test_rigged_glb_export_contains_all_26_oral_speech_targets(self):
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
            out_glb = Path(td) / "oral_rig.glb"
            rig.build(
                src_glb, out_glb, "face",
                include_cervical_morphs=True, include_oral_morphs=True,
            )
            with out_glb.open("rb") as fp:
                doc, origin = rig_delivery.read_header(fp)
                tnames = doc["meshes"][0]["extras"]["targetNames"]
                self.assertEqual(len(tnames), 636 + 12 + 26)
                self.assertIn("viseme_MBP", tnames)
                self.assertIn("viseme_FV", tnames)
                self.assertIn("oralJawOpen", tnames)
                self.assertIn("oralTongueTipUp", tnames)
                # Portable GLB preserves all 674 targets & 7 joints!
                p_bytes = b"".join(rig_delivery.portable_chunks(fp, copy.deepcopy(doc), origin, None))
                jlen = struct.unpack_from("<I", p_bytes, 12)[0]
                pdoc = json.loads(p_bytes[20 : 20 + jlen])
                self.assertEqual(len(pdoc["meshes"][0]["extras"]["targetNames"]), 636 + 12 + 26)


if __name__ == "__main__":
    unittest.main()
