# Copyright (C) 2025-2026 True Good Craft
# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import sys
from pathlib import Path

import pytest

from core.runtime import windows_tray as tray

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[1]
ICON = ROOT / "core/ui/Logo.ico"
windows = pytest.mark.skipif(sys.platform != "win32", reason="Win32 notification area")


def test_tray_dependency_contract():
    assert ICON.read_bytes()[:4] == b"\x00\x00\x01\x00"
    spec = (ROOT / "BUS-Core.spec").read_text(encoding="utf-8")
    assert "Logo.ico" in spec
    for target in ("linux", "windows"):
        lock = (ROOT / f"requirements-{target}.lock.txt").read_text(encoding="utf-8").lower()
        assert "pillow==" not in lock and "pystray==" not in lock


@windows
@pytest.mark.parametrize("missing", [False, True])
def test_native_tray_lifecycle(monkeypatch, tmp_path, missing):
    import win32con as c
    import win32gui as gui

    calls = []
    deleted = []
    destroy_icon = gui.DestroyIcon

    def destroy(handle):
        deleted.append(handle)
        destroy_icon(handle)

    def notify(action, data):
        hwnd, uid = data[:2]
        calls.append(action)
        if action == gui.NIM_ADD and len(calls) == 1:
            message = data[3]
            gui.PostMessage(hwnd, message, uid, c.WM_LBUTTONDBLCLK)
            gui.PostMessage(hwnd, message, uid, c.WM_RBUTTONUP)
            gui.PostMessage(hwnd, c.WM_COMMAND, 99, 0)
            gui.PostMessage(hwnd, c.WM_COMMAND, tray._OPEN, 0)
            gui.PostMessage(hwnd, c.WM_COMMAND, tray._CONSOLE, 0)
            gui.PostMessage(hwnd, gui.RegisterWindowMessage("TaskbarCreated"), 0, 0)
            if missing:
                gui.PostMessage(hwnd, c.WM_CLOSE, 0, 0)
            else:
                gui.PostMessage(hwnd, c.WM_COMMAND, tray._QUIT, 0)

    monkeypatch.setattr(gui, "Shell_NotifyIcon", notify)
    monkeypatch.setattr(gui, "DestroyIcon", destroy)
    monkeypatch.setattr(gui, "SetForegroundWindow", lambda hwnd: None)
    monkeypatch.setattr(gui, "TrackPopupMenu", lambda *args: calls.append("menu"))
    tray.run_tray(tmp_path / "missing.ico" if missing else ICON,
                  lambda: calls.append("open"), lambda: calls.append("console"))
    assert calls == [gui.NIM_ADD, "open", "menu", "open", "console", gui.NIM_ADD, gui.NIM_DELETE]
    assert len(deleted) == (0 if missing else 1)


@windows
def test_registration_error_releases_window_class(monkeypatch):
    import win32gui as gui

    def fail(*args):
        raise RuntimeError("shell unavailable")

    monkeypatch.setattr(gui, "Shell_NotifyIcon", fail)
    for _ in range(2):
        with pytest.raises(RuntimeError, match="shell unavailable"):
            tray.run_tray(ICON, lambda: None, lambda: None)
