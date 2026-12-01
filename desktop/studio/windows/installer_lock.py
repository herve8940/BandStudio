"""Prevent the standalone Setup from changing an engine used by an open app."""
from contextlib import contextmanager
import ctypes
from ctypes import wintypes


@contextmanager
def application_session(engine, *, exclusive):
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                       wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    create.restype = wintypes.HANDLE
    # The application and its Settings assistant share read access. Website Setup
    # requests exclusive access. Windows releases all handles after a crash.
    handle = create(str(engine/'.session.lock'), 0x80000000, 0 if exclusive else 1,
                    None, 4, 0x80, None)
    if handle == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        yield
    finally:
        close = kernel.CloseHandle
        close.argtypes = [wintypes.HANDLE]
        close(handle)
