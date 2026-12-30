"""Choose an export directory in Windows. Never take a filesystem path from HTTP."""
import ctypes as c
import os
from pathlib import Path
import stat
import secrets
import threading
import time
import uuid

import pipeline as pipe


def _dialog(show=True):
    # IFileOpenDialog in FOS_PICKFOLDERS mode. Use the system file picker
    # on a fresh STA request thread without requiring Tk or an extra program.
    ole = c.WinDLL('ole32', winmode=0x800)
    ptr = c.c_void_p

    def check(hr):
        if hr < 0:
            raise OSError('Windows folder picker', hr)

    def guid(text):
        return c.create_string_buffer(uuid.UUID(text).bytes_le)

    def call(obj, slot, types=(), *args):
        table = c.cast(obj, c.POINTER(c.POINTER(ptr))).contents
        return c.WINFUNCTYPE(c.c_long, ptr, *types)(table[slot])(obj, *args)

    dialog, item, name = ptr(), ptr(), ptr()
    check(ole.CoInitializeEx(None, 2))
    try:
        check(ole.CoCreateInstance(guid('dc1c5a9c-e88a-4dde-a5a1-60f82a20aef7'), None, 1,
                                   guid('d57c7288-d4ad-4768-be02-9d969532d960'), c.byref(dialog)))
        options = c.c_uint()
        check(call(dialog, 10, (ptr,), c.byref(options)))
        # Pick folders, filesystem only, path must exist, do not change CWD.
        check(call(dialog, 9, (c.c_uint,), options.value | 0x20 | 0x40 | 0x800 | 0x8 | 0x2000000))
        check(call(dialog, 17, (c.c_wchar_p,), 'TENSORA 3D Studio · 모델 저장 폴더 선택'))
        if not show:
            return
        hr = call(dialog, 3, (ptr,), None)
        if hr & 0xffffffff == 0x800704c7:  # ERROR_CANCELLED
            return None
        check(hr)
        check(call(dialog, 20, (ptr,), c.byref(item)))
        check(call(item, 5, (c.c_uint, ptr), 0x80058000, c.byref(name)))
        return Path(c.wstring_at(name))
    finally:
        if name:
            ole.CoTaskMemFree(name)
        if item:
            call(item, 2)
        if dialog:
            call(dialog, 2)
        ole.CoUninitialize()


def checked(folder):
    if not folder.is_absolute() or folder.as_posix().startswith('//') or '..' in folder.parts:
        raise pipe.InputError('로컬 저장 폴더를 선택하세요.')
    if os.name == 'nt' and c.windll.kernel32.GetDriveTypeW(c.c_wchar_p(folder.anchor)) not in (2, 3, 6):
        raise pipe.InputError('로컬 저장 폴더를 선택하세요.')
    for part in (*reversed(folder.parents), folder):
        info = part.lstat()
        if (not stat.S_ISDIR(info.st_mode) or
                getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise pipe.InputError('로컬 저장 폴더를 선택하세요.')
    folder = folder.resolve(strict=True)
    if any(folder.is_relative_to((pipe.ROOT / key).resolve()) for key in ('jobs', 'tmp')):
        raise pipe.InputError('작업 데이터와 임시 폴더 밖에 저장하세요.')
    return folder


def regular(path):
    info = path.lstat()
    return (stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and not getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


class Destinations:
    def __init__(self):
        self.lock = threading.Lock()
        self.recent = {}
        self.receipt_lock = threading.Lock()

    def choose(self):
        if not self.lock.acquire(False):
            raise pipe.Busy('저장 폴더 선택 창이 이미 열려 있습니다.')
        try:
            try:
                folder = _dialog()
            except OSError as exc:
                raise pipe.InputError('저장 폴더 선택 창을 열 수 없습니다.') from exc
            return checked(folder) if folder else None
        finally:
            self.lock.release()

    def receipt(self, folder, result):
        # Reveal accepts only a short-lived handle to an actual completed save.
        if folder is None:
            return result
        with self.receipt_lock:
            while len(self.recent) >= 16:
                del self.recent[next(iter(self.recent))]
            ticket = secrets.token_hex(16)
            self.recent[ticket] = (time.monotonic()+1800, folder)
        for part in [result, result.get('bundle')]:
            if part:
                part.update(path=str(folder / part['file']), folderTicket=ticket)
        return result

    def reveal(self, ticket):
        with self.receipt_lock:
            expires, folder = self.recent.get(ticket, (0, None))
        if not folder or time.monotonic() >= expires:
            raise pipe.InputError('저장 폴더 열기 시간이 만료되었습니다.')
        os.startfile(str(checked(folder)))
