"""Convert a complete Windows CPython 3.12 pip --report to a candidate hash lock.

Reads a local reviewed report only. Does not execute pip, download or install.
The candidate still requires clean Windows installation and separately pinned
build backend dependencies before enabling it in the production launcher.
"""
import argparse
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
GNM_LINE = next(line for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
                if line.startswith("google-gnm[predict] @ "))
GNM_URL, GNM_HASH = GNM_LINE.split(" @ ", 1)[1].split("#sha256=")


def normalize(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def reference():
    pairs = [line.split("==") for line in (ROOT / "constraints-win-cp312.txt").read_text(encoding="utf-8").splitlines()
             if line and not line.startswith("#")]
    return {**{normalize(name): version for name, version in pairs}, "google-gnm": "3.0.0"}


def candidate(report, expected):
    env = report.get("environment", {})
    if (env.get("sys_platform") != "win32" or env.get("platform_machine", "").upper() not in ("AMD64", "X86_64")
            or env.get("implementation_name") != "cpython" or env.get("python_version") != "3.12"):
        raise ValueError("Report must come from Windows x64 CPython 3.12")
    locked = {}
    for item in report["install"]:
        metadata = item["metadata"]
        name, version = normalize(metadata["name"]), metadata["version"]
        if name in locked or expected.get(name) != version:
            raise ValueError("Unexpected, duplicate or changed dependency: " + name)
        info = item["download_info"]
        url = info["url"]
        sha = info.get("archive_info", {}).get("hashes", {}).get("sha256", "")
        if not re.fullmatch(r"[a-f0-9]{64}", sha):
            raise ValueError("Missing SHA-256 artifact digest: " + name)
        if name == "google-gnm":
            if url.split("#", 1)[0] != GNM_URL or sha != GNM_HASH:
                raise ValueError("Google GNM artifact differs from audited source")
            line = GNM_LINE
        else:
            parsed = urlsplit(url)
            if parsed.scheme != "https" or parsed.netloc != "files.pythonhosted.org" or item.get("is_direct"):
                raise ValueError("Unexpected artifact origin: " + name)
            line = f"{name}=={version}"
        locked[name] = f"{line} --hash=sha256:{sha}"
    if locked.keys() != expected.keys():
        raise ValueError("Incomplete reference dependency set")
    return [locked[name] for name in sorted(locked)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        report = json.loads(args.report.read_text(encoding="utf-8"))
        lines = candidate(report, reference())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))
    print("# Candidate Windows lock: validate the clean install and pin build backend before release.")
    print("# Generate only from the trusted Windows reference report. Never use an unreviewed report.")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
