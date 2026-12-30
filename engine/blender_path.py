"""Windows-only Blender selection. No path or command is accepted from HTTP."""
import ctypes
from ctypes import wintypes as wt
import os
from pathlib import Path
import subprocess
import stat
import tempfile
import threading
import uuid

import pipeline as pipe

_lock = threading.Lock()
INVALID = "Blender 4.5 이상 공식 설치 폴더의 blender.exe를 선택하세요."
PICK_FAILED = "Blender 선택 창을 열 수 없습니다. TENSORA_BLENDER 설정을 확인하세요."


def _local(path):
    if not path.is_absolute() or path.as_posix().startswith("//") or ":" in str(path)[2:]:
        return False
    return ctypes.windll.kernel32.GetDriveTypeW(str(path.anchor)) in (2, 3)


def _signed(path):
    """Verify Authenticode with cached trust data, without a network lookup."""
    class FileInfo(ctypes.Structure):
        _fields_ = [('size', wt.DWORD), ('file', wt.LPCWSTR), ('handle', wt.HANDLE),
                    ('subject', ctypes.c_void_p)]

    class TrustData(ctypes.Structure):
        _fields_ = [('size', wt.DWORD), ('policy', ctypes.c_void_p), ('client', ctypes.c_void_p),
                    ('ui', wt.DWORD), ('revocation', wt.DWORD), ('choice', wt.DWORD),
                    ('info', ctypes.POINTER(FileInfo)), ('action', wt.DWORD),
                    ('state', wt.HANDLE), ('url', wt.LPCWSTR), ('flags', wt.DWORD),
                    ('context', wt.DWORD), ('signature', ctypes.c_void_p)]

    info = FileInfo(ctypes.sizeof(FileInfo), str(path))
    # WTD_UI_NONE, WTD_CHOICE_FILE, WTD_CACHE_ONLY_URL_RETRIEVAL
    data = TrustData(size=ctypes.sizeof(TrustData), ui=2, choice=1, info=ctypes.pointer(info), flags=0x1000)
    guid = ctypes.create_string_buffer(uuid.UUID('00aac56b-cd44-11d0-8cc2-00c04fc295ee').bytes_le)
    verify = ctypes.WinDLL('wintrust.dll', winmode=0x800).WinVerifyTrust
    verify.argtypes = [wt.HWND, ctypes.c_void_p, ctypes.POINTER(TrustData)]
    verify.restype = wt.LONG
    return verify(None, ctypes.byref(guid), ctypes.byref(data)) == 0


# All commands are fixed. Data is carried as literal strings, never evaluated.
_DESKTOP = r"""
$desk = [Environment]::GetFolderPath('DesktopDirectory')
$lnk = Join-Path $desk 'Blender.lnk'
if (Test-Path -LiteralPath $lnk -PathType Leaf) {
    (New-Object -ComObject WScript.Shell).CreateShortcut($lnk).TargetPath
}
"""
_INFO = r"""
$p = $env:TENSORA_CHECK_EXE
$v = [Diagnostics.FileVersionInfo]::GetVersionInfo($p)
$cert = [Security.Cryptography.X509Certificates.X509Certificate2]::new(
    [Security.Cryptography.X509Certificates.X509Certificate]::CreateFromSignedFile($p))
if ($cert.GetNameInfo('SimpleName',$false) -eq 'Blender Foundation' -and
    $v.OriginalFilename -eq 'blender.exe' -and $v.ProductName -eq 'Blender' -and
    [version]$v.ProductVersion -ge [version]'4.5') { 'OK' }
"""
_PICK = r"""
Add-Type -AssemblyName System.Windows.Forms
$dialog = New-Object System.Windows.Forms.OpenFileDialog
try {
    $dialog.Filter = 'Blender (blender.exe)|blender.exe'
    $dialog.Title = 'TENSORA 3D Studio - Blender'
    $dialog.CheckFileExists = $true
    $dialog.RestoreDirectory = $true
    $dialog.DereferenceLinks = $false
    if ($dialog.ShowDialog() -eq 'OK') { $dialog.FileName }
} finally { $dialog.Dispose() }
"""


def _shell(script, path=None):
    directory = Path(os.environ['SystemRoot']) / 'System32'
    exe = directory / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe'
    cmd = "$ErrorActionPreference='Stop';[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false);\n" + script
    env = dict(os.environ, TENSORA_CHECK_EXE=str(path or ''))
    result = subprocess.run([str(exe), '-NoProfile', '-NonInteractive', '-STA', '-Command', cmd],
                            cwd=directory, env=env, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            creationflags=subprocess.CREATE_NO_WINDOW, timeout=120 if script == _PICK else 10,
                            check=True)
    return result.stdout.decode('utf-8-sig').strip()


def verified(raw):
    try:
        path = Path(raw)
        if path.name.lower() != 'blender.exe' or not _local(path) or _redirected(path):
            return None
        path = path.resolve(strict=True)
        if (not _local(path) or path.name.lower() != 'blender.exe' or not path.is_file()
                or pipe.ROOT.resolve() in path.parents):
            return None
        if _signed(path) and _shell(_INFO, path) == 'OK':
            return path
    except (ValueError, OSError, KeyError, RuntimeError, subprocess.SubprocessError):
        pass
    return None


def desktop():
    try:
        return verified(_shell(_DESKTOP))
    except (ValueError, OSError, KeyError, subprocess.SubprocessError):
        return None


def _redirected(path):
    return (path.is_symlink() or (path.exists() and
            getattr(path.lstat(), 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT))


def _config():
    base = Path(os.environ['LOCALAPPDATA']) / 'TENSORA 3D Studio'
    if not _local(base) or _redirected(base) or (base.exists() and not base.is_dir()):
        raise OSError('Invalid preference directory')
    file = base / 'blender-path.txt'
    if _redirected(file):
        raise OSError('Invalid preference file')
    return file


def preference():
    try:
        file = _config()
        if not file.exists():
            return None
        if file.is_file() and file.stat().st_size <= 32768:
            return file.read_text(encoding='utf-8').strip()
    except (UnicodeError, OSError, KeyError):
        pass
    return ''  # Distinguish an invalid setting from automatic detection.


def _save(path):
    file = _config()
    if path is None:
        file.unlink(missing_ok=True)
        return
    file.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', dir=file.parent, encoding='utf-8', delete=False) as f:
        tmp = Path(f.name)
        f.write(str(path))
    try:
        tmp.replace(file)
    finally:
        tmp.unlink(missing_ok=True)


def configure(action, installation):
    if os.name != 'nt':
        return dict(mode='system', editable=False, custom=False)
    if not _lock.acquire(False):
        raise pipe.Busy("Blender 경로를 확인하고 있습니다.")
    try:
        if action not in ('status', 'choose', 'reset'):
            raise pipe.InputError(INVALID)
        override = bool(os.environ.get('TENSORA_BLENDER'))
        if override and action != 'status':
            raise pipe.InputError("TENSORA_BLENDER 환경 변수가 우선 적용됩니다.")
        if action == 'choose':
            raw = _shell(_PICK)
            if raw:
                selected = verified(raw)
                if not selected:
                    raise pipe.InputError(INVALID)
                _save(selected)
        elif action == 'reset':
            _save(None)
        custom = not override and preference() is not None
        try:
            installation()
            mode = 'environment' if override else 'selected' if custom else 'automatic'
        except pipe.InputError:
            mode = 'invalid' if override or custom else 'missing'
        return dict(mode=mode, editable=not override, custom=custom)
    except (KeyError, OSError, subprocess.SubprocessError) as exc:
        raise pipe.InputError(PICK_FAILED) from exc
    finally:
        _lock.release()
