"""TENSORA Rig bridge checks using the installed GNM v4 template."""
import sys
from pathlib import Path
import unittest
import numpy as np
from scipy.spatial.transform import Rotation

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine.runtime import BODY
from engine.adaptive_rig import bind_for_shape, fit
from engine.tensora_rig.kinematics import build_bind_matrices


@unittest.skipUnless(BODY.is_file(), "Local GNM Body v4 required")
class TestAdaptiveRig(unittest.TestCase):
    def test_controls_and_neutral(self):
        with np.load(BODY, allow_pickle=False) as ref:
            rig, meta = fit(ref["template_vertex_positions"], ref)
            self.assertEqual(rig.joint_names[:64], ref["joint_names"].tolist())
            self.assertEqual((rig.num_joints, len(meta["helpers"])), (108,20))
            self.assertTrue(all(0 <= row["driver"] < 64 for row in meta["helpers"]))
            self.assertEqual(meta["version"], "V2.7.4")
            np.testing.assert_allclose(Rotation.from_quat(meta["frames"]).as_matrix(),
                                       rig.joint_orientations, atol=1e-7)
            np.testing.assert_allclose(rig.weights.sum(0), 1, atol=1e-6)
            bind, inverse, _ = build_bind_matrices(rig)
            np.testing.assert_allclose(bind @ inverse, np.tile(np.eye(4),(108,1,1)), atol=1e-6)
            delta = np.random.default_rng(7).uniform(-.004,.004,(64,3))
            moved = bind_for_shape(meta, rig.joint_parents, delta)
            parents = rig.joint_parents[64:]
            np.testing.assert_allclose(moved[64:]-moved[parents],
                                       rig.joint_positions[64:]-rig.joint_positions[parents], atol=1e-8)
