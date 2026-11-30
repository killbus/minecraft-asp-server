"""Minimal native Windows adapter: nonblocking leases and durable publication."""

import ctypes as C
from ctypes import wintypes as W
import msvcrt
import time


K = C.WinDLL("kernel32", use_last_error=True)
ULONG_PTR = C.c_size_t


class OVERLAPPED(C.Structure):
    _fields_ = [("Internal", ULONG_PTR), ("InternalHigh", ULONG_PTR),
                ("Offset", W.DWORD), ("OffsetHigh", W.DWORD), ("hEvent", W.HANDLE)]


LockFileEx = K.LockFileEx
LockFileEx.restype = W.BOOL
LockFileEx.argtypes = [W.HANDLE, W.DWORD, W.DWORD, W.DWORD, W.DWORD, C.POINTER(OVERLAPPED)]
MoveFileExW = K.MoveFileExW
MoveFileExW.restype = W.BOOL
MoveFileExW.argtypes = [W.LPCWSTR, W.LPCWSTR, W.DWORD]


def lock(fd):
    overlap = OVERLAPPED()
    if not LockFileEx(msvcrt.get_osfhandle(fd), 0x1 | 0x2, 0, 1, 0, C.byref(overlap)):
        raise C.WinError(C.get_last_error())


def durable_replace(source, destination):
    # Ordinary Windows readers do not share deletion: even a brief status read
    # can deny replacement. Retry the same staged bytes, never regenerate them.
    # A persistent denial still fails; no copy/delete or permission fallback.
    deadline = time.monotonic() + 1.0
    while not MoveFileExW(str(source), str(destination), 0x1 | 0x8):
        error = C.get_last_error()
        remaining = deadline - time.monotonic()
        if error not in (5, 32) or remaining <= 0:
            raise C.WinError(error)
        time.sleep(min(0.01, remaining))
