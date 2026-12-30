"""Explicit, offline export of a Studio scene. Inputs come from the in-process rig builder."""
import io
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

import pipeline as pipe

NOT_FOUND = "Blender 4.5 이상을 설치하거나 TENSORA_BLENDER에 실행 파일의 절대 경로를 지정하세요."
FAILED = "Blender 파일을 만들지 못했습니다. 설치 버전과 여유 공간을 확인하세요."
TOOLS = ("blender/tensora_look.py", "blender/README.md", "unity/README.md",
         "unity/Editor/TensoraStudioLook.cs", "unity/TensoraStudio.shader")


def _win_registry_blenders():
    try:
        import winreg
    except ImportError:
        return []
    found = []
    subkey = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\blender.exe"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, subkey) as key:
                value, _ = winreg.QueryValueEx(key, None)
            if isinstance(value, str) and value.strip():
                found.append(Path(value.strip().strip('"')))
        except OSError:
            continue
    return found


def installation():
    configured = os.environ.get("TENSORA_BLENDER")
    explicit = bool(configured)
    if configured:
        candidates = [Path(configured)]
    elif os.name == "nt":
        from . import blender_path
        selected = blender_path.preference()
        if selected is not None:
            path = blender_path.verified(selected)
            if not path:
                raise pipe.InputError(blender_path.INVALID)
            return path
        def order(path):
            return tuple(map(int, re.findall(r"[0-9]+", path.parent.name)))
        candidates = []
        roots = []
        if pf := os.environ.get("ProgramFiles"):
            roots.append(Path(pf) / "Blender Foundation")
        if local := os.environ.get("LOCALAPPDATA"):
            roots.append(Path(local) / "Programs" / "Blender Foundation")
        for root in roots:
            if root.is_dir():
                candidates.extend(sorted(root.glob("Blender */blender.exe"), key=order, reverse=True))
        candidates.extend(_win_registry_blenders())
        for directory in os.get_exec_path():
            folder = Path(directory)
            if not folder.is_absolute() or folder.as_posix().startswith("//"):
                continue
            if "windowsapps" in {part.lower() for part in folder.parts}:
                continue
            candidates.append(folder / "blender.exe")
    elif sys.platform == "darwin":
        candidates = [Path("/Applications/Blender.app/Contents/MacOS/Blender")]
    else:
        candidates = [Path("/usr/bin/blender"), Path("/opt/blender/blender")]
    root_resolved = pipe.ROOT.resolve()
    for candidate in candidates:
        if (not candidate.is_absolute() or candidate.as_posix().startswith("//")
                or candidate.name.lower() != ("blender.exe" if os.name == "nt" else "blender")):
            continue
        path = candidate.resolve()
        if not explicit and (path == root_resolved or root_resolved in path.parents):
            continue
        if path.is_file() and not path.as_posix().startswith("//") and os.access(path, os.X_OK):
            return path
    if not explicit and os.name == 'nt':
        # Portable installs may leave only a desktop shortcut. Never run its arguments.
        path = blender_path.desktop()
        if path:
            return path
    raise pipe.InputError(NOT_FOUND)


def tools_zip():
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in (*TOOLS, "LICENSE", "NOTICE"):
            src = pipe.ROOT / ("integrations" if "/" in name else "") / name
            if not pipe.plain_local(src) or src.stat().st_size > 512 * 1024:
                raise pipe.InputError("Studio Look 파일을 확인하세요.")
            entry = zipfile.ZipInfo("TENSORA-Studio-Look/" + name)
            entry.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(entry, src.read_bytes())
    return stream.getvalue()


def build(exe, chunks, level):
    """Run only bundled code, never an executable, script or input path from HTTP."""
    worker = pipe.ROOT / "integrations" / "blender" / "make_scene.py"
    tmp = pipe.ROOT / "tmp"
    if not (pipe.plain_local(tmp, directory=True) and pipe.plain_local(worker)
            and pipe.plain_local(worker.with_name("tensora_look.py"))):
        raise pipe.InputError(FAILED)
    if shutil.disk_usage(tmp).free < 1200 * 1024**2:
        raise pipe.InputError("Blender 저장에는 여유 공간 1.2GB가 필요합니다.")
    with tempfile.TemporaryDirectory(prefix="look-", dir=tmp) as path:
        folder = Path(path)
        glb, blend = folder / "character.glb", folder / "studio.blend"
        with glb.open("xb") as stream:
            for block in chunks:
                stream.write(block)
        env = pipe.env(folder)
        for key in ("BLENDER_USER_CONFIG", "BLENDER_USER_SCRIPTS", "BLENDER_USER_DATAFILES"):
            env[key] = str(folder / key)
        cmd = [str(exe), "--background", "--factory-startup", "--disable-autoexec", "--offline-mode",
               "--python-exit-code", "1", "--python", str(worker), "--", str(glb), str(blend),
               str(level / 100)]
        try:
            with (folder / "worker.log").open("xb") as log:
                subprocess.run(cmd, cwd=folder, env=env, timeout=300, check=True,
                               stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError) as exc:
            raise pipe.InputError(FAILED) from exc
        if not pipe.plain_local(blend) or blend.stat().st_size < 128:
            raise pipe.InputError(FAILED)
        with blend.open("rb") as project:
            while block := project.read(1024**2):
                yield block


def deliver_tools():
    from . import rig_delivery
    export = pipe.ROOT / "exports"
    if not pipe.plain_local(export, directory=True):
        raise pipe.InputError("내보내기 폴더 위치를 확인해 주세요.")
    data = tools_zip()
    digest = hashlib.sha256(data).hexdigest()
    name = f"TENSORA-Studio-Look-{digest[:12]}.zip"
    target = export / name
    with pipe.LOCK:
        if not os.path.lexists(target):
            with tempfile.TemporaryDirectory(prefix=".kit-", dir=export) as temp:
                src = Path(temp) / "kit.zip"
                src.write_bytes(data)
                rig_delivery.publish(src, target)
        if (not pipe.plain_local(target) or target.stat().st_size != len(data)
                or hashlib.sha256(target.read_bytes()).hexdigest() != digest):
            raise pipe.InputError("Studio Look 파일을 확인하세요.")
    return dict(file=name, path="exports/" + name, bytes=len(data))
