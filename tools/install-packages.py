"""Run pip in the launcher's console and report package activity during quiet steps."""
from pathlib import Path
import os
import platform
import re
import runpy
import sys
import sysconfig
import threading
import time


def package_records(folder):
    # RECORD is written near the end of a wheel install. A partial folder alone
    # is not a record, and only pip's exit code determines success.
    try:
        return {
            path.parent.name: path.stat().st_mtime_ns
            for path in folder.glob("*.dist-info/RECORD") if path.is_file()
        }
    except OSError:
        return None


def report(stop, folder, before, start):
    seen = set(before or ())
    last_update = start
    while not stop.wait(5):
        current = package_records(folder)
        new = current.keys() - seen if before is not None and current else set()
        now = time.monotonic()
        if not new and now - last_update < 15:
            continue
        minutes, seconds = divmod(int(now - start), 60)
        if new:
            seen.update(new)
            latest = max(new, key=current.get).removesuffix(".dist-info").rsplit("-", 1)[0]
            name = re.sub(r"[^a-zA-Z0-9_.-]", "?", latest)[:60]
            message = f"New package records this run: {len(seen) - len(before)} | Latest: {name}"
        else:
            message = "Waiting for pip"
        if not stop.is_set():
            print(f"[2/5] {minutes}:{seconds:02d} elapsed | {message}", flush=True)
        last_update = now


def install_arguments(root):
    """Use the audited direct requirements and the compatible Windows CPython 3.12 constraints."""
    args = ["pip", "install", "--disable-pip-version-check", "--no-cache-dir",
            "--progress-bar", "on", "--index-url", "https://pypi.org/simple/",
            "-r", str(root / "requirements.txt")]
    if (platform.system() == "Windows" and platform.machine().upper() in ("AMD64", "X86_64")
            and sys.implementation.name == "cpython" and sys.version_info[:2] == (3, 12)):
        args.extend(["-c", str(root / "constraints-win-cp312.txt")])
    return args


def configure_pip_environment():
    """Exclude unexpected indexes, extra requirements, trusted hosts and user configs."""
    for name in list(os.environ):
        if name.upper().startswith("PIP_"):
            os.environ.pop(name, None)
    # The special null config disables system, user and site pip configuration files.
    os.environ["PIP_CONFIG_FILE"] = os.devnull
    os.environ["PIP_NO_INPUT"] = "1"


def main():
    folder = Path(sysconfig.get_path("purelib"))
    stop = threading.Event()
    status = threading.Thread(
        target=report, args=(stop, folder, package_records(folder), time.monotonic()), daemon=True
    )
    status.start()
    try:
        # Keep pip's terminal, Ctrl+C handling, diagnostics and exit status intact.
        configure_pip_environment()
        sys.argv = install_arguments(Path(__file__).resolve().parents[1])
        runpy.run_module("pip", run_name="__main__", alter_sys=True)
    finally:
        stop.set()
        status.join()


if __name__ == "__main__":
    main()
