"""Small native Windows adapter: LockFileEx and atomic suspended Job launch."""

import ctypes as C
from ctypes import wintypes as W
import msvcrt
import os
import subprocess
import sys
import time


K = C.WinDLL("kernel32", use_last_error=True)
SIZE_T = C.c_size_t
ULONG_PTR = C.c_size_t


class OVERLAPPED(C.Structure):
    _fields_ = [("Internal", ULONG_PTR), ("InternalHigh", ULONG_PTR),
                ("Offset", W.DWORD), ("OffsetHigh", W.DWORD), ("hEvent", W.HANDLE)]


class STARTUPINFO(C.Structure):
    _fields_ = [("cb", W.DWORD), ("lpReserved", W.LPWSTR), ("lpDesktop", W.LPWSTR),
                ("lpTitle", W.LPWSTR), ("dwX", W.DWORD), ("dwY", W.DWORD),
                ("dwXSize", W.DWORD), ("dwYSize", W.DWORD),
                ("dwXCountChars", W.DWORD), ("dwYCountChars", W.DWORD),
                ("dwFillAttribute", W.DWORD), ("dwFlags", W.DWORD),
                ("wShowWindow", W.WORD), ("cbReserved2", W.WORD),
                ("lpReserved2", C.POINTER(W.BYTE)), ("hStdInput", W.HANDLE),
                ("hStdOutput", W.HANDLE), ("hStdError", W.HANDLE)]


class STARTUPINFOEX(C.Structure):
    _fields_ = [("StartupInfo", STARTUPINFO), ("lpAttributeList", C.c_void_p)]


class PROCESS_INFORMATION(C.Structure):
    _fields_ = [("hProcess", W.HANDLE), ("hThread", W.HANDLE),
                ("dwProcessId", W.DWORD), ("dwThreadId", W.DWORD)]


class SECURITY_ATTRIBUTES(C.Structure):
    _fields_ = [("nLength", W.DWORD), ("lpSecurityDescriptor", C.c_void_p),
                ("bInheritHandle", W.BOOL)]


class BASIC_LIMIT(C.Structure):
    _fields_ = [("PerProcessUserTimeLimit", C.c_longlong),
                ("PerJobUserTimeLimit", C.c_longlong), ("LimitFlags", W.DWORD),
                ("MinimumWorkingSetSize", SIZE_T), ("MaximumWorkingSetSize", SIZE_T),
                ("ActiveProcessLimit", W.DWORD), ("Affinity", ULONG_PTR),
                ("PriorityClass", W.DWORD), ("SchedulingClass", W.DWORD)]


class IO_COUNTERS(C.Structure):
    _fields_ = [(name, C.c_ulonglong) for name in (
        "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
        "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]


class EXTENDED_LIMIT(C.Structure):
    _fields_ = [("BasicLimitInformation", BASIC_LIMIT), ("IoInfo", IO_COUNTERS),
                ("ProcessMemoryLimit", SIZE_T), ("JobMemoryLimit", SIZE_T),
                ("PeakProcessMemoryUsed", SIZE_T), ("PeakJobMemoryUsed", SIZE_T)]


def _api(name, result, *arguments):
    function = getattr(K, name)
    function.restype = result
    function.argtypes = arguments
    return function


CloseHandle = _api("CloseHandle", W.BOOL, W.HANDLE)
LockFileEx = _api("LockFileEx", W.BOOL, W.HANDLE, W.DWORD, W.DWORD,
                  W.DWORD, W.DWORD, C.POINTER(OVERLAPPED))
OpenProcess = _api("OpenProcess", W.HANDLE, W.DWORD, W.BOOL, W.DWORD)
GetProcessTimes = _api("GetProcessTimes", W.BOOL, W.HANDLE,
                      *([C.POINTER(W.FILETIME)] * 4))
WaitForSingleObject = _api("WaitForSingleObject", W.DWORD, W.HANDLE, W.DWORD)
GetExitCodeProcess = _api("GetExitCodeProcess", W.BOOL, W.HANDLE, C.POINTER(W.DWORD))
CreateJobObjectW = _api("CreateJobObjectW", W.HANDLE, C.c_void_p, W.LPCWSTR)
SetInformationJobObject = _api("SetInformationJobObject", W.BOOL, W.HANDLE,
                             C.c_int, C.c_void_p, W.DWORD)
InitializeProcThreadAttributeList = _api("InitializeProcThreadAttributeList", W.BOOL,
                                        C.c_void_p, W.DWORD, W.DWORD, C.POINTER(SIZE_T))
UpdateProcThreadAttribute = _api("UpdateProcThreadAttribute", W.BOOL, C.c_void_p,
                               W.DWORD, ULONG_PTR, C.c_void_p, SIZE_T,
                               C.c_void_p, C.c_void_p)
DeleteProcThreadAttributeList = _api("DeleteProcThreadAttributeList", None, C.c_void_p)
CreatePipe = _api("CreatePipe", W.BOOL, C.POINTER(W.HANDLE), C.POINTER(W.HANDLE),
                  C.POINTER(SECURITY_ATTRIBUTES), W.DWORD)
SetHandleInformation = _api("SetHandleInformation", W.BOOL, W.HANDLE, W.DWORD, W.DWORD)
CreateProcessW = _api("CreateProcessW", W.BOOL, W.LPCWSTR, W.LPWSTR,
                     C.c_void_p, C.c_void_p, W.BOOL, W.DWORD, C.c_void_p,
                     W.LPCWSTR, C.POINTER(STARTUPINFOEX), C.POINTER(PROCESS_INFORMATION))
ResumeThread = _api("ResumeThread", W.DWORD, W.HANDLE)
MoveFileExW = _api("MoveFileExW", W.BOOL, W.LPCWSTR, W.LPCWSTR, W.DWORD)


def _check(result):
    if not result:
        raise C.WinError(C.get_last_error())
    return result


def lock(fd):
    overlap = OVERLAPPED()
    _check(LockFileEx(msvcrt.get_osfhandle(fd), 0x1 | 0x2, 0, 1, 0, C.byref(overlap)))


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


def process_identity(pid):
    handle = OpenProcess(0x1000 | 0x100000, False, pid)
    if not handle:
        error = C.get_last_error()
        if error == 87:  # ERROR_INVALID_PARAMETER: no such PID
            return None
        raise C.WinError(error)
    try:
        status = WaitForSingleObject(handle, 0)
        if status == 0:
            return None
        if status != 258:
            raise C.WinError(C.get_last_error())
        creation, exit_time, kernel, user = (W.FILETIME() for _ in range(4))
        _check(GetProcessTimes(handle, C.byref(creation), C.byref(exit_time),
                               C.byref(kernel), C.byref(user)))
        created = (creation.dwHighDateTime << 32) | creation.dwLowDateTime
        return {"pid": pid, "created": str(created), "platform": "windows"}
    finally:
        CloseHandle(handle)


class SuspendedProcess:
    """No create-then-assign fallback; no inherited Job handle in the child."""

    def __init__(self):
        if sys.getwindowsversion().major < 10:
            raise OSError("atomic Job creation requires Windows 10 or later")
        self.job = None
        self.info = PROCESS_INFORMATION()
        self.stdin = self.stdout = None
        self._attributes = None
        self._pipe_handles = []
        self._child_handles = []
        self._resumed = False
        try:
            self.job = _check(CreateJobObjectW(None, None))
            limits = EXTENDED_LIMIT()
            limits.BasicLimitInformation.LimitFlags = 0x2000  # KILL_ON_JOB_CLOSE
            _check(SetInformationJobObject(self.job, 9, C.byref(limits), C.sizeof(limits)))
            size = SIZE_T()
            InitializeProcThreadAttributeList(None, 2, 0, C.byref(size))
            if not size.value:
                raise C.WinError(C.get_last_error())
            self._buffer = C.create_string_buffer(size.value)
            _check(InitializeProcThreadAttributeList(self._buffer, 2, 0, C.byref(size)))
            self._attributes = C.cast(self._buffer, C.c_void_p)
            self._jobs = (W.HANDLE * 1)(self.job)
            _check(UpdateProcThreadAttribute(self._attributes, 0, 0x2000D,
                                             self._jobs, C.sizeof(self._jobs), None, None))
            security = SECURITY_ATTRIBUTES(C.sizeof(SECURITY_ATTRIBUTES), None, True)
            read_in, write_in, read_out, write_out = (W.HANDLE() for _ in range(4))
            _check(CreatePipe(C.byref(read_in), C.byref(write_in), C.byref(security), 0))
            self._pipe_handles.extend((read_in.value, write_in.value))
            _check(CreatePipe(C.byref(read_out), C.byref(write_out), C.byref(security), 0))
            self._pipe_handles.extend((read_out.value, write_out.value))
            _check(SetHandleInformation(write_in, 1, 0))
            _check(SetHandleInformation(read_out, 1, 0))
            self._handles = (W.HANDLE * 2)(read_in.value, write_out.value)
            _check(UpdateProcThreadAttribute(self._attributes, 0, 0x20002,
                                             self._handles, C.sizeof(self._handles), None, None))
            self._child_handles = [read_in.value, write_out.value]
            self._parent_in, self._parent_out = write_in.value, read_out.value
            self._startup = STARTUPINFOEX()
            self._startup.StartupInfo.cb = C.sizeof(STARTUPINFOEX)
            self._startup.StartupInfo.dwFlags = 0x100 | 0x1
            self._startup.StartupInfo.wShowWindow = 0  # SW_HIDE
            self._startup.StartupInfo.hStdInput = read_in
            self._startup.StartupInfo.hStdOutput = write_out
            self._startup.StartupInfo.hStdError = write_out
            self._startup.lpAttributeList = self._attributes
        except BaseException:
            self.abort_launch()
            raise

    @property
    def pid(self):
        return self.info.dwProcessId

    def create(self, argv, cwd):
        command = C.create_unicode_buffer(subprocess.list2cmdline(argv))
        # CREATE_SUSPENDED | EXTENDED_STARTUPINFO_PRESENT | CREATE_NO_WINDOW
        _check(CreateProcessW(None, command, None, None, True, 0x4 | 0x80000 | 0x8000000,
                              None, str(cwd), C.byref(self._startup), C.byref(self.info)))
        for handle in self._child_handles:
            CloseHandle(handle)
            self._pipe_handles.remove(handle)
        self._child_handles = []
        fd_in = msvcrt.open_osfhandle(self._parent_in, os.O_WRONLY | os.O_BINARY)
        self._pipe_handles.remove(self._parent_in)
        self.stdin = os.fdopen(fd_in, "wb", buffering=0)
        fd_out = msvcrt.open_osfhandle(self._parent_out, os.O_RDONLY | os.O_BINARY)
        self._pipe_handles.remove(self._parent_out)
        self.stdout = os.fdopen(fd_out, "rb", buffering=0)

    def resume(self):
        previous = ResumeThread(self.info.hThread)
        if previous != 1:
            raise OSError(f"unexpected suspended-thread state: {previous}")
        self._resumed = True
        CloseHandle(self.info.hThread)
        self.info.hThread = None

    def poll(self):
        result = WaitForSingleObject(self.info.hProcess, 0)
        if result == 258:
            return None
        if result != 0:
            raise C.WinError(C.get_last_error())
        code = W.DWORD()
        _check(GetExitCodeProcess(self.info.hProcess, C.byref(code)))
        return code.value

    def wait(self, timeout=None):
        milliseconds = 0xFFFFFFFF if timeout is None else min(0xFFFFFFFE, max(0, int(timeout * 1000)))
        result = WaitForSingleObject(self.info.hProcess, milliseconds)
        if result == 258:
            raise subprocess.TimeoutExpired("owned process", timeout)
        if result != 0:
            raise C.WinError(C.get_last_error())
        return self.poll()

    def close(self):
        if self.info.hProcess and self.poll() is None:
            raise OSError("refusing to close a live process Job")
        self.abort_launch()

    def abort_launch(self):
        # Closing the sole Job handle contains every member, even if the owner
        # failed between kernel creation and publishing PID/creation identity.
        if self.job:
            CloseHandle(self.job)
            self.job = None
        if self._attributes:
            DeleteProcThreadAttributeList(self._attributes)
            self._attributes = None
        for name in ("hThread", "hProcess"):
            handle = getattr(self.info, name)
            if handle:
                CloseHandle(handle)
                setattr(self.info, name, None)
        for handle in self._pipe_handles:
            CloseHandle(handle)
        self._pipe_handles = []
        for stream in (self.stdin, self.stdout):
            if stream is not None:
                stream.close()
