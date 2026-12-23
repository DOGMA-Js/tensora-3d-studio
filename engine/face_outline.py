"""Compare projected contours under fixed cameras. All distances are in model mm."""

import json

import numpy as np

from face_views import Silhouette, calibrated, capture, ramp, read_photo, surface_guard


def observe(job, xyz, skin_faces, groups):
    """Use enabled photos only. An unreliable background gives no outline vote."""
    shell = Silhouette(xyz, skin_faces, groups["skin_exterior"])
    path = job / "settings.json"
    weights = json.loads(path.read_text("utf-8"))["views"] if path.is_file() else [100] + [0] * 7
    cameras = []
    for slot, weight in enumerate(weights):
        if not weight or (slot and not (job / f"view{slot}.png").is_file()):
            continue
        try:
            if slot:
                fit, _ = capture(job, slot, shell)
            else:
                photo = read_photo(job / "fit" / "source.png", 0)
                fit = calibrated(photo, shell, 0)
                if fit["y"][-1] >= len(photo[0]):
                    continue
        except ValueError:
            continue
        if fit["score"] < 6.5 and fit["scale"] >= .95 and abs(fit["tilt"]) < .085:
            confidence = weight / 100. * ramp(7., 3.5, fit["score"])
            cameras.append((slot, fit, confidence))
    return cameras


def errors(points, skin_faces, groups, cameras):
    """Fixed image rows and projection parameters before and after the edit."""
    shell = Silhouette(points, skin_faces, groups["skin_exterior"])
    return np.array([np.abs(shell.outline(cam["axis"])[0] - cam["target"]).mean()
                     for _, cam, _ in cameras])


def fit_rims(xyz, t, skin_faces, groups, cameras, graph):
    """Constrain upper and lower ear width and pitch from silhouette residuals."""
    shell = Silhouette(xyz, skin_faces, groups["skin_exterior"])
    x, y, _ = t.T
    ears = groups["ears"]
    upper = ramp(254, 293, y)
    outer = ramp(68, 87, np.abs(x)) * ears
    basis = np.zeros((len(t), 3, 4))
    basis[:, 2, 2] = outer * upper
    basis[:, 2, 3] = outer * (1 - upper)
    basis[:, 0, :2] = np.sign(x)[:, None] * basis[:, 2, 2:]
    # A smooth support over the actual quad graph protects the ear root.
    for _ in range(32):
        average = (graph @ basis.reshape(len(t), -1)).reshape(basis.shape)
        basis = (.2 * basis + .8 * average) * ears[:, None, None]
    field = shell.crossings(basis)
    gram = np.eye(4) * 1.5
    rhs = np.zeros(4)
    for _, fit, weight in cameras:
        outline, idx = shell.outline(fit["axis"])
        residual = (fit["target"] - outline).ravel()
        confidence = weight * ramp(12., 6., abs(residual)) / (1 + (residual / 6.) ** 2)
        design = np.einsum("...ij,i->...j", field[idx], fit["axis"]).reshape(-1, 4)
        gram += design.T @ (confidence[:, None] * design)
        rhs += design.T @ (confidence * residual)
    delta = surface_guard(xyz, basis @ np.linalg.solve(gram, rhs), skin_faces)
    # Every step is measured in the same cameras. Never infer ear pitch from a frontal image.
    if np.abs(delta).max() < .05:
        return xyz
    return xyz + delta
