"""Remission calculator dialog.

The user chooses a Mouza scope (one Mouza or all saved bills) and describes
the remission goal either as an amount / amount percentage and optionally as
a bill count / bill percentage.  The engine selects an approximate subset and
the result can be exported to Excel, ODF or PDF.
"""

from __future__ import annotations

from datetime import datetime

import wx
import wx.dataview as dv

from core.excel_export import export_bills_to_excel
from core.models import Bill
from core.numbers import to_float
from core.paths import exports_dir
from core.remission import RemissionResult, calculate_remission
from core.report_export import export_bills_to_odf, export_bills_to_pdf
from ui.pdf_options_dialog import PdfOptionsDialog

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
    def __init__(self, parent: wx.Window, bills: list[Bill]):
        super().__init__(
            parent,
            title="Remission Calculator",
            size=(1120, 780),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.bills = list(bills)
        self.result: RemissionResult | None = None
        self._mouza_values: list[str | None] = [None]

        panel = wx.Panel(self)
        root = wx.BoxSizer(wx.VERTICAL)

        # ----- Scope -----
        scope_box = wx.StaticBox(panel, label="Scope (one Mouza or all saved bills)")
        scope_sizer = wx.StaticBoxSizer(scope_box, wx.HORIZONTAL)
        scope_sizer.Add(wx.StaticText(scope_box, label="Mouza:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.mouza_choice = wx.Choice(scope_box)
        self.mouza_choice.SetMinSize((260, -1))
        scope_sizer.Add(self.mouza_choice, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 14)
        scope_sizer.Add(wx.StaticText(scope_box, label="Exclude bills below (PKR):"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.min_amount_ctrl = wx.TextCtrl(scope_box, size=(100, -1))
        scope_sizer.Add(self.min_amount_ctrl, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 14)
        self.scope_total_label = wx.StaticText(scope_box, label="")
        scope_sizer.Add(self.scope_total_label, 0, wx.ALIGN_CENTER_VERTICAL)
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

        self.table = dv.DataViewListCtrl(panel, style=dv.DV_ROW_LINES | dv.DV_VERT_RULES)
        self.table.AppendTextColumn("SR", width=60)
        self.table.AppendTextColumn("Mouza", width=170)
        self.table.AppendTextColumn("Consumer Name", width=220)
        self.table.AppendTextColumn("PSID", width=180)
        self.table.AppendTextColumn("Khata", width=100)
        self.table.AppendTextColumn("Amount", width=120)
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
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(panel, 1, wx.EXPAND)
        self.SetSizer(outer)
        self.CentreOnParent()

        self.btn_calculate.Bind(wx.EVT_BUTTON, self._on_calculate)
        self.mouza_choice.Bind(wx.EVT_CHOICE, self._on_scope_changed)
        self.min_amount_ctrl.Bind(wx.EVT_TEXT, self._on_scope_changed)
        self.btn_excel.Bind(wx.EVT_BUTTON, self._on_export_excel)
        self.btn_odf.Bind(wx.EVT_BUTTON, self._on_export_odf)
        self.btn_pdf.Bind(wx.EVT_BUTTON, self._on_export_pdf)

        self._refresh_scope_choices()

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
        self._update_scope_total()

    def _min_amount(self) -> float | None:
        try:
            return _parse_optional_float(self.min_amount_ctrl)
        except ValueError:
            return None

    def _scoped_bills(self) -> list[Bill]:
        index = self.mouza_choice.GetSelection()
        scope = self._mouza_values[index] if 0 <= index < len(self._mouza_values) else None
        bills = self.bills if scope is None else [b for b in self.bills if (b.mouza or "N/A") == scope]
        minimum = self._min_amount()
        if minimum is not None:
            bills = [b for b in bills if to_float(b.amount) >= minimum]
        return bills

    def _selected_scope_name(self) -> str:
        index = self.mouza_choice.GetSelection()
        scope = self._mouza_values[index] if 0 <= index < len(self._mouza_values) else None
        return scope or "All_Mouzas"

    def _update_scope_total(self) -> None:
        scoped = self._scoped_bills()
        total_amount = sum(to_float(b.amount) for b in scoped)
        self.scope_total_label.SetLabel(f"Scope total: {len(scoped):,} bills  |  PKR {total_amount:,.0f}")

    def _on_scope_changed(self, event: wx.CommandEvent) -> None:
        self._update_scope_total()
        self._clear_result()

    def _clear_result(self) -> None:
        self.result = None
        self.table.DeleteAllItems()
        self.preview_label.SetLabel("Preview: no calculation yet")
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
                )
        except ValueError as exc:
            wx.MessageBox(str(exc), "Remission", wx.OK | wx.ICON_WARNING, parent=self)
            return

        self._show_result(self.result)

    def _show_result(self, result: RemissionResult) -> None:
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
        try:
            export_bills_to_excel(self.result.selected, path, sheet_name=self._selected_scope_name())
        except Exception as exc:
            wx.MessageBox(f"Excel export failed:\n{exc}", "Export Error", wx.OK | wx.ICON_ERROR, parent=self)
            return
        wx.MessageBox(f"Excel file saved:\n{path}", "Export Complete", wx.OK | wx.ICON_INFORMATION, parent=self)

    def _on_export_odf(self, event: wx.CommandEvent) -> None:
        if not self.result or not self.result.selected:
            return
        path = self._save_path("Export remission bills to ODF", "ods", "ODF Spreadsheet (*.ods)|*.ods")
        if not path:
            return
        try:
            export_bills_to_odf(self.result.selected, path, sheet_name=self._selected_scope_name())
        except Exception as exc:
            wx.MessageBox(f"ODF export failed:\n{exc}", "Export Error", wx.OK | wx.ICON_ERROR, parent=self)
            return
        wx.MessageBox(f"ODF file saved:\n{path}", "Export Complete", wx.OK | wx.ICON_INFORMATION, parent=self)

    def _on_export_pdf(self, event: wx.CommandEvent) -> None:
        if not self.result or not self.result.selected:
            return

        options_dialog = PdfOptionsDialog(
            self,
            title="Abiana Remission Bills",
            summary_lines=self._summary_lines(self.result),
            column_labels=("SR", "Mouza", "Consumer Name", "PSID Number", "Khata", "Amount"),
        )
        try:
            if options_dialog.ShowModal() != wx.ID_OK:
                return
            options = options_dialog.get_options()
        finally:
            options_dialog.Destroy()

        path = self._save_path("Export remission bills to PDF", "pdf", "PDF Document (*.pdf)|*.pdf")
        if not path:
            return
        try:
            export_bills_to_pdf(self.result.selected, path, options=options)
        except Exception as exc:
            wx.MessageBox(f"PDF export failed:\n{exc}", "Export Error", wx.OK | wx.ICON_ERROR, parent=self)
            return
        wx.MessageBox(f"PDF file saved:\n{path}", "Export Complete", wx.OK | wx.ICON_INFORMATION, parent=self)
