"""Use a baked A-9 F corrective with just NumPy on this reference A-8 body.
Call once on each fresh A-8 pose in the reference frame, before world transforms.
"""

import hashlib
from pathlib import Path

import numpy as np


def _digest(arr, dtype):
    return hashlib.sha256(np.ascontiguousarray(arr, dtype=dtype).tobytes()).hexdigest()


def export(a9, output):
    base = a9.base.base
    np.savez_compressed(
        output,
        ids=a9.ids.astype("<i4"),
        delta=a9.delta,
        motions=np.asarray(a9.h["motions"]),
        unit=a9.h["nine"]["unit"],
        rest_hash=_digest(base.rest, "<f4"),
        face_hash=_digest(base.tri, "<i4"),
    )


class FemaleTest:
    def __init__(self, rest, faces, file=None):
        path = Path(file) if file else Path(__file__).with_name("a9_f.npz")
        with np.load(path, allow_pickle=False) as z:
            if np.shape(rest) != (37105, 3) or np.shape(faces) != (74000, 3):
                raise ValueError(
                    "Expected the reference APose and native GNM v4 topology"
                )
            if _digest(rest, "<f4") != str(z["rest_hash"]) or _digest(
                faces, "<i4"
            ) != str(z["face_hash"]):
                raise ValueError(
                    "Different body, coordinate system or topology. Refit before use."
                )
            self.ids = z["ids"]
            self.motions = z["motions"].tolist()
            self.delta = z["delta"]
            self.unit = float(z["unit"])

    def apply(self, posed_a8, motion, degrees, sliders=(65, 55, 50, 95, 100)):
        """Angles in degrees, points in metres. Match A-8 settings including forearm pose."""
        if motion not in self.motions or not 0 <= degrees <= 180:
            raise ValueError("Use flexion or abduction at 0–180 degrees")
        q = np.array(posed_a8, copy=True, dtype=np.float32)
        params = np.asarray(sliders, dtype=float)
        if q.shape != (37105, 3) or not np.isfinite(q).all():
            raise ValueError("Use full finite A-8 coordinates")
        if params.shape != (5,) or not np.all(
            (params >= 0) & (params <= [100, 100, 100, 150, 150])
        ):
            raise ValueError("Invalid A-8 control values")
        u, b, r, d, c = params * 0.01
        i = min(int(degrees / 5), 35)
        t = degrees / 5 - i
        j = i + self.motions.index(motion) * 37
        for k, g in enumerate([1.0, u, b, r, u * r, b * r, d, c]):
            s = self.unit * g
            if s:
                q[self.ids] += self.delta[j, k] * ((1 - t) * s) + self.delta[
                    j + 1, k
                ] * (t * s)
        return q
