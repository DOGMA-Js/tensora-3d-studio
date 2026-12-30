"""Offline GNM Body v4 verification. Studio supplies an explicit local path."""
import hashlib,os
from pathlib import Path
SHA256 = "262c7a3ff1a3b28926b3b251324a58c465eace7a8d1950c9da28f41db3556353"
SIZE = 78725750


def model_path(path=None):
    return Path(
        path
        or os.getenv("TENSORA_GNM_BODY")
        or Path.home() / ".cache" / "tensora-rig" / "gnm_body.npz"
    ).expanduser()


def verify(path):
    if not path.is_file():
        raise FileNotFoundError(
            "GNM Body v4 is missing. Check GNM_HOME."
        )
    with path.open("rb") as f:
        if path.stat().st_size != SIZE or hashlib.file_digest(f, "sha256").hexdigest() != SHA256:
            raise ValueError("GNM Body v4 checksum mismatch. Choose a fresh model path.")
    return path


