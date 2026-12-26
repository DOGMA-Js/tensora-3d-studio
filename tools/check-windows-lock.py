"""Check the Windows x64 CPython 3.12 wheel inventory and dependency closure offline."""
import argparse
import json
import re
from collections import deque
from pathlib import Path
from urllib.parse import urlsplit
from pip._vendor.packaging.requirements import Requirement
from pip._vendor.packaging.specifiers import SpecifierSet
from pip._vendor.packaging.tags import cpython_tags, compatible_tags
from pip._vendor.packaging.utils import canonicalize_name, parse_wheel_filename

ROOT = Path(__file__).resolve().parents[1]
ENV = {"implementation_name":"cpython", "implementation_version":"3.12.14", "os_name":"nt",
       "platform_machine":"AMD64", "platform_release":"11", "platform_system":"Windows",
       "platform_version":"10.0.26100", "python_full_version":"3.12.14", "python_version":"3.12",
       "platform_python_implementation":"CPython", "sys_platform":"win32", "extra":""}
TAGS = set(cpython_tags((3,12), ["cp312"], ["win_amd64"])) | set(compatible_tags((3,12), "cp312", ["win_amd64"]))


def check():
    manifest = json.loads((ROOT / "requirements-win-cp312-artifacts.json").read_text(encoding="utf-8"))
    expected = dict(line.split("==") for line in (ROOT / "constraints-win-cp312.txt").read_text().splitlines() if line and not line.startswith("#"))
    items = {row["name"]:row for row in manifest["artifacts"]}
    if len(items) != len(manifest["artifacts"]) or set(items) != set(expected) | {"setuptools"}:
        raise ValueError("artifact inventory does not match constraints")
    if any(items[name]["version"] != version for name,version in expected.items()):
        raise ValueError("recorded version mismatch")
    eligible = {}
    for name,row in items.items():
        if row.get("kind") != "bdist_wheel":
            continue
        parsed = urlsplit(row["url"])
        wname,wver,_,wtags = parse_wheel_filename(row["filename"])
        if (parsed.scheme != "https" or parsed.netloc != "files.pythonhosted.org" or parsed.query or parsed.fragment
                or not parsed.path.endswith("/" + row["filename"]) or not re.fullmatch(r"[a-f0-9]{64}",row["sha256"])
                or row["bytes"] <= 0 or canonicalize_name(name) != wname or str(wver) != row["version"]
                or not TAGS & wtags or not SpecifierSet(row.get("requires_python") or "").contains("3.12.14")):
            raise ValueError("ineligible wheel: " + name)
        if name != "setuptools":
            eligible[name] = f"{name}=={row['version']} --hash=sha256:{row['sha256']}"
    lock_name = "requirements-win-cp312-wheels.lock"
    lock_lines = [line for line in (ROOT / lock_name).read_text().splitlines() if line and not line.startswith("#")]
    if len(lock_lines) != len(eligible) or set(lock_lines) != set(eligible.values()):
        raise ValueError("wheel lock does not match artifact inventory")
    # Keep source build evidence and pinned GNM archive aligned; this is not a build execution.
    bootstrap = items["setuptools"]
    gnm = next(line for line in (ROOT / "requirements.txt").read_text().splitlines() if line.startswith("google-gnm[predict] @ "))
    source_lines = [line for line in (ROOT / "requirements-win-cp312-gnm-build.lock").read_text().splitlines() if line and not line.startswith("#")]
    if source_lines != [f"setuptools=={bootstrap['version']} --hash=sha256:{bootstrap['sha256']}", gnm + " --hash=sha256:" + gnm.split("#sha256=")[1]]:
        raise ValueError("source/build inventory differs from audited pins")
    gnm_meta = manifest["gnm_source"]
    roots = gnm_meta["runtime_requirements"] + gnm_meta["predict_requirements"] + ["jaxlib", "huggingface-hub"]
    pending = deque((Requirement(raw),"GNM/direct") for raw in roots)
    seen, issues = set(), set()
    while pending:
        req,owner = pending.popleft()
        name = canonicalize_name(req.name)
        item = items.get(name)
        if not item:
            issues.add(f"{owner} requires {req}: missing")
            continue
        if not req.specifier.contains(item["version"]):
            issues.add(f"{owner} requires {req}: pinned {item['version']}")
        if name not in eligible:
            issues.add(f"{owner} requires {name}=={item['version']}: no eligible Windows CPython 3.12 artifact")
        for extra in {""} | set(req.extras):
            if (name,extra) in seen:
                continue
            seen.add((name,extra))
            for raw in item["requires_dist"]:
                dep = Requirement(raw)
                if not dep.marker or dep.marker.evaluate({**ENV,"extra":extra}):
                    pending.append((dep,name))
    if set(expected) != {name for name,extra in seen}:
        issues.add("reference dependency reachability differs")
    for raw in gnm_meta["build_requires"]:
        req = Requirement(raw)
        if canonicalize_name(req.name) != "setuptools" or not req.specifier.contains(bootstrap["version"]):
            issues.add("GNM build backend version incompatible")
    return len(eligible), sorted(issues)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--alternative", action="store_true", help="Legacy alias for the default 1.2.8 inventory")
    parser.parse_args()
    try:
        count, issues = check()
    except (OSError,ValueError,KeyError,TypeError) as exc:
        parser.error(str(exc))
    print(f"Windows CPython 3.12: {count} hash-pinned runtime wheels; metadata check only.")
    for issue in issues:
        print("BLOCKER:",issue)
    if not issues:
        print("Dependency metadata is consistent. This check does not install wheels or build GNM.")
    return 1 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
