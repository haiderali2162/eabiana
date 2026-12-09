"""Editor for per-Mouza remission caps (max bills / % and max amount / %)."""

from __future__ import annotations

import wx
import wx.dataview as dv

from core.remission import MouzaLimit


class MouzaLimitsDialog(wx.Dialog):
    def __init__(
        self,
        parent: wx.Window,
        mouza_totals: dict[str, tuple[int, float]],
        limits: dict[str, MouzaLimit] | None = None,
    ):
        super().__init__(
            parent,
            title="Per-Mouza Limits",
            size=(980, 620),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.mouza_totals = dict(mouza_totals)
        self.mouza_names = sorted(self.mouza_totals, key=str.lower)
        self.limits: dict[str, MouzaLimit] = {}
        existing = limits or {}

        panel = wx.Panel(self)
        root = wx.BoxSizer(wx.VERTICAL)

        hint = wx.StaticText(
            panel,
            label=(
                "Set a limit for any Mouza. Leave a field empty for no limit. "
                "Double-click a limit cell to edit it.\n"
                "Max bills / Bills % cap the number of bills; Max amount / Amount % cap the total amount."
            ),
        )
        root.Add(hint, 0, wx.ALL, 8)

        self.table = dv.DataViewListCtrl(panel, style=dv.DV_ROW_LINES | dv.DV_VERT_RULES)
        self.table.AppendTextColumn("Mouza", width=170)
        self.table.AppendTextColumn("Bills", width=70)
        self.table.AppendTextColumn("Amount", width=110)
        self.table.AppendTextColumn("Max Bills", width=90, mode=dv.DATAVIEW_CELL_EDITABLE)
        self.table.AppendTextColumn("Bills %", width=80, mode=dv.DATAVIEW_CELL_EDITABLE)
        self.table.AppendTextColumn("Max Amount", width=110, mode=dv.DATAVIEW_CELL_EDITABLE)
        self.table.AppendTextColumn("Amount %", width=90, mode=dv.DATAVIEW_CELL_EDITABLE)

        for mouza in self.mouza_names:
            count, amount = self.mouza_totals[mouza]
            limit = existing.get(mouza) or MouzaLimit()
            self.table.AppendItem([
                mouza,
                f"{count:,}",
                f"{amount:,.0f}",
                "" if limit.max_bills is None else str(limit.max_bills),
                "" if limit.bills_percent is None else f"{limit.bills_percent:g}",
                "" if limit.max_amount is None else f"{limit.max_amount:g}",
                "" if limit.amount_percent is None else f"{limit.amount_percent:g}",
            ])
        root.Add(self.table, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

        quick = wx.BoxSizer(wx.HORIZONTAL)
        quick.Add(wx.StaticText(panel, label="Bills % for all:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        self.all_bills_pct = wx.TextCtrl(panel, size=(70, -1))
        quick.Add(self.all_bills_pct, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        self.btn_all_bills = wx.Button(panel, label="Apply")
        quick.Add(self.btn_all_bills, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 18)
        quick.Add(wx.StaticText(panel, label="Amount % for all:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        self.all_amount_pct = wx.TextCtrl(panel, size=(70, -1))
        quick.Add(self.all_amount_pct, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        self.btn_all_amount = wx.Button(panel, label="Apply")
        quick.Add(self.btn_all_amount, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 18)
        self.btn_clear = wx.Button(panel, label="Clear All Limits")
        quick.Add(self.btn_clear, 0, wx.ALIGN_CENTER_VERTICAL)
        root.Add(quick, 0, wx.EXPAND | wx.ALL, 8)

        panel.SetSizer(root)

        buttons = self.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(panel, 1, wx.EXPAND)
        outer.Add(buttons, 0, wx.EXPAND | wx.ALL, 8)
        self.SetSizer(outer)
        self.CentreOnParent()

        self.btn_all_bills.Bind(wx.EVT_BUTTON, lambda e: self._apply_all(4, self.all_bills_pct))
        self.btn_all_amount.Bind(wx.EVT_BUTTON, lambda e: self._apply_all(6, self.all_amount_pct))
        self.btn_clear.Bind(wx.EVT_BUTTON, self._on_clear)

        ok_button = self.FindWindowById(wx.ID_OK)
        if ok_button:
            ok_button.Bind(wx.EVT_BUTTON, self._on_ok)

    # ------------------------------------------------------------------
    def _apply_all(self, column: int, ctrl: wx.TextCtrl) -> None:
        value = ctrl.GetValue().strip()
        for row in range(self.table.GetItemCount()):
            self.table.SetTextValue(value, row, column)

    def _on_clear(self, event: wx.CommandEvent) -> None:
        for row in range(self.table.GetItemCount()):
            for column in (3, 4, 5, 6):
                self.table.SetTextValue("", row, column)

    def _read_number(self, row: int, column: int, mouza: str, field: str, is_int: bool) -> int | float | None:
        text = self.table.GetTextValue(row, column).strip().replace(",", "")
        if not text:
            return None
        try:
            value = int(text) if is_int else float(text)
        except ValueError:
            raise ValueError(f"{mouza}: '{field}' must be a number.")
        if value < 0:
            raise ValueError(f"{mouza}: '{field}' cannot be negative.")
        if not is_int and value > 100 and column in (4, 6):
            raise ValueError(f"{mouza}: '{field}' percentage cannot be more than 100.")
        return value

    def _on_ok(self, event: wx.CommandEvent) -> None:
        parsed: dict[str, MouzaLimit] = {}
        try:
            for row, mouza in enumerate(self.mouza_names):
                limit = MouzaLimit(
                    max_bills=self._read_number(row, 3, mouza, "Max Bills", True),
                    bills_percent=self._read_number(row, 4, mouza, "Bills %", False),
                    max_amount=self._read_number(row, 5, mouza, "Max Amount", False),
                    amount_percent=self._read_number(row, 6, mouza, "Amount %", False),
                )
                if not limit.is_empty():
                    parsed[mouza] = limit
        except ValueError as exc:
            wx.MessageBox(str(exc), "Invalid Limit", wx.OK | wx.ICON_WARNING, parent=self)
            return
        self.limits = parsed
        self.EndModal(wx.ID_OK)

    def get_limits(self) -> dict[str, MouzaLimit]:
        return dict(self.limits)
