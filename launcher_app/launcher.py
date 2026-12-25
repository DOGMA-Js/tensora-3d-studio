#!/usr/bin/env python3
"""TENSORA 3D Studio — light launcher entry point.

The launcher is a tiny helper that lives next to ``Start-TENSORA-3D-Studio.cmd``:

1. Checks ``releases/latest`` with a short timeout (5 s by default). Offline,
   rate-limited or broken responses only print a warning; Studio still starts.
2. If a newer version exists, shows a consent dialog
   (``새 버전 vX.Y.Z가 있습니다 — 지금 업데이트 / 나중에`` with a summary of the
   release notes). Nothing is ever installed without the user's answer.
3. On agreement: downloads the release payload, verifies it against
   ``SHA256SUMS.txt`` and applies it with staging, backup and rollback
   (see :mod:`updater`).
4. Launches ``Start-TENSORA-3D-Studio.cmd`` in a new console window.

Python 3.12 standard library only. ``tkinter`` is used when available for the
consent dialog; otherwise the launcher falls back to a console prompt.
``--dry-run`` and ``--check-only`` make the launcher testable on Linux/CI.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

try:  # ``python -m launcher_app.launcher``
    from . import updater
except ImportError:  # frozen PyInstaller exe or ``python launcher_app/launcher.py``
    try:
        from launcher_app import updater  # type: ignore[no-redef]
    except ImportError:
        import updater  # type: ignore[no-redef]

WINDOW_TITLE = "TENSORA 3D Studio 업데이트"
SHORTCUT_NAME = "START Tensora 3D Studio.lnk"
SHORTCUT_ICON_REL = Path("static") / "tensora.ico"
SHORTCUT_MARKER_REL = Path("tmp") / ".shortcut-prompted"


# ---------------------------------------------------------------------------
# Paths and arguments
# ---------------------------------------------------------------------------


def resolve_base_dir(value: str | os.PathLike[str] | None = None) -> Path:
    """Return the installation folder that holds ``studio.py`` and the .cmd."""
    if value:
        return Path(value).resolve()
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return updater.DEFAULT_BASE_DIR


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="TENSORA-3D-Studio-Launcher",
        description="Lightweight launcher with consent-based auto-update for TENSORA 3D Studio.",
    )
    parser.add_argument("--base-dir", default=None, help="installation folder (default: folder containing the launcher)")
    parser.add_argument("--repo", default=updater.DEFAULT_REPO, help=f"GitHub repository (default: {updater.DEFAULT_REPO})")
    parser.add_argument("--timeout", type=float, default=updater.DEFAULT_HTTP_TIMEOUT, help="update-check timeout in seconds")
    parser.add_argument("--api-timeout", type=float, default=30.0, help="download timeout in seconds")
    parser.add_argument("--check-only", action="store_true", help="check for updates, print the result and exit (no prompt, no launch)")
    parser.add_argument("--update-only", action="store_true", help="check, prompt, download and apply updates without launching Studio")
    parser.add_argument("--dry-run", action="store_true", help="run the startup logic without prompting, downloading or launching")
    parser.add_argument("--skip-update-check", action="store_true", help="start Studio without checking for updates")
    parser.add_argument("--no-gui", action="store_true", help="use the console prompt instead of the tkinter dialog")
    parser.add_argument("--json", action="store_true", help="print the final report as JSON")
    parser.add_argument("--release-json", default=None, help="read release metadata from a JSON file (offline tests)")
    return parser


# ---------------------------------------------------------------------------
# Consent prompt
# ---------------------------------------------------------------------------


def build_update_prompt(plan: Mapping[str, Any]) -> tuple[str, str]:
    """Build the consent dialog text from a ``check_for_update`` result."""
    latest = plan.get("latest_version") or "0.0.0"
    current = plan.get("current_version") or updater.get_current_version()
    release = plan.get("release") or {}
    message = f"새 버전 v{latest}가 있습니다 — 지금 업데이트 / 나중에"
    notes = updater.summarize_notes(str(release.get("notes") or ""), limit=800)
    details = (
        f"현재 버전 v{current} → 새 버전 v{latest}\n\n"
        f"릴리스 노트\n{notes}\n\n"
        "지금 업데이트를 선택하면 다운로드 → SHA-256 검증 → 안전 적용"
        "(보호 폴더 유지, 실패 시 자동 롤백) 후 스튜디오를 실행합니다.\n"
        "나중에를 선택하면 업데이트 없이 현재 버전을 실행합니다."
    )
    return message, details


def ask_update_consent_gui(
    message: str,
    details: str,
    *,
    title: str = WINDOW_TITLE,
) -> bool | None:
    """Show a tkinter consent window.

    Returns ``True`` for "지금 업데이트", ``False`` for "나중에" / window close
    and ``None`` when tkinter is missing or no display is available (caller
    then falls back to the console prompt).
    """
    try:
        import tkinter as tk
    except Exception:  # noqa: BLE001 - tkinter is optional
        return None
    try:
        root = tk.Tk()
    except Exception:  # noqa: BLE001 - headless session, no display
        return None

    result = {"accepted": False}
    try:
        root.title(title)
        root.resizable(False, False)
        try:
            root.attributes("-topmost", True)
        except Exception:  # noqa: BLE001 - attribute not supported everywhere
            pass
        outer = tk.Frame(root, padx=18, pady=16)
        outer.pack(fill="both", expand=True)
        tk.Label(outer, text=message, justify="left", anchor="w").pack(fill="x", anchor="w")
        notes_box = tk.Text(outer, width=66, height=13, wrap="word", relief="solid", borderwidth=1)
        notes_box.insert("1.0", details)
        notes_box.configure(state="disabled")
        notes_box.pack(fill="both", expand=True, pady=(10, 12))
        buttons = tk.Frame(outer)
        buttons.pack(fill="x")

        def accept(_event: Any = None) -> None:
            result["accepted"] = True
            root.destroy()

        def decline(_event: Any = None) -> None:
            result["accepted"] = False
            root.destroy()

        tk.Button(buttons, text="나중에", width=14, command=decline).pack(side="right")
        tk.Button(buttons, text="지금 업데이트", width=16, command=accept).pack(side="right", padx=(0, 8))
        root.protocol("WM_DELETE_WINDOW", decline)
        root.bind("<Escape>", decline)
        root.update_idletasks()
        width, height = root.winfo_width(), root.winfo_height()
        screen_w, screen_h = root.winfo_screenwidth(), root.winfo_screenheight()
        x = max(0, (screen_w - width) // 2)
        y = max(0, (screen_h - height) // 3)
        root.geometry(f"+{x}+{y}")
        root.mainloop()
    except Exception:  # noqa: BLE001 - dialog failure → console fallback
        try:
            root.destroy()
        except Exception:  # noqa: BLE001
            pass
        return None
    return bool(result["accepted"])


def ask_update_consent_console(
    message: str,
    details: str,
    *,
    input_func: Callable[[str], str] = input,
    print_func: Callable[[str], Any] = print,
    is_tty: bool | None = None,
) -> bool:
    """Console fallback prompt. Non-interactive stdin counts as "나중에"."""
    print_func(message)
    if details:
        print_func(details)
    tty = (sys.stdin is not None and sys.stdin.isatty()) if is_tty is None else is_tty
    if not tty:
        print_func("비대화형 실행이므로 업데이트하지 않고 계속합니다 (나중에).")
        return False
    try:
        answer = input_func("지금 업데이트할까요? [y/N]: ")
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.strip().lower() in {"y", "yes", "예", "네"}


def ask_update_consent(
    plan: Mapping[str, Any],
    *,
    no_gui: bool = False,
    gui_func: Callable[[str, str], bool | None] | None = None,
    console_func: Callable[[str, str], bool] | None = None,
) -> bool:
    """Ask the user whether to install the update. Default answer is "나중에"."""
    message, details = build_update_prompt(plan)
    if not no_gui:
        dialog = gui_func or ask_update_consent_gui
        answer = dialog(message, details)
        if answer is not None:
            return bool(answer)
    prompt = console_func or ask_update_consent_console
    return bool(prompt(message, details))


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------


def notify(kind: str, title: str, message: str) -> None:
    """Best-effort user notification: native message box on frozen Windows, print otherwise."""
    if os.name == "nt" and getattr(sys, "frozen", False):
        try:
            import ctypes

            flags = {"info": 0x40, "warning": 0x30, "error": 0x10}.get(kind, 0x40)
            ctypes.windll.user32.MessageBoxW(None, message, title, flags)
            return
        except Exception:  # noqa: BLE001 - fall through to stderr
            pass
    stream = sys.stderr if kind in ("warning", "error") else sys.stdout
    print(f"[{kind}] {title}: {message}", file=stream)


# ---------------------------------------------------------------------------
# Launching Studio
# ---------------------------------------------------------------------------


def launch_command(base_dir: Path) -> list[str]:
    """Command that starts the existing ``Start-TENSORA-3D-Studio.cmd``."""
    return ["cmd.exe", "/c", str(Path(base_dir) / updater.START_SCRIPT_NAME)]


def _create_windows_shortcut(link_path: Path, target_path: Path, work_dir: Path, icon_path: Path | None) -> bool:
    if os.name != "nt":
        return False
    ps = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    if not ps.is_file():
        return False
    env = os.environ.copy()
    env["TS_SC_LINK"] = str(link_path)
    env["TS_SC_TARGET"] = str(target_path)
    env["TS_SC_DIR"] = str(work_dir)
    env["TS_SC_ICON"] = str(icon_path) if (icon_path and icon_path.is_file()) else ""
    cmd = [
        str(ps), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command",
        "$ws=New-Object -ComObject WScript.Shell;"
        "$s=$ws.CreateShortcut($env:TS_SC_LINK);"
        "$s.TargetPath=$env:TS_SC_TARGET;$s.WorkingDirectory=$env:TS_SC_DIR;"
        "$s.Description='START Tensora 3D Studio';"
        "if ($env:TS_SC_ICON -and (Test-Path -LiteralPath $env:TS_SC_ICON)) { $s.IconLocation=($env:TS_SC_ICON+',0') };"
        "$s.Save()",
    ]
    try:
        res = subprocess.run(
            cmd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return res.returncode == 0 and link_path.is_file()
    except (OSError, subprocess.SubprocessError):
        return False


def _windows_desktop_dir() -> Path | None:
    if os.name != "nt":
        return None
    ps = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    if not ps.is_file():
        return None
    try:
        res = subprocess.run(
            [str(ps), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", "[Environment]::GetFolderPath('Desktop')"],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        text = (res.stdout or "").strip()
        return Path(text) if text else None
    except (OSError, subprocess.SubprocessError):
        return None


def ensure_first_run_shortcuts(base_dir: Path, *, no_gui: bool = False) -> None:
    """Create the folder shortcut and offer a Desktop shortcut once on first Windows launch."""
    if os.name != "nt" or os.environ.get("TENSORA_SKIP_SHORTCUT_PROMPT"):
        return
    base = Path(base_dir)
    icon_path = base / SHORTCUT_ICON_REL
    exe_candidate = base / "TENSORA-3D-Studio-Launcher.exe"
    target_path = exe_candidate if exe_candidate.is_file() else (base / updater.START_SCRIPT_NAME)
    if not target_path.is_file():
        return
    folder_link = base / SHORTCUT_NAME
    if not folder_link.exists():
        _create_windows_shortcut(folder_link, target_path, base, icon_path)
    marker = base / SHORTCUT_MARKER_REL
    if marker.exists() or no_gui:
        return
    create_desktop = False
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        try:
            root.attributes("-topmost", True)
        except Exception:
            pass
        try:
            create_desktop = bool(
                messagebox.askyesno(
                    "TENSORA 3D Studio",
                    "바탕화면에 'START Tensora 3D Studio' 바로가기를 만들까요?\n\n"
                    "아니오를 선택해도 설치 폴더의 'START Tensora 3D Studio' 바로가기를 언제든 사용하실 수 있습니다.",
                    parent=root,
                )
            )
        finally:
            root.destroy()
    except Exception:
        return
    if create_desktop:
        desktop = _windows_desktop_dir()
        if desktop and desktop.is_dir():
            _create_windows_shortcut(desktop / SHORTCUT_NAME, target_path, base, icon_path)
    try:
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("done\n", encoding="utf-8")
    except OSError:
        pass


def launch_studio(base_dir: str | os.PathLike[str]) -> int:
    """Start Studio through the existing .cmd in a new console window (Windows only)."""
    base = Path(base_dir)
    script = base / updater.START_SCRIPT_NAME
    if os.name != "nt":
        print(
            f"TENSORA 3D Studio 실행은 Windows에서만 지원됩니다 ({script.name}을 Windows에서 실행). "
            f"설치 폴더: {base}",
            file=sys.stderr,
        )
        return 2
    if not script.is_file():
        notify(
            "error",
            "TENSORA 3D Studio",
            f"{script.name} 파일을 찾을 수 없습니다.\nZIP 전체를 압축 해제한 폴더에 런처를 두고 다시 실행해 주세요.\n폴더: {base}",
        )
        return 1
    try:
        env = os.environ.copy()
        env["TENSORA_SKIP_UPDATE_CHECK"] = "1"
        subprocess.Popen(
            launch_command(base),
            cwd=str(base),
            env=env,
            creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
            close_fds=True,
        )
    except OSError as exc:
        notify("error", "TENSORA 3D Studio", f"스튜디오를 실행하지 못했습니다: {exc}")
        return 1
    return 0


# ---------------------------------------------------------------------------
# Main flow
# ---------------------------------------------------------------------------


def _log(args: argparse.Namespace, text: str) -> None:
    """Print informational text to stdout, or to stderr when ``--json`` is set.

    With ``--json`` stdout must carry the JSON report only, so progress and
    dry-run notices go to stderr instead of mixing with it.
    """
    print(text, file=sys.stderr if args.json else sys.stdout)


def run(argv: Iterable[str] | None = None) -> int:
    """Run the launcher flow and return the process exit code."""
    args = build_arg_parser().parse_args(list(argv) if argv is not None else None)
    base = resolve_base_dir(args.base_dir)

    if args.check_only:
        result = updater.check_for_update(
            args.repo,
            base_dir=base,
            timeout=args.timeout,
            release_json_path=args.release_json,
        )
        if args.json:
            print(json.dumps(result, ensure_ascii=False))
        else:
            print(updater.format_check_text(result))
        return 0

    report: dict[str, Any] = {
        "base_dir": str(base),
        "dry_run": bool(args.dry_run),
        "update": "skipped",
        "launched": False,
    }

    if not args.skip_update_check:
        check = updater.check_for_update(
            args.repo,
            base_dir=base,
            timeout=args.timeout,
            release_json_path=args.release_json,
        )
        if check["status"] == "update_available":
            release = check.get("release") or {}
            release_url = release.get("url") or ""
            if not check.get("can_apply"):
                reason = check.get("error") or "update package is incomplete"
                text = (
                    f"새 버전 {check.get('latest_tag') or check.get('latest_version')}가 있지만 "
                    f"자동 업데이트 패키지를 확인할 수 없어 건너뜁니다: {reason}"
                )
                if release_url:
                    text += f"\n직접 내려받기: {release_url}"
                report["update"] = "not_applicable"
                report["error"] = reason
                if args.dry_run:
                    _log(args, f"[dry-run] {text}")
                else:
                    notify("warning", "업데이트 안내", text)
            elif args.dry_run:
                message, details = build_update_prompt(check)
                _log(args, f"[dry-run] {message}")
                _log(args, details)
                _log(args, "[dry-run] 사용자 동의가 있으면 다운로드 → SHA-256 검증 → 적용을 진행했을 것입니다. 동의 없이 자동 설치하지 않습니다.")
                report["update"] = "would_prompt"
                report["latest_version"] = check.get("latest_version")
            else:
                if ask_update_consent(check, no_gui=args.no_gui):
                    _log(args, f"새 버전 v{check.get('latest_version')}(으)로 업데이트합니다...")
                    try:
                        apply_result = updater.apply_checked_update(
                            check,
                            base,
                            timeout=max(args.timeout, args.api_timeout),
                        )
                    except updater.UpdateError as exc:
                        if getattr(exc, "rollback_performed", False):
                            text = f"업데이트에 실패해 이전 버전으로 되돌렸습니다.\n{exc}"
                        else:
                            text = f"업데이트를 적용하지 못했습니다. 기존 버전으로 스튜디오를 실행합니다.\n{exc}"
                        report["update"] = "failed"
                        report["error"] = str(exc)
                        notify("warning", "업데이트 실패", text)
                    else:
                        report["update"] = "applied"
                        report["applied"] = apply_result.to_dict()
                        _log(
                            args,
                            f"v{apply_result.version} 업데이트 완료: "
                            f"{len(apply_result.updated_files)}개 파일 갱신, "
                            f"{len(apply_result.skipped_protected)}개 보호 파일 유지",
                        )
                else:
                    report["update"] = "declined"
        elif check["status"] == "error":
            # Never block startup because the update check failed.
            report["update"] = "check_failed"
            report["error"] = check.get("error")
            print(f"Warning: update check failed ({check.get('error')}); starting the current version.", file=sys.stderr)
        else:
            report["update"] = check["status"]

    if args.dry_run:
        _log(args, f"[dry-run] would launch: {' '.join(launch_command(base))}")
        report["launched"] = False
        if args.json:
            print(json.dumps(report, ensure_ascii=False))
        return 0

    if args.update_only:
        report["launched"] = False
        if args.json:
            print(json.dumps(report, ensure_ascii=False))
        return 0

    ensure_first_run_shortcuts(base, no_gui=args.no_gui)
    rc = launch_studio(base)
    report["launched"] = rc == 0
    if args.json:
        print(json.dumps(report, ensure_ascii=False))
    return rc


def main() -> int:
    return run()


if __name__ == "__main__":
    raise SystemExit(main())
