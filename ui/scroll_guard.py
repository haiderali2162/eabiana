"""Best-effort touchpad inertia guard.

Windows touchpads keep sending mouse-wheel events after the fingers stop.
After a click or key press we swallow the remaining inertia events until the
wheel stream has been idle briefly, so scrolling stops immediately instead of
drifting for seconds. A fresh gesture after the pause works normally.
"""

from __future__ import annotations

import time

import wx


def install_scroll_guard(window: wx.Window, idle_reset: float = 0.25) -> None:
    state = {"suppressed": False, "last_wheel": 0.0}

    def suppress() -> None:
        state["suppressed"] = True
        state["last_wheel"] = time.monotonic()

    def on_click(event: wx.MouseEvent) -> None:
        suppress()
        event.Skip()

    def on_key(event: wx.KeyEvent) -> None:
        suppress()
        event.Skip()

    def on_wheel(event: wx.MouseEvent) -> None:
        now = time.monotonic()
        if state["suppressed"]:
            if now - state["last_wheel"] > idle_reset:
                state["suppressed"] = False
            else:
                state["last_wheel"] = now
                return  # consume the inertia tail
        state["last_wheel"] = now
        event.Skip()

    window.Bind(wx.EVT_LEFT_DOWN, on_click)
    window.Bind(wx.EVT_RIGHT_DOWN, on_click)
    window.Bind(wx.EVT_KEY_DOWN, on_key)
    window.Bind(wx.EVT_MOUSEWHEEL, on_wheel)
