"""Abiana Pro - Offline Desktop Edition entry point."""

from __future__ import annotations

import ctypes
import sys

import wx

from ui.main_frame import MainFrame


def _enable_high_dpi() -> None:
    """Enable per-monitor DPI awareness on Windows before wx.App starts."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


class AbianaApp(wx.App):
    def OnInit(self) -> bool:
        self.SetAppName("Abiana Pro")
        self.SetAppDisplayName("Abiana Pro - Offline Extractor")
        self.frame = MainFrame()
        self.frame.Show()
        self.SetTopWindow(self.frame)
        return True


def main() -> None:
    _enable_high_dpi()
    app = AbianaApp(redirect=False)
    app.MainLoop()


if __name__ == "__main__":
    main()
