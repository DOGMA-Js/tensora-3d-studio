#!/usr/bin/env python3
"""TENSORA 3D Studio — lightweight launcher updater.

Checks GitHub Releases for a newer version, downloads the release payload ZIP,
verifies it against ``SHA256SUMS.txt`` and applies it to the installation
folder without ever touching user data.

Python 3.12 standard library only: no third-party packages are required.

Safety model
------------
* Network failures never block the application from starting; callers catch
  :class:`UpdateError` and continue to launch Studio.
* Every downloaded archive is verified against its expected SHA-256 before it
  is opened. A mismatch deletes the file immediately and stops the install.
* Archives are extracted through :func:`safe_extract_zip`, which rejects
  absolute paths, ``..`` traversal, drive-qualified paths, symlink entries,
  Windows reserved device names (``CON``, ``NUL``, ``COM1`` … including
  ``CON.txt``) and oversized payloads (Zip Slip / Zip Bomb).
* Only ``https://`` URLs are accepted for release metadata and downloads.
* Paths named in :data:`PROTECTED_NAMES` (``.venv``, ``models``, ``outputs``,
  ``projects``, ``tmp``, ``config``, ``jobs``, ``exports``, ``logs``,
  ``runtime``, ``settings.json``, ``.env``, ``launcher-settings.json``,
  ``.git``) are never written, backed up or deleted by an update. Archive
  members that target them are skipped before extraction, by their original
  archive path (case-insensitively).
* An update is refused while Studio is running: ``studio.py`` holds
  ``tmp/studio.lock`` (``msvcrt.locking`` / ``fcntl.flock``) and the updater
  probes that same lock read-only before touching anything.
* Updates are staged inside the installation folder, existing files are
  copied to ``_backup_prev`` first, and each file is swapped atomically with
  ``os.replace``. Any failure triggers an automatic rollback from the backup.

CLI
---
    python launcher_app/updater.py --check
    python launcher_app/updater.py --apply
    python launcher_app/updater.py --current-version
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import hmac
import json
import os
import re
import shutil
import ssl
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Iterable, Mapping

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DEFAULT_REPO = "DOGMA-Js/tensora-3d-studio"
DEFAULT_CURRENT_VERSION = "1.0.0"
VERSION_FILE = "VERSION"
GITHUB_API_BASE = "https://api.github.com"
LATEST_RELEASE_URL = GITHUB_API_BASE + "/repos/{repo}/releases/latest"
USER_AGENT = "TENSORA-3D-Studio-Launcher"
GITHUB_API_VERSION = "2022-11-28"
SHA256SUMS_NAME = "SHA256SUMS.txt"
LAUNCHER_EXE_NAME = "TENSORA-3D-Studio-Launcher.exe"
START_SCRIPT_NAME = "Start-TENSORA-3D-Studio.cmd"

DEFAULT_HTTP_TIMEOUT = 5.0
DEFAULT_DOWNLOAD_TIMEOUT = 30.0
MAX_RELEASE_JSON_BYTES = 2 * 1024 * 1024
MAX_SUMS_BYTES = 1 * 1024 * 1024
CHUNK_SIZE = 1024 * 1024

#: Folders and files that belong to the user or hold secret/runtime state.
#: An update must never overwrite, back up or delete any of them.
PROTECTED_NAMES: frozenset[str] = frozenset(
    {
        ".venv",
        "models",
        "outputs",
        "projects",
        "tmp",
        "config",
        "jobs",
        "exports",
        "logs",
        "runtime",
        "settings.json",
        ".env",
        "launcher-settings.json",
        ".git",
    }
)

#: Single-instance lock that ``studio.py`` holds (relative to the install folder)
#: while Studio is running. Only read when probing; never created or written here.
STUDIO_LOCK_RELATIVE = ("tmp", "studio.lock")

#: Internal names used while an update is staged/backed up. Archive members
#: that collide with them are skipped as well.
BACKUP_DIR_NAME = "_backup_prev"
STAGE_DIR_NAME = "_update_stage"
BACKUP_MANIFEST_NAME = "_backup_prev.manifest.json"
RESERVED_NAMES: frozenset[str] = frozenset({BACKUP_DIR_NAME, STAGE_DIR_NAME, BACKUP_MANIFEST_NAME})

MAX_ZIP_ENTRIES = 20_000
MAX_ZIP_UNCOMPRESSED_BYTES = 4 * 1024 * 1024 * 1024  # 4 GiB

_PROTECTED_CF = frozenset(name.casefold() for name in PROTECTED_NAMES)
_RESERVED_CF = frozenset(name.casefold() for name in RESERVED_NAMES)

#: Repository root (parent of ``launcher_app/``) — the default install folder.
DEFAULT_BASE_DIR = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


class UpdateError(Exception):
    """Base class for every updater failure that callers may recover from."""


class ReleaseNotFoundError(UpdateError):
    """The repository has no published GitHub Release yet (HTTP 404)."""


class ChecksumMismatchError(UpdateError):
    """A downloaded file did not match the expected SHA-256 and was discarded."""


class UnsafeArchiveError(UpdateError):
    """The archive contains an entry that could escape the install folder."""


class UpdateApplyError(UpdateError):
    """Applying an update failed. ``rollback_performed`` says if the old files
    were restored from ``_backup_prev``."""

    def __init__(
        self,
        message: str,
        *,
        rollback_performed: bool = False,
        rollback_errors: list[str] | None = None,
    ) -> None:
        super().__init__(message)
        self.rollback_performed = rollback_performed
        self.rollback_errors = list(rollback_errors or [])


# ---------------------------------------------------------------------------
# SemVer
# ---------------------------------------------------------------------------

_SEMVER_RE = re.compile(
    r"^(?P<major>0|[1-9]\d*)\.(?P<minor>0|[1-9]\d*)\.(?P<patch>0|[1-9]\d*)"
    r"(?:-(?P<pre>[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+(?P<build>[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$"
)


@dataclass(frozen=True)
class Version:
    """A parsed SemVer 2.0.0 version. Build metadata is ignored in precedence."""

    major: int
    minor: int
    patch: int
    prerelease: tuple[str, ...] = ()
    build: str = ""

    @property
    def is_prerelease(self) -> bool:
        return bool(self.prerelease)

    def core(self) -> tuple[int, int, int]:
        return (self.major, self.minor, self.patch)

    def precedence_key(self) -> tuple[Any, ...]:
        """Sort key implementing SemVer 2.0.0 section 11 precedence."""
        if not self.prerelease:
            # A normal release has higher precedence than any prerelease.
            return (self.core(), 1, ())
        identifiers = []
        for ident in self.prerelease:
            if ident.isdigit():
                identifiers.append((0, int(ident), ""))
            else:
                identifiers.append((1, 0, ident))
        return (self.core(), 0, tuple(identifiers))

    def __str__(self) -> str:
        text = f"{self.major}.{self.minor}.{self.patch}"
        if self.prerelease:
            text += "-" + ".".join(self.prerelease)
        if self.build:
            text += "+" + self.build
        return text


def parse_version(value: str | Version) -> Version:
    """Parse ``1.2.3``, ``v1.2.3``, ``1.2.3-rc.1+build.5`` into a :class:`Version`.

    A single leading ``v``/``V`` (as used by GitHub tags) is accepted.
    Raises ``ValueError`` for anything that is not SemVer ``MAJOR.MINOR.PATCH``.
    """
    if isinstance(value, Version):
        return value
    if not isinstance(value, str):
        raise ValueError(f"version must be a string, got {type(value).__name__}")
    text = value.strip()
    if text[:1] in ("v", "V"):
        text = text[1:]
    match = _SEMVER_RE.match(text)
    if not match:
        raise ValueError(f"not a SemVer version: {value!r}")
    prerelease = tuple(match.group("pre").split(".")) if match.group("pre") else ()
    return Version(
        major=int(match.group("major")),
        minor=int(match.group("minor")),
        patch=int(match.group("patch")),
        prerelease=prerelease,
        build=match.group("build") or "",
    )


def compare_versions(left: str | Version, right: str | Version) -> int:
    """Return -1, 0 or 1 comparing two versions by SemVer precedence."""
    lkey = parse_version(left).precedence_key()
    rkey = parse_version(right).precedence_key()
    return (lkey > rkey) - (lkey < rkey)


def is_newer_version(candidate: str | Version, current: str | Version) -> bool:
    """True when ``candidate`` has strictly higher SemVer precedence."""
    return compare_versions(candidate, current) > 0


def normalize_version_label(value: str | Version) -> str:
    """Return the canonical ``MAJOR.MINOR.PATCH[-pre]`` string for a version."""
    return str(parse_version(value))


# ---------------------------------------------------------------------------
# Local version resolution
# ---------------------------------------------------------------------------


def read_version_file(base_dir: str | os.PathLike[str] | None = None) -> str | None:
    """Read the ``VERSION`` file from an install folder; ``None`` if absent."""
    base = Path(base_dir) if base_dir is not None else DEFAULT_BASE_DIR
    version_path = base / VERSION_FILE
    try:
        if not version_path.is_file():
            return None
        text = version_path.read_text(encoding="utf-8-sig")
    except OSError:
        return None
    for line in text.splitlines():
        line = line.strip()
        if line:
            return line
    return None


def get_current_version(
    base_dir: str | os.PathLike[str] | None = None,
    *,
    override: str | None = None,
) -> str:
    """Resolve the installed version: explicit override → ``VERSION`` → default."""
    if override is not None and str(override).strip():
        return str(override).strip()
    from_file = read_version_file(base_dir)
    if from_file:
        return from_file
    return DEFAULT_CURRENT_VERSION


# ---------------------------------------------------------------------------
# GitHub Releases
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ReleaseAsset:
    name: str
    url: str
    size: int = 0
    digest: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "url": self.url, "size": self.size, "digest": self.digest}


@dataclass(frozen=True)
class ReleaseInfo:
    tag_name: str
    version: Version
    html_url: str = ""
    name: str = ""
    body: str = ""
    published_at: str = ""
    prerelease: bool = False
    assets: tuple[ReleaseAsset, ...] = ()

    def asset_named(self, name: str) -> ReleaseAsset | None:
        wanted = name.casefold()
        for asset in self.assets:
            if asset.name.casefold() == wanted:
                return asset
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "tag": self.tag_name,
            "version": str(self.version),
            "name": self.name,
            "url": self.html_url,
            "published_at": self.published_at,
            "prerelease": self.prerelease,
            "notes": self.body,
            "assets": [asset.to_dict() for asset in self.assets],
        }


def _ssl_context() -> ssl.SSLContext:
    return ssl.create_default_context()


def _build_request(url: str, *, accept: str, extra_headers: Mapping[str, str] | None = None) -> urllib.request.Request:
    headers = {
        "Accept": accept,
        "User-Agent": f"{USER_AGENT}/{DEFAULT_CURRENT_VERSION}",
    }
    if extra_headers:
        headers.update(extra_headers)
    return urllib.request.Request(url, headers=headers, method="GET")


def _is_https_url(url: str) -> bool:
    """True only for absolute ``https://`` URLs. Plain ``http://`` is rejected."""
    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    return parsed.scheme.lower() == "https" and bool(parsed.netloc)


def parse_release(data: Mapping[str, Any]) -> ReleaseInfo:
    """Convert a GitHub ``/releases/latest`` JSON object into :class:`ReleaseInfo`."""
    if not isinstance(data, Mapping):
        raise UpdateError("release data is not a JSON object")
    tag = data.get("tag_name")
    if not isinstance(tag, str) or not tag.strip():
        raise UpdateError("release has no tag_name")
    tag = tag.strip()
    try:
        version = parse_version(tag)
    except ValueError as exc:
        raise UpdateError(f"release tag is not SemVer: {tag!r}") from exc

    assets: list[ReleaseAsset] = []
    raw_assets = data.get("assets") or []
    if isinstance(raw_assets, list):
        for item in raw_assets:
            if not isinstance(item, Mapping):
                continue
            name = item.get("name")
            url = item.get("browser_download_url")
            if not isinstance(name, str) or not name or not isinstance(url, str):
                continue
            size = item.get("size") if isinstance(item.get("size"), int) else 0
            digest = item.get("digest") if isinstance(item.get("digest"), str) else None
            assets.append(ReleaseAsset(name=name, url=url, size=max(0, int(size)), digest=digest))

    return ReleaseInfo(
        tag_name=tag,
        version=version,
        html_url=str(data.get("html_url") or ""),
        name=str(data.get("name") or ""),
        body=str(data.get("body") or ""),
        published_at=str(data.get("published_at") or ""),
        prerelease=bool(data.get("prerelease")),
        assets=tuple(assets),
    )


def fetch_latest_release(
    repo: str = DEFAULT_REPO,
    *,
    timeout: float = DEFAULT_HTTP_TIMEOUT,
    urlopen_func: Callable[..., Any] | None = None,
) -> ReleaseInfo:
    """Query ``GET /repos/{repo}/releases/latest`` with TLS and a short timeout.

    Raises :class:`ReleaseNotFoundError` when no Release is published yet and
    :class:`UpdateError` for network, HTTP or JSON problems.
    """
    url = LATEST_RELEASE_URL.format(repo=urllib.parse.quote(repo, safe="/"))
    request = _build_request(
        url,
        accept="application/vnd.github+json",
        extra_headers={"X-GitHub-Api-Version": GITHUB_API_VERSION},
    )
    opener = urlopen_func or urllib.request.urlopen
    try:
        with opener(request, timeout=timeout, context=_ssl_context()) as response:
            raw = response.read(MAX_RELEASE_JSON_BYTES + 1)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise ReleaseNotFoundError(f"no published GitHub Release yet for {repo}") from exc
        if exc.code in (403, 429):
            raise UpdateError(f"GitHub API access denied or rate limited (HTTP {exc.code})") from exc
        raise UpdateError(f"GitHub API error (HTTP {exc.code})") from exc
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise UpdateError(f"update check failed: {exc}") from exc

    if len(raw) > MAX_RELEASE_JSON_BYTES:
        raise UpdateError("release JSON response is too large")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise UpdateError(f"invalid release JSON: {exc}") from exc
    return parse_release(data)


def load_release_json(path: str | os.PathLike[str]) -> ReleaseInfo:
    """Load a GitHub release JSON document from disk (offline checks/tests)."""
    source = Path(path)
    try:
        text = source.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise UpdateError(f"cannot read release JSON {source}: {exc}") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise UpdateError(f"invalid release JSON {source}: {exc}") from exc
    return parse_release(data)


def load_release(
    repo: str = DEFAULT_REPO,
    *,
    timeout: float = DEFAULT_HTTP_TIMEOUT,
    release_json_path: str | os.PathLike[str] | None = None,
    urlopen_func: Callable[..., Any] | None = None,
) -> ReleaseInfo:
    """Load release metadata from a local JSON file or the GitHub API."""
    if release_json_path is not None:
        return load_release_json(release_json_path)
    return fetch_latest_release(repo, timeout=timeout, urlopen_func=urlopen_func)


def find_checksum_asset(release: ReleaseInfo) -> ReleaseAsset | None:
    """Locate the ``SHA256SUMS.txt`` release asset (name match, case-insensitive)."""
    return release.asset_named(SHA256SUMS_NAME)


def select_update_asset(release: ReleaseInfo) -> ReleaseAsset | None:
    """Pick the application payload ZIP from the release assets.

    ``*-source*`` archives are ignored (GitHub's auto-generated source zips are
    never attached as release assets, but a mirror might include one). When
    several ZIPs remain, the one whose name carries the release version wins;
    an ambiguous release raises :class:`UpdateError` instead of guessing.
    """
    zips = [
        asset
        for asset in release.assets
        if asset.name.lower().endswith(".zip") and "source" not in asset.name.casefold()
    ]
    if not zips:
        return None
    version_text = str(release.version).lower()
    tag_text = release.tag_name.lower()
    tagged = [a for a in zips if version_text in a.name.lower() or tag_text in a.name.lower()]
    pool = tagged or zips
    if len(pool) == 1:
        return pool[0]
    preferred = [a for a in pool if a.name.casefold().startswith("tensora-3d-studio")]
    if len(preferred) == 1:
        return preferred[0]
    raise UpdateError(
        "release has multiple update ZIP assets and none is uniquely identifiable: "
        + ", ".join(a.name for a in pool)
    )


def summarize_notes(body: str, limit: int = 600) -> str:
    """Shorten release notes for the consent dialog."""
    text = (body or "").strip()
    if not text:
        return "릴리스 노트가 비어 있습니다."
    if len(text) > limit:
        text = text[:limit].rstrip() + " …"
    return text


def check_for_update(
    repo: str = DEFAULT_REPO,
    current_version: str | None = None,
    *,
    base_dir: str | os.PathLike[str] | None = None,
    timeout: float = DEFAULT_HTTP_TIMEOUT,
    release_json_path: str | os.PathLike[str] | None = None,
    urlopen_func: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Check for an update and never raise: returns a JSON-serializable dict.

    ``status`` is one of ``update_available``, ``up_to_date``, ``no_release``
    or ``error``. ``can_apply`` is true only when the release ships both an
    update ZIP and ``SHA256SUMS.txt``.
    """
    current_text = current_version if current_version is not None else get_current_version(base_dir)
    result: dict[str, Any] = {
        "status": "error",
        "current_version": str(current_text),
        "latest_version": None,
        "latest_tag": None,
        "update_available": False,
        "can_apply": False,
        "release": None,
        "update_asset": None,
        "checksum_asset": None,
        "error": None,
        "repo": repo,
    }
    try:
        current = parse_version(current_text)
    except ValueError as exc:
        result["error"] = f"invalid current version: {current_text!r}"
        return result

    try:
        release = load_release(
            repo,
            timeout=timeout,
            release_json_path=release_json_path,
            urlopen_func=urlopen_func,
        )
    except ReleaseNotFoundError as exc:
        result["status"] = "no_release"
        result["error"] = str(exc)
        return result
    except UpdateError as exc:
        result["error"] = str(exc)
        return result

    result["release"] = release.to_dict()
    result["latest_version"] = str(release.version)
    result["latest_tag"] = release.tag_name
    if is_newer_version(release.version, current):
        result["status"] = "update_available"
        result["update_available"] = True
        try:
            asset = select_update_asset(release)
        except UpdateError as exc:
            asset = None
            result["error"] = str(exc)
        checksum = find_checksum_asset(release)
        result["update_asset"] = asset.to_dict() if asset else None
        result["checksum_asset"] = checksum.to_dict() if checksum else None
        result["can_apply"] = bool(asset and checksum)
        if not result["can_apply"] and result["error"] is None:
            if asset is None:
                result["error"] = "release has no update ZIP asset"
            else:
                result["error"] = f"release has no {SHA256SUMS_NAME} asset"
    else:
        result["status"] = "up_to_date"
    return result


# ---------------------------------------------------------------------------
# SHA-256 checksums
# ---------------------------------------------------------------------------

_SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")
_SUM_LINE_RE = re.compile(r"^(?P<hex>[0-9a-fA-F]{64})\s+\*?(?P<name>.+?)\s*$")


def is_sha256_hex(value: str) -> bool:
    return bool(_SHA256_HEX_RE.match(value.strip().lower().removeprefix("sha256:")))


def parse_sha256sums(text: str) -> dict[str, str]:
    """Parse ``sha256sum`` output into ``{filename: lowercase hex digest}``.

    Supports the ``<hex>  <name>`` text mode and ``<hex> *<name>`` binary mode,
    ignores blank lines and ``#`` comments, and raises :class:`UpdateError`
    when the same filename is listed with two different digests.
    """
    sums: dict[str, str] = {}
    for raw_line in (text or "").splitlines():
        line = raw_line.lstrip("\ufeff").strip()
        if not line or line.startswith("#"):
            continue
        match = _SUM_LINE_RE.match(line)
        if not match:
            continue
        digest = match.group("hex").lower()
        name = match.group("name").strip()
        if name.startswith("./"):
            name = name[2:]
        if not name:
            continue
        previous = sums.get(name)
        if previous is not None and previous != digest:
            raise UpdateError(f"conflicting SHA-256 entries for {name!r} in {SHA256SUMS_NAME}")
        sums[name] = digest
    return sums


def lookup_sha256(sums: Mapping[str, str], filename: str) -> str | None:
    """Find the digest for ``filename`` (exact path or unique basename)."""
    candidate = filename.replace("\\", "/")
    if candidate.startswith("./"):
        candidate = candidate[2:]
    if candidate in sums:
        return sums[candidate]
    basename = PurePosixPath(candidate).name
    if basename in sums:
        return sums[basename]
    matches = {digest for name, digest in sums.items() if PurePosixPath(name).name == basename}
    if len(matches) == 1:
        return next(iter(matches))
    return None


def sha256_file(path: str | os.PathLike[str]) -> str:
    """Stream a file and return its lowercase SHA-256 hex digest."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_sha256(path: str | os.PathLike[str], expected_hex: str) -> bool:
    """True when the file's SHA-256 matches ``expected_hex``.

    A malformed expected digest never matches (fail closed); the comparison
    itself is constant-time.
    """
    if not isinstance(expected_hex, str):
        return False
    expected = expected_hex.strip().lower().removeprefix("sha256:")
    if not _SHA256_HEX_RE.match(expected):
        return False
    try:
        actual = sha256_file(path)
    except OSError:
        return False
    return hmac.compare_digest(actual, expected)


def _check_asset_digest(asset: ReleaseAsset, expected_sha256: str) -> None:
    """Cross-check GitHub's server-side asset digest when it is present."""
    digest = asset.digest or ""
    if not digest:
        return
    normalized = digest.strip().lower().removeprefix("sha256:")
    if not _SHA256_HEX_RE.match(normalized):
        return
    if not hmac.compare_digest(normalized, expected_sha256.lower()):
        raise ChecksumMismatchError(
            f"GitHub asset digest for {asset.name} disagrees with {SHA256SUMS_NAME}; refusing to install"
        )


def _safe_remove(path: Path) -> None:
    try:
        if path.is_file() or path.is_symlink():
            path.unlink()
    except OSError:
        pass


def http_get_text(
    url: str,
    *,
    timeout: float = DEFAULT_DOWNLOAD_TIMEOUT,
    max_bytes: int = MAX_SUMS_BYTES,
    urlopen_func: Callable[..., Any] | None = None,
) -> str:
    """Download a small text asset (``SHA256SUMS.txt``) over HTTPS only."""
    if not _is_https_url(url):
        raise UpdateError(f"unsupported URL (https required): {url!r}")
    request = _build_request(url, accept="text/plain, */*")
    opener = urlopen_func or urllib.request.urlopen
    try:
        with opener(request, timeout=timeout, context=_ssl_context()) as response:
            raw = response.read(max_bytes + 1)
    except urllib.error.HTTPError as exc:
        raise UpdateError(f"download failed for {url}: HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise UpdateError(f"download failed for {url}: {exc}") from exc
    if len(raw) > max_bytes:
        raise UpdateError(f"text asset is too large: {url}")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise UpdateError(f"text asset is not valid UTF-8: {url}") from exc


def download_asset(
    url: str,
    dest: str | os.PathLike[str],
    *,
    expected_sha256: str,
    timeout: float = DEFAULT_DOWNLOAD_TIMEOUT,
    urlopen_func: Callable[..., Any] | None = None,
    progress: Callable[[int], None] | None = None,
) -> Path:
    """Download ``url`` to ``dest`` and verify its SHA-256 while streaming.

    The file is written to ``<dest>.part`` and only renamed into place after
    the digest matches. Any failure or mismatch removes the partial file
    immediately and raises (:class:`ChecksumMismatchError` on mismatch).
    """
    if not _is_https_url(url):
        raise UpdateError(f"unsupported download URL (https required): {url!r}")
    expected = (expected_sha256 or "").strip().lower().removeprefix("sha256:")
    if not _SHA256_HEX_RE.match(expected):
        raise ChecksumMismatchError("expected SHA-256 is malformed; refusing to download")

    target = Path(dest)
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    _safe_remove(part)
    _safe_remove(target)

    request = _build_request(url, accept="application/octet-stream")
    opener = urlopen_func or urllib.request.urlopen
    digest = hashlib.sha256()
    total = 0
    try:
        with opener(request, timeout=timeout, context=_ssl_context()) as response, open(part, "wb") as handle:
            while True:
                chunk = response.read(CHUNK_SIZE)
                if not chunk:
                    break
                handle.write(chunk)
                digest.update(chunk)
                total += len(chunk)
                if progress is not None:
                    progress(total)
    except Exception as exc:  # noqa: BLE001 - any download failure discards the file
        _safe_remove(part)
        _safe_remove(target)
        if isinstance(exc, UpdateError):
            raise
        raise UpdateError(f"download failed: {exc}") from exc

    actual = digest.hexdigest()
    if not hmac.compare_digest(actual, expected):
        _safe_remove(part)
        _safe_remove(target)
        raise ChecksumMismatchError(
            f"SHA-256 mismatch for {target.name}: expected {expected}, got {actual}; file discarded"
        )
    os.replace(part, target)
    return target


# ---------------------------------------------------------------------------
# Archive safety (Zip Slip / Zip Bomb / symlinks)
# ---------------------------------------------------------------------------

_DRIVE_RE = re.compile(r"^[A-Za-z]:")


def is_unsafe_member_name(name: str) -> bool:
    """True for absolute paths, drive-qualified paths or ``..`` traversal."""
    if not name or "\x00" in name:
        return True
    normalized = name.replace("\\", "/")
    if normalized.startswith("/") or _DRIVE_RE.match(normalized):
        return True
    parts = [part for part in normalized.split("/") if part not in ("", ".")]
    if not parts:
        return True
    return any(part == ".." for part in parts)


def _is_symlink_entry(info: zipfile.ZipInfo) -> bool:
    return ((info.external_attr >> 16) & 0o170000) == 0o120000


#: Windows device names (NTFS reserves them in every folder, case-insensitively).
_WINDOWS_RESERVED_NAMES: frozenset[str] = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"COM{i}" for i in range(1, 10)}
    | {f"LPT{i}" for i in range(1, 10)}
)
_WINDOWS_RESERVED_CF: frozenset[str] = frozenset(n.casefold() for n in _WINDOWS_RESERVED_NAMES)


def is_windows_reserved_segment(segment: str) -> bool:
    """True for a path segment that Windows cannot use as a normal file name.

    Covers the reserved device names ``CON``, ``PRN``, ``AUX``, ``NUL``,
    ``COM1``-``COM9`` and ``LPT1``-``LPT9`` – also with an extension
    (``CON.txt``, ``nul.json``) and in any case – and names that end with a
    dot or a space (Windows strips those, so they alias another name).
    A bare ``.`` segment is not flagged here; the normal relative-path rules
    already drop it before segments are checked.
    """
    if not segment or segment == ".":
        return False
    if segment != segment.rstrip(" ."):
        return True
    stem = segment.split(".", 1)[0].rstrip(" ")
    return stem.casefold() in _WINDOWS_RESERVED_CF


@dataclass
class ExtractResult:
    """Outcome of :func:`extract_zip_safely`."""

    extracted_files: list[str] = field(default_factory=list)
    skipped_protected: list[str] = field(default_factory=list)


def extract_zip_safely(
    zip_path: str | os.PathLike[str],
    dest_dir: str | os.PathLike[str],
    *,
    skip_protected: bool = False,
) -> ExtractResult:
    """Extract ``zip_path`` into ``dest_dir`` defensively.

    Every member is validated before anything is written: absolute names,
    drive letters, ``..`` components, symlink entries, Windows reserved
    device names, names ending with a dot/space, more than
    :data:`MAX_ZIP_ENTRIES` entries and more than
    :data:`MAX_ZIP_UNCOMPRESSED_BYTES` of content raise
    :class:`UnsafeArchiveError`.

    With ``skip_protected`` every member that targets a protected or reserved
    path (:func:`is_protected_path`, case-insensitive) is skipped **before** it
    is written to ``dest_dir``. The check uses the original archive path, so
    the reported name keeps the archive's spelling (``Models/upper.npz``) on
    every filesystem – on Windows NTFS a case-insensitive extraction would
    fold it into the existing ``models`` folder and lose that original name.
    """
    dest = Path(dest_dir)
    try:
        dest.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise UpdateError(f"cannot create staging folder {dest}: {exc}") from exc
    dest_resolved = dest.resolve()
    extracted: list[str] = []
    skipped_protected: list[str] = []

    try:
        archive = zipfile.ZipFile(zip_path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise UpdateError(f"not a readable ZIP archive: {zip_path}: {exc}") from exc

    with archive:
        infos = archive.infolist()
        if len(infos) > MAX_ZIP_ENTRIES:
            raise UnsafeArchiveError(f"archive has too many entries ({len(infos)} > {MAX_ZIP_ENTRIES})")
        checked: list[tuple[zipfile.ZipInfo, tuple[str, ...], Path]] = []
        declared_total = 0
        for info in infos:
            name = info.filename
            if is_unsafe_member_name(name):
                raise UnsafeArchiveError(f"unsafe path in archive: {name!r}")
            if _is_symlink_entry(info):
                raise UnsafeArchiveError(f"symbolic link entry in archive: {name!r}")
            declared_total += max(0, info.file_size)
            if declared_total > MAX_ZIP_UNCOMPRESSED_BYTES:
                raise UnsafeArchiveError("archive expands beyond the allowed size limit")
            normalized = name.replace("\\", "/")
            parts = tuple(part for part in normalized.split("/") if part not in ("", "."))
            if not parts:
                continue
            for part in parts:
                if is_windows_reserved_segment(part):
                    raise UnsafeArchiveError(f"reserved Windows path segment in archive: {name!r}")
            is_directory = info.is_dir() or name.endswith(("/", "\\"))
            if skip_protected and is_protected_path("/".join(parts)):
                if not is_directory:
                    skipped_protected.append(name)
                continue
            target = dest_resolved.joinpath(*parts)
            try:
                target.relative_to(dest_resolved)
            except ValueError as exc:  # defense in depth
                raise UnsafeArchiveError(f"path escapes destination: {name!r}") from exc
            checked.append((info, parts, target))

        written_total = 0
        for info, parts, target in checked:
            rel = "/".join(parts)
            if info.is_dir() or info.filename.endswith(("/", "\\")):
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                with archive.open(info) as source, open(target, "wb") as handle:
                    while True:
                        chunk = source.read(CHUNK_SIZE)
                        if not chunk:
                            break
                        written_total += len(chunk)
                        if written_total > MAX_ZIP_UNCOMPRESSED_BYTES:
                            raise UnsafeArchiveError("archive expands beyond the allowed size limit")
                        handle.write(chunk)
            except UnsafeArchiveError:
                raise
            except (zipfile.BadZipFile, OSError, RuntimeError) as exc:
                raise UpdateError(f"failed to extract {rel!r}: {exc}") from exc
            extracted.append(rel)
    return ExtractResult(extracted_files=extracted, skipped_protected=skipped_protected)


def safe_extract_zip(zip_path: str | os.PathLike[str], dest_dir: str | os.PathLike[str]) -> list[str]:
    """Extract ``zip_path`` into ``dest_dir`` and return extracted relative paths.

    Validation is the one of :func:`extract_zip_safely` (without the protected
    path filter, which :func:`apply_update_safely` enables).
    """
    return extract_zip_safely(zip_path, dest_dir).extracted_files


# ---------------------------------------------------------------------------
# Protected paths and staged apply / backup / rollback
# ---------------------------------------------------------------------------


def _is_protected_name(name: str) -> bool:
    lowered = name.casefold()
    return lowered in _PROTECTED_CF or lowered.startswith(".env.")


def is_protected_path(rel_path: str) -> bool:
    """True when any component of ``rel_path`` is a protected name."""
    parts = PurePosixPath(str(rel_path).replace("\\", "/")).parts
    return any(_is_protected_name(part) or part.casefold() in _RESERVED_CF for part in parts)


@dataclass
class ApplyResult:
    """Summary of a successful :func:`apply_update_safely` run."""

    applied: bool = True
    version: str | None = None
    updated_files: list[str] = field(default_factory=list)
    created_files: list[str] = field(default_factory=list)
    skipped_protected: list[str] = field(default_factory=list)
    backup_removed: bool = True

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tensora-tmp-{os.getpid()}")
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(tmp, path)
    except BaseException:
        _safe_remove(tmp)
        raise


def _write_manifest(manifest_path: Path, manifest: Mapping[str, Any]) -> None:
    _atomic_write_text(manifest_path, json.dumps(manifest, ensure_ascii=False, indent=1))


def _read_manifest(manifest_path: Path) -> dict[str, Any]:
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise UpdateError(f"cannot read backup manifest {manifest_path}: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        raise UpdateError(f"backup manifest is malformed: {manifest_path}")
    return data


def _manifest_rel_parts(rel: Any) -> tuple[str, ...]:
    if not isinstance(rel, str) or is_unsafe_member_name(rel):
        raise UpdateError(f"backup manifest contains an unsafe path: {rel!r}")
    normalized = rel.replace("\\", "/")
    parts = tuple(part for part in normalized.split("/") if part not in ("", "."))
    if not parts:
        raise UpdateError(f"backup manifest contains an empty path: {rel!r}")
    return parts


def _prune_empty_dirs(directory: Path, stop: Path) -> None:
    """Remove empty folders created by a rolled-back update, up to ``stop``."""
    stop_resolved = stop.resolve()
    current = directory
    while True:
        try:
            resolved = current.resolve()
        except OSError:
            break
        if resolved == stop_resolved or stop_resolved not in resolved.parents:
            break
        try:
            resolved.rmdir()
        except OSError:
            break
        current = current.parent


def _rollback_from_manifest(base: Path, manifest_path: Path, backup_dir: Path) -> list[str]:
    """Restore original files from ``backup_dir`` according to the manifest.

    Returns a list of error strings; an empty list means a clean rollback.
    """
    errors: list[str] = []
    try:
        manifest = _read_manifest(manifest_path)
        entries = manifest["entries"]
    except UpdateError as exc:
        return [str(exc)]

    for entry in reversed(entries):
        if not isinstance(entry, Mapping):
            errors.append("malformed manifest entry")
            continue
        rel = entry.get("path")
        try:
            parts = _manifest_rel_parts(rel)
            dest = base.joinpath(*parts)
            resolved_dest = dest.resolve(strict=False)
            if resolved_dest != base and base not in resolved_dest.parents:
                raise UpdateError(f"refusing to restore outside base folder: {rel!r}")
            if entry.get("existed"):
                backup_file = backup_dir.joinpath(*parts)
                if not backup_file.is_file():
                    raise UpdateError(f"backup file missing: {rel!r}")
                dest.parent.mkdir(parents=True, exist_ok=True)
                tmp = dest.with_name(f".{dest.name}.tensora-restore-{os.getpid()}")
                try:
                    shutil.copy2(backup_file, tmp)
                    os.replace(tmp, dest)
                finally:
                    _safe_remove(tmp)
            else:
                if dest.is_dir() and not dest.is_symlink():
                    raise UpdateError(f"expected a file to roll back, found a folder: {rel!r}")
                _safe_remove(dest)
                _prune_empty_dirs(dest.parent, base)
        except (OSError, UpdateError) as exc:
            errors.append(f"{rel!r}: {exc}")
    return errors


def _recover_leftover_backup(base: Path, backup_dir: Path, manifest_path: Path) -> None:
    """Undo an interrupted earlier update before starting a new one."""
    if not backup_dir.exists() and not manifest_path.exists():
        return
    if not manifest_path.is_file():
        raise UpdateError(
            f"found leftover {BACKUP_DIR_NAME} without a manifest; remove it manually before updating"
        )
    errors = _rollback_from_manifest(base, manifest_path, backup_dir)
    if errors:
        raise UpdateError(
            "could not recover the previous interrupted update (files kept in "
            f"{BACKUP_DIR_NAME}): " + "; ".join(errors[:3])
        )
    shutil.rmtree(backup_dir, ignore_errors=True)
    _safe_remove(manifest_path)


def _build_plan(base: Path, stage_dir: Path) -> tuple[list[tuple[str, Path, Path]], list[str]]:
    """List archive files to install, skipping protected/reserved targets."""
    plan: list[tuple[str, Path, Path]] = []
    skipped: list[str] = []
    for staged in sorted(stage_dir.rglob("*")):
        if not staged.is_file():
            continue
        rel = staged.relative_to(stage_dir).as_posix()
        parts = PurePosixPath(rel).parts
        if any(_is_protected_name(part) or part.casefold() in _RESERVED_CF for part in parts):
            skipped.append(rel)
            continue
        dest = base.joinpath(*parts)
        resolved = dest.resolve(strict=False)
        if resolved != base and base not in resolved.parents:
            raise UnsafeArchiveError(f"update path escapes the install folder: {rel!r}")
        try:
            resolved_rel = resolved.relative_to(base).parts
        except ValueError as exc:
            raise UnsafeArchiveError(f"update path escapes the install folder: {rel!r}") from exc
        if any(_is_protected_name(part) or part.casefold() in _RESERVED_CF for part in resolved_rel):
            # A symlinked folder points into a protected location.
            skipped.append(rel)
            continue
        if dest.exists() and dest.is_dir() and not dest.is_symlink():
            raise UpdateError(f"update would replace a folder with a file: {rel!r}")
        plan.append((rel, staged, dest))
    return plan, skipped


def _cleanup_internal(stage_dir: Path, backup_dir: Path, manifest_path: Path, *, keep_backup: bool) -> None:
    shutil.rmtree(stage_dir, ignore_errors=True)
    if not keep_backup:
        shutil.rmtree(backup_dir, ignore_errors=True)
        _safe_remove(manifest_path)


def studio_lock_path(base_dir: str | os.PathLike[str]) -> Path:
    """Path of the single-instance lock that ``studio.py`` holds while running."""
    return Path(base_dir).joinpath(*STUDIO_LOCK_RELATIVE)


def is_studio_running(base_dir: str | os.PathLike[str]) -> bool:
    """Probe ``studio.py``'s single-instance lock (``tmp/studio.lock``) read-only.

    ``studio.py`` keeps ``tmp/studio.lock`` locked (``msvcrt.locking`` on
    Windows, ``fcntl.flock`` on POSIX) for as long as the Studio process runs.
    Replacing files under a running Studio would swap code the process has
    already loaded, so the updater tries the same non-blocking probe lock on
    the existing file, releases it immediately and never creates or writes
    the lock file.

    Returns True when the lock is held (Studio is running) or the lock file
    cannot be opened; False when the lock file is missing or the probe lock
    was acquired and released.
    """
    lock_path = studio_lock_path(base_dir)
    if not lock_path.is_file():
        return False
    try:
        handle = open(lock_path, "r+b")
    except OSError:
        return True
    try:
        handle.seek(0)
        if os.name == "nt":
            import msvcrt

            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                return True
            handle.seek(0)
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            except OSError:
                pass
            return False
        import fcntl

        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return True
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        return False
    finally:
        handle.close()


def apply_update_safely(
    zip_path: str | os.PathLike[str],
    base_dir: str | os.PathLike[str],
    *,
    new_version: str | None = None,
    fail_after: int | None = None,
    fault_hook: Callable[[str, int], None] | None = None,
) -> ApplyResult:
    """Stage, back up, atomically replace and (on failure) roll back an update.

    Parameters
    ----------
    zip_path:
        The verified update payload ZIP. Files are placed relative to the
        archive root (no wrapper folder).
    base_dir:
        Installation folder that contains ``studio.py`` and ``VERSION``.
    new_version:
        When given, ``<base_dir>/VERSION`` is written with this canonical
        version after the files are swapped (so the next check knows the
        installed version).
    fail_after / fault_hook:
        Deterministic fault-injection hooks for tests. ``fail_after=N`` raises
        after N files were replaced; ``fault_hook(rel_path, index)`` is called
        after each replacement and may raise.

    On any failure after the first modification, original files are restored
    from ``_backup_prev`` and :class:`UpdateApplyError` is raised. Protected
    paths are never touched. Unlisted files already in ``base_dir`` stay as
    they are (overlay update, never a mirror delete).

    The update is refused with :class:`UpdateError` before anything is
    changed when Studio is running in ``base_dir`` (the ``tmp/studio.lock``
    single-instance lock of ``studio.py`` is held).
    """
    base = Path(base_dir).resolve()
    if not base.is_dir():
        raise UpdateError(f"install folder does not exist: {base}")
    source_zip = Path(zip_path)
    if not source_zip.is_file():
        raise UpdateError(f"update archive does not exist: {source_zip}")
    if is_studio_running(base):
        raise UpdateError(
            "TENSORA 3D Studio is running in this folder (tmp/studio.lock is held); "
            "close Studio before applying an update"
        )

    backup_dir = base / BACKUP_DIR_NAME
    stage_dir = base / STAGE_DIR_NAME
    manifest_path = base / BACKUP_MANIFEST_NAME

    _recover_leftover_backup(base, backup_dir, manifest_path)
    shutil.rmtree(stage_dir, ignore_errors=True)

    manifest: dict[str, Any] = {"schema": 1, "version": new_version, "entries": []}
    plan: list[tuple[str, Path, Path]] = []
    skipped: list[str] = []
    updated: list[str] = []
    created: list[str] = []
    manifest_written = False

    try:
        stage_dir.mkdir(parents=True, exist_ok=False)
        extraction = extract_zip_safely(source_zip, stage_dir, skip_protected=True)
        plan, skipped_after_extract = _build_plan(base, stage_dir)
        skipped = list(extraction.skipped_protected) + skipped_after_extract
        if not plan:
            raise UpdateError("update archive contains no installable files")

        # Phase A — back up every existing destination, then write the manifest.
        # No file in base_dir has been modified yet.
        backup_dir.mkdir(parents=True, exist_ok=False)
        for rel, _staged, dest in plan:
            existed = dest.exists() or dest.is_symlink()
            manifest["entries"].append({"path": rel, "existed": existed})
            if existed:
                backup_file = backup_dir.joinpath(*PurePosixPath(rel).parts)
                backup_file.parent.mkdir(parents=True, exist_ok=True)
                try:
                    shutil.copy2(dest, backup_file, follow_symlinks=False)
                except OSError as exc:
                    raise UpdateError(f"could not back up {rel!r}: {exc}") from exc
        _write_manifest(manifest_path, manifest)
        manifest_written = True

        # Phase B — swap each file atomically.
        for index, (rel, staged, dest) in enumerate(plan):
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_name(f".{dest.name}.tensora-tmp-{os.getpid()}")
            try:
                shutil.copy2(staged, tmp)
                os.replace(tmp, dest)
            except OSError as exc:
                _safe_remove(tmp)
                raise UpdateError(f"could not replace {rel!r}: {exc}") from exc
            updated.append(rel)
            if not manifest["entries"][index]["existed"]:
                created.append(rel)
            if fail_after is not None and len(updated) >= fail_after:
                raise UpdateError(f"simulated failure after replacing {len(updated)} file(s)")
            if fault_hook is not None:
                fault_hook(rel, index)

        # Update VERSION so the next launch knows the installed version.
        if new_version:
            canonical = normalize_version_label(new_version)
            version_path = base / VERSION_FILE
            in_plan = any(rel.casefold() == VERSION_FILE.casefold() for rel, _s, _d in plan)
            if not in_plan:
                existed = version_path.exists() or version_path.is_symlink()
                manifest["entries"].append({"path": VERSION_FILE, "existed": existed})
                if existed:
                    backup_file = backup_dir / VERSION_FILE
                    backup_file.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(version_path, backup_file, follow_symlinks=False)
                _write_manifest(manifest_path, manifest)
                if not existed:
                    created.append(VERSION_FILE)
                updated.append(VERSION_FILE)
            _atomic_write_text(version_path, canonical + "\n")
        else:
            canonical = None

        backup_removed = True
        try:
            shutil.rmtree(backup_dir)
            manifest_path.unlink(missing_ok=True)
        except OSError:
            backup_removed = False
        shutil.rmtree(stage_dir, ignore_errors=True)
        return ApplyResult(
            applied=True,
            version=canonical,
            updated_files=updated,
            created_files=created,
            skipped_protected=skipped,
            backup_removed=backup_removed,
        )
    except BaseException as exc:
        if manifest_written:
            rollback_errors = _rollback_from_manifest(base, manifest_path, backup_dir)
            if rollback_errors:
                # Keep _backup_prev for manual recovery.
                shutil.rmtree(stage_dir, ignore_errors=True)
                raise UpdateApplyError(
                    "update failed and automatic rollback was incomplete (backup kept in "
                    f"{BACKUP_DIR_NAME}): " + "; ".join(rollback_errors[:3]),
                    rollback_performed=False,
                    rollback_errors=rollback_errors,
                ) from exc
            _cleanup_internal(stage_dir, backup_dir, manifest_path, keep_backup=False)
            if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                raise
            raise UpdateApplyError(
                f"update failed and was rolled back to the previous version: {exc}",
                rollback_performed=True,
            ) from exc
        # Nothing was modified yet: discard staging/backup safely.
        _cleanup_internal(stage_dir, backup_dir, manifest_path, keep_backup=False)
        if isinstance(exc, UpdateError):
            raise
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        raise UpdateError(f"update preparation failed: {exc}") from exc


# ---------------------------------------------------------------------------
# End-to-end download + verify + apply
# ---------------------------------------------------------------------------


def release_from_check_result(check: Mapping[str, Any]) -> ReleaseInfo:
    """Rebuild a :class:`ReleaseInfo` from a :func:`check_for_update` result."""
    release = check.get("release")
    if not isinstance(release, Mapping):
        raise UpdateError("check result has no release information")
    assets = tuple(
        ReleaseAsset(
            name=str(item.get("name") or ""),
            url=str(item.get("url") or ""),
            size=int(item.get("size") or 0),
            digest=item.get("digest") if isinstance(item.get("digest"), str) else None,
        )
        for item in (release.get("assets") or [])
        if isinstance(item, Mapping)
    )
    tag = str(check.get("latest_tag") or release.get("tag") or "")
    version_text = str(check.get("latest_version") or release.get("version") or "")
    return ReleaseInfo(
        tag_name=tag,
        version=parse_version(version_text),
        html_url=str(release.get("url") or ""),
        name=str(release.get("name") or ""),
        body=str(release.get("notes") or ""),
        published_at=str(release.get("published_at") or ""),
        prerelease=bool(release.get("prerelease")),
        assets=assets,
    )


def apply_checked_update(
    check_result: Mapping[str, Any],
    base_dir: str | os.PathLike[str],
    *,
    timeout: float = DEFAULT_DOWNLOAD_TIMEOUT,
    urlopen_func: Callable[..., Any] | None = None,
    progress: Callable[[int], None] | None = None,
    **apply_kwargs: Any,
) -> ApplyResult:
    """Download and apply the update described by a :func:`check_for_update` result."""
    release = release_from_check_result(check_result)
    return download_and_apply_update(
        release,
        base_dir,
        timeout=timeout,
        urlopen_func=urlopen_func,
        progress=progress,
        **apply_kwargs,
    )


def download_and_apply_update(
    release: ReleaseInfo,
    base_dir: str | os.PathLike[str],
    *,
    timeout: float = DEFAULT_DOWNLOAD_TIMEOUT,
    urlopen_func: Callable[..., Any] | None = None,
    progress: Callable[[int], None] | None = None,
    sums_text: str | None = None,
    fail_after: int | None = None,
    fault_hook: Callable[[str, int], None] | None = None,
) -> ApplyResult:
    """Download the release payload, verify it with ``SHA256SUMS.txt`` and apply it."""
    asset = select_update_asset(release)
    if asset is None:
        raise UpdateError("release has no update ZIP asset")
    checksum_asset = find_checksum_asset(release)

    if sums_text is None:
        if checksum_asset is None:
            raise UpdateError(f"release has no {SHA256SUMS_NAME} asset; refusing to install without verification")
        sums_text = http_get_text(checksum_asset.url, timeout=timeout, urlopen_func=urlopen_func)

    sums = parse_sha256sums(sums_text)
    expected = lookup_sha256(sums, asset.name)
    if expected is None:
        raise UpdateError(f"{SHA256SUMS_NAME} has no entry for {asset.name}; refusing to install")
    _check_asset_digest(asset, expected)

    safe_name = PurePosixPath(asset.name.replace("\\", "/")).name
    if not safe_name or safe_name in (".", ".."):
        raise UpdateError(f"unsafe asset name: {asset.name!r}")

    with tempfile.TemporaryDirectory(prefix="tensora-update-") as tmp_dir:
        archive_path = download_asset(
            asset.url,
            Path(tmp_dir) / safe_name,
            expected_sha256=expected,
            timeout=timeout,
            urlopen_func=urlopen_func,
            progress=progress,
        )
        return apply_update_safely(
            archive_path,
            base_dir,
            new_version=str(release.version),
            fail_after=fail_after,
            fault_hook=fault_hook,
        )


# ---------------------------------------------------------------------------
# CLI helpers
# ---------------------------------------------------------------------------


def format_check_text(result: Mapping[str, Any]) -> str:
    status = result.get("status")
    lines = [f"current version: {result.get('current_version')}"]
    if status == "update_available":
        lines.append(f"latest version : {result.get('latest_tag')} (update available)")
        release = result.get("release") or {}
        if release.get("url"):
            lines.append(f"release url    : {release.get('url')}")
        asset = result.get("update_asset") or {}
        if asset:
            lines.append(f"update asset   : {asset.get('name')} ({asset.get('size', 0)} bytes)")
        checksum = result.get("checksum_asset") or {}
        if checksum:
            lines.append(f"checksums      : {checksum.get('name')}")
        lines.append(f"can apply      : {result.get('can_apply')}")
        if result.get("error"):
            lines.append(f"note           : {result.get('error')}")
        notes = summarize_notes(release.get("notes") or "", limit=400)
        lines.append("release notes  :")
        lines.extend("  " + line for line in notes.splitlines())
    elif status == "up_to_date":
        lines.append(f"latest version : {result.get('latest_tag')} (up to date)")
    elif status == "no_release":
        lines.append("no published GitHub Release yet")
    else:
        lines.append(f"update check failed: {result.get('error')}")
    return "\n".join(lines)


def _write_stdout(text: str) -> None:
    sys.stdout.write(text)
    if not text.endswith("\n"):
        sys.stdout.write("\n")
    sys.stdout.flush()


def _confirm_apply(message: str, notes: str, *, assume_yes: bool) -> bool:
    if assume_yes:
        return True
    if sys.stdin is None or not sys.stdin.isatty():
        raise PermissionError("--apply needs --yes when stdin is not an interactive terminal")
    _write_stdout(message)
    if notes:
        _write_stdout(notes)
    try:
        answer = input("지금 업데이트할까요? [y/N]: ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False
    return answer in {"y", "yes", "예", "네"}


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="updater.py",
        description="TENSORA 3D Studio launcher updater (stdlib only).",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="check GitHub Releases for a newer version")
    mode.add_argument("--apply", action="store_true", help="download, verify and apply the latest update")
    mode.add_argument("--current-version", action="store_true", help="print the current version and exit")
    parser.add_argument("--repo", default=DEFAULT_REPO, help=f"GitHub repository (default: {DEFAULT_REPO})")
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")
    parser.add_argument("--base-dir", default=None, help="installation folder (default: repository root)")
    parser.add_argument("--assume-version", default=None, help="treat this as the current version")
    parser.add_argument("--timeout", type=float, default=DEFAULT_HTTP_TIMEOUT, help="network timeout in seconds")
    parser.add_argument("--release-json", default=None, help="read release metadata from a JSON file (offline)")
    parser.add_argument("--zip", dest="zip_path", default=None, help="apply this local update ZIP (offline)")
    parser.add_argument("--sums", dest="sums_path", default=None, help="local SHA256SUMS.txt for --zip")
    parser.add_argument("--new-version", default=None, help="VERSION value to write after a local --zip update")
    parser.add_argument("--yes", action="store_true", help="skip the confirmation prompt for --apply")
    parser.add_argument(
        "--fail-after",
        type=int,
        default=None,
        help="test hook: fail after replacing N files to exercise rollback",
    )
    return parser


def _emit(payload: Mapping[str, Any], as_json: bool, text: str) -> None:
    if as_json:
        _write_stdout(json.dumps(payload, ensure_ascii=False))
    else:
        _write_stdout(text)


def _apply_local_zip(args: argparse.Namespace, base: Path) -> int:
    if not args.sums_path:
        raise UpdateError("--zip requires --sums <SHA256SUMS.txt> so the archive can be verified")
    zip_path = Path(args.zip_path)
    if not zip_path.is_file():
        raise UpdateError(f"update archive does not exist: {zip_path}")
    try:
        sums = parse_sha256sums(Path(args.sums_path).read_text(encoding="utf-8-sig"))
    except OSError as exc:
        raise UpdateError(f"cannot read {args.sums_path}: {exc}") from exc
    expected = lookup_sha256(sums, zip_path.name)
    if expected is None:
        raise UpdateError(f"{SHA256SUMS_NAME} has no entry for {zip_path.name}; refusing to install")
    if not verify_sha256(zip_path, expected):
        raise ChecksumMismatchError(f"SHA-256 mismatch for {zip_path.name}; update aborted")
    new_version = args.new_version
    confirmed = _confirm_apply(
        f"업데이트 파일 {zip_path.name}을(를) {base}에 적용할까요? (SHA-256 검증됨)",
        "",
        assume_yes=args.yes,
    )
    if not confirmed:
        payload = {"ok": True, "status": "declined", "mode": "local-zip"}
        _emit(payload, args.json, "업데이트를 취소했습니다.")
        return 0
    result = apply_update_safely(zip_path, base, new_version=new_version, fail_after=args.fail_after)
    payload = {"ok": True, "mode": "local-zip", **result.to_dict()}
    text = (
        f"applied update to {base}: {len(result.updated_files)} file(s) updated, "
        f"{len(result.skipped_protected)} protected file(s) skipped"
    )
    _emit(payload, args.json, text)
    return 0


def _apply_remote(args: argparse.Namespace, base: Path) -> int:
    current_text = get_current_version(base, override=args.assume_version)
    try:
        current = parse_version(current_text)
    except ValueError as exc:
        raise UpdateError(f"invalid current version: {current_text!r}") from exc

    try:
        release = load_release(
            args.repo,
            timeout=args.timeout,
            release_json_path=args.release_json,
        )
    except ReleaseNotFoundError as exc:
        payload = {"ok": True, "status": "no_release", "current_version": current_text, "message": str(exc)}
        _emit(payload, args.json, "게시된 GitHub Release가 아직 없어 적용할 업데이트가 없습니다.")
        return 0

    if not is_newer_version(release.version, current):
        payload = {
            "ok": True,
            "status": "up_to_date",
            "current_version": current_text,
            "latest_version": str(release.version),
        }
        _emit(payload, args.json, f"이미 최신 버전입니다 (v{current_text} ≥ {release.tag_name}).")
        return 0

    asset = select_update_asset(release)
    if asset is None:
        raise UpdateError("release has no update ZIP asset")
    if find_checksum_asset(release) is None:
        raise UpdateError(f"release has no {SHA256SUMS_NAME} asset; refusing to install without verification")

    message = f"새 버전 {release.tag_name}가 있습니다 — 지금 업데이트 / 나중에 (현재 v{current_text})"
    notes = summarize_notes(release.body)
    if not _confirm_apply(message, notes, assume_yes=args.yes):
        payload = {"ok": True, "status": "declined", "current_version": current_text}
        _emit(payload, args.json, "업데이트를 취소했습니다.")
        return 0

    result = download_and_apply_update(
        release,
        base,
        timeout=max(args.timeout, DEFAULT_DOWNLOAD_TIMEOUT),
        fail_after=args.fail_after,
    )
    payload = {"ok": True, "status": "applied", "previous_version": current_text, **result.to_dict()}
    text = f"v{release.version} 업데이트 적용 완료: {len(result.updated_files)}개 파일 갱신, {len(result.skipped_protected)}개 보호 파일 유지"
    _emit(payload, args.json, text)
    return 0


def main(argv: Iterable[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    base = Path(args.base_dir).resolve() if args.base_dir else DEFAULT_BASE_DIR

    if not (args.check or args.apply or args.current_version):
        parser.print_help()
        return 2

    if args.current_version:
        version = get_current_version(base, override=args.assume_version)
        _emit({"current_version": version}, args.json, version)
        return 0

    if args.check:
        result = check_for_update(
            args.repo,
            base_dir=base,
            timeout=args.timeout,
            release_json_path=args.release_json,
            current_version=args.assume_version,
        )
        _emit(result, args.json, format_check_text(result))
        return 1 if result.get("status") == "error" else 0

    # --apply
    try:
        if args.zip_path:
            return _apply_local_zip(args, base)
        return _apply_remote(args, base)
    except PermissionError as exc:
        payload = {"ok": False, "error": str(exc)}
        _emit(payload, args.json, f"error: {exc}")
        return 2
    except UpdateError as exc:
        payload = {
            "ok": False,
            "error": str(exc),
            "rolled_back": bool(getattr(exc, "rollback_performed", False)),
        }
        _emit(payload, args.json, f"update failed: {exc}")
        return 1
    except OSError as exc:
        payload = {"ok": False, "error": str(exc)}
        _emit(payload, args.json, f"update failed: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
