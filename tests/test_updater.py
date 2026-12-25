#!/usr/bin/env python3
"""Unit tests for the TENSORA 3D Studio launcher/updater (stdlib unittest only).

Run from the repository root:

    python3 -m unittest tests/test_updater.py -v
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from launcher_app import launcher, updater  # noqa: E402
from launcher_app.updater import (  # noqa: E402
    ChecksumMismatchError,
    ReleaseAsset,
    ReleaseInfo,
    UnsafeArchiveError,
    UpdateApplyError,
    UpdateError,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def make_zip(path: Path, files: dict[str, str | bytes]) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            if isinstance(data, str):
                data = data.encode("utf-8")
            archive.writestr(name, data)
    return path


def write_sums(path: Path, files: dict[str, str | bytes]) -> Path:
    lines = []
    for name, data in files.items():
        if isinstance(data, str):
            data = data.encode("utf-8")
        lines.append(f"{sha256_bytes(data)}  {name}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def write_archive_sums(sums_path: Path, archive: Path, extra: dict[str, str | bytes] | None = None) -> Path:
    """Write SHA256SUMS.txt whose first entry is the archive's own digest."""
    lines = [f"{sha256_bytes(archive.read_bytes())}  {archive.name}"]
    for name, data in (extra or {}).items():
        if isinstance(data, str):
            data = data.encode("utf-8")
        lines.append(f"{sha256_bytes(data)}  {name}")
    sums_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return sums_path


def make_release_json(
    path: Path,
    *,
    tag: str = "v1.0.1",
    body: str = "- 버그 수정\n- 성능 개선",
    assets: list[dict] | None = None,
    name: str = "TENSORA 3D Studio 1.0.1",
) -> Path:
    if assets is None:
        assets = [
            {
                "name": "TENSORA-3D-Studio-1.0.1.zip",
                "browser_download_url": "https://example.test/TENSORA-3D-Studio-1.0.1.zip",
                "size": 1234,
                "digest": None,
            },
            {
                "name": "TENSORA-3D-Studio-Launcher.exe",
                "browser_download_url": "https://example.test/TENSORA-3D-Studio-Launcher.exe",
                "size": 4321,
                "digest": None,
            },
            {
                "name": updater.SHA256SUMS_NAME,
                "browser_download_url": "https://example.test/SHA256SUMS.txt",
                "size": 200,
                "digest": None,
            },
        ]
    data = {
        "tag_name": tag,
        "name": name,
        "html_url": f"https://github.com/DOGMA-Js/tensora-3d-studio/releases/tag/{tag}",
        "body": body,
        "published_at": "2026-12-25T00:00:00Z",
        "prerelease": False,
        "assets": assets,
    }
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


class FakeResponse(io.BytesIO):
    """Minimal urllib response stand-in for urlopen injection."""

    def __init__(self, data: bytes, status: int = 200):
        super().__init__(data)
        self.status = status

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *exc) -> bool:
        self.close()
        return False


def make_fake_urlopen(routes: dict[str, bytes], calls: list | None = None):
    def _open(request, timeout=None, context=None):
        url = request.full_url if hasattr(request, "full_url") else str(request)
        if calls is not None:
            calls.append({"url": url, "timeout": timeout, "context": context, "headers": dict(request.header_items())})
        if url not in routes:
            raise urllib.error.HTTPError(url, 404, "Not Found", None, io.BytesIO(b""))
        return FakeResponse(routes[url])

    return _open


def http_error(url: str, code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(url, code, f"HTTP {code}", None, io.BytesIO(b""))


def make_base(tmp: Path) -> Path:
    """Create a realistic install folder."""
    base = tmp / "install"
    base.mkdir()
    (base / "studio.py").write_text("# old studio\n", encoding="utf-8")
    (base / "VERSION").write_text("1.0.0\n", encoding="utf-8")
    (base / "engine").mkdir()
    (base / "engine" / "runtime.py").write_text("# old runtime\n", encoding="utf-8")
    (base / "keep_me.txt").write_text("user notes\n", encoding="utf-8")
    # Protected paths that an update must never touch.
    (base / ".venv").mkdir()
    (base / ".venv" / "pyvenv.cfg").write_text("venv-config\n", encoding="utf-8")
    (base / "models" / "v4_0").mkdir(parents=True)
    (base / "models" / "v4_0" / "gnm_body.npz").write_bytes(b"model-weights")
    (base / "outputs").mkdir()
    (base / "outputs" / "result.glb").write_bytes(b"glb-output")
    (base / "projects").mkdir()
    (base / "projects" / "p1.json").write_text('{"name":"p1"}', encoding="utf-8")
    (base / "tmp").mkdir()
    (base / "tmp" / "scratch.txt").write_text("scratch", encoding="utf-8")
    (base / "config").mkdir()
    (base / "config" / "app.json").write_text('{"theme":"dark"}', encoding="utf-8")
    # Folders the real Studio writes to.
    for folder in ("jobs", "exports", "logs", "runtime"):
        (base / folder).mkdir()
        (base / folder / "keep.txt").write_text(f"{folder}-data\n", encoding="utf-8")
    (base / "settings.json").write_text('{"user":true}', encoding="utf-8")
    (base / ".env").write_text("SECRET=1\n", encoding="utf-8")
    (base / "launcher-settings.json").write_text('{"skip":false}', encoding="utf-8")
    (base / ".git").mkdir()
    (base / ".git" / "config").write_text("[core]\n", encoding="utf-8")
    return base


PROTECTED_FILES = {
    ".venv/pyvenv.cfg": "venv-config\n",
    "models/v4_0/gnm_body.npz": b"model-weights",
    "outputs/result.glb": b"glb-output",
    "projects/p1.json": '{"name":"p1"}',
    "tmp/scratch.txt": "scratch",
    "config/app.json": '{"theme":"dark"}',
    "jobs/keep.txt": "jobs-data\n",
    "exports/keep.txt": "exports-data\n",
    "logs/keep.txt": "logs-data\n",
    "runtime/keep.txt": "runtime-data\n",
    "settings.json": '{"user":true}',
    ".env": "SECRET=1\n",
    "launcher-settings.json": '{"skip":false}',
    ".git/config": "[core]\n",
}


# ---------------------------------------------------------------------------
# SemVer
# ---------------------------------------------------------------------------


class SemVerTests(unittest.TestCase):
    def test_parse_plain_and_v_prefix(self):
        self.assertEqual(updater.parse_version("1.0.0"), updater.Version(1, 0, 0))
        self.assertEqual(updater.parse_version("v1.0.1"), updater.Version(1, 0, 1))
        self.assertEqual(updater.parse_version("  V2.3.4 "), updater.Version(2, 3, 4))
        self.assertEqual(str(updater.parse_version("v1.2.3")), "1.2.3")

    def test_parse_prerelease_and_build(self):
        version = updater.parse_version("1.0.0-rc.1+build.5")
        self.assertEqual(version.prerelease, ("rc", "1"))
        self.assertEqual(version.build, "build.5")
        self.assertTrue(version.is_prerelease)
        self.assertEqual(str(version), "1.0.0-rc.1+build.5")

    def test_invalid_versions_raise(self):
        for bad in ["", "1.0", "1.0.0.0", "01.0.0", "1.0.0-", "abc", "v", "1.0.0-01?x"]:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    updater.parse_version(bad)

    def test_is_newer_version(self):
        self.assertTrue(updater.is_newer_version("1.0.1", "1.0.0"))
        self.assertTrue(updater.is_newer_version("v1.0.1", "1.0.0"))
        self.assertTrue(updater.is_newer_version("2.0.0", "1.99.99"))
        self.assertTrue(updater.is_newer_version("1.10.0", "1.9.0"))
        self.assertFalse(updater.is_newer_version("1.0.0", "1.0.1"))
        self.assertFalse(updater.is_newer_version("v1.0.1", "1.0.1"))
        self.assertFalse(updater.is_newer_version("1.0.0", "1.0.0"))
        # Build metadata is ignored for precedence.
        self.assertFalse(updater.is_newer_version("1.0.0+build.2", "1.0.0+build.1"))
        self.assertFalse(updater.is_newer_version("1.0.0+build.1", "1.0.0+build.2"))

    def test_prerelease_precedence_follows_semver(self):
        self.assertTrue(updater.is_newer_version("1.0.0", "1.0.0-rc.1"))
        self.assertFalse(updater.is_newer_version("1.0.0-rc.1", "1.0.0"))
        self.assertTrue(updater.is_newer_version("1.0.0-rc.2", "1.0.0-rc.1"))
        self.assertTrue(updater.is_newer_version("1.0.0-beta", "1.0.0-alpha"))
        self.assertTrue(updater.is_newer_version("1.0.0-alpha.1", "1.0.0-alpha"))
        self.assertTrue(updater.is_newer_version("1.0.0-alpha.beta", "1.0.0-alpha.1"))
        self.assertTrue(updater.is_newer_version("1.0.0-beta.2", "1.0.0-beta"))
        self.assertTrue(updater.is_newer_version("1.0.0-beta.11", "1.0.0-beta.2"))
        self.assertTrue(updater.is_newer_version("1.0.0-rc.1", "1.0.0-beta.11"))

    def test_compare_versions(self):
        self.assertEqual(updater.compare_versions("1.0.1", "1.0.0"), 1)
        self.assertEqual(updater.compare_versions("1.0.0", "1.0.1"), -1)
        self.assertEqual(updater.compare_versions("v1.0.0", "1.0.0"), 0)

    def test_get_current_version_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            self.assertEqual(updater.get_current_version(base), updater.DEFAULT_CURRENT_VERSION)
            (base / "VERSION").write_text("\ufeff1.2.3\n", encoding="utf-8")
            self.assertEqual(updater.get_current_version(base), "1.2.3")
            self.assertEqual(updater.get_current_version(base, override="9.9.9"), "9.9.9")


# ---------------------------------------------------------------------------
# SHA256SUMS / download verification
# ---------------------------------------------------------------------------


class Sha256Tests(unittest.TestCase):
    def test_parse_sha256sums_formats(self):
        h1 = "A" * 64
        h2 = "b" * 64
        h3 = "c" * 64
        text = (
            f"{h1}  TENSORA-3D-Studio-1.0.1.zip\n"
            f"{h2} *TENSORA-3D-Studio-Launcher.exe\n"
            "# comment line\n"
            "\n"
            f"{h3}\t./name with spaces.zip\n"
            "not a checksum line\n"
            "zzzz  short.zip\n"
        )
        sums = updater.parse_sha256sums(text)
        self.assertEqual(
            sums,
            {
                "TENSORA-3D-Studio-1.0.1.zip": "a" * 64,
                "TENSORA-3D-Studio-Launcher.exe": "b" * 64,
                "name with spaces.zip": "c" * 64,
            },
        )

    def test_parse_sha256sums_conflicting_duplicate_raises(self):
        text = f"{'a' * 64}  dup.zip\n{'b' * 64}  dup.zip\n"
        with self.assertRaises(UpdateError):
            updater.parse_sha256sums(text)

    def test_lookup_sha256_by_exact_and_basename(self):
        sums = {"dist/app.zip": "a" * 64, "other.exe": "b" * 64}
        self.assertEqual(updater.lookup_sha256(sums, "dist/app.zip"), "a" * 64)
        self.assertEqual(updater.lookup_sha256(sums, "app.zip"), "a" * 64)
        self.assertEqual(updater.lookup_sha256(sums, "./app.zip"), "a" * 64)
        self.assertIsNone(updater.lookup_sha256(sums, "missing.zip"))
        ambiguous = {"x/app.zip": "a" * 64, "y/app.zip": "b" * 64}
        self.assertIsNone(updater.lookup_sha256(ambiguous, "app.zip"))

    def test_verify_sha256_match_and_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "payload.zip"
            data = b"hello tensora"
            target.write_bytes(data)
            self.assertTrue(updater.verify_sha256(target, sha256_bytes(data)))
            self.assertTrue(updater.verify_sha256(target, sha256_bytes(data).upper()))
            self.assertTrue(updater.verify_sha256(target, "sha256:" + sha256_bytes(data)))
            self.assertFalse(updater.verify_sha256(target, "0" * 64))
            self.assertFalse(updater.verify_sha256(target, "not-a-hash"))
            self.assertFalse(updater.verify_sha256(Path(tmp) / "missing.zip", sha256_bytes(data)))

    def test_download_asset_verifies_and_moves_into_place(self):
        data = b"zip-bytes-123"
        url = "https://example.test/app.zip"
        calls = []
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "app.zip"
            result = updater.download_asset(
                url,
                dest,
                expected_sha256=sha256_bytes(data),
                urlopen_func=make_fake_urlopen({url: data}, calls),
            )
            self.assertEqual(result, dest)
            self.assertEqual(dest.read_bytes(), data)
            self.assertFalse(dest.with_name(dest.name + ".part").exists())
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0]["url"], url)
            self.assertIn("TENSORA-3D-Studio-Launcher", calls[0]["headers"].get("User-agent", ""))

    def test_download_asset_discards_file_on_mismatch(self):
        data = b"tampered-bytes"
        url = "https://example.test/app.zip"
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "app.zip"
            with self.assertRaises(ChecksumMismatchError):
                updater.download_asset(
                    url,
                    dest,
                    expected_sha256="0" * 64,
                    urlopen_func=make_fake_urlopen({url: data}),
                )
            self.assertFalse(dest.exists())
            self.assertFalse(dest.with_name(dest.name + ".part").exists())
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_download_asset_rejects_malformed_expected_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ChecksumMismatchError):
                updater.download_asset(
                    "https://example.test/app.zip",
                    Path(tmp) / "app.zip",
                    expected_sha256="xyz",
                    urlopen_func=make_fake_urlopen({}),
                )

    def test_download_asset_network_error_cleans_up(self):
        def failing_open(request, timeout=None, context=None):
            raise urllib.error.URLError("offline")

        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "app.zip"
            with self.assertRaises(UpdateError):
                updater.download_asset(
                    "https://example.test/app.zip",
                    dest,
                    expected_sha256="a" * 64,
                    urlopen_func=failing_open,
                )
            self.assertFalse(dest.exists())
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_http_get_text(self):
        url = "https://example.test/SHA256SUMS.txt"
        text = ("a" * 64) + "  app.zip\n"
        self.assertEqual(
            updater.http_get_text(url, urlopen_func=make_fake_urlopen({url: text.encode("utf-8")})),
            text,
        )
        with self.assertRaises(UpdateError):
            updater.http_get_text("file:///etc/passwd", urlopen_func=make_fake_urlopen({}))
        with self.assertRaises(UpdateError):
            updater.http_get_text(url, urlopen_func=make_fake_urlopen({}))


# ---------------------------------------------------------------------------
# Release metadata handling
# ---------------------------------------------------------------------------


class ReleaseApiTests(unittest.TestCase):
    def test_fetch_latest_release_success(self):
        calls = []
        payload = {
            "tag_name": "v1.2.0",
            "name": "TENSORA 3D Studio 1.2.0",
            "html_url": "https://github.com/DOGMA-Js/tensora-3d-studio/releases/tag/v1.2.0",
            "body": "notes",
            "published_at": "2026-12-25T00:00:00Z",
            "prerelease": False,
            "assets": [
                {
                    "name": "TENSORA-3D-Studio-1.2.0.zip",
                    "browser_download_url": "https://example.test/TENSORA-3D-Studio-1.2.0.zip",
                    "size": 10,
                    "digest": "sha256:" + "a" * 64,
                }
            ],
        }
        raw = json.dumps(payload).encode("utf-8")
        release = updater.fetch_latest_release(
            "DOGMA-Js/tensora-3d-studio",
            timeout=3.0,
            urlopen_func=make_fake_urlopen({updater.LATEST_RELEASE_URL.format(repo="DOGMA-Js/tensora-3d-studio"): raw}, calls),
        )
        self.assertEqual(release.tag_name, "v1.2.0")
        self.assertEqual(str(release.version), "1.2.0")
        self.assertEqual(release.assets[0].name, "TENSORA-3D-Studio-1.2.0.zip")
        self.assertEqual(release.assets[0].digest, "sha256:" + "a" * 64)
        self.assertEqual(calls[0]["timeout"], 3.0)
        self.assertIsNotNone(calls[0]["context"])
        headers = {k.lower(): v for k, v in calls[0]["headers"].items()}
        self.assertEqual(headers["accept"], "application/vnd.github+json")
        self.assertIn("TENSORA-3D-Studio-Launcher", headers["user-agent"])
        self.assertEqual(headers["x-github-api-version"], "2022-11-28")

    def test_fetch_latest_release_404_means_no_release(self):
        def op(request, timeout=None, context=None):
            raise http_error(request.full_url, 404)

        with self.assertRaises(updater.ReleaseNotFoundError):
            updater.fetch_latest_release("DOGMA-Js/tensora-3d-studio", urlopen_func=op)

    def test_fetch_latest_release_http_errors(self):
        for code in (500, 403):
            def op(request, timeout=None, context=None, code=code):
                raise http_error(request.full_url, code)

            with self.subTest(code=code), self.assertRaises(UpdateError) as ctx:
                updater.fetch_latest_release("DOGMA-Js/tensora-3d-studio", urlopen_func=op)
            self.assertNotIsInstance(ctx.exception, updater.ReleaseNotFoundError)

    def test_fetch_latest_release_offline(self):
        def op(request, timeout=None, context=None):
            raise urllib.error.URLError("network unreachable")

        with self.assertRaises(UpdateError):
            updater.fetch_latest_release("DOGMA-Js/tensora-3d-studio", urlopen_func=op)

    def test_fetch_latest_release_timeout(self):
        def op(request, timeout=None, context=None):
            raise TimeoutError("timed out")

        with self.assertRaises(UpdateError):
            updater.fetch_latest_release("DOGMA-Js/tensora-3d-studio", urlopen_func=op)

    def test_fetch_latest_release_bad_json(self):
        url = updater.LATEST_RELEASE_URL.format(repo=updater.DEFAULT_REPO)
        with self.assertRaises(UpdateError):
            updater.fetch_latest_release(urlopen_func=make_fake_urlopen({url: b"not json"}))
        with self.assertRaises(UpdateError):
            updater.fetch_latest_release(
                urlopen_func=make_fake_urlopen({url: json.dumps({"tag_name": "not-semver"}).encode()})
            )

    def test_select_update_asset(self):
        def release(*names: str) -> ReleaseInfo:
            assets = tuple(ReleaseAsset(name=n, url="https://example.test/" + n) for n in names)
            return ReleaseInfo(tag_name="v1.0.1", version=updater.parse_version("1.0.1"), assets=assets)

        self.assertEqual(
            updater.select_update_asset(
                release("TENSORA-3D-Studio-1.0.1.zip", "TENSORA-3D-Studio-Launcher.exe", "SHA256SUMS.txt")
            ).name,
            "TENSORA-3D-Studio-1.0.1.zip",
        )
        self.assertEqual(
            updater.select_update_asset(release("TENSORA-3D-Studio-1.0.1-source.zip", "TENSORA-3D-Studio-1.0.1.zip")).name,
            "TENSORA-3D-Studio-1.0.1.zip",
        )
        self.assertEqual(
            updater.select_update_asset(release("TENSORA-3D-Studio-1.0.0.zip", "TENSORA-3D-Studio-1.0.1.zip")).name,
            "TENSORA-3D-Studio-1.0.1.zip",
        )
        self.assertIsNone(updater.select_update_asset(release("TENSORA-3D-Studio-Launcher.exe", "SHA256SUMS.txt")))
        with self.assertRaises(UpdateError):
            updater.select_update_asset(release("app-a-v1.0.1.zip", "app-b-v1.0.1.zip"))

    def test_check_for_update_states(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = tmp_path / "install"
            base.mkdir()
            (base / "VERSION").write_text("1.0.0\n", encoding="utf-8")
            release_json = make_release_json(tmp_path / "release.json")

            result = updater.check_for_update(base_dir=base, release_json_path=release_json)
            self.assertEqual(result["status"], "update_available")
            self.assertTrue(result["update_available"])
            self.assertTrue(result["can_apply"])
            self.assertEqual(result["latest_version"], "1.0.1")
            self.assertEqual(result["update_asset"]["name"], "TENSORA-3D-Studio-1.0.1.zip")
            self.assertEqual(result["checksum_asset"]["name"], "SHA256SUMS.txt")
            json.dumps(result)  # must stay JSON serializable

            # Up to date when VERSION already matches.
            (base / "VERSION").write_text("1.0.1\n", encoding="utf-8")
            same = updater.check_for_update(base_dir=base, release_json_path=release_json)
            self.assertEqual(same["status"], "up_to_date")
            self.assertFalse(same["update_available"])

            # Newer local build: no downgrade offered.
            newer = updater.check_for_update(base_dir=base, current_version="2.0.0", release_json_path=release_json)
            self.assertEqual(newer["status"], "up_to_date")

            # Release without payload ZIP: update visible but not applyable.
            exe_only = make_release_json(
                tmp_path / "exe_only.json",
                assets=[{"name": "TENSORA-3D-Studio-Launcher.exe", "browser_download_url": "https://example.test/l.exe", "size": 1}],
            )
            partial = updater.check_for_update(base_dir=base, current_version="1.0.0", release_json_path=exe_only)
            self.assertEqual(partial["status"], "update_available")
            self.assertFalse(partial["can_apply"])
            self.assertTrue(partial["error"])

            # Missing checksum asset: not applyable.
            no_sums = make_release_json(
                tmp_path / "no_sums.json",
                assets=[{"name": "TENSORA-3D-Studio-1.0.1.zip", "browser_download_url": "https://example.test/a.zip", "size": 1}],
            )
            partial2 = updater.check_for_update(base_dir=base, current_version="1.0.0", release_json_path=no_sums)
            self.assertFalse(partial2["can_apply"])
            self.assertIn("SHA256SUMS.txt", partial2["error"])

            # Offline/API failure never raises.
            url = updater.LATEST_RELEASE_URL.format(repo=updater.DEFAULT_REPO)
            err = updater.check_for_update(
                base_dir=base,
                urlopen_func=make_fake_urlopen({}),
            )
            self.assertEqual(err["status"], "no_release")

            def offline(request, timeout=None, context=None):
                raise urllib.error.URLError("offline")

            err = updater.check_for_update(base_dir=base, urlopen_func=offline)
            self.assertEqual(err["status"], "error")
            self.assertFalse(err["update_available"])
            self.assertTrue(err["error"])

            missing = updater.check_for_update(base_dir=base, release_json_path=tmp_path / "nope.json")
            self.assertEqual(missing["status"], "error")

            invalid_current = updater.check_for_update(base_dir=base, current_version="banana", release_json_path=release_json)
            self.assertEqual(invalid_current["status"], "error")

            # Suppress unused warning for `url`.
            self.assertIn("tensora-3d-studio", url)


# ---------------------------------------------------------------------------
# Safe ZIP extraction
# ---------------------------------------------------------------------------


class SafeExtractTests(unittest.TestCase):
    def test_rejects_parent_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            archive = make_zip(tmp_path / "evil.zip", {"../../evil.txt": "pwned", "ok.txt": "fine"})
            dest = tmp_path / "sub" / "stage"
            with self.assertRaises(UnsafeArchiveError):
                updater.safe_extract_zip(archive, dest)
            self.assertFalse((tmp_path / "evil.txt").exists())
            self.assertFalse((tmp_path.parent / "evil.txt").exists())
            self.assertEqual(list(dest.iterdir()), [])

    def test_rejects_absolute_and_drive_and_backslash_traversal(self):
        bad_names = ["/etc/evil.txt", "C:\\evil.txt", "c:/evil.txt", "..\\..\\evil.txt", "a/../../evil.txt", "a\\..\\..\\evil"]
        for i, name in enumerate(bad_names):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                archive = tmp_path / "evil.zip"
                with zipfile.ZipFile(archive, "w") as zf:
                    zf.writestr(zipfile.ZipInfo(name), b"pwned")
                with self.assertRaises(UnsafeArchiveError):
                    updater.safe_extract_zip(archive, tmp_path / "stage")

    def test_rejects_symlink_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            archive = tmp_path / "symlink.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                info = zipfile.ZipInfo("link")
                info.external_attr = (0o120777 << 16)
                zf.writestr(info, "/etc/passwd")
            with self.assertRaises(UnsafeArchiveError):
                updater.safe_extract_zip(archive, tmp_path / "stage")

    def test_extracts_normal_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            archive = make_zip(
                tmp_path / "good.zip",
                {"studio.py": "print('hi')\n", "engine/runtime.py": "x = 1\n", "nested/dir/file.txt": b"\x00\x01"},
            )
            dest = tmp_path / "stage"
            extracted = updater.safe_extract_zip(archive, dest)
            self.assertEqual(sorted(extracted), ["engine/runtime.py", "nested/dir/file.txt", "studio.py"])
            self.assertEqual((dest / "studio.py").read_text(encoding="utf-8"), "print('hi')\n")
            self.assertEqual((dest / "nested" / "dir" / "file.txt").read_bytes(), b"\x00\x01")

    def test_rejects_non_zip_and_too_many_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            bogus = tmp_path / "bogus.zip"
            bogus.write_bytes(b"not a zip")
            with self.assertRaises(UpdateError):
                updater.safe_extract_zip(bogus, tmp_path / "stage")

            many = make_zip(tmp_path / "many.zip", {f"f{i}.txt": "x" for i in range(5)})
            with mock.patch.object(updater, "MAX_ZIP_ENTRIES", 3):
                with self.assertRaises(UnsafeArchiveError):
                    updater.safe_extract_zip(many, tmp_path / "stage2")

    def test_rejects_windows_reserved_device_names(self):
        bad_names = [
            "CON",
            "con.txt",
            "NUL",
            "nul.json",
            "PRN.log",
            "AUX",
            "COM1",
            "com9.txt",
            "LPT1",
            "lpt9.dat",
            "dir/CON/file.txt",
            "dir/aux.txt/file.txt",
            "COM1/sub/x.txt",
        ]
        for i, name in enumerate(bad_names):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                archive = make_zip(tmp_path / f"reserved-{i}.zip", {name: "x", "ok.txt": "fine"})
                with self.assertRaises(UnsafeArchiveError):
                    updater.safe_extract_zip(archive, tmp_path / "stage")
                self.assertFalse((tmp_path / "stage" / "ok.txt").exists())

    def test_rejects_names_ending_with_dot_or_space(self):
        bad_names = ["file.", "file ", "dir./file.txt", "dir /file.txt", "trail. ", "..."]
        for i, name in enumerate(bad_names):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                archive = make_zip(tmp_path / f"dot-{i}.zip", {name: "x", "ok.txt": "fine"})
                with self.assertRaises(UnsafeArchiveError):
                    updater.safe_extract_zip(archive, tmp_path / "stage")

    def test_accepts_names_similar_to_reserved_ones(self):
        good_names = ["console.py", "con_file.txt", "null.txt", "com10.txt", "lpt0.txt", ".env.example", "a..b/c.txt", "./studio.py"]
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            archive = make_zip(tmp_path / "good.zip", {name: "ok" for name in good_names})
            extracted = updater.safe_extract_zip(archive, tmp_path / "stage")
            self.assertIn("studio.py", extracted)
            self.assertIn("com10.txt", extracted)
            self.assertIn("a..b/c.txt", extracted)

    def test_extract_zip_safely_skips_protected_before_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            archive = make_zip(
                tmp_path / "update.zip",
                {
                    "studio.py": "# new\n",
                    "Models/upper.npz": "HACKED",
                    "models/v4_0/gnm_body.npz": "HACKED",
                    "jobs/keep.txt": "HACKED",
                    "LOGS/run.txt": "HACKED",
                },
            )
            stage = tmp_path / "stage"
            result = updater.extract_zip_safely(archive, stage, skip_protected=True)
            self.assertEqual(result.extracted_files, ["studio.py"])
            # The original archive spelling is kept (important on Windows NTFS,
            # where the extraction itself would fold Models/ into models/).
            self.assertEqual(
                sorted(result.skipped_protected),
                sorted(["Models/upper.npz", "models/v4_0/gnm_body.npz", "jobs/keep.txt", "LOGS/run.txt"]),
            )
            self.assertEqual((stage / "studio.py").read_text(encoding="utf-8"), "# new\n")
            self.assertEqual(sorted(p.name for p in stage.iterdir()), ["studio.py"])

    def test_rejects_http_and_non_https_urls(self):
        self.assertTrue(updater._is_https_url("https://example.test/SHA256SUMS.txt"))
        for bad in (
            "http://example.test/SHA256SUMS.txt",
            "HTTP://example.test/a.zip",
            "ftp://example.test/a.zip",
            "file:///etc/passwd",
            "https://",
            "example.test/a.zip",
        ):
            with self.subTest(url=bad):
                self.assertFalse(updater._is_https_url(bad))
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(UpdateError):
                updater.http_get_text("http://example.test/SHA256SUMS.txt", urlopen_func=make_fake_urlopen({}))
            with self.assertRaises(UpdateError):
                updater.download_asset(
                    "http://example.test/a.zip",
                    Path(tmp) / "a.zip",
                    expected_sha256="a" * 64,
                    urlopen_func=make_fake_urlopen({}),
                )
            self.assertEqual(list(Path(tmp).iterdir()), [])


# ---------------------------------------------------------------------------
# Protected paths + normal apply + rollback
# ---------------------------------------------------------------------------


class ApplyUpdateTests(unittest.TestCase):
    def test_protected_paths_are_never_touched(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            before = {rel: (base / rel).read_bytes() for rel in PROTECTED_FILES}
            before_mtime = {rel: (base / rel).stat().st_mtime_ns for rel in PROTECTED_FILES}

            payload_files: dict[str, str | bytes] = {
                "studio.py": "# new studio\n",
                "engine/runtime.py": "# new runtime\n",
                "engine/added.py": "# added\n",
                "VERSION": "9.9.9\n",
                # Everything below targets a protected path and must be skipped.
            }
            for rel in PROTECTED_FILES:
                payload_files[rel] = "HACKED"
            payload_files["sub/models/nested.npz"] = "HACKED"
            payload_files["Models/upper.npz"] = "HACKED"
            payload_files[".env.local"] = "HACKED"
            payload_files["deep/config/x.json"] = "HACKED"
            archive = make_zip(tmp_path / "update.zip", payload_files)

            result = updater.apply_update_safely(archive, base, new_version="1.0.1")

            self.assertTrue(result.applied)
            self.assertEqual(result.version, "1.0.1")
            self.assertEqual((base / "studio.py").read_text(encoding="utf-8"), "# new studio\n")
            self.assertEqual((base / "engine" / "runtime.py").read_text(encoding="utf-8"), "# new runtime\n")
            self.assertEqual((base / "engine" / "added.py").read_text(encoding="utf-8"), "# added\n")
            # VERSION is always the canonical release version, even if the archive had another value.
            self.assertEqual((base / "VERSION").read_text(encoding="utf-8"), "1.0.1\n")
            # Unlisted user file stays untouched (overlay, never delete).
            self.assertEqual((base / "keep_me.txt").read_text(encoding="utf-8"), "user notes\n")

            for rel, original in before.items():
                with self.subTest(rel=rel):
                    self.assertEqual((base / rel).read_bytes(), original)
                    self.assertEqual((base / rel).stat().st_mtime_ns, before_mtime[rel])

            for skipped in ("settings.json", ".env", ".venv/pyvenv.cfg", "models/v4_0/gnm_body.npz"):
                self.assertIn(skipped, result.skipped_protected)
            self.assertIn("sub/models/nested.npz", result.skipped_protected)
            self.assertIn("Models/upper.npz", result.skipped_protected)
            self.assertIn(".env.local", result.skipped_protected)
            self.assertIn("VERSION", result.updated_files)

            # No internal leftovers once the update succeeded.
            self.assertFalse((base / updater.BACKUP_DIR_NAME).exists())
            self.assertFalse((base / updater.STAGE_DIR_NAME).exists())
            self.assertFalse((base / updater.BACKUP_MANIFEST_NAME).exists())
            self.assertTrue(result.backup_removed)

    def test_actual_studio_folders_are_protected(self):
        for folder in ("jobs", "exports", "logs", "runtime"):
            self.assertIn(folder, updater.PROTECTED_NAMES)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            before = {folder: (base / folder / "keep.txt").read_bytes() for folder in ("jobs", "exports", "logs", "runtime")}
            payload: dict[str, str | bytes] = {"studio.py": "# new studio\n"}
            for folder in ("jobs", "exports", "logs", "runtime"):
                # Existing file, a new file, a nested path and an upper-case variant.
                payload[f"{folder}/keep.txt"] = "HACKED"
                payload[f"{folder}/new.txt"] = "HACKED"
                payload[f"{folder}/nested/deep.txt"] = "HACKED"
                payload[f"{folder.upper()}/upper.txt"] = "HACKED"
            archive = make_zip(tmp_path / "update.zip", payload)

            result = updater.apply_update_safely(archive, base, new_version="1.0.1")

            for folder in ("jobs", "exports", "logs", "runtime"):
                with self.subTest(folder=folder):
                    self.assertEqual((base / folder / "keep.txt").read_bytes(), before[folder])
                    self.assertFalse((base / folder / "new.txt").exists())
                    self.assertFalse((base / folder / "nested").exists())
                    self.assertIn(f"{folder}/keep.txt", result.skipped_protected)
                    self.assertIn(f"{folder}/new.txt", result.skipped_protected)
                    self.assertIn(f"{folder.upper()}/upper.txt", result.skipped_protected)
            self.assertEqual((base / "studio.py").read_text(encoding="utf-8"), "# new studio\n")
            self.assertEqual((base / "VERSION").read_text(encoding="utf-8"), "1.0.1\n")

    def test_normal_update_cleans_staging_and_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            archive = make_zip(
                tmp_path / "update.zip",
                {"studio.py": "# new\n", "engine/runtime.py": "# runtime 2\n", "docs/guide.txt": "guide\n"},
            )
            result = updater.apply_update_safely(archive, base, new_version="v1.0.1")
            self.assertEqual(result.version, "1.0.1")
            self.assertEqual(result.created_files, ["docs/guide.txt"])
            self.assertIn("studio.py", result.updated_files)
            self.assertEqual((base / "VERSION").read_text(encoding="utf-8"), "1.0.1\n")
            self.assertEqual((base / "docs" / "guide.txt").read_text(encoding="utf-8"), "guide\n")
            leftovers = [p.name for p in base.iterdir() if p.name.startswith(("_backup", "_update"))]
            self.assertEqual(leftovers, [])

    def test_forced_failure_rolls_back_existing_and_new_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            archive = make_zip(
                tmp_path / "update.zip",
                {
                    "studio.py": "# broken new studio\n",
                    "engine/runtime.py": "# broken runtime\n",
                    "engine/added.py": "# added\n",
                    "newdir/deep/new.txt": "new\n",
                },
            )
            with self.assertRaises(UpdateApplyError) as ctx:
                updater.apply_update_safely(archive, base, new_version="1.0.1", fail_after=2)
            self.assertTrue(ctx.exception.rollback_performed)

            self.assertEqual((base / "studio.py").read_text(encoding="utf-8"), "# old studio\n")
            self.assertEqual((base / "engine" / "runtime.py").read_text(encoding="utf-8"), "# old runtime\n")
            self.assertFalse((base / "engine" / "added.py").exists())
            self.assertFalse((base / "newdir").exists())
            self.assertEqual((base / "VERSION").read_text(encoding="utf-8"), "1.0.0\n")
            self.assertEqual((base / "keep_me.txt").read_text(encoding="utf-8"), "user notes\n")
            leftovers = [p.name for p in base.iterdir() if p.name.startswith(("_backup", "_update")) or ".tensora-" in p.name]
            self.assertEqual(leftovers, [])
            # No temp files inside subfolders either.
            self.assertEqual(list((base / "engine").glob("*.tensora-*")), [])

    def test_fault_hook_triggers_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            archive = make_zip(
                tmp_path / "update.zip",
                {"a.txt": "new-a\n", "b.txt": "new-b\n", "c.txt": "new-c\n"},
            )

            def hook(rel: str, index: int) -> None:
                if rel == "b.txt":
                    raise RuntimeError("injected fault")

            with self.assertRaises(UpdateApplyError) as ctx:
                updater.apply_update_safely(archive, base, fault_hook=hook)
            self.assertTrue(ctx.exception.rollback_performed)
            self.assertFalse((base / "a.txt").exists())
            self.assertFalse((base / "b.txt").exists())
            self.assertFalse((base / "c.txt").exists())
            self.assertEqual((base / "studio.py").read_text(encoding="utf-8"), "# old studio\n")

    def test_rollback_restores_version_when_payload_replaced_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            archive = make_zip(
                tmp_path / "update.zip",
                {"VERSION": "9.9.9\n", "studio.py": "# new\n", "engine/runtime.py": "# new\n"},
            )
            with self.assertRaises(UpdateApplyError):
                updater.apply_update_safely(archive, base, new_version="1.0.1", fail_after=2)
            self.assertEqual((base / "VERSION").read_text(encoding="utf-8"), "1.0.0\n")

    def test_unsafe_archive_changes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            archive = make_zip(tmp_path / "evil.zip", {"studio.py": "# new\n", "../../evil.txt": "pwned"})
            with self.assertRaises(UnsafeArchiveError):
                updater.apply_update_safely(archive, base)
            self.assertEqual((base / "studio.py").read_text(encoding="utf-8"), "# old studio\n")
            self.assertFalse((tmp_path / "evil.txt").exists())
            self.assertFalse((base / updater.STAGE_DIR_NAME).exists())
            self.assertFalse((base / updater.BACKUP_DIR_NAME).exists())

    def test_archive_with_only_protected_files_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            archive = make_zip(tmp_path / "protected.zip", {"settings.json": "HACKED", "models/x.npz": "HACKED"})
            with self.assertRaises(UpdateError):
                updater.apply_update_safely(archive, base)
            self.assertEqual((base / "settings.json").read_text(encoding="utf-8"), '{"user":true}')

    def test_recovers_leftover_backup_before_new_update(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            # Simulate a crash after backing up: studio.py was changed ("partial")
            # and _backup_prev holds the original.
            (base / "studio.py").write_text("# partial\n", encoding="utf-8")
            backup_dir = base / updater.BACKUP_DIR_NAME
            backup_dir.mkdir()
            (backup_dir / "studio.py").write_text("# original\n", encoding="utf-8")
            manifest = {"schema": 1, "version": "1.0.1", "entries": [{"path": "studio.py", "existed": True}]}
            (base / updater.BACKUP_MANIFEST_NAME).write_text(json.dumps(manifest), encoding="utf-8")

            archive = make_zip(tmp_path / "update.zip", {"other.txt": "new\n"})
            result = updater.apply_update_safely(archive, base)
            self.assertTrue(result.applied)
            # Recovered to the backed-up original, then the new update overlaid on top.
            self.assertEqual((base / "studio.py").read_text(encoding="utf-8"), "# original\n")
            self.assertEqual((base / "other.txt").read_text(encoding="utf-8"), "new\n")
            self.assertFalse(backup_dir.exists())
            self.assertFalse((base / updater.BACKUP_MANIFEST_NAME).exists())

    def test_leftover_backup_without_manifest_refuses_to_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            (base / updater.BACKUP_DIR_NAME).mkdir()
            (base / updater.BACKUP_DIR_NAME / "studio.py").write_text("# backup\n", encoding="utf-8")
            archive = make_zip(tmp_path / "update.zip", {"studio.py": "# new\n"})
            with self.assertRaises(UpdateError):
                updater.apply_update_safely(archive, base)
            self.assertEqual((base / "studio.py").read_text(encoding="utf-8"), "# old studio\n")
            self.assertTrue((base / updater.BACKUP_DIR_NAME).exists())


class StudioRunningTests(unittest.TestCase):
    """studio.py holds tmp/studio.lock while running; the updater must refuse."""

    def _hold_lock(self, lock_path: Path):
        handle = open(lock_path, "r+b")
        handle.seek(0)
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return handle

    def _release_lock(self, handle) -> None:
        try:
            handle.seek(0)
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        finally:
            handle.close()

    def test_lock_path_matches_studio_py(self):
        base = Path("/tmp/tensora-install")
        self.assertEqual(updater.studio_lock_path(base), base / "tmp" / "studio.lock")

    def test_missing_lock_file_means_not_running(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_base(Path(tmp))
            self.assertFalse((base / "tmp" / "studio.lock").exists())
            self.assertFalse(updater.is_studio_running(base))
            # The probe must not create the lock file either.
            self.assertFalse((base / "tmp" / "studio.lock").exists())

    def test_update_refused_while_studio_lock_is_held(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            lock_path = updater.studio_lock_path(base)
            lock_path.write_bytes(b"")
            archive = make_zip(tmp_path / "update.zip", {"studio.py": "# new\n", "engine/runtime.py": "# new\n"})

            self.assertFalse(updater.is_studio_running(base))
            handle = self._hold_lock(lock_path)
            try:
                self.assertTrue(updater.is_studio_running(base))
                with self.assertRaises(UpdateError) as ctx:
                    updater.apply_update_safely(archive, base, new_version="1.0.1")
                self.assertIn("studio.lock", str(ctx.exception))
                self.assertIn("running", str(ctx.exception).lower())
                # Nothing was touched or staged.
                self.assertEqual((base / "studio.py").read_text(encoding="utf-8"), "# old studio\n")
                self.assertEqual((base / "engine" / "runtime.py").read_text(encoding="utf-8"), "# old runtime\n")
                self.assertEqual((base / "VERSION").read_text(encoding="utf-8"), "1.0.0\n")
                self.assertFalse((base / updater.STAGE_DIR_NAME).exists())
                self.assertFalse((base / updater.BACKUP_DIR_NAME).exists())
                self.assertFalse((base / updater.BACKUP_MANIFEST_NAME).exists())
            finally:
                self._release_lock(handle)

            self.assertEqual(lock_path.read_bytes(), b"")
            # Once Studio has exited (lock released) the same update applies.
            self.assertFalse(updater.is_studio_running(base))
            result = updater.apply_update_safely(archive, base, new_version="1.0.1")
            self.assertTrue(result.applied)
            self.assertEqual((base / "studio.py").read_text(encoding="utf-8"), "# new\n")
            self.assertEqual((base / "VERSION").read_text(encoding="utf-8"), "1.0.1\n")


# ---------------------------------------------------------------------------
# End-to-end: download -> SHA-256 verify -> apply
# ---------------------------------------------------------------------------


class DownloadAndApplyTests(unittest.TestCase):
    def _release_and_routes(self, tmp_path: Path, payload: bytes, sums_override: str | None = None):
        zip_url = "https://example.test/TENSORA-3D-Studio-1.0.1.zip"
        sums_url = "https://example.test/SHA256SUMS.txt"
        exe_url = "https://example.test/TENSORA-3D-Studio-Launcher.exe"
        sums_text = sums_override if sums_override is not None else f"{sha256_bytes(payload)}  TENSORA-3D-Studio-1.0.1.zip\n" + "f" * 64 + "  TENSORA-3D-Studio-Launcher.exe\n"
        release_json = make_release_json(
            tmp_path / "release.json",
            assets=[
                {"name": "TENSORA-3D-Studio-1.0.1.zip", "browser_download_url": zip_url, "size": len(payload), "digest": None},
                {"name": "TENSORA-3D-Studio-Launcher.exe", "browser_download_url": exe_url, "size": 1, "digest": None},
                {"name": "SHA256SUMS.txt", "browser_download_url": sums_url, "size": len(sums_text), "digest": None},
            ],
        )
        release = updater.load_release_json(release_json)
        routes = {
            zip_url: payload,
            sums_url: sums_text.encode("utf-8"),
            exe_url: b"exe",
            updater.LATEST_RELEASE_URL.format(repo=updater.DEFAULT_REPO): release_json.read_bytes(),
        }
        return release, routes, zip_url, sums_url

    def test_download_verify_and_apply(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            payload = make_zip(
                tmp_path / "payload-source.zip",
                {"studio.py": "# v1.0.1 studio\n", "engine/runtime.py": "# v1.0.1 runtime\n", "new_feature.py": "# new\n"},
            ).read_bytes()
            release, routes, zip_url, sums_url = self._release_and_routes(tmp_path, payload)
            calls: list = []

            result = updater.download_and_apply_update(release, base, urlopen_func=make_fake_urlopen(routes, calls))

            self.assertEqual(result.version, "1.0.1")
            self.assertEqual((base / "studio.py").read_text(encoding="utf-8"), "# v1.0.1 studio\n")
            self.assertEqual((base / "new_feature.py").read_text(encoding="utf-8"), "# new\n")
            self.assertEqual((base / "VERSION").read_text(encoding="utf-8"), "1.0.1\n")
            self.assertEqual((base / "models" / "v4_0" / "gnm_body.npz").read_bytes(), b"model-weights")
            self.assertEqual([c["url"] for c in calls], [sums_url, zip_url])
            leftovers = [p.name for p in base.iterdir() if p.name.startswith(("_backup", "_update"))]
            self.assertEqual(leftovers, [])

    def test_checksum_mismatch_aborts_before_apply(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            payload = make_zip(tmp_path / "payload-source.zip", {"studio.py": "# tampered\n"}).read_bytes()
            release, routes, _zip_url, _sums_url = self._release_and_routes(
                tmp_path, payload, sums_override=f"{'0' * 64}  TENSORA-3D-Studio-1.0.1.zip\n"
            )
            with self.assertRaises(ChecksumMismatchError):
                updater.download_and_apply_update(release, base, urlopen_func=make_fake_urlopen(routes))
            self.assertEqual((base / "studio.py").read_text(encoding="utf-8"), "# old studio\n")
            self.assertEqual((base / "VERSION").read_text(encoding="utf-8"), "1.0.0\n")
            self.assertFalse((base / updater.STAGE_DIR_NAME).exists())

    def test_missing_sums_entry_aborts(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            payload = make_zip(tmp_path / "payload-source.zip", {"studio.py": "# new\n"}).read_bytes()
            release, routes, _zip_url, _sums_url = self._release_and_routes(
                tmp_path, payload, sums_override=f"{'a' * 64}  something-else.zip\n"
            )
            calls: list = []
            with self.assertRaises(UpdateError):
                updater.download_and_apply_update(release, base, urlopen_func=make_fake_urlopen(routes, calls))
            # Only the checksum file was fetched; the archive was never downloaded.
            self.assertEqual(len(calls), 1)
            self.assertEqual((base / "studio.py").read_text(encoding="utf-8"), "# old studio\n")

    def test_release_without_checksum_asset_is_refused(self):
        release = ReleaseInfo(
            tag_name="v1.0.1",
            version=updater.parse_version("1.0.1"),
            assets=(ReleaseAsset(name="TENSORA-3D-Studio-1.0.1.zip", url="https://example.test/a.zip"),),
        )
        with tempfile.TemporaryDirectory() as tmp:
            base = make_base(Path(tmp))
            with self.assertRaises(UpdateError):
                updater.download_and_apply_update(release, base, urlopen_func=make_fake_urlopen({}))
            self.assertEqual((base / "studio.py").read_text(encoding="utf-8"), "# old studio\n")

    def test_github_asset_digest_cross_check(self):
        payload = b"whatever"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            release = ReleaseInfo(
                tag_name="v1.0.1",
                version=updater.parse_version("1.0.1"),
                assets=(
                    ReleaseAsset(
                        name="TENSORA-3D-Studio-1.0.1.zip",
                        url="https://example.test/TENSORA-3D-Studio-1.0.1.zip",
                        digest="sha256:" + "1" * 64,
                    ),
                    ReleaseAsset(name="SHA256SUMS.txt", url="https://example.test/SHA256SUMS.txt"),
                ),
            )
            sums = f"{sha256_bytes(payload)}  TENSORA-3D-Studio-1.0.1.zip\n"
            with self.assertRaises(ChecksumMismatchError):
                updater.download_and_apply_update(
                    release,
                    base,
                    urlopen_func=make_fake_urlopen({"https://example.test/SHA256SUMS.txt": sums.encode()}),
                )
            self.assertEqual((base / "studio.py").read_text(encoding="utf-8"), "# old studio\n")

    def test_download_apply_rolls_back_on_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            payload = make_zip(
                tmp_path / "payload-source.zip",
                {"studio.py": "# v1.0.1\n", "engine/runtime.py": "# v1.0.1\n"},
            ).read_bytes()
            release, routes, _zip_url, _sums_url = self._release_and_routes(tmp_path, payload)
            with self.assertRaises(UpdateApplyError) as ctx:
                updater.download_and_apply_update(release, base, urlopen_func=make_fake_urlopen(routes), fail_after=1)
            self.assertTrue(ctx.exception.rollback_performed)
            self.assertEqual((base / "studio.py").read_text(encoding="utf-8"), "# old studio\n")
            self.assertEqual((base / "engine" / "runtime.py").read_text(encoding="utf-8"), "# old runtime\n")
            self.assertEqual((base / "VERSION").read_text(encoding="utf-8"), "1.0.0\n")


# ---------------------------------------------------------------------------
# Launcher (consent dialog logic, dry-run, check-only)
# ---------------------------------------------------------------------------


class LauncherTests(unittest.TestCase):
    def test_prompt_text_matches_required_wording(self):
        plan = {
            "current_version": "1.0.0",
            "latest_version": "1.0.2",
            "latest_tag": "v1.0.2",
            "release": {"notes": "- 고친 점 하나\n- 고친 점 둘", "url": "https://example.test/r"},
        }
        message, details = launcher.build_update_prompt(plan)
        self.assertEqual(message, "새 버전 v1.0.2가 있습니다 — 지금 업데이트 / 나중에")
        self.assertIn("지금 업데이트", details)
        self.assertIn("나중에", details)
        self.assertIn("고친 점 하나", details)

    def test_console_prompt_accepts_only_explicit_yes(self):
        printed: list[str] = []
        yes = launcher.ask_update_consent_console(
            "msg", "details", input_func=lambda _prompt: "y", print_func=printed.append, is_tty=True
        )
        self.assertTrue(yes)
        for answer in ["", "n", "no", "아니"]:
            self.assertFalse(
                launcher.ask_update_consent_console(
                    "msg", "details", input_func=lambda _p, a=answer: a, print_func=printed.append, is_tty=True
                )
            )
        # EOF (closed stdin) defaults to "나중에".
        def eof(_prompt):
            raise EOFError

        self.assertFalse(
            launcher.ask_update_consent_console("msg", "details", input_func=eof, print_func=printed.append, is_tty=True)
        )
        # Non-interactive stdin never blocks and never installs.
        self.assertFalse(
            launcher.ask_update_consent_console(
                "msg", "details", input_func=lambda _p: "y", print_func=printed.append, is_tty=False
            )
        )

    def test_consent_prefers_gui_and_falls_back_to_console(self):
        plan = {"current_version": "1.0.0", "latest_version": "1.0.1", "release": {"notes": "notes"}}
        seen: dict[str, str] = {}

        def gui_yes(message, details):
            seen["message"] = message
            return True

        self.assertTrue(launcher.ask_update_consent(plan, gui_func=gui_yes, console_func=lambda m, d: self.fail("console used")))
        self.assertEqual(seen["message"], "새 버전 v1.0.1가 있습니다 — 지금 업데이트 / 나중에")

        self.assertFalse(launcher.ask_update_consent(plan, gui_func=lambda m, d: False, console_func=lambda m, d: True))
        self.assertTrue(launcher.ask_update_consent(plan, gui_func=lambda m, d: None, console_func=lambda m, d: True))
        self.assertTrue(launcher.ask_update_consent(plan, no_gui=True, gui_func=lambda m, d: False, console_func=lambda m, d: True))

    def test_check_only_json_with_release_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            release_json = make_release_json(tmp_path / "release.json")
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                rc = launcher.run(
                    ["--check-only", "--base-dir", str(base), "--release-json", str(release_json), "--json"]
                )
            self.assertEqual(rc, 0)
            result = json.loads(buffer.getvalue())
            self.assertEqual(result["status"], "update_available")
            self.assertTrue(result["can_apply"])
            self.assertEqual((base / "studio.py").read_text(encoding="utf-8"), "# old studio\n")

    def test_dry_run_offers_update_but_never_installs_or_launches(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            release_json = make_release_json(tmp_path / "release.json", body="- 새 기능")
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                rc = launcher.run(["--dry-run", "--base-dir", str(base), "--release-json", str(release_json)])
            output = buffer.getvalue()
            self.assertEqual(rc, 0)
            self.assertIn("[dry-run] 새 버전 v1.0.1가 있습니다 — 지금 업데이트 / 나중에", output)
            self.assertIn("- 새 기능", output)
            self.assertIn("동의 없이 자동 설치하지 않습니다", output)
            self.assertIn("would launch: cmd.exe /c", output)
            self.assertEqual((base / "studio.py").read_text(encoding="utf-8"), "# old studio\n")
            self.assertEqual((base / "VERSION").read_text(encoding="utf-8"), "1.0.0\n")
            self.assertFalse((base / updater.STAGE_DIR_NAME).exists())

    def test_update_check_failure_does_not_block_startup(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), mock.patch.object(sys, "stderr", err):
                rc = launcher.run(
                    ["--dry-run", "--base-dir", str(base), "--release-json", str(tmp_path / "missing.json")]
                )
            self.assertEqual(rc, 0)
            self.assertIn("update check failed", err.getvalue())
            self.assertIn("would launch: cmd.exe /c", out.getvalue())

    def test_dry_run_handles_release_without_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            release_json = make_release_json(
                tmp_path / "release.json",
                assets=[{"name": "TENSORA-3D-Studio-Launcher.exe", "browser_download_url": "https://example.test/l.exe", "size": 1}],
            )
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                rc = launcher.run(["--dry-run", "--base-dir", str(base), "--release-json", str(release_json)])
            out = buffer.getvalue()
            self.assertEqual(rc, 0)
            self.assertIn("자동 업데이트 패키지를 확인할 수 없어 건너뜁니다", out)
            self.assertIn("would launch: cmd.exe /c", out)

    def test_skip_update_check_and_up_to_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            release_json = make_release_json(tmp_path / "release.json", tag="v1.0.0")
            (base / "VERSION").write_text("1.0.0\n", encoding="utf-8")
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                rc = launcher.run(["--dry-run", "--base-dir", str(base), "--release-json", str(release_json)])
            self.assertEqual(rc, 0)
            out = buffer.getvalue()
            self.assertNotIn("새 버전", out)
            self.assertIn("would launch: cmd.exe /c", out)

            buffer = io.StringIO()
            with redirect_stdout(buffer):
                rc = launcher.run(["--dry-run", "--skip-update-check", "--base-dir", str(base)])
            self.assertEqual(rc, 0)
            self.assertIn("would launch: cmd.exe /c", buffer.getvalue())

    def test_launch_studio_on_non_windows_reports_clearly(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_base(Path(tmp))
            (base / "Start-TENSORA-3D-Studio.cmd").write_text("@echo off\r\n", encoding="utf-8")
            if sys.platform == "win32":
                self.skipTest("non-Windows behaviour")
            err = io.StringIO()
            with mock.patch.object(sys, "stderr", err):
                rc = launcher.launch_studio(base)
            self.assertEqual(rc, 2)
            self.assertIn("Windows", err.getvalue())

    def test_launch_command_targets_existing_cmd(self):
        base = Path("/tmp/tensora-install")
        self.assertEqual(
            launcher.launch_command(base),
            ["cmd.exe", "/c", str(base / "Start-TENSORA-3D-Studio.cmd")],
        )

    def test_dry_run_json_stdout_is_pure_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            release_json = make_release_json(tmp_path / "release.json", body="- 새 기능")
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), mock.patch.object(sys, "stderr", err):
                rc = launcher.run(
                    ["--dry-run", "--json", "--base-dir", str(base), "--release-json", str(release_json)]
                )
            self.assertEqual(rc, 0)
            stdout = out.getvalue()
            data = json.loads(stdout)  # stdout must be JSON and nothing else
            self.assertTrue(data["dry_run"])
            self.assertEqual(data["update"], "would_prompt")
            self.assertEqual(data["latest_version"], "1.0.1")
            self.assertFalse(data["launched"])
            self.assertNotIn("[dry-run]", stdout)
            self.assertNotIn("새 버전", stdout)
            # The human-readable notices are still available on stderr.
            self.assertIn("[dry-run] 새 버전 v1.0.1가 있습니다", err.getvalue())
            self.assertIn("would launch: cmd.exe /c", err.getvalue())
            self.assertEqual((base / "studio.py").read_text(encoding="utf-8"), "# old studio\n")

            # Skip-check path and "no payload" path are pure JSON as well.
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), mock.patch.object(sys, "stderr", err):
                rc = launcher.run(
                    ["--dry-run", "--json", "--skip-update-check", "--base-dir", str(base)]
                )
            self.assertEqual(rc, 0)
            self.assertEqual(json.loads(out.getvalue())["update"], "skipped")

            bare = make_release_json(
                tmp_path / "bare.json",
                assets=[{"name": "TENSORA-3D-Studio-Launcher.exe", "browser_download_url": "https://example.test/l.exe", "size": 1}],
            )
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), mock.patch.object(sys, "stderr", err):
                rc = launcher.run(
                    ["--dry-run", "--json", "--base-dir", str(base), "--release-json", str(bare)]
                )
            self.assertEqual(rc, 0)
            self.assertEqual(json.loads(out.getvalue())["update"], "not_applicable")

            # Update check failure: warning stays on stderr, stdout is still JSON.
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), mock.patch.object(sys, "stderr", err):
                rc = launcher.run(
                    ["--dry-run", "--json", "--base-dir", str(base), "--release-json", str(tmp_path / "missing.json")]
                )
            self.assertEqual(rc, 0)
            self.assertEqual(json.loads(out.getvalue())["update"], "check_failed")
            self.assertIn("update check failed", err.getvalue())

    def test_update_only_applies_without_launching_studio(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            payload = make_zip(tmp_path / "payload.zip", {"studio.py": "# updated 1.0.1\n"}).read_bytes()
            sums = f"{sha256_bytes(payload)}  TENSORA-3D-Studio-1.0.1.zip\n".encode("utf-8")
            release_json = make_release_json(tmp_path / "release.json")
            routes = {
                "https://example.test/TENSORA-3D-Studio-1.0.1.zip": payload,
                "https://example.test/SHA256SUMS.txt": sums,
            }
            out = io.StringIO()
            with (
                redirect_stdout(out),
                mock.patch.object(launcher, "ask_update_consent", return_value=True),
                mock.patch.object(launcher, "launch_studio") as mock_launch,
                mock.patch.object(updater.urllib.request, "urlopen", side_effect=make_fake_urlopen(routes)),
            ):
                rc = launcher.run(
                    ["--update-only", "--json", "--base-dir", str(base), "--release-json", str(release_json)]
                )
            self.assertEqual(rc, 0)
            data = json.loads(out.getvalue())
            self.assertEqual(data["update"], "applied")
            self.assertFalse(data["launched"])
            mock_launch.assert_not_called()
            self.assertEqual((base / "studio.py").read_text(encoding="utf-8"), "# updated 1.0.1\n")
            self.assertEqual((base / "VERSION").read_text(encoding="utf-8"), "1.0.1\n")

    def test_update_only_declined_or_error_never_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            release_json = make_release_json(tmp_path / "release.json")
            out = io.StringIO()
            with (
                redirect_stdout(out),
                mock.patch.object(launcher, "ask_update_consent", return_value=False),
                mock.patch.object(launcher, "launch_studio") as mock_launch,
            ):
                rc = launcher.run(
                    ["--update-only", "--json", "--base-dir", str(base), "--release-json", str(release_json)]
                )
            self.assertEqual(rc, 0)
            data = json.loads(out.getvalue())
            self.assertEqual(data["update"], "declined")
            self.assertFalse(data["launched"])
            mock_launch.assert_not_called()
            self.assertEqual((base / "VERSION").read_text(encoding="utf-8"), "1.0.0\n")


# ---------------------------------------------------------------------------
# CLI (updater.py)
# ---------------------------------------------------------------------------


class CliTests(unittest.TestCase):
    def _run_cli(self, argv: list[str]) -> tuple[int, str]:
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            rc = updater.main(argv)
        return rc, buffer.getvalue()

    def test_current_version_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = make_base(Path(tmp))
            rc, out = self._run_cli(["--current-version", "--base-dir", str(base)])
            self.assertEqual((rc, out.strip()), (0, "1.0.0"))
            rc, out = self._run_cli(["--current-version", "--base-dir", str(base), "--json"])
            self.assertEqual(json.loads(out), {"current_version": "1.0.0"})

    def test_check_cli_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            release_json = make_release_json(tmp_path / "release.json")
            rc, out = self._run_cli(
                ["--check", "--base-dir", str(base), "--release-json", str(release_json), "--json"]
            )
            self.assertEqual(rc, 0)
            data = json.loads(out)
            self.assertEqual(data["status"], "update_available")
            self.assertEqual(data["latest_version"], "1.0.1")

            rc, out = self._run_cli(
                ["--check", "--base-dir", str(base), "--release-json", str(release_json)]
            )
            self.assertEqual(rc, 0)
            self.assertIn("update available", out)
            self.assertIn("TENSORA-3D-Studio-1.0.1.zip", out)

            rc, out = self._run_cli(
                ["--check", "--base-dir", str(base), "--release-json", str(tmp_path / "nope.json"), "--json"]
            )
            self.assertEqual(rc, 1)
            self.assertEqual(json.loads(out)["status"], "error")

    def test_apply_local_zip_with_yes(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            files = {
                "studio.py": "# cli new studio\n",
                "engine/runtime.py": "# cli new runtime\n",
                "VERSION": "9.9.9\n",
                "settings.json": "HACKED",
                "newfile.txt": "hello\n",
            }
            archive = make_zip(tmp_path / "TENSORA-3D-Studio-1.0.1.zip", files)
            sums = write_archive_sums(tmp_path / "SHA256SUMS.txt", archive, {"TENSORA-3D-Studio-Launcher.exe": b"exe"})

            rc, out = self._run_cli(
                [
                    "--apply",
                    "--zip",
                    str(archive),
                    "--sums",
                    str(sums),
                    "--base-dir",
                    str(base),
                    "--new-version",
                    "1.0.1",
                    "--yes",
                    "--json",
                ]
            )
            self.assertEqual(rc, 0, out)
            data = json.loads(out)
            self.assertTrue(data["ok"])
            self.assertEqual(data["version"], "1.0.1")
            self.assertIn("settings.json", data["skipped_protected"])
            self.assertEqual((base / "studio.py").read_text(encoding="utf-8"), "# cli new studio\n")
            self.assertEqual((base / "VERSION").read_text(encoding="utf-8"), "1.0.1\n")
            self.assertEqual((base / "settings.json").read_text(encoding="utf-8"), '{"user":true}')
            self.assertEqual((base / "newfile.txt").read_text(encoding="utf-8"), "hello\n")

    def test_apply_without_yes_is_refused_when_non_interactive(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            files = {"studio.py": "# new\n"}
            archive = make_zip(tmp_path / "TENSORA-3D-Studio-1.0.1.zip", files)
            sums = write_archive_sums(tmp_path / "SHA256SUMS.txt", archive)
            with mock.patch.object(sys, "stdin", io.StringIO()):
                rc, out = self._run_cli(
                    [
                        "--apply",
                        "--zip",
                        str(archive),
                        "--sums",
                        str(sums),
                        "--base-dir",
                        str(base),
                        "--new-version",
                        "1.0.1",
                        "--json",
                    ]
                )
            self.assertEqual(rc, 2)
            self.assertFalse(json.loads(out)["ok"])
            self.assertEqual((base / "studio.py").read_text(encoding="utf-8"), "# old studio\n")

    def test_apply_local_zip_rejects_checksum_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            archive = make_zip(tmp_path / "TENSORA-3D-Studio-1.0.1.zip", {"studio.py": "# new\n"})
            sums = tmp_path / "SHA256SUMS.txt"
            sums.write_text(f"{'0' * 64}  TENSORA-3D-Studio-1.0.1.zip\n", encoding="utf-8")
            rc, out = self._run_cli(
                [
                    "--apply",
                    "--zip",
                    str(archive),
                    "--sums",
                    str(sums),
                    "--base-dir",
                    str(base),
                    "--new-version",
                    "1.0.1",
                    "--yes",
                    "--json",
                ]
            )
            self.assertEqual(rc, 1)
            data = json.loads(out)
            self.assertFalse(data["ok"])
            self.assertIn("SHA-256", data["error"])
            self.assertEqual((base / "studio.py").read_text(encoding="utf-8"), "# old studio\n")
            self.assertEqual((base / "VERSION").read_text(encoding="utf-8"), "1.0.0\n")

    def test_apply_local_zip_requires_sums(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            archive = make_zip(tmp_path / "TENSORA-3D-Studio-1.0.1.zip", {"studio.py": "# new\n"})
            rc, out = self._run_cli(
                ["--apply", "--zip", str(archive), "--base-dir", str(base), "--yes", "--json"]
            )
            self.assertEqual(rc, 1)
            self.assertIn("--sums", json.loads(out)["error"])
            self.assertEqual((base / "studio.py").read_text(encoding="utf-8"), "# old studio\n")

    def test_apply_local_zip_declined_leaves_files_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            files = {
                "studio.py": "# new studio\n",
                "engine/runtime.py": "# new runtime\n",
                "newfile.txt": "hello\n",
            }
            archive = make_zip(tmp_path / "TENSORA-3D-Studio-1.0.1.zip", files)
            sums = write_archive_sums(tmp_path / "SHA256SUMS.txt", archive)

            class FakeTty(io.StringIO):
                def isatty(self) -> bool:
                    return True

            prompts: list[str] = []

            def fake_input(prompt: str = "") -> str:
                prompts.append(prompt)
                return "n"

            with mock.patch.object(sys, "stdin", FakeTty("n\n")), mock.patch("builtins.input", side_effect=fake_input):
                rc, out = self._run_cli(
                    [
                        "--apply",
                        "--zip",
                        str(archive),
                        "--sums",
                        str(sums),
                        "--base-dir",
                        str(base),
                        "--new-version",
                        "1.0.1",
                        "--json",
                    ]
                )
            self.assertEqual(rc, 0)
            self.assertIn("적용할까요?", out)
            self.assertEqual(len(prompts), 1)
            self.assertIn("지금 업데이트할까요?", prompts[0])
            data = json.loads(out.strip().splitlines()[-1])
            self.assertTrue(data["ok"])
            self.assertEqual(data["status"], "declined")
            # Declined: not a single file changed, no staging/backup left behind.
            self.assertEqual((base / "studio.py").read_text(encoding="utf-8"), "# old studio\n")
            self.assertEqual((base / "engine" / "runtime.py").read_text(encoding="utf-8"), "# old runtime\n")
            self.assertEqual((base / "VERSION").read_text(encoding="utf-8"), "1.0.0\n")
            self.assertFalse((base / "newfile.txt").exists())
            self.assertEqual(
                [p.name for p in base.iterdir() if p.name.startswith(("_backup", "_update"))],
                [],
            )

    def test_apply_local_zip_fail_after_reports_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            files = {"studio.py": "# new\n", "engine/runtime.py": "# new runtime\n"}
            archive = make_zip(tmp_path / "TENSORA-3D-Studio-1.0.1.zip", files)
            sums = write_archive_sums(tmp_path / "SHA256SUMS.txt", archive)
            rc, out = self._run_cli(
                [
                    "--apply",
                    "--zip",
                    str(archive),
                    "--sums",
                    str(sums),
                    "--base-dir",
                    str(base),
                    "--new-version",
                    "1.0.1",
                    "--yes",
                    "--fail-after",
                    "1",
                    "--json",
                ]
            )
            self.assertEqual(rc, 1)
            data = json.loads(out)
            self.assertFalse(data["ok"])
            self.assertTrue(data["rolled_back"])
            self.assertEqual((base / "studio.py").read_text(encoding="utf-8"), "# old studio\n")
            self.assertEqual((base / "engine" / "runtime.py").read_text(encoding="utf-8"), "# old runtime\n")
            self.assertEqual((base / "VERSION").read_text(encoding="utf-8"), "1.0.0\n")

    def test_apply_remote_up_to_date_returns_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            base = make_base(tmp_path)
            release_json = make_release_json(tmp_path / "release.json", tag="v1.0.0")
            rc, out = self._run_cli(
                ["--apply", "--base-dir", str(base), "--release-json", str(release_json), "--yes", "--json"]
            )
            self.assertEqual(rc, 0)
            self.assertEqual(json.loads(out)["status"], "up_to_date")

    def test_no_mode_prints_help(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            rc = updater.main([])
        self.assertEqual(rc, 2)
        self.assertIn("--check", buffer.getvalue())


class WorkflowNotesTests(unittest.TestCase):
    """Regression guard for the release-notes $VERSION substitution."""

    def setUp(self):
        self.workflow = (ROOT / ".github" / "workflows" / "build-launcher.yml").read_text(encoding="utf-8")

    def test_release_notes_heredoc_is_quoted_and_version_is_substituted(self):
        self.assertIn("<<'EOF'", self.workflow)
        self.assertIn("TENSORA 3D Studio $VERSION — draft release", self.workflow)
        self.assertIn('sed "s/[$]VERSION/${VERSION}/g"', self.workflow)
        self.assertNotIn("--notes-file -", self.workflow)
        self.assertIn('--notes-file "$NOTES_FILE"', self.workflow)


if __name__ == "__main__":
    unittest.main(verbosity=2)
