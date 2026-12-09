"""Small helper that runs a slow export in a worker thread while showing a
pulsing progress window on the GUI thread."""

from __future__ import annotations

import threading
from typing import Callable, TypeVar

import wx

T = TypeVar("T")


def run_with_progress(
    parent: wx.Window,
    title: str,
    message: str,
    task: Callable[[], T],
    on_done: Callable[[T | None, Exception | None], None],
) -> None:
    """Run ``task`` in a thread and call ``on_done`` on the GUI thread.

    ``on_done`` receives ``(result, error)``; exactly one of them is set.
    The progress window is non-modal and is destroyed before ``on_done`` runs.
    """
    dialog = wx.Dialog(parent, title=title, size=(380, 150), style=wx.DEFAULT_DIALOG_STYLE)
    panel = wx.Panel(dialog)
    sizer = wx.BoxSizer(wx.VERTICAL)
    label = wx.StaticText(panel, label=message)
    gauge = wx.Gauge(panel, range=100)
    sizer.Add(label, 0, wx.ALL | wx.EXPAND, 14)
    sizer.Add(gauge, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM | wx.EXPAND, 14)
    panel.SetSizer(sizer)
    dialog.CentreOnParent()
    dialog.Bind(wx.EVT_CLOSE, lambda event: event.Veto())
    dialog.Show()
    dialog.Raise()

    timer = wx.Timer()

    def on_timer(event: wx.TimerEvent) -> None:
        try:
            gauge.Pulse()
        except RuntimeError:
            timer.Stop()

    timer.Bind(wx.EVT_TIMER, on_timer)
    timer.Start(120)

    def finish(result: T | None, error: Exception | None) -> None:
        timer.Stop()
        try:
            dialog.Destroy()
        except RuntimeError:
            pass
        on_done(result, error)

    def worker() -> None:
        try:
            result = task()
            error = None
        except Exception as exc:  # surfaced through on_done
            result = None
            error = exc
        wx.CallAfter(finish, result, error)

    threading.Thread(target=worker, daemon=True).start()
