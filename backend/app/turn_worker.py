"""Identify the owner of a saved RFx turn on this application's local host."""
import os
from uuid import uuid4


_PROCESS_INSTANCE = uuid4().hex


def claim_owner() -> str:
    return f"{os.getpid()}:{_PROCESS_INSTANCE}:{uuid4().hex}"


def owner_is_running(owner: str | None) -> bool:
    if not owner:
        return False
    try:
        pid_text, instance, _attempt = owner.split(":", 2)
        pid = int(pid_text)
    except ValueError:
        return True
    if pid <= 0:
        return True
    if pid == os.getpid():
        return instance == _PROCESS_INSTANCE
    if os.name == "nt":
        return _windows_process_is_running(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _windows_process_is_running(pid: int) -> bool:
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel.CloseHandle.restype = wintypes.BOOL
    synchronize = 0x00100000
    invalid_parameter = 87
    process_signaled = 0
    handle = kernel.OpenProcess(synchronize, False, pid)
    if not handle:
        # A process we cannot inspect may still be running.
        return ctypes.get_last_error() != invalid_parameter
    try:
        return kernel.WaitForSingleObject(handle, 0) != process_signaled
    finally:
        kernel.CloseHandle(handle)
