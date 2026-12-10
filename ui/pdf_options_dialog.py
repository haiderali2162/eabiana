"""Options dialog for customising the remission PDF report."""

from __future__ import annotations

from typing import Callable, Sequence

import wx

from core.fonts import list_system_fonts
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
        preview_callback: Callable[[PdfExportOptions, wx.Window], None] | None = None,
    ):
        super().__init__(
            parent,
            title="PDF Export Options",
            size=(960, 900),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self._preview_callback = preview_callback
        defaults = PdfExportOptions()
        selected_keys = list(column_keys or defaults.column_keys)
        custom_labels = dict(zip(selected_keys, column_labels or ()))
        self._column_order = [key for key, _, _ in PDF_COLUMNS]
        self.column_checks: dict[str, wx.CheckBox] = {}
        self.column_ctrls: dict[str, wx.TextCtrl] = {}

        self.font_families = self._load_font_families()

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
            size=(-1, 80),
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
        for key, default_label, _ in PDF_COLUMNS:
            checked = key in selected_keys
            chk = wx.CheckBox(columns_box, label=default_label)
            chk.SetValue(checked)
            ctrl = wx.TextCtrl(columns_box, value=custom_labels.get(key) or default_label)
            ctrl.Enable(checked)
            chk.Bind(wx.EVT_CHECKBOX, lambda e, k=key: self._on_column_toggle(k))
            self.column_checks[key] = chk
            self.column_ctrls[key] = ctrl
            grid.Add(chk, 0, wx.ALIGN_CENTER_VERTICAL)
            grid.Add(ctrl, 1, wx.EXPAND)
        grid.AddGrowableCol(1, 1)
        grid.AddGrowableCol(3, 1)
        columns_sizer.Add(grid, 1, wx.EXPAND | wx.ALL, 6)
        root.Add(columns_sizer, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

        # ----- Fonts & formatting -----
        format_box = wx.StaticBox(panel, label="Fonts, headings, totals && page formatting")
        formatting = wx.StaticBoxSizer(format_box, wx.VERTICAL)

        self.title_font_choice, self.title_size = self._add_font_row(formatting, format_box, "Title font:", "Helvetica", 14, 8, 40)
        self.header_font_choice, self.header_size = self._add_font_row(formatting, format_box, "Table header font:", "Helvetica", 9, 5, 24)
        self.body_font_choice, self.body_size = self._add_font_row(formatting, format_box, "Body font:", "Helvetica", 8, 5, 18)

        repeat_row = wx.BoxSizer(wx.HORIZONTAL)
        repeat_row.Add(wx.StaticText(format_box, label="Title heading:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.title_repeat = wx.Choice(format_box, choices=["First page only", "Every page"])
        self.title_repeat.SetSelection(0)
        repeat_row.Add(self.title_repeat, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 18)
        repeat_row.Add(wx.StaticText(format_box, label="Table heading:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.table_repeat = wx.Choice(format_box, choices=["Every page", "First page only"])
        self.table_repeat.SetSelection(0)
        repeat_row.Add(self.table_repeat, 0, wx.ALIGN_CENTER_VERTICAL)
        formatting.Add(repeat_row, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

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

        button_row = wx.BoxSizer(wx.HORIZONTAL)
        if self._preview_callback is not None:
            self.btn_preview = wx.Button(self, label="👁 Preview PDF")
            self.btn_preview.Bind(wx.EVT_BUTTON, self._on_preview)
            button_row.Add(self.btn_preview, 0, wx.ALIGN_CENTER_VERTICAL)
        button_row.AddStretchSpacer()
        self.btn_ok = wx.Button(self, wx.ID_OK, "OK")
        self.btn_ok.SetDefault()
        self.btn_ok.Bind(wx.EVT_BUTTON, self._on_ok)
        self.btn_cancel = wx.Button(self, wx.ID_CANCEL, "Cancel")
        button_row.Add(self.btn_ok, 0, wx.RIGHT, 6)
        button_row.Add(self.btn_cancel, 0)

        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(panel, 1, wx.EXPAND)
        outer.Add(button_row, 0, wx.EXPAND | wx.ALL, 8)
        self.SetSizer(outer)
        self.CentreOnParent()

        self.btn_select_all.Bind(wx.EVT_BUTTON, lambda e: self._set_all(True))
        self.btn_select_none.Bind(wx.EVT_BUTTON, lambda e: self._set_all(False))

    # ------------------------------------------------------------------
    def _load_font_families(self) -> list[str]:
        families = list_system_fonts()
        seen = {f.lower() for f in families}
        for fallback in PDF_FONT_FAMILIES:
            if fallback.lower() not in seen:
                families.insert(0, fallback)
                seen.add(fallback.lower())
        return families or list(PDF_FONT_FAMILIES)

    def _select_font(self, choice: wx.Choice, family: str) -> None:
        wanted = family.lower()
        for index, name in enumerate(self.font_families):
            if name.lower() == wanted:
                choice.SetSelection(index)
                return
        choice.SetSelection(0)

    def _add_font_row(
        self,
        sizer: wx.Sizer,
        parent: wx.Window,
        label: str,
        family: str,
        size: int,
        min_size: int,
        max_size: int,
    ) -> tuple[wx.Choice, wx.SpinCtrl]:
        row = wx.BoxSizer(wx.HORIZONTAL)
        row.Add(wx.StaticText(parent, label=label), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        choice = wx.Choice(parent, choices=self.font_families)
        self._select_font(choice, family)
        choice.SetMinSize((220, -1))
        row.Add(choice, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        row.Add(wx.StaticText(parent, label="Size:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        spin = wx.SpinCtrl(parent, min=min_size, max=max_size, initial=size)
        row.Add(spin, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer.Add(row, 0, wx.LEFT | wx.RIGHT | wx.TOP, 6)
        return choice, spin

    def _on_column_toggle(self, key: str) -> None:
        checked = self.column_checks[key].GetValue()
        self.column_ctrls[key].Enable(checked)

    def _set_all(self, value: bool) -> None:
        for key, chk in self.column_checks.items():
            chk.SetValue(value)
            self.column_ctrls[key].Enable(value)

    def _validate(self) -> bool:
        if not any(chk.GetValue() for chk in self.column_checks.values()):
            wx.MessageBox("Select at least one column to print.", "PDF Options", wx.OK | wx.ICON_WARNING, parent=self)
            return False
        return True

    def _on_ok(self, event: wx.CommandEvent) -> None:
        if not self._validate():
            return
        self.EndModal(wx.ID_OK)

    def _on_preview(self, event: wx.CommandEvent) -> None:
        if not self._validate():
            return
        if self._preview_callback is not None:
            self._preview_callback(self.get_options(), self)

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
            title_font=self.title_font_choice.GetStringSelection() or "Helvetica",
            header_font=self.header_font_choice.GetStringSelection() or "Helvetica",
            body_font=self.body_font_choice.GetStringSelection() or "Helvetica",
            title_font_size=float(self.title_size.GetValue()),
            header_font_size=float(self.header_size.GetValue()),
            body_font_size=float(self.body_size.GetValue()),
            title_on_all_pages=self.title_repeat.GetSelection() == 1,
            table_header_on_all_pages=self.table_repeat.GetSelection() == 0,
        )
