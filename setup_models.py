#!/usr/bin/env python3
"""Explicit installation or offline verification of the Google GNM v4 weights.

Use GNM_HOME to select a model root. Only this installer requests downloads.
The Studio server and the inference workers use local model files exclusively.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import stat
import sys
import tempfile
from pathlib import Path

from engine.runtime import MODELS, head_to_body


ASSETS = [
    # Core parametric meshes (Apache 2.0 — google/gnm-v4)
    {
        "group": "body",
        "repo_id": "google/gnm-v4",
        "filename": "v4_0/gnm_body.npz",
        "revision": "main",  # Body is independently pinned by its file digest.
        "dest": "v4_0/gnm_body.npz",
        "sha256": "262c7a3ff1a3b28926b3b251324a58c465eace7a8d1950c9da28f41db3556353",
    },
    {
        "group": "head",
        "repo_id": "google/gnm-v4",
        "filename": "v4_0/gnm_head.npz",
        "revision": "8d61589a34a9d2edbaf29a36bf280421f3aab632",
        "dest": "v4_0/gnm_head.npz",
        "sha256": "89bfb586614cf9baf7afbbe552877d6e96ea9d1877117fb8d01ebca0b0a2fc44",
    },
    # GNM Mesh Regressor — GMR v4 (Apache 2.0 — google/gmr-v4)
    {
        "group": "head",
        "repo_id": "google/gmr-v4",
        "filename": "v4_0/tflite/gmr_head/metadata.json",
        "revision": "d035e2875e132e7b82924862c5e05974b041364c",
        "dest": "prediction/v4_0/gmr/head/vit_large/metadata.json",
        "sha256": "2f5a27643cbf29a6d534668f2228aa8b86e2d701e61c9c78d19225025dad15e8",
    },
    {
        "group": "head",
        "repo_id": "google/gmr-v4",
        "filename": "v4_0/tflite/gmr_head/model.tflite",
        "revision": "d035e2875e132e7b82924862c5e05974b041364c",
        "dest": "prediction/v4_0/gmr/head/vit_large/model.tflite",
        "sha256": "6ad55f8ce0404940b7ac1da758ec7a663f7b433de20f6d3146c41506ddf7e877",
    },
    # GNM Landmarks Regressor — GLR v4 (Apache 2.0 — google/glr-v4)
    {
        "group": "head",
        "repo_id": "google/glr-v4",
        "filename": "v4_0/tflite/glr_head_large/metadata.json",
        "revision": "e7139c988ea7c1c6f0fc481fc0a5d7198f0f217a",
        "dest": "prediction/v4_0/landmarks/head/vit_large/metadata.json",
        "sha256": "6e3426d4e9d84eeef0fc6fd29b00ed01ce7ea57d7da85e729a00c16bf41102b2",
    },
    {
        "group": "head",
        "repo_id": "google/glr-v4",
        "filename": "v4_0/tflite/glr_head_large/model.tflite",
        "revision": "e7139c988ea7c1c6f0fc481fc0a5d7198f0f217a",
        "dest": "prediction/v4_0/landmarks/head/vit_large/model.tflite",
        "sha256": "78a9d416fa61f290d0c1a22be8a60626e0b6ce4befab048b8f8ba0e5039459cc",
    },
    {
        "group": "head",
        "repo_id": "google/glr-v4",
        "filename": "v4_0/tflite/glr_head_small/metadata.json",
        "revision": "e7139c988ea7c1c6f0fc481fc0a5d7198f0f217a",
        "dest": "prediction/v4_0/landmarks/head/edge_xxs/metadata.json",
        "sha256": "6e3426d4e9d84eeef0fc6fd29b00ed01ce7ea57d7da85e729a00c16bf41102b2",
    },
    {
        "group": "head",
        "repo_id": "google/glr-v4",
        "filename": "v4_0/tflite/glr_head_small/model.tflite",
        "revision": "e7139c988ea7c1c6f0fc481fc0a5d7198f0f217a",
        "dest": "prediction/v4_0/landmarks/head/edge_xxs/model.tflite",
        "sha256": "3bc19356b095dd4973e9781c771eb0838787f7dc5c3e1544b56c7670d01cb174",
    },
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def check_destination(root, dest):
    """Do not follow local filesystem links when checking or installing an asset."""
    relative = dest.relative_to(root)
    current = root
    for part in ('', *relative.parts):
        current = current / part
        if not os.path.lexists(current):
            continue
        info = current.lstat()
        if (stat.S_ISLNK(info.st_mode) or
                getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT or
                (current == dest and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1)) or
                (current != dest and not stat.S_ISDIR(info.st_mode))):
            raise ValueError("Unexpected model path")


def install(item, dest, *, force=False):
    # No implicit account credentials are needed for these public weights.
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    from huggingface_hub import hf_hub_download

    cached = Path(hf_hub_download(
        repo_id=item["repo_id"], filename=item["filename"],
        revision=item["revision"], token=False, force_download=force,
    ))
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as tmp:
        temp = Path(tmp.name)
    try:
        shutil.copyfile(cached, temp)
        if sha256_file(temp) != item["sha256"]:
            raise ValueError("SHA-256 mismatch")
        temp.replace(dest)
    finally:
        temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=Path, default=MODELS,
                        help="Destination models directory (default GNM_HOME/models)")
    parser.add_argument("--body-only", action="store_true",
                        help="Only the standalone body workflow, without portrait fitting")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--verify-only", action="store_true",
                       help="Check existing files without network access or changes")
    group.add_argument("--force", action="store_true", help="Fetch every selected asset again")
    args = parser.parse_args()
    target = Path(os.path.abspath(args.target.expanduser()))
    failed = False
    selected = [item for item in ASSETS if not args.body_only or item["group"] == "body"]
    for index, item in enumerate(selected, 1):
        name = item["dest"]
        print(f"[Model {index}/{len(selected)}] Checking {name}...", flush=True)
        dest = target / name
        try:
            check_destination(target, dest)
            if not args.force and dest.is_file() and sha256_file(dest) == item["sha256"]:
                print(f"[OK] {name} (SHA-256)", flush=True)
                continue
            if args.verify_only:
                reason = "SHA-256 mismatch" if dest.is_file() else "missing"
                print(f"[ERROR] {name} {reason}", file=sys.stderr)
                failed = True
                continue
            print(f"[GET] {item['repo_id']} / {item['filename']}", flush=True)
            install(item, dest, force=args.force)
            print(f"[OK] {name} (SHA-256)", flush=True)
        except Exception as exc:
            message = str(exc) if str(exc) in ("SHA-256 mismatch", "Unexpected model path") else type(exc).__name__
            print(f"[ERROR] {name} ({message}). Check network, permissions and free space.", file=sys.stderr)
            return 2
    if failed:
        return 2
    if not args.body_only:
        try:
            mapping = head_to_body(target)
        except Exception as exc:
            print(f"[ERROR] Head/body mapping verification failed ({type(exc).__name__})", file=sys.stderr)
            return 2
        print(f"[OK] Head/body mapping ({len(mapping)} indices, computed in memory)")
    print("All selected models are ready for offline use.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
