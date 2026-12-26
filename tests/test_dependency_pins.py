"""Offline regression tests for reproducible reference versions and installer policy."""
import importlib.util
import json
import os
from pathlib import Path
import re
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("install_packages", ROOT / "tools/install-packages.py")
INSTALLER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(INSTALLER)
LOCK_SPEC = importlib.util.spec_from_file_location("lock_report", ROOT / "tools/python-lock-from-report.py")
LOCK_REPORT = importlib.util.module_from_spec(LOCK_SPEC)
LOCK_SPEC.loader.exec_module(LOCK_REPORT)
PREFLIGHT_SPEC = importlib.util.spec_from_file_location("check_windows_lock", ROOT / "tools/check-windows-lock.py")
PREFLIGHT = importlib.util.module_from_spec(PREFLIGHT_SPEC)
PREFLIGHT_SPEC.loader.exec_module(PREFLIGHT)



class DependencyPinsTest(unittest.TestCase):
    def test_windows_constraints_replace_only_incompatible_reference_pin(self):
        reference = dict(re.findall(r"^\| \[([^]]+)\]\(https://pypi.org/project/[^)]+\) \| ([^ |]+) \|",
                                    (ROOT / "docs/dependencies-python.md").read_text(encoding="utf-8"), re.M))
        constraints = dict(line.split("==") for line in (ROOT / "constraints-win-cp312.txt").read_text(encoding="utf-8").splitlines()
                           if line and not line.startswith("#"))
        self.assertEqual(len(reference), 154)
        self.assertEqual(reference["backports-strenum"], "1.3.1")
        self.assertEqual(constraints, {**reference, "backports-strenum": "1.2.8"})
        with patch.object(INSTALLER.platform, "system", return_value="Windows"), patch.object(INSTALLER.platform, "machine", return_value="AMD64"), patch.object(INSTALLER.sys, "version_info", (3, 12)):
            args = INSTALLER.install_arguments(ROOT)
            self.assertIn("-c", args)
            self.assertIn(str(ROOT / "constraints-win-cp312.txt"), args)
            self.assertIn("https://pypi.org/simple/", args)
        with patch.object(INSTALLER.platform, "system", return_value="Linux"):
            self.assertNotIn("-c", INSTALLER.install_arguments(ROOT))

    def test_pip_environment_ignores_unexpected_config(self):
        with patch.dict(os.environ, {"PIP_EXTRA_INDEX_URL": "https://example.invalid", "PIP_TRUSTED_HOST": "example.invalid", "PIP_REQUIREMENT": "fake", "PIP_CONFIG_FILE": "fake"}, clear=True):
            INSTALLER.configure_pip_environment()
            self.assertEqual(os.environ["PIP_CONFIG_FILE"], os.devnull)
            self.assertEqual(os.environ["PIP_NO_INPUT"], "1")
            for key in ("PIP_EXTRA_INDEX_URL", "PIP_TRUSTED_HOST", "PIP_REQUIREMENT"):
                self.assertNotIn(key, os.environ)

    def test_hash_candidate_requires_complete_and_verified_source_report(self):
        expected = LOCK_REPORT.reference()
        report = {"environment": {"sys_platform": "win32", "platform_machine": "AMD64",
                  "implementation_name": "cpython", "python_version": "3.12"}, "install": []}
        for name, version in expected.items():
            gnm = name == "google-gnm"
            report["install"].append({"metadata": {"name": name, "version": version}, "download_info": {
                "url": LOCK_REPORT.GNM_URL if gnm else "https://files.pythonhosted.org/test.whl",
                "archive_info": {"hashes": {"sha256": LOCK_REPORT.GNM_HASH if gnm else "a" * 64}}}})
        self.assertEqual(len(LOCK_REPORT.candidate(report, expected)), 155)
        gnm = next(item for item in report["install"] if item["metadata"]["name"] == "google-gnm")
        gnm["download_info"]["archive_info"]["hashes"]["sha256"] = "b" * 64
        with self.assertRaisesRegex(ValueError, "differs"):
            LOCK_REPORT.candidate(report, expected)
        gnm["download_info"]["archive_info"]["hashes"]["sha256"] = LOCK_REPORT.GNM_HASH
        report["install"].pop()
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            LOCK_REPORT.candidate(report, expected)

    def test_windows_artifact_hashes_and_dependency_metadata(self):
        self.assertEqual(PREFLIGHT.check(), (154, []))

    def test_preflight_rejects_incompatible_wheel_even_when_version_matches(self):
        manifest = json.loads((ROOT / "requirements-win-cp312-artifacts.json").read_bytes())
        item = next(x for x in manifest["artifacts"] if x["name"] == "backports-strenum")
        item["requires_python"] = ">=3.8.6,<3.11"
        with patch.object(PREFLIGHT.json, "loads", return_value=manifest):
            with self.assertRaisesRegex(ValueError, "ineligible wheel: backports-strenum"):
                PREFLIGHT.check()

    def test_node_lock_integrity_and_windows_native_entries(self):
        lock = json.loads((ROOT / "package-lock.json").read_text(encoding="utf-8"))
        manifest = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
        self.assertEqual(lock["lockfileVersion"], 3)
        self.assertEqual(lock["packages"][""]["devDependencies"], manifest["devDependencies"])
        for name, package in lock["packages"].items():
            if name:
                self.assertTrue(package["resolved"].startswith("https://registry.npmjs.org/"), name)
                self.assertRegex(package["integrity"], r"^sha512-[A-Za-z0-9+/=]+$")
        self.assertIn("node_modules/@esbuild/win32-x64", lock["packages"])
        self.assertIn("node_modules/@rolldown/binding-win32-x64-msvc", lock["packages"])


if __name__ == "__main__":
    unittest.main()
