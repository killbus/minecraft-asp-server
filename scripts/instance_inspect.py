"""Conservative discovery of unowned Paper processes before offline operations."""

import os
from pathlib import Path
import sys

from instance_process import ProcessSafetyError, process_identity


def assert_no_foreign_game(contexts=(), owned=None):
    """Refuse unowned Paper even with no listeners (startup or hung shutdown).

    Unknown Java command lines fail closed. Windows cannot reliably recover a
    foreign process's cwd through supported APIs; a relative Paper jar therefore
    conservatively blocks even when its deployment is unknown.
    """
    for pid, command in _java_commands():
        identity = process_identity(pid)
        if identity is None or (owned is not None and identity == owned):
            continue
        if command is None:
            raise ProcessSafetyError(f"cannot inspect Java process {pid}; offline status is unknown")
        if "paper-server.jar" in command.casefold():
            raise ProcessSafetyError(f"unowned Paper process {pid}; stop it using its actual console before proceeding")


def _java_commands():
    if os.name == "nt":
        return _windows_java_commands()
    if sys.platform != "linux":
        raise ProcessSafetyError("process inspection supports Windows and Linux only")
    result = []
    try:
        for directory in Path("/proc").iterdir():
            if not directory.name.isdecimal():
                continue
            try:
                name = (directory / "comm").read_text().strip()
                if name not in {"java", "javaw"}:
                    continue
                try:
                    args = (directory / "cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace")
                except PermissionError:
                    args = None
                result.append((int(directory.name), args))
            except FileNotFoundError:
                continue
    except OSError as error:
        raise ProcessSafetyError(f"cannot enumerate Java processes: {error}") from error
    return result


def _windows_java_commands():
    import ctypes as C
    from ctypes import wintypes as W
    kernel = C.WinDLL("kernel32", use_last_error=True)
    native = C.WinDLL("ntdll")

    class ProcessEntry(C.Structure):
        _fields_ = [("size", W.DWORD), ("usage", W.DWORD), ("pid", W.DWORD),
                    ("heap", C.c_size_t), ("module", W.DWORD), ("threads", W.DWORD),
                    ("parent", W.DWORD), ("priority", W.LONG), ("flags", W.DWORD),
                    ("executable", W.WCHAR * 260)]

    class UnicodeString(C.Structure):
        _fields_ = [("length", W.USHORT), ("maximum", W.USHORT), ("buffer", C.c_void_p)]

    kernel.CreateToolhelp32Snapshot.argtypes = [W.DWORD, W.DWORD]
    kernel.CreateToolhelp32Snapshot.restype = W.HANDLE
    for name in ("Process32FirstW", "Process32NextW"):
        getattr(kernel, name).argtypes = [W.HANDLE, C.POINTER(ProcessEntry)]
    kernel.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
    kernel.OpenProcess.restype = W.HANDLE
    kernel.CloseHandle.argtypes = [W.HANDLE]
    native.NtQueryInformationProcess.argtypes = [W.HANDLE, W.ULONG, C.c_void_p, W.ULONG, C.POINTER(W.ULONG)]
    native.NtQueryInformationProcess.restype = W.LONG
    snapshot = kernel.CreateToolhelp32Snapshot(2, 0)
    if snapshot == C.c_void_p(-1).value:
        raise ProcessSafetyError("cannot enumerate native process table")
    result = []
    try:
        entry = ProcessEntry()
        entry.size = C.sizeof(entry)
        more = kernel.Process32FirstW(snapshot, C.byref(entry))
        while more:
            if entry.executable.casefold() in {"java.exe", "javaw.exe"}:
                handle = kernel.OpenProcess(0x1000, False, entry.pid)
                command = None
                if handle:
                    try:
                        size = W.ULONG()
                        native.NtQueryInformationProcess(handle, 60, None, 0, C.byref(size))
                        if 0 < size.value <= 1024 * 1024:
                            buffer = C.create_string_buffer(size.value)
                            status = native.NtQueryInformationProcess(handle, 60, buffer, size.value, C.byref(size))
                            if status == 0:
                                text = C.cast(buffer, C.POINTER(UnicodeString)).contents
                                start = C.addressof(buffer)
                                if text.buffer and start <= text.buffer and text.buffer + text.length <= start + len(buffer):
                                    command = C.wstring_at(text.buffer, text.length // 2)
                    finally:
                        kernel.CloseHandle(handle)
                result.append((entry.pid, command))
            more = kernel.Process32NextW(snapshot, C.byref(entry))
        if C.get_last_error() != 18:
            raise ProcessSafetyError("incomplete native process table")
    finally:
        kernel.CloseHandle(snapshot)
    return result
