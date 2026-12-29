# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Windows notification area adapter. Only invoked by the native launcher."""
from __future__ import annotations

import logging
import os
from contextlib import ExitStack
from pathlib import Path
from typing import Callable

logger = logging.getLogger(__name__)
_OPEN, _CONSOLE, _QUIT = 1, 2, 3
_MENU = ((_OPEN, "Open Dashboard"), (_CONSOLE, "Show Console"), (_QUIT, "Quit BUS Core"))


def run_tray(icon_path: Path, on_open: Callable[[], None], on_console: Callable[[], None]) -> None:
    """Block on the launcher thread until Quit or window shutdown."""
    if os.name != "nt":
        raise RuntimeError("Native tray requires Windows. Use Docker or source --dev.")

    import win32api
    import win32con as c
    import win32gui as gui

    callback = c.WM_APP + 1
    restart = gui.RegisterWindowMessage("TaskbarCreated")
    instance = win32api.GetModuleHandle(None)
    failure = None

    def publish(hwnd, *, restoring=False):
        flags = gui.NIF_ICON | gui.NIF_MESSAGE | gui.NIF_TIP
        data = (hwnd, 1, flags, callback, icon, "TGC BUS Core")
        try:
            gui.Shell_NotifyIcon(gui.NIM_ADD, data)
        except gui.error:
            if not restoring:
                raise
            # A shell refresh can also leave the original icon registered.
            gui.Shell_NotifyIcon(gui.NIM_MODIFY, data)

    def unpublish(hwnd):
        try:
            gui.Shell_NotifyIcon(gui.NIM_DELETE, (hwnd, 1))
        except gui.error:
            logger.warning("Tray icon already unavailable during shutdown", exc_info=True)

    def popup(hwnd):
        x, y = gui.GetCursorPos()
        gui.SetForegroundWindow(hwnd)
        gui.TrackPopupMenu(menu, c.TPM_RIGHTBUTTON, x, y, 0, hwnd, None)
        gui.PostMessage(hwnd, c.WM_NULL, 0, 0)

    def dispatch(hwnd, message, wparam, lparam):
        nonlocal failure
        try:
            if message == restart:
                publish(hwnd, restoring=True)
            elif message == callback and wparam == 1:
                if lparam == c.WM_LBUTTONDBLCLK:
                    on_open()
                elif lparam == c.WM_RBUTTONUP:
                    popup(hwnd)
            elif message == c.WM_COMMAND and not lparam:
                if wparam == _OPEN:
                    on_open()
                elif wparam == _CONSOLE:
                    on_console()
                elif wparam == _QUIT:
                    gui.PostQuitMessage(0)
            elif message == c.WM_CLOSE:
                gui.PostQuitMessage(0)
        except Exception as exc:
            # Win32 callbacks cannot propagate exceptions through the native loop.
            failure = exc
            gui.PostQuitMessage(1)
        return 0

    with ExitStack() as resources:
        try:
            icon = gui.LoadImage(
                0, str(icon_path), c.IMAGE_ICON, win32api.GetSystemMetrics(c.SM_CXSMICON),
                win32api.GetSystemMetrics(c.SM_CYSMICON), c.LR_LOADFROMFILE,
            )
        except gui.error:
            logger.warning("Unable to load bundled tray icon, using system icon", exc_info=True)
            icon = gui.LoadIcon(0, c.IDI_APPLICATION)  # Shared handle owned by Windows.
        else:
            resources.callback(gui.DestroyIcon, icon)

        menu = gui.CreatePopupMenu()
        resources.callback(gui.DestroyMenu, menu)
        for command, label in _MENU:
            gui.AppendMenu(menu, c.MF_STRING, command, label)

        wc = gui.WNDCLASS()
        wc.hInstance = instance
        wc.lpszClassName = f"TGC_BUS_Core_Tray_{os.getpid()}"
        wc.lpfnWndProc = {msg: dispatch for msg in (callback, restart, c.WM_COMMAND, c.WM_CLOSE)}
        gui.RegisterClass(wc)
        resources.callback(gui.UnregisterClass, wc.lpszClassName, instance)
        # Hidden top-level window so Explorer can broadcast TaskbarCreated to it.
        hwnd = gui.CreateWindow(wc.lpszClassName, "BUS Core", 0, 0, 0, 0, 0, 0, 0, instance, None)
        resources.callback(gui.DestroyWindow, hwnd)
        publish(hwnd)
        resources.callback(unpublish, hwnd)
        gui.PumpMessages()
        if failure is not None:
            raise failure
