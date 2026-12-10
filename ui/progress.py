"""Run a slow export in a worker thread while showing a percentage progress
window on the GUI thread."""

from __future__ import annotations

import threading
from typing import Callable, TypeVar

import wx

T = TypeVar("T")


def run_with_progress(
    parent: wx.Window,
    title: str,
    message: str,
    task: Callable[[Callable[[int, int], None]], T],
    on_done: Callable[[T | None, Exception | None], None],
) -> None:
    """Run ``task(progress)`` in a thread and call ``on_done`` on the GUI thread.

    ``task`` receives a thread-safe ``progress(current, total)`` callback.
    ``on_done`` receives ``(result, error)``; exactly one of them is set.
    """
    dialog = wx.Dialog(parent, title=title, size=(430, 175), style=wx.DEFAULT_DIALOG_STYLE)
    panel = wx.Panel(dialog)
    sizer = wx.BoxSizer(wx.VERTICAL)

    detail_label = wx.StaticText(panel, label=message)
    gauge = wx.Gauge(panel, range=100)
    percent_label = wx.StaticText(panel, label="0%")
    percent_label.SetFont(percent_label.GetFont().Bold())

    top = wx.BoxSizer(wx.HORIZONTAL)
    top.Add(detail_label, 1, wx.ALIGN_CENTER_VERTICAL)
    top.Add(percent_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 8)
    sizer.Add(top, 0, wx.ALL | wx.EXPAND, 14)
    sizer.Add(gauge, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM | wx.EXPAND, 14)
    panel.SetSizer(sizer)

    dialog.CentreOnParent()
    dialog.Bind(wx.EVT_CLOSE, lambda event: event.Veto())
    dialog.Show()
    dialog.Raise()

    state = {"reported": False, "alive": True}

    def apply_progress(current: int, total: int) -> None:
        if not state["alive"]:
            return
        state["reported"] = True
        percent = int((current / total) * 100) if total else 0
        percent = max(0, min(100, percent))
        gauge.SetValue(percent)
        percent_label.SetLabel(f"{percent}%")
        detail_label.SetLabel(f"{message} ({current:,}/{total:,})")

    def progress(current: int, total: int) -> None:
        wx.CallAfter(apply_progress, current, total)

    timer = wx.Timer()

    def on_timer(event: wx.TimerEvent) -> None:
        if not state["alive"]:
            timer.Stop()
            return
        if not state["reported"]:
            gauge.Pulse()

    timer.Bind(wx.EVT_TIMER, on_timer)
    timer.Start(120)

    def finish(result: T | None, error: Exception | None) -> None:
        state["alive"] = False
        timer.Stop()
        try:
            dialog.Destroy()
        except RuntimeError:
            pass
        on_done(result, error)

    def worker() -> None:
        try:
            result = task(progress)
            error = None
        except Exception as exc:  # surfaced through on_done
            result = None
            error = exc
        wx.CallAfter(finish, result, error)

    threading.Thread(target=worker, daemon=True).start()
