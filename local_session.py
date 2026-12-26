"""Local launcher authentication, deliberately distinct from MCP review consent.

The launcher secret is readable only by the operating-system account running
Studio (DPAPI CurrentUser on Windows; owner-only file on POSIX). Administrators
and other applications running as the same OS user remain trusted.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import stat
import tempfile
import threading
import time

TICKET_AGE = 120
TICKET_RE = re.compile(r"[0-9]{1,12}\.[0-9a-f]{32}\.[0-9a-f]{64}")
MASTER_SIZE = 32


def _dpapi(data: bytes, protect: bool) -> bytes:
    # Current-user DPAPI; never request CRYPTPROTECT_LOCAL_MACHINE.
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD),
                    ("data", ctypes.POINTER(ctypes.c_ubyte))]

    source_buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    src = Blob(len(data), source_buffer)
    dst = Blob()
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    func = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    func.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p,
                     ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD,
                     ctypes.POINTER(Blob)]
    func.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    # CRYPTPROTECT_UI_FORBIDDEN: fail instead of requesting a prompt.
    if not func(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(dst)):
        raise OSError("Cannot use the current user's local launcher protection")
    try:
        return ctypes.string_at(dst.data, dst.size)
    finally:
        kernel.LocalFree(ctypes.cast(dst.data, ctypes.c_void_p))


def write_master(path, master: bytes) -> None:
    if len(master) != MASTER_SIZE:
        raise ValueError("Invalid launcher secret")
    payload = _dpapi(master, True) if os.name == "nt" else master
    # mkstemp grants only the owner access on POSIX. On Windows DPAPI protects
    # the data even if another ordinary account can read the installation.
    fd, name = tempfile.mkstemp(prefix=".launcher-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            if os.name != "nt":
                os.fchmod(stream.fileno(), 0o600)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def read_master(path) -> bytes:
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0) |
                 getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not 0 < info.st_size <= 4096:
            raise OSError("Invalid launcher protection file")
        if os.name != "nt" and (info.st_uid != os.geteuid() or info.st_mode & 0o077):
            raise OSError("Launcher protection file is not private")
        data = stream.read(4097)
    master = _dpapi(data, False) if os.name == "nt" else data
    if len(master) != MASTER_SIZE:
        raise OSError("Invalid launcher protection file")
    return master


def make_ticket(master: bytes, instance: str, *, now=None) -> str:
    stamp = str(int(time.time() if now is None else now))
    body = stamp + "." + secrets.token_hex(16)
    signature = hmac.new(master, (instance + "." + body).encode("ascii"), hashlib.sha256).hexdigest()
    return body + "." + signature


class Tickets:
    def __init__(self, instance, master=None, clock=time.time):
        self.instance = instance
        self.master = secrets.token_bytes(MASTER_SIZE) if master is None else master
        self.clock = clock
        self.used = {}
        self.lock = threading.Lock()

    def consume(self, ticket):
        if not isinstance(ticket, str) or not TICKET_RE.fullmatch(ticket):
            return False
        stamp, nonce, supplied = ticket.split(".")
        expected = hmac.new(self.master, (self.instance+"."+stamp+"."+nonce).encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(supplied, expected):
            return False
        with self.lock:
            now = self.clock()
            if not -5 <= now-int(stamp) <= TICKET_AGE:
                return False
            self.used = {n: expiry for n, expiry in self.used.items() if now <= expiry}
            if nonce in self.used or len(self.used) >= 1024:
                return False
            self.used[nonce] = int(stamp) + TICKET_AGE
            return True
