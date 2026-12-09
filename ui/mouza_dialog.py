"""Dialog that lets the user confirm/rename the Mouza of every selected PDF."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import wx
import wx.dataview as dv

from core.pdf_extractor import mouza_from_filename


class MouzaDialog(wx.Dialog):
    def __init__(self, parent: wx.Window, pdf_paths: list[str]):
        super().__init__(
            parent,
            title="Selected PDFs - Mouza Names",
            size=(860, 610),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.pdf_paths = list(pdf_paths)
        self._syncing = False

        panel = wx.Panel(self)
        root = wx.BoxSizer(wx.VERTICAL)

        hint = wx.StaticText(
            panel,
            label=(
                "Every PDF file name is used as its Mouza name.\n"
                "Select a file and correct its Mouza below, or double-click the Mouza cell in the list."
            ),
        )
        root.Add(hint, 0, wx.ALL, 10)

        self.list = dv.DataViewListCtrl(
            panel,
            style=dv.DV_ROW_LINES | dv.DV_VERT_RULES | dv.DV_SINGLE,
        )
        self.list.AppendTextColumn("PDF File", width=480)
        self.list.AppendTextColumn("Mouza Name (editable)", width=300, mode=dv.DATAVIEW_CELL_EDITABLE)
        for path in self.pdf_paths:
            self.list.AppendItem([Path(path).name, mouza_from_filename(path)])
        root.Add(self.list, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 10)

        selected_row = wx.BoxSizer(wx.HORIZONTAL)
        selected_row.Add(wx.StaticText(panel, label="Selected file Mouza:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.selected_mouza_ctrl = wx.TextCtrl(panel)
        selected_row.Add(self.selected_mouza_ctrl, 1, wx.ALIGN_CENTER_VERTICAL)
        root.Add(selected_row, 0, wx.EXPAND | wx.ALL, 10)

        apply_row = wx.BoxSizer(wx.HORIZONTAL)
        apply_row.Add(wx.StaticText(panel, label="Apply one Mouza to all files:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.apply_all_ctrl = wx.TextCtrl(panel)
        apply_row.Add(self.apply_all_ctrl, 1, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.btn_apply_all = wx.Button(panel, label="Apply to All")
        apply_row.Add(self.btn_apply_all, 0, wx.ALIGN_CENTER_VERTICAL)
        root.Add(apply_row, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 10)

        meta_row = wx.BoxSizer(wx.HORIZONTAL)
        meta_row.Add(wx.StaticText(panel, label="Year:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.year_ctrl = wx.TextCtrl(panel, value=str(datetime.now().year), size=(90, -1))
        meta_row.Add(self.year_ctrl, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 20)
        meta_row.Add(wx.StaticText(panel, label="Crop Season:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.season_choice = wx.Choice(panel, choices=["(none)", "Kharif", "Rabi"])
        self.season_choice.SetSelection(0)
        meta_row.Add(self.season_choice, 0, wx.ALIGN_CENTER_VERTICAL)
        root.Add(meta_row, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 10)

        panel.SetSizer(root)

        buttons = self.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL)
        frame_sizer = wx.BoxSizer(wx.VERTICAL)
        frame_sizer.Add(panel, 1, wx.EXPAND)
        frame_sizer.Add(buttons, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        self.SetSizer(frame_sizer)

        self.btn_apply_all.Bind(wx.EVT_BUTTON, self._on_apply_all)
        self.list.Bind(dv.EVT_DATAVIEW_SELECTION_CHANGED, self._on_selection_changed)
        self.selected_mouza_ctrl.Bind(wx.EVT_TEXT, self._on_selected_text)

        if self.list.GetItemCount() > 0:
            self.list.SelectRow(0)
            self._load_row_into_selected_field(0)

    # ------------------------------------------------------------------
    def _load_row_into_selected_field(self, row: int) -> None:
        if row == wx.NOT_FOUND:
            return
        self._syncing = True
        self.selected_mouza_ctrl.SetValue(self.list.GetTextValue(row, 1))
        self._syncing = False

    def _on_selection_changed(self, event: dv.DataViewEvent) -> None:
        row = self.list.GetSelectedRow()
        if row != wx.NOT_FOUND:
            self._load_row_into_selected_field(row)
            self.apply_all_ctrl.SetValue(self.list.GetTextValue(row, 1))

    def _on_selected_text(self, event: wx.CommandEvent) -> None:
        if self._syncing:
            return
        row = self.list.GetSelectedRow()
        if row == wx.NOT_FOUND and self.list.GetItemCount() == 1:
            row = 0
        if row != wx.NOT_FOUND:
            self.list.SetTextValue(self.selected_mouza_ctrl.GetValue(), row, 1)

    def _on_apply_all(self, event: wx.CommandEvent) -> None:
        value = self.apply_all_ctrl.GetValue().strip()
        if not value:
            wx.MessageBox("Enter a Mouza name first.", "Mouza Name", wx.OK | wx.ICON_INFORMATION, parent=self)
            return
        for row in range(self.list.GetItemCount()):
            self.list.SetTextValue(value, row, 1)
        if self.list.GetItemCount() > 0:
            self._load_row_into_selected_field(max(0, self.list.GetSelectedRow()))

    # ------------------------------------------------------------------
    def get_values(self) -> dict[str, str]:
        values: dict[str, str] = {}
        for row, path in enumerate(self.pdf_paths):
            value = self.list.GetTextValue(row, 1).strip()
            values[path] = value or mouza_from_filename(path)
        return values

    def get_year(self) -> str:
        return self.year_ctrl.GetValue().strip()

    def get_season(self) -> str:
        index = self.season_choice.GetSelection()
        return "" if index <= 0 else self.season_choice.GetString(index)
