"""Options dialog for customising the remission PDF report."""

from __future__ import annotations

from typing import Sequence

import wx

from core.report_export import PdfExportOptions


_DEFAULT_LABELS = ("SR", "Mouza", "Consumer Name", "PSID Number", "Khata", "Amount")


class PdfOptionsDialog(wx.Dialog):
    def __init__(
        self,
        parent: wx.Window,
        title: str = "Abiana Remission Bills",
        summary_lines: Sequence[str] = (),
        column_labels: Sequence[str] = _DEFAULT_LABELS,
    ):
        super().__init__(
            parent,
            title="PDF Export Options",
            size=(760, 720),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )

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
            size=(-1, 110),
        )
        heading.Add(self.summary_ctrl, 1, wx.EXPAND | wx.ALL, 6)
        root.Add(heading, 1, wx.EXPAND | wx.ALL, 8)

        # ----- Table headings -----
        columns_box = wx.StaticBox(panel, label="Table column headings")
        columns_sizer = wx.StaticBoxSizer(columns_box, wx.VERTICAL)
        grid = wx.FlexGridSizer(cols=4, vgap=6, hgap=8)
        self.column_ctrls: list[wx.TextCtrl] = []
        for index in range(6):
            default = column_labels[index] if index < len(column_labels) else _DEFAULT_LABELS[index]
            grid.Add(wx.StaticText(columns_box, label=f"Column {index + 1}:"), 0, wx.ALIGN_CENTER_VERTICAL)
            ctrl = wx.TextCtrl(columns_box, value=default)
            grid.Add(ctrl, 1, wx.EXPAND)
            self.column_ctrls.append(ctrl)
        grid.AddGrowableCol(1, 1)
        grid.AddGrowableCol(3, 1)
        columns_sizer.Add(grid, 1, wx.EXPAND | wx.ALL, 6)
        root.Add(columns_sizer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

        # ----- Formatting -----
        format_box = wx.StaticBox(panel, label="Formatting & totals")
        formatting = wx.StaticBoxSizer(format_box, wx.VERTICAL)

        orientation_row = wx.BoxSizer(wx.HORIZONTAL)
        self.orientation = wx.RadioBox(
            format_box,
            label="Page orientation",
            choices=["Portrait", "Landscape"],
            majorDimension=2,
            style=wx.RA_SPECIFY_COLS,
        )
        orientation_row.Add(self.orientation, 0, wx.RIGHT, 20)
        font_row = wx.BoxSizer(wx.HORIZONTAL)
        font_row.Add(wx.StaticText(format_box, label="Font size:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.font_size = wx.SpinCtrl(format_box, min=6, max=12, initial=8)
        font_row.Add(self.font_size, 0, wx.ALIGN_CENTER_VERTICAL)
        orientation_row.Add(font_row, 0, wx.ALIGN_CENTER_VERTICAL)
        formatting.Add(orientation_row, 0, wx.ALL, 6)

        totals_row = wx.BoxSizer(wx.HORIZONTAL)
        self.show_totals_chk = wx.CheckBox(format_box, label="Show totals row")
        self.show_totals_chk.SetValue(True)
        totals_row.Add(self.show_totals_chk, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 12)
        totals_row.Add(wx.StaticText(format_box, label="Totals label:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.total_label_ctrl = wx.TextCtrl(format_box, value="Total", size=(140, -1))
        totals_row.Add(self.total_label_ctrl, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 12)
        self.show_pages_chk = wx.CheckBox(format_box, label="Show page numbers")
        self.show_pages_chk.SetValue(True)
        totals_row.Add(self.show_pages_chk, 0, wx.ALIGN_CENTER_VERTICAL)
        formatting.Add(totals_row, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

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

    def get_options(self) -> PdfExportOptions:
        labels = tuple(ctrl.GetValue().strip() or _DEFAULT_LABELS[index] for index, ctrl in enumerate(self.column_ctrls))
        summary_text = self.summary_ctrl.GetValue()
        summary_lines = tuple(line for line in summary_text.splitlines() if line.strip()) if self.show_summary_chk.GetValue() else ()
        return PdfExportOptions(
            title=self.title_ctrl.GetValue().strip() or "Abiana Remission Bills",
            summary_lines=summary_lines,
            show_summary=self.show_summary_chk.GetValue(),
            column_labels=labels,
            show_totals=self.show_totals_chk.GetValue(),
            total_label=self.total_label_ctrl.GetValue().strip() or "Total",
            footer_note=self.footer_ctrl.GetValue().strip(),
            show_page_numbers=self.show_pages_chk.GetValue(),
            landscape=self.orientation.GetSelection() == 1,
            font_size=float(self.font_size.GetValue()),
        )
