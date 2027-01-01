"""Use a baked A-11 F corrective with just NumPy on this reference A-10 relaxed (strength=0) body.
Call once on each fresh A-10 relaxed (strength=0) pose in the reference frame, before world transforms.
"""

import hashlib
from pathlib import Path

import numpy as np


def _digest(arr, dtype):
    return hashlib.sha256(np.ascontiguousarray(arr, dtype=dtype).tobytes()).hexdigest()


def export(a11, output):
    base = a11.base.base.base.base
    np.savez_compressed(
        output,
        ids=a11.ids.astype("<i4"),
        delta=a11.delta,
        motions=np.asarray(a11.h["motions"]),
        unit=a11.h["eleven"]["unit"],
        rest_hash=_digest(base.rest, "<f4"),
        face_hash=_digest(base.tri, "<i4"),
    )


def gains(position, strength, contour):
    if not 0 <= position <= 100 or not 0 <= strength <= 130:
        raise ValueError("Expected position in [0, 100] and strength in [0, 130]")
    i = min(3, int(position / 25))
    t = position / 25 - i
    if not 0 <= contour <= 150:
        raise ValueError("contour must be 0 to 150")
    w = [1.0, contour / 100, 0.0, 0.0, 0.0, 0.0, 0.0]
    strength *= contour / 100
    w[2 + i] = (1.0 - t) * strength * 0.01
    w[3 + i] = t * strength * 0.01
    return w


class AnteriorFold:
    def __init__(self, rest, faces, file=None):
        path = Path(file) if file else Path(__file__).with_name("a11_f.npz")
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

    def apply(
        self, posed_a10_relaxed, motion, degrees, position=50, strength=100, contour=100
    ):
        """Angles in degrees, points in metres. Match A-10 relaxed (strength=0) settings including forearm pose."""
        if motion not in self.motions or not 0 <= degrees <= 180:
            raise ValueError("Use flexion or abduction at 0–180 degrees")
        q = np.array(posed_a10_relaxed, copy=True, dtype=np.float32)
        if q.shape != (37105, 3) or not np.isfinite(q).all():
            raise ValueError("Use full finite A-10 relaxed (strength=0) coordinates")
        i = min(int(degrees / 5), 35)
        t = degrees / 5 - i
        j = i + self.motions.index(motion) * 37
        for k, g in enumerate(gains(position, strength, contour)):
            s = self.unit * g
            if s:
                q[self.ids] += self.delta[j, k] * ((1 - t) * s) + self.delta[
                    j + 1, k
                ] * (t * s)
        return q
