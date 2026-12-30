"""Native Windows file drag-and-drop for Tk windows.

Uses ``WS_EX_ACCEPTFILES`` / ``WM_DROPFILES`` through ctypes so no extra
runtime package is needed and the behavior survives PyInstaller packaging.
Dropped paths are delivered on the Tk event loop via ``after(0, ...)``.
"""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from pathlib import Path
from typing import Callable

WM_DROPFILES = 0x0233
GWLP_WNDPROC = -4
GA_ROOT = 2

_LRESULT = ctypes.c_ssize_t
_WNDPROC = ctypes.WINFUNCTYPE(_LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class WindowsDropTarget:
    """Accept folders/files dropped on a Tk top-level window."""

    def __init__(self, root, on_drop: Callable[[list[str]], None]) -> None:
        self.root = root
        self.on_drop = on_drop
        self._installed = False
        self._hwnd: int | None = None
        self._old_proc = None
        self._proc = None

    def install(self) -> bool:
        if sys.platform != "win32":
            return False
        try:
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            shell32 = ctypes.WinDLL("shell32", use_last_error=True)
            self._user32 = user32
            self._shell32 = shell32

            user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
            user32.GetAncestor.restype = wintypes.HWND
            get_long = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
            set_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
            get_long.argtypes = [wintypes.HWND, ctypes.c_int]
            get_long.restype = ctypes.c_void_p
            set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
            set_long.restype = ctypes.c_void_p
            self._get_long = get_long
            self._set_long = set_long

            user32.CallWindowProcW.argtypes = [
                ctypes.c_void_p,
                wintypes.HWND,
                wintypes.UINT,
                wintypes.WPARAM,
                wintypes.LPARAM,
            ]
            user32.CallWindowProcW.restype = _LRESULT

            shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
            shell32.DragAcceptFiles.restype = None
            shell32.DragQueryFileW.argtypes = [
                wintypes.HANDLE,
                wintypes.UINT,
                wintypes.LPWSTR,
                wintypes.UINT,
            ]
            shell32.DragQueryFileW.restype = wintypes.UINT
            shell32.DragFinish.argtypes = [wintypes.HANDLE]
            shell32.DragFinish.restype = None

            self.root.update_idletasks()
            client_hwnd = self.root.winfo_id()
            root_hwnd = user32.GetAncestor(client_hwnd, GA_ROOT) or client_hwnd
            self._hwnd = root_hwnd
            self._proc = _WNDPROC(self._wndproc)
            old = set_long(root_hwnd, GWLP_WNDPROC, ctypes.cast(self._proc, ctypes.c_void_p))
            if not old:
                return False
            self._old_proc = old
            shell32.DragAcceptFiles(root_hwnd, True)
            self._installed = True
            return True
        except Exception:
            self._old_proc = None
            self._proc = None
            self._hwnd = None
            self._installed = False
            return False

    def _query_paths(self, hdrop) -> list[str]:
        handle = wintypes.HANDLE(hdrop)
        count = self._shell32.DragQueryFileW(handle, 0xFFFFFFFF, None, 0)
        paths: list[str] = []
        for index in range(int(count)):
            length = self._shell32.DragQueryFileW(handle, index, None, 0)
            if not length:
                continue
            buffer = ctypes.create_unicode_buffer(int(length) + 1)
            self._shell32.DragQueryFileW(handle, index, buffer, len(buffer))
            if buffer.value:
                paths.append(buffer.value)
        return paths

    def _wndproc(self, hwnd, msg, wparam, lparam):
        if msg == WM_DROPFILES:
            try:
                paths = self._query_paths(wparam)
            except Exception:
                paths = []
            finally:
                try:
                    self._shell32.DragFinish(wintypes.HANDLE(wparam))
                except Exception:
                    pass
            if paths:
                try:
                    self.root.after(0, lambda found=paths: self._deliver(found))
                except Exception:
                    pass
            return 0
        return self._user32.CallWindowProcW(self._old_proc, hwnd, msg, wparam, lparam)

    def _deliver(self, paths: list[str]) -> None:
        try:
            self.on_drop(paths)
        except Exception:
            import traceback

            traceback.print_exc()

    def uninstall(self) -> None:
        if not self._installed or self._hwnd is None:
            return
        try:
            self._shell32.DragAcceptFiles(self._hwnd, False)
        except Exception:
            pass
        try:
            if self._old_proc:
                self._set_long(self._hwnd, GWLP_WNDPROC, self._old_proc)
        except Exception:
            pass
        self._installed = False
        self._old_proc = None
        self._proc = None
        self._hwnd = None


def dropped_paths_hook(root, on_drop: Callable[[list[str]], None]) -> WindowsDropTarget:
    """Create and install the drop target, returning it so it can be uninstalled."""
    target = WindowsDropTarget(root, on_drop)
    target.install()
    return target
