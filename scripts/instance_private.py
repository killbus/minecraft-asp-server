"""Restrict lifecycle tokens and captured settings to the current operator."""

import os
from pathlib import Path

from instance_process import ProcessSafetyError, _checked_path


def _windows_private(path):
    import ctypes as C
    from ctypes import wintypes as W

    kernel = C.WinDLL("kernel32", use_last_error=True)
    security = C.WinDLL("advapi32", use_last_error=True)
    kernel.GetCurrentProcess.restype = W.HANDLE
    kernel.CloseHandle.argtypes = [W.HANDLE]
    kernel.LocalFree.argtypes = [C.c_void_p]
    security.OpenProcessToken.argtypes = [W.HANDLE, W.DWORD, C.POINTER(W.HANDLE)]
    security.GetTokenInformation.argtypes = [W.HANDLE, C.c_int, C.c_void_p, W.DWORD, C.POINTER(W.DWORD)]
    security.ConvertSidToStringSidW.argtypes = [C.c_void_p, C.POINTER(W.LPWSTR)]
    security.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [W.LPCWSTR, W.DWORD, C.POINTER(C.c_void_p), C.POINTER(W.DWORD)]
    security.GetSecurityDescriptorDacl.argtypes = [C.c_void_p, C.POINTER(W.BOOL), C.POINTER(C.c_void_p), C.POINTER(W.BOOL)]
    security.SetNamedSecurityInfoW.argtypes = [W.LPWSTR, C.c_int, W.DWORD, C.c_void_p, C.c_void_p, C.c_void_p, C.c_void_p]
    security.SetNamedSecurityInfoW.restype = W.DWORD
    token, descriptor, sid_text = W.HANDLE(), C.c_void_p(), W.LPWSTR()

    def check(value):
        if not value:
            raise C.WinError(C.get_last_error())

    try:
        check(security.OpenProcessToken(kernel.GetCurrentProcess(), 8, C.byref(token)))
        size = W.DWORD()
        security.GetTokenInformation(token, 1, None, 0, C.byref(size))
        buffer = C.create_string_buffer(size.value)
        check(security.GetTokenInformation(token, 1, buffer, size, C.byref(size)))
        sid = C.cast(buffer, C.POINTER(C.c_void_p))[0]
        check(security.ConvertSidToStringSidW(sid, C.byref(sid_text)))
        inherit = "OICI" if path.is_dir() else ""
        sddl = f"D:P(A;{inherit};FA;;;{sid_text.value})"
        check(security.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, 1, C.byref(descriptor), None))
        present, defaulted, acl = W.BOOL(), W.BOOL(), C.c_void_p()
        check(security.GetSecurityDescriptorDacl(descriptor, C.byref(present), C.byref(acl), C.byref(defaulted)))
        result = security.SetNamedSecurityInfoW(str(path), 1, 0x80000004, None, None, acl, None)
        if result:
            raise C.WinError(result)
    finally:
        if sid_text:
            kernel.LocalFree(C.cast(sid_text, C.c_void_p))
        if descriptor:
            kernel.LocalFree(descriptor)
        if token:
            kernel.CloseHandle(token)


def protect(path):
    path = _checked_path(path)
    try:
        if os.name == "nt":
            _windows_private(path)
        else:
            os.chmod(path, 0o700 if path.is_dir() else 0o600)
    except OSError as error:
        raise ProcessSafetyError(f"cannot restrict operator state permissions: {path}: {error}") from error
    return path


def private_directory(path):
    path = _checked_path(path)
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return protect(path)
