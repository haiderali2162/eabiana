"""Remission calculator dialog.

The user chooses a Mouza scope (one Mouza or all saved bills) and describes
the remission goal either as an amount / amount percentage and optionally as
a bill count / bill percentage.  The engine selects an approximate subset and
the result can be exported to Excel, ODF or PDF.
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path

import wx
import wx.dataview as dv
from wx.lib.scrolledpanel import ScrolledPanel

from core.excel_export import export_bills_to_excel
from core.models import Bill
from core.numbers import to_float
from core.paths import exports_dir
from core.remission import MouzaLimit, RemissionResult, calculate_remission
from core.reason_assignment import (
    ReasonRule,
    apply_one_random_reason,
    apply_random_reasons,
    apply_reason_rules,
)
from core.report_export import PdfExportOptions, export_bills_to_odf, export_bills_to_pdf
from core.storage import BillRepository
from ui.mouza_limits_dialog import MouzaLimitsDialog
from ui.pdf_options_dialog import PdfOptionsDialog
from ui.pdf_preview_dialog import PdfPreviewDialog
from ui.progress import run_with_progress
from ui.reason_assignment_dialog import ReasonAssignmentDialog
from ui.saved_remission_dialog import SavedRemissionDialog

_PREVIEW_LIMIT = 2000


def _parse_optional_float(ctrl: wx.TextCtrl) -> float | None:
    text = ctrl.GetValue().strip().replace(",", "")
    if not text:
        return None
    return float(text)


def _parse_optional_int(ctrl: wx.TextCtrl) -> int | None:
    text = ctrl.GetValue().strip().replace(",", "")
    if not text:
        return None
    return int(float(text))


class RemissionDialog(wx.Dialog):
    def __init__(self, parent: wx.Window, bills: list[Bill], repository: BillRepository | None = None):
        super().__init__(
            parent,
            title="Remission Calculator",
            size=(1120, 780),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.bills = list(bills)
        self.repo = repository
        self.result: RemissionResult | None = None
        self.mouza_limits: dict[str, MouzaLimit] = {}
        self.reason_rules: list[ReasonRule] = []
        self._mouza_values: list[str | None] = [None]
        reason_pool: set[str] = set(self.repo.load_reasons()) if self.repo is not None else set()
        reason_pool.update(b.reason for b in self.bills if b.reason)
        self.reasons: list[str] = sorted(reason_pool, key=str.lower)

        panel = ScrolledPanel(self)
        self.panel = panel
        root = wx.BoxSizer(wx.VERTICAL)

        # ----- Scope -----
        scope_box = wx.StaticBox(panel, label="Scope (one Mouza or all saved bills)")
        scope_sizer = wx.StaticBoxSizer(scope_box, wx.VERTICAL)

        scope_row = wx.BoxSizer(wx.HORIZONTAL)
        scope_row.Add(wx.StaticText(scope_box, label="Mouza:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.mouza_choice = wx.Choice(scope_box)
        self.mouza_choice.SetMinSize((260, -1))
        scope_row.Add(self.mouza_choice, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 14)
        scope_row.Add(wx.StaticText(scope_box, label="Exclude bills below (PKR):"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.min_amount_ctrl = wx.TextCtrl(scope_box, size=(100, -1))
        scope_row.Add(self.min_amount_ctrl, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 14)
        self.scope_total_label = wx.StaticText(scope_box, label="")
        scope_row.Add(self.scope_total_label, 0, wx.ALIGN_CENTER_VERTICAL)
        scope_sizer.Add(scope_row, 0, wx.EXPAND | wx.ALL, 6)

        limits_row = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_limits = wx.Button(scope_box, label="Per-Mouza Limits...")
        self.limits_label = wx.StaticText(scope_box, label="No per-Mouza limits")
        limits_row.Add(self.btn_limits, 0, wx.RIGHT, 8)
        limits_row.Add(self.limits_label, 0, wx.ALIGN_CENTER_VERTICAL)
        scope_sizer.Add(limits_row, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

        root.Add(scope_sizer, 0, wx.EXPAND | wx.ALL, 8)

        # ----- Targets -----
        target_box = wx.StaticBox(panel, label="Remission Goal (approximate)")
        target = wx.StaticBoxSizer(target_box, wx.VERTICAL)

        amount_row = wx.BoxSizer(wx.HORIZONTAL)
        amount_row.Add(wx.StaticText(target_box, label="Remission amount (PKR):"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.amount_ctrl = wx.TextCtrl(target_box, size=(140, -1))
        amount_row.Add(self.amount_ctrl, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 18)
        amount_row.Add(wx.StaticText(target_box, label="or Remission %:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.amount_pct_ctrl = wx.TextCtrl(target_box, size=(90, -1))
        amount_row.Add(self.amount_pct_ctrl, 0, wx.ALIGN_CENTER_VERTICAL)
        target.Add(amount_row, 0, wx.ALL, 8)

        count_row = wx.BoxSizer(wx.HORIZONTAL)
        count_row.Add(wx.StaticText(target_box, label="Number of bills:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.count_ctrl = wx.TextCtrl(target_box, size=(140, -1))
        count_row.Add(self.count_ctrl, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 18)
        count_row.Add(wx.StaticText(target_box, label="or Bills %:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.count_pct_ctrl = wx.TextCtrl(target_box, size=(90, -1))
        count_row.Add(self.count_pct_ctrl, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 18)
        self.btn_calculate = wx.Button(target_box, label="🧮 Calculate")
        count_row.Add(self.btn_calculate, 0, wx.ALIGN_CENTER_VERTICAL)
        target.Add(count_row, 0, wx.ALL, 8)

        hint = wx.StaticText(
            target_box,
            label=(
                "Fill amount OR amount %, and optionally count OR bills %. "
                "Leave count empty to estimate it from the average bill amount.\n"
                "The calculator tries to reach the goal but does not guarantee 100% accuracy."
            ),
        )
        target.Add(hint, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
        root.Add(target, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

        saved_row = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_save = wx.Button(panel, label="💾 Save Remission")
        self.btn_load = wx.Button(panel, label="📂 Load Saved")
        self.saved_label = wx.StaticText(panel, label="")
        saved_row.Add(self.btn_save, 0, wx.RIGHT, 6)
        saved_row.Add(self.btn_load, 0, wx.RIGHT, 10)
        saved_row.Add(self.saved_label, 0, wx.ALIGN_CENTER_VERTICAL)
        root.Add(saved_row, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        # ----- Optional reasons -----
        reasons_box = wx.StaticBox(panel, label="Remission Reasons (optional)")
        reasons_sizer = wx.StaticBoxSizer(reasons_box, wx.VERTICAL)

        add_reason_row = wx.BoxSizer(wx.HORIZONTAL)
        add_reason_row.Add(wx.StaticText(reasons_box, label="New reason:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.new_reason_ctrl = wx.TextCtrl(reasons_box)
        add_reason_row.Add(self.new_reason_ctrl, 1, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.btn_add_reason = wx.Button(reasons_box, label="Add Reason")
        add_reason_row.Add(self.btn_add_reason, 0, wx.ALIGN_CENTER_VERTICAL)
        reasons_sizer.Add(add_reason_row, 0, wx.EXPAND | wx.ALL, 6)

        reason_body = wx.BoxSizer(wx.HORIZONTAL)
        self.reasons_list = wx.ListBox(reasons_box, size=(260, 80))
        reason_body.Add(self.reasons_list, 0, wx.RIGHT, 10)
        reason_actions = wx.BoxSizer(wx.VERTICAL)
        self.btn_delete_reason = wx.Button(reasons_box, label="Delete Reason")
        reason_actions.Add(self.btn_delete_reason, 0, wx.BOTTOM, 4)
        self.reason_choice = wx.Choice(reasons_box)
        self.reason_choice.SetMinSize((220, -1))
        reason_actions.Add(self.reason_choice, 0, wx.BOTTOM, 4)
        assign_row = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_assign_reason = wx.Button(reasons_box, label="Assign to Selected Bills")
        self.btn_clear_reason = wx.Button(reasons_box, label="Clear Reason")
        assign_row.Add(self.btn_assign_reason, 0, wx.RIGHT, 4)
        assign_row.Add(self.btn_clear_reason, 0)
        reason_actions.Add(assign_row, 0)

        self.btn_auto_reason = wx.Button(reasons_box, label="Auto-Assign Reasons...")
        reason_actions.Add(self.btn_auto_reason, 0, wx.TOP, 6)
        reason_body.Add(reason_actions, 1)
        reasons_sizer.Add(reason_body, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

        self.reason_status_label = wx.StaticText(reasons_box, label="")
        reasons_sizer.Add(self.reason_status_label, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        root.Add(reasons_sizer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

        # ----- Summary -----
        summary_box = wx.StaticBox(panel, label="Result Summary")
        summary = wx.StaticBoxSizer(summary_box, wx.VERTICAL)
        grid = wx.FlexGridSizer(cols=2, vgap=4, hgap=18)
        grid.AddGrowableCol(1, 1)
        self.summary_labels: dict[str, wx.StaticText] = {}
        for key, caption in (
            ("target_amount", "Target amount:"),
            ("target_count", "Target bills:"),
            ("selected", "Selected bills:"),
            ("selected_amount", "Selected amount:"),
            ("amount_accuracy", "Amount accuracy:"),
            ("count_accuracy", "Count accuracy:"),
            ("remaining", "Remaining bills:"),
            ("remaining_amount", "Remaining amount:"),
        ):
            grid.Add(wx.StaticText(summary_box, label=caption), 0, wx.ALIGN_CENTER_VERTICAL)
            value = wx.StaticText(summary_box, label="—")
            font = value.GetFont()
            font.MakeBold()
            value.SetFont(font)
            grid.Add(value, 1, wx.EXPAND)
            self.summary_labels[key] = value
        summary.Add(grid, 1, wx.EXPAND | wx.ALL, 8)
        root.Add(summary, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

        # ----- Preview table -----
        self.preview_label = wx.StaticText(panel, label="Preview: no calculation yet")
        root.Add(self.preview_label, 0, wx.LEFT | wx.RIGHT | wx.TOP, 10)

        self.table = dv.DataViewListCtrl(panel, style=dv.DV_ROW_LINES | dv.DV_VERT_RULES | dv.DV_MULTIPLE)
        self.table.AppendTextColumn("SR", width=60)
        self.table.AppendTextColumn("Mouza", width=170)
        self.table.AppendTextColumn("Consumer Name", width=220)
        self.table.AppendTextColumn("PSID", width=180)
        self.table.AppendTextColumn("Khata", width=100)
        self.table.AppendTextColumn("Amount", width=120)
        self.table.AppendTextColumn("Reason", width=160)
        self.table.SetMinSize((-1, 240))
        root.Add(self.table, 1, wx.EXPAND | wx.ALL, 8)

        # ----- Export buttons -----
        export_row = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_excel = wx.Button(panel, label="📥 Export Excel")
        self.btn_odf = wx.Button(panel, label="📄 Export ODF")
        self.btn_pdf = wx.Button(panel, label="🖨 Export PDF")
        self.btn_excel.Enable(False)
        self.btn_odf.Enable(False)
        self.btn_pdf.Enable(False)
        export_row.Add(self.btn_excel, 0, wx.RIGHT, 6)
        export_row.Add(self.btn_odf, 0, wx.RIGHT, 6)
        export_row.Add(self.btn_pdf, 0, wx.RIGHT, 6)
        export_row.AddStretchSpacer()
        export_row.Add(wx.Button(panel, id=wx.ID_CANCEL, label="Close"), 0)
        root.Add(export_row, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        panel.SetSizer(root)
        panel.SetupScrolling(scroll_x=False, scroll_y=True)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(panel, 1, wx.EXPAND)
        self.SetSizer(outer)
        self.CentreOnParent()

        self.btn_calculate.Bind(wx.EVT_BUTTON, self._on_calculate)
        self.mouza_choice.Bind(wx.EVT_CHOICE, self._on_scope_changed)
        self.min_amount_ctrl.Bind(wx.EVT_TEXT, self._on_scope_changed)
        self.btn_limits.Bind(wx.EVT_BUTTON, self._on_open_limits)
        self.btn_save.Bind(wx.EVT_BUTTON, self._on_save)
        self.btn_load.Bind(wx.EVT_BUTTON, self._on_load_saved)
        self.btn_add_reason.Bind(wx.EVT_BUTTON, self._on_add_reason)
        self.btn_delete_reason.Bind(wx.EVT_BUTTON, self._on_delete_reason)
        self.btn_assign_reason.Bind(wx.EVT_BUTTON, self._on_assign_reason)
        self.btn_clear_reason.Bind(wx.EVT_BUTTON, self._on_clear_reason)
        self.btn_auto_reason.Bind(wx.EVT_BUTTON, self._on_auto_assign_reasons)
        self.btn_excel.Bind(wx.EVT_BUTTON, self._on_export_excel)
        self.btn_odf.Bind(wx.EVT_BUTTON, self._on_export_odf)
        self.btn_pdf.Bind(wx.EVT_BUTTON, self._on_export_pdf)

        self._refresh_scope_choices()
        self._refresh_reasons()

    # ------------------------------------------------------------------
    def _relayout_scrolled(self) -> None:
        panel = getattr(self, "panel", None)
        if panel is not None:
            wx.CallAfter(panel.SetupScrolling, scroll_x=False, scroll_y=True, scrollToTop=False)

    def _refresh_reasons(self) -> None:
        self.reasons = sorted(set(r for r in self.reasons if r), key=str.lower)
        self.reasons_list.Set(self.reasons)
        self.reason_choice.Set(self.reasons)
        if self.reasons:
            self.reason_choice.SetSelection(0)
        has_reasons = bool(self.reasons)
        self.btn_delete_reason.Enable(has_reasons)
        self.btn_assign_reason.Enable(has_reasons)
        self.btn_clear_reason.Enable(has_reasons)
        self.btn_auto_reason.Enable(has_reasons)
        self._relayout_scrolled()

    def _on_add_reason(self, event: wx.CommandEvent) -> None:
        value = self.new_reason_ctrl.GetValue().strip()
        if not value:
            return
        if value not in self.reasons:
            self.reasons.append(value)
            if self.repo is not None:
                self.repo.add_reason(value)
        self.new_reason_ctrl.SetValue("")
        self._refresh_reasons()
        index = self.reasons.index(value) if value in self.reasons else -1
        if index >= 0:
            self.reasons_list.SetSelection(index)
            self.reason_choice.SetSelection(index)

    def _on_delete_reason(self, event: wx.CommandEvent) -> None:
        selection = self.reasons_list.GetSelection()
        if selection == wx.NOT_FOUND:
            return
        reason = self.reasons[selection]
        if wx.MessageBox(
            f"Remove the reason '{reason}' from the list?\nBills that already use it keep their reason.",
            "Delete Reason",
            wx.YES_NO | wx.ICON_QUESTION,
            parent=self,
        ) != wx.YES:
            return
        self.reasons.pop(selection)
        if self.repo is not None:
            self.repo.delete_reason(reason)
        self._refresh_reasons()

    def _reason_target_rows(self) -> list[int]:
        rows = sorted(self.table.ItemToRow(item) for item in self.table.GetSelections())
        return [row for row in rows if 0 <= row < len(self.result.selected)] if self.result else []

    def _save_reasons_to_repo(self, bills: list[Bill]) -> None:
        if self.repo is None or not bills:
            return
        grouped: dict[str, list[str]] = {}
        for bill in bills:
            grouped.setdefault(bill.reason or "", []).append(bill.id)
        for reason, ids in grouped.items():
            self.repo.set_reason_many(ids, reason)

    def _refresh_preview_reasons(self) -> None:
        if not self.result:
            return
        preview = self.result.selected[:_PREVIEW_LIMIT]
        for row, bill in enumerate(preview):
            self.table.SetTextValue(bill.reason or "", row, 6)

    def _on_assign_reason(self, event: wx.CommandEvent) -> None:
        reason = self.reason_choice.GetStringSelection()
        if not reason:
            return
        rows = self._reason_target_rows()
        if not rows:
            wx.MessageBox("Select one or more bills in the preview table first.", "Assign Reason", wx.OK | wx.ICON_INFORMATION, parent=self)
            return
        targets = [self.result.selected[row] for row in rows]
        for bill in targets:
            bill.reason = reason
        self._save_reasons_to_repo(targets)
        for row in rows:
            self.table.SetTextValue(reason, row, 6)
        self.reason_status_label.SetLabel(f"Assigned '{reason}' to {len(targets):,} bill(s)")

    def _on_clear_reason(self, event: wx.CommandEvent) -> None:
        rows = self._reason_target_rows()
        if not rows:
            wx.MessageBox("Select one or more bills in the preview table first.", "Clear Reason", wx.OK | wx.ICON_INFORMATION, parent=self)
            return
        targets = [self.result.selected[row] for row in rows]
        for bill in targets:
            bill.reason = ""
        self._save_reasons_to_repo(targets)
        for row in rows:
            self.table.SetTextValue("", row, 6)
        self.reason_status_label.SetLabel(f"Cleared reason from {len(targets):,} bill(s)")

    def _on_auto_assign_reasons(self, event: wx.CommandEvent) -> None:
        if not self.reasons:
            wx.MessageBox("Add at least one reason first.", "Auto-Assign Reasons", wx.OK | wx.ICON_INFORMATION, parent=self)
            return
        if not self.result or not self.result.selected:
            wx.MessageBox(
                "Calculate a remission first so there are selected bills to assign reasons to.",
                "Auto-Assign Reasons",
                wx.OK | wx.ICON_INFORMATION,
                parent=self,
            )
            return

        selected = self.result.selected
        dialog = ReasonAssignmentDialog(self, self.reasons, len(selected), self.reason_rules)
        try:
            if dialog.ShowModal() != wx.ID_OK:
                return
            mode = dialog.get_mode()
            rules = dialog.get_rules()
            count = dialog.get_count()
            percent = dialog.get_percent()
        finally:
            dialog.Destroy()

        changed: list[Bill] = []
        status = ""
        try:
            if mode == ReasonAssignmentDialog.MODE_RULES:
                self.reason_rules = rules
                changed = apply_reason_rules(selected, rules)
                status = f"Applied amount rules to {len(changed):,} bill(s)"
            elif mode == ReasonAssignmentDialog.MODE_RANDOM_ONE:
                reason = apply_one_random_reason(selected, self.reasons)
                changed = list(selected) if reason else []
                status = f"Applied '{reason}' to {len(changed):,} bill(s)"
            elif mode == ReasonAssignmentDialog.MODE_RANDOM_SUBSET:
                changed = apply_random_reasons(selected, self.reasons, count=count, percent=percent)
                status = f"Applied random reasons to {len(changed):,} of {len(selected):,} bill(s)"
            else:
                changed = apply_random_reasons(selected, self.reasons)
                status = f"Applied random reasons to {len(changed):,} bill(s)"
        except ValueError as exc:
            wx.MessageBox(str(exc), "Auto-Assign Reasons", wx.OK | wx.ICON_WARNING, parent=self)
            return

        self._save_reasons_to_repo(changed)
        self._refresh_preview_reasons()
        self.reason_status_label.SetLabel(status)
        self.panel.Layout()

    # ------------------------------------------------------------------
    def _refresh_scope_choices(self) -> None:
        counts: dict[str, int] = {}
        for bill in self.bills:
            key = bill.mouza or "N/A"
            counts[key] = counts.get(key, 0) + 1
        mouzas = sorted(counts, key=str.lower)
        self._mouza_values = [None] + mouzas
        self.mouza_choice.Set([f"All Mouzas ({len(self.bills):,})"] + [f"{m} ({counts[m]:,})" for m in mouzas])
        self.mouza_choice.SetSelection(0)
        self.btn_limits.Enable(True)
        self._update_limits_label()
        self._update_scope_total()

    def _min_amount(self) -> float | None:
        try:
            return _parse_optional_float(self.min_amount_ctrl)
        except ValueError:
            return None

    def _selected_scope(self) -> str | None:
        index = self.mouza_choice.GetSelection()
        return self._mouza_values[index] if 0 <= index < len(self._mouza_values) else None

    def _scoped_bills(self) -> list[Bill]:
        scope = self._selected_scope()
        bills = self.bills if scope is None else [b for b in self.bills if (b.mouza or "N/A") == scope]
        minimum = self._min_amount()
        if minimum is not None:
            bills = [b for b in bills if to_float(b.amount) >= minimum]
        return bills

    def _selected_scope_name(self) -> str:
        return self._selected_scope() or "All_Mouzas"

    def _update_scope_total(self) -> None:
        scoped = self._scoped_bills()
        total_amount = sum(to_float(b.amount) for b in scoped)
        self.scope_total_label.SetLabel(f"Scope total: {len(scoped):,} bills  |  PKR {total_amount:,.0f}")

    def _on_scope_changed(self, event: wx.CommandEvent | None) -> None:
        self.btn_limits.Enable(self._selected_scope() is None)
        self._update_scope_total()
        self._clear_result()

    def _on_open_limits(self, event: wx.CommandEvent) -> None:
        totals: dict[str, tuple[int, float]] = {}
        for bill in self.bills:
            mouza = bill.mouza or "N/A"
            count, amount = totals.get(mouza, (0, 0.0))
            totals[mouza] = (count + 1, amount + to_float(bill.amount))

        dialog = MouzaLimitsDialog(self, totals, self.mouza_limits)
        try:
            if dialog.ShowModal() == wx.ID_OK:
                self.mouza_limits = dialog.get_limits()
                self._update_limits_label()
                self._clear_result()
        finally:
            dialog.Destroy()

    def _update_limits_label(self) -> None:
        count = len(self.mouza_limits)
        self.limits_label.SetLabel(
            "No per-Mouza limits" if count == 0 else f"{count} Mouza limit(s) configured"
        )

    def _clear_result(self) -> None:
        self.result = None
        self.table.DeleteAllItems()
        self.preview_label.SetLabel("Preview: no calculation yet")
        self.reason_status_label.SetLabel("")
        for label in self.summary_labels.values():
            label.SetLabel("—")
        for button in (self.btn_excel, self.btn_odf, self.btn_pdf):
            button.Enable(False)

    # ------------------------------------------------------------------
    def _on_calculate(self, event: wx.CommandEvent) -> None:
        scoped = self._scoped_bills()
        if not scoped:
            wx.MessageBox("No bills are available in this scope.", "Remission", wx.OK | wx.ICON_INFORMATION, parent=self)
            return

        try:
            amount = _parse_optional_float(self.amount_ctrl)
            amount_pct = _parse_optional_float(self.amount_pct_ctrl)
            count = _parse_optional_int(self.count_ctrl)
            count_pct = _parse_optional_float(self.count_pct_ctrl)
        except ValueError:
            wx.MessageBox("Enter valid numbers only.", "Remission", wx.OK | wx.ICON_WARNING, parent=self)
            return

        try:
            with wx.BusyCursor():
                self.result = calculate_remission(
                    scoped,
                    amount=amount,
                    amount_percent=amount_pct,
                    count=count,
                    count_percent=count_pct,
                    mouza_limits=self.mouza_limits if self._selected_scope() is None else None,
                )
        except ValueError as exc:
            wx.MessageBox(str(exc), "Remission", wx.OK | wx.ICON_WARNING, parent=self)
            return

        self._show_result(self.result)

    def _show_result(self, result: RemissionResult) -> None:
        self.reason_status_label.SetLabel("")
        self.summary_labels["target_amount"].SetLabel(f"PKR {result.target_amount:,.0f}")
        self.summary_labels["target_count"].SetLabel(f"{result.target_count:,}")
        self.summary_labels["selected"].SetLabel(f"{result.selected_count:,}")
        self.summary_labels["selected_amount"].SetLabel(f"PKR {result.selected_amount:,.0f}")
        self.summary_labels["amount_accuracy"].SetLabel(f"{result.amount_accuracy * 100:.1f}%")
        self.summary_labels["count_accuracy"].SetLabel(f"{result.count_accuracy * 100:.1f}%")
        self.summary_labels["remaining"].SetLabel(f"{result.total_count - result.selected_count:,}")
        self.summary_labels["remaining_amount"].SetLabel(f"PKR {result.remaining_amount:,.0f}")

        preview = result.selected[:_PREVIEW_LIMIT]
        self.table.Freeze()
        try:
            self.table.DeleteAllItems()
            for index, bill in enumerate(preview, start=1):
                self.table.AppendItem([
                    str(index),
                    bill.mouza or "",
                    bill.name or "",
                    bill.psid or "",
                    bill.khata or "",
                    bill.amount or "0",
                    bill.reason or "",
                ])
        finally:
            self.table.Thaw()
        if result.selected_count > len(preview):
            self.preview_label.SetLabel(f"Preview: first {len(preview):,} of {result.selected_count:,} selected bills")
        else:
            self.preview_label.SetLabel(f"Preview: all {result.selected_count:,} selected bills")

        for button in (self.btn_excel, self.btn_odf, self.btn_pdf):
            button.Enable(result.selected_count > 0)

    # ------------------------------------------------------------------
    # Save / load remission criteria
    # ------------------------------------------------------------------
    def _criteria_dict(self) -> dict:
        return {
            "scope": self._selected_scope(),
            "min_amount": self.min_amount_ctrl.GetValue().strip(),
            "amount": self.amount_ctrl.GetValue().strip(),
            "amount_percent": self.amount_pct_ctrl.GetValue().strip(),
            "count": self.count_ctrl.GetValue().strip(),
            "count_percent": self.count_pct_ctrl.GetValue().strip(),
            "mouza_limits": {mouza: limit.to_dict() for mouza, limit in self.mouza_limits.items()},
            "reasons": list(self.reasons),
            "reason_rules": [rule.to_dict() for rule in self.reason_rules],
        }

    def _on_save(self, event: wx.CommandEvent) -> None:
        if self.repo is None:
            wx.MessageBox("Saving is not available.", "Save Remission", wx.OK | wx.ICON_WARNING, parent=self)
            return
        default_name = f"Remission {datetime.now():%Y-%m-%d %H:%M}"
        with wx.TextEntryDialog(self, "Name for this remission:", "Save Remission", default_name) as dialog:
            if dialog.ShowModal() != wx.ID_OK:
                return
            name = dialog.GetValue().strip() or default_name

        result = self.result
        saved = self.repo.save_remission(
            name=name,
            criteria=self._criteria_dict(),
            selected_bill_ids=[b.id for b in result.selected] if result else [],
            target_amount=result.target_amount if result else 0,
            target_count=result.target_count if result else 0,
            selected_amount=result.selected_amount if result else 0,
            selected_count=result.selected_count if result else 0,
        )
        self.saved_label.SetLabel(f"Saved: {saved.name}")

    def _on_load_saved(self, event: wx.CommandEvent) -> None:
        if self.repo is None:
            wx.MessageBox("Loading is not available.", "Load Remission", wx.OK | wx.ICON_WARNING, parent=self)
            return
        dialog = SavedRemissionDialog(self, self.repo)
        try:
            if dialog.ShowModal() != wx.ID_OK:
                return
            item = dialog.get_selected_remission()
        finally:
            dialog.Destroy()
        if item is None:
            return
        try:
            criteria = json.loads(item.criteria_json or "{}")
        except Exception:
            criteria = {}
        self._apply_criteria(criteria)
        self.saved_label.SetLabel(f"Loaded: {item.name}")
        self._on_calculate(None)

    def _apply_criteria(self, criteria: dict) -> None:
        scope = criteria.get("scope")
        if scope:
            try:
                index = self._mouza_values.index(scope)
            except ValueError:
                index = 0
        else:
            index = 0
        self.mouza_choice.SetSelection(index)

        self.min_amount_ctrl.SetValue(str(criteria.get("min_amount") or ""))
        self.amount_ctrl.SetValue(str(criteria.get("amount") or ""))
        self.amount_pct_ctrl.SetValue(str(criteria.get("amount_percent") or ""))
        self.count_ctrl.SetValue(str(criteria.get("count") or ""))
        self.count_pct_ctrl.SetValue(str(criteria.get("count_percent") or ""))

        limits = criteria.get("mouza_limits") or {}
        self.mouza_limits = {
            mouza: MouzaLimit.from_dict(data) for mouza, data in limits.items()
        }
        for reason in (criteria.get("reasons") or []):
            if reason and reason not in self.reasons:
                self.reasons.append(str(reason))
        self.reason_rules = [
            ReasonRule.from_dict(data)
            for data in (criteria.get("reason_rules") or [])
            if isinstance(data, dict)
        ]
        self._refresh_reasons()
        self._update_limits_label()
        self.btn_limits.Enable(scope is None)
        self._update_scope_total()
        self._clear_result()

    # ------------------------------------------------------------------
    def _default_name(self, extension: str) -> str:
        scope = self._selected_scope_name().replace(" ", "_")
        return f"Remission_{scope}_{datetime.now():%Y%m%d_%H%M%S}.{extension}"

    def _save_path(self, title: str, extension: str, wildcard: str) -> str | None:
        with wx.FileDialog(
            self,
            title,
            defaultDir=str(exports_dir()),
            defaultFile=self._default_name(extension),
            wildcard=wildcard,
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
        ) as dialog:
            if dialog.ShowModal() != wx.ID_OK:
                return None
            return dialog.GetPath()

    def _summary_lines(self, result: RemissionResult) -> list[str]:
        return [
            f"Scope: {self._selected_scope_name()}",
            f"Target: {result.target_count:,} bills / PKR {result.target_amount:,.0f}",
            f"Selected: {result.selected_count:,} bills / PKR {result.selected_amount:,.0f}",
            f"Accuracy: amount {result.amount_accuracy * 100:.1f}% | count {result.count_accuracy * 100:.1f}%",
        ]

    def _on_export_excel(self, event: wx.CommandEvent) -> None:
        if not self.result or not self.result.selected:
            return
        path = self._save_path("Export remission bills to Excel", "xlsx", "Excel Workbook (*.xlsx)|*.xlsx")
        if not path:
            return
        selected = list(self.result.selected)
        scope = self._selected_scope_name()

        def task(progress):
            return export_bills_to_excel(selected, path, sheet_name=scope, progress=progress)

        def done(result, error):
            if error is not None:
                wx.MessageBox(f"Excel export failed:\n{error}", "Export Error", wx.OK | wx.ICON_ERROR, parent=self)
                return
            wx.MessageBox(f"Excel file saved:\n{path}", "Export Complete", wx.OK | wx.ICON_INFORMATION, parent=self)

        run_with_progress(self, "Exporting Excel", "Writing remission bills to Excel...", task, done)

    def _on_export_odf(self, event: wx.CommandEvent) -> None:
        if not self.result or not self.result.selected:
            return
        path = self._save_path("Export remission bills to ODF", "ods", "ODF Spreadsheet (*.ods)|*.ods")
        if not path:
            return
        selected = list(self.result.selected)
        scope = self._selected_scope_name()

        def task(progress):
            return export_bills_to_odf(selected, path, sheet_name=scope, progress=progress)

        def done(result, error):
            if error is not None:
                wx.MessageBox(f"ODF export failed:\n{error}", "Export Error", wx.OK | wx.ICON_ERROR, parent=self)
                return
            wx.MessageBox(f"ODF file saved:\n{path}", "Export Complete", wx.OK | wx.ICON_INFORMATION, parent=self)

        run_with_progress(self, "Exporting ODF", "Writing remission bills to ODF...", task, done)

    def _on_export_pdf(self, event: wx.CommandEvent) -> None:
        if not self.result or not self.result.selected:
            return

        options_dialog = PdfOptionsDialog(
            self,
            title="Abiana Remission Bills",
            summary_lines=self._summary_lines(self.result),
            preview_callback=self._preview_pdf_options,
        )
        try:
            if options_dialog.ShowModal() != wx.ID_OK:
                return
            options = options_dialog.get_options()
        finally:
            options_dialog.Destroy()

        fd, temp_name = tempfile.mkstemp(prefix="abiana_preview_", suffix=".pdf", dir=str(exports_dir()))
        os.close(fd)
        temp_path = Path(temp_name)
        temp_path.unlink(missing_ok=True)

        selected = list(self.result.selected)
        default_name = self._default_name("pdf")

        def task(progress):
            return export_bills_to_pdf(selected, temp_path, options=options, progress=progress)

        def done(result, error):
            if error is not None:
                wx.MessageBox(f"PDF export failed:\n{error}", "Export Error", wx.OK | wx.ICON_ERROR, parent=self)
                temp_path.unlink(missing_ok=True)
                return
            try:
                preview = PdfPreviewDialog(
                    self,
                    temp_path,
                    title="PDF Preview - Remission Bills",
                    allow_save=True,
                    default_save_name=default_name,
                )
                try:
                    preview.ShowModal()
                finally:
                    preview.Destroy()
            finally:
                temp_path.unlink(missing_ok=True)

        run_with_progress(self, "Exporting PDF", "Building PDF preview...", task, done)

    def _preview_pdf_options(self, options: PdfExportOptions, parent: wx.Window) -> None:
        """Preview the PDF from inside the options dialog, before saving."""
        if not self.result or not self.result.selected:
            return

        fd, temp_name = tempfile.mkstemp(prefix="abiana_preview_", suffix=".pdf", dir=str(exports_dir()))
        os.close(fd)
        temp_path = Path(temp_name)
        temp_path.unlink(missing_ok=True)
        selected = list(self.result.selected)

        def task(progress):
            return export_bills_to_pdf(selected, temp_path, options=options, progress=progress)

        def done(result, error):
            if error is not None:
                wx.MessageBox(f"PDF preview failed:\n{error}", "Preview Error", wx.OK | wx.ICON_ERROR, parent=parent)
                temp_path.unlink(missing_ok=True)
                return
            try:
                preview = PdfPreviewDialog(parent, temp_path, title="PDF Preview", allow_save=False)
                try:
                    preview.ShowModal()
                finally:
                    preview.Destroy()
            finally:
                temp_path.unlink(missing_ok=True)

        run_with_progress(parent, "Building Preview", "Generating PDF preview...", task, done)
