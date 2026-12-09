"""Options dialog for customising the remission PDF report."""

from __future__ import annotations

from typing import Sequence

import wx

from core.report_export import (
    PDF_COLUMNS,
    PDF_COLUMN_LABELS,
    PDF_FONT_FAMILIES,
    PdfExportOptions,
)


class PdfOptionsDialog(wx.Dialog):
    def __init__(
        self,
        parent: wx.Window,
        title: str = "Abiana Remission Bills",
        summary_lines: Sequence[str] = (),
        column_keys: Sequence[str] | None = None,
        column_labels: Sequence[str] | None = None,
    ):
        super().__init__(
            parent,
            title="PDF Export Options",
            size=(900, 820),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        defaults = PdfExportOptions()
        selected_keys = list(column_keys or defaults.column_keys)
        custom_labels = dict(zip(selected_keys, column_labels or ()))
        self._column_order = [key for key, _, _ in PDF_COLUMNS]
        self.column_checks: dict[str, wx.CheckBox] = {}
        self.column_ctrls: dict[str, wx.TextCtrl] = {}

        panel = wx.Panel(self)
        root = wx.BoxSizer(wx.VERTICAL)

        # ----- Heading -----
        heading_box = wx.StaticBox(panel, label="Heading")
        heading = wx.StaticBoxSizer(heading_box, wx.VERTICAL)
        title_row = wx.BoxSizer(wx.HORIZONTAL)
        title_row.Add(wx.StaticText(heading_box, label="Report title:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.title_ctrl = wx.TextCtrl(heading_box, value=title)
        title_row.Add(self.title_ctrl, 1, wx.ALIGN_CENTER_VERTICAL)
        heading.Add(title_row, 0, wx.EXPAND | wx.ALL, 6)

        self.show_summary_chk = wx.CheckBox(heading_box, label="Print details block (edit the text below)")
        self.show_summary_chk.SetValue(True)
        heading.Add(self.show_summary_chk, 0, wx.LEFT | wx.RIGHT | wx.TOP, 6)
        self.summary_ctrl = wx.TextCtrl(
            heading_box,
            value="\n".join(summary_lines),
            style=wx.TE_MULTILINE,
            size=(-1, 90),
        )
        heading.Add(self.summary_ctrl, 1, wx.EXPAND | wx.ALL, 6)
        root.Add(heading, 0, wx.EXPAND | wx.ALL, 8)

        # ----- Columns -----
        columns_box = wx.StaticBox(panel, label="Columns to print (check the fields you want)")
        columns_sizer = wx.StaticBoxSizer(columns_box, wx.VERTICAL)
        top_row = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_select_all = wx.Button(columns_box, label="Select All")
        self.btn_select_none = wx.Button(columns_box, label="Select None")
        top_row.Add(self.btn_select_all, 0, wx.RIGHT, 6)
        top_row.Add(self.btn_select_none, 0)
        columns_sizer.Add(top_row, 0, wx.ALL, 6)

        grid = wx.FlexGridSizer(cols=4, vgap=5, hgap=10)
        for index, (key, default_label, _) in enumerate(PDF_COLUMNS):
            checked = key in selected_keys
            chk = wx.CheckBox(columns_box, label=default_label)
            chk.SetValue(checked)
            ctrl = wx.TextCtrl(columns_box, value=custom_labels.get(key) or default_label)
            ctrl.Enable(checked)
            chk.Bind(wx.EVT_CHECKBOX, lambda e, c=ctrl, k=key: self._on_column_toggle(k))
            self.column_checks[key] = chk
            self.column_ctrls[key] = ctrl
            grid.Add(chk, 0, wx.ALIGN_CENTER_VERTICAL)
            grid.Add(ctrl, 1, wx.EXPAND)
        grid.AddGrowableCol(1, 1)
        grid.AddGrowableCol(3, 1)
        columns_sizer.Add(grid, 1, wx.EXPAND | wx.ALL, 6)
        root.Add(columns_sizer, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

        # ----- Fonts & formatting -----
        format_box = wx.StaticBox(panel, label="Fonts, totals && page formatting")
        formatting = wx.StaticBoxSizer(format_box, wx.VERTICAL)

        heading_font_row = wx.BoxSizer(wx.HORIZONTAL)
        heading_font_row.Add(wx.StaticText(format_box, label="Heading font:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.heading_font_choice = wx.Choice(format_box, choices=list(PDF_FONT_FAMILIES))
        self.heading_font_choice.SetSelection(0)
        heading_font_row.Add(self.heading_font_choice, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        heading_font_row.Add(wx.StaticText(format_box, label="Size:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.heading_size = wx.SpinCtrl(format_box, min=8, max=30, initial=14)
        heading_font_row.Add(self.heading_size, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 24)
        heading_font_row.Add(wx.StaticText(format_box, label="Body font:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.body_font_choice = wx.Choice(format_box, choices=list(PDF_FONT_FAMILIES))
        self.body_font_choice.SetSelection(0)
        heading_font_row.Add(self.body_font_choice, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        heading_font_row.Add(wx.StaticText(format_box, label="Size:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.body_size = wx.SpinCtrl(format_box, min=5, max=16, initial=8)
        heading_font_row.Add(self.body_size, 0, wx.ALIGN_CENTER_VERTICAL)
        formatting.Add(heading_font_row, 0, wx.ALL, 6)

        options_row = wx.BoxSizer(wx.HORIZONTAL)
        self.orientation = wx.RadioBox(
            format_box,
            label="Page orientation",
            choices=["Portrait", "Landscape"],
            majorDimension=2,
            style=wx.RA_SPECIFY_COLS,
        )
        options_row.Add(self.orientation, 0, wx.RIGHT, 18)
        options_row.Add(wx.StaticText(format_box, label="Totals label:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.total_label_ctrl = wx.TextCtrl(format_box, value="Total", size=(140, -1))
        options_row.Add(self.total_label_ctrl, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 18)
        self.show_totals_chk = wx.CheckBox(format_box, label="Show totals row")
        self.show_totals_chk.SetValue(True)
        options_row.Add(self.show_totals_chk, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 12)
        self.show_pages_chk = wx.CheckBox(format_box, label="Show page numbers")
        self.show_pages_chk.SetValue(True)
        options_row.Add(self.show_pages_chk, 0, wx.ALIGN_CENTER_VERTICAL)
        formatting.Add(options_row, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

        footer_row = wx.BoxSizer(wx.HORIZONTAL)
        footer_row.Add(wx.StaticText(format_box, label="Footer note:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.footer_ctrl = wx.TextCtrl(format_box, value="")
        footer_row.Add(self.footer_ctrl, 1, wx.ALIGN_CENTER_VERTICAL)
        formatting.Add(footer_row, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        root.Add(formatting, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

        panel.SetSizer(root)

        buttons = self.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(panel, 1, wx.EXPAND)
        outer.Add(buttons, 0, wx.EXPAND | wx.ALL, 8)
        self.SetSizer(outer)
        self.CentreOnParent()

        self.btn_select_all.Bind(wx.EVT_BUTTON, lambda e: self._set_all(True))
        self.btn_select_none.Bind(wx.EVT_BUTTON, lambda e: self._set_all(False))
        ok_button = self.FindWindowById(wx.ID_OK)
        if ok_button:
            ok_button.Bind(wx.EVT_BUTTON, self._on_ok)

    # ------------------------------------------------------------------
    def _on_column_toggle(self, key: str) -> None:
        checked = self.column_checks[key].GetValue()
        self.column_ctrls[key].Enable(checked)

    def _set_all(self, value: bool) -> None:
        for key, chk in self.column_checks.items():
            chk.SetValue(value)
            self.column_ctrls[key].Enable(value)

    def _on_ok(self, event: wx.CommandEvent) -> None:
        if not any(chk.GetValue() for chk in self.column_checks.values()):
            wx.MessageBox("Select at least one column to print.", "PDF Options", wx.OK | wx.ICON_WARNING, parent=self)
            return
        self.EndModal(wx.ID_OK)

    def get_options(self) -> PdfExportOptions:
        keys = [key for key in self._column_order if self.column_checks[key].GetValue()]
        labels = tuple(
            self.column_ctrls[key].GetValue().strip() or PDF_COLUMN_LABELS[key]
            for key in keys
        )
        summary_text = self.summary_ctrl.GetValue()
        summary_lines = (
            tuple(line for line in summary_text.splitlines() if line.strip())
            if self.show_summary_chk.GetValue()
            else ()
        )
        return PdfExportOptions(
            title=self.title_ctrl.GetValue().strip() or "Abiana Remission Bills",
            summary_lines=summary_lines,
            show_summary=self.show_summary_chk.GetValue(),
            column_keys=tuple(keys),
            column_labels=labels,
            show_totals=self.show_totals_chk.GetValue(),
            total_label=self.total_label_ctrl.GetValue().strip() or "Total",
            footer_note=self.footer_ctrl.GetValue().strip(),
            show_page_numbers=self.show_pages_chk.GetValue(),
            landscape=self.orientation.GetSelection() == 1,
            heading_font=self.heading_font_choice.GetStringSelection() or "Helvetica",
            body_font=self.body_font_choice.GetStringSelection() or "Helvetica",
            heading_font_size=float(self.heading_size.GetValue()),
            body_font_size=float(self.body_size.GetValue()),
        )
