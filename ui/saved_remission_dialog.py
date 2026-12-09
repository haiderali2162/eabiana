"""List, load and delete saved remission criteria/results."""

from __future__ import annotations

import json

import wx
import wx.dataview as dv

from core.models import SavedRemission
from core.storage import BillRepository


class SavedRemissionDialog(wx.Dialog):
    def __init__(self, parent: wx.Window, repository: BillRepository):
        super().__init__(
            parent,
            title="Saved Remissions",
            size=(1000, 560),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.repo = repository
        self.saved_items: list[SavedRemission] = []
        self.selected_remission: SavedRemission | None = None

        panel = wx.Panel(self)
        root = wx.BoxSizer(wx.VERTICAL)

        self.table = dv.DataViewListCtrl(panel, style=dv.DV_ROW_LINES | dv.DV_VERT_RULES | dv.DV_SINGLE)
        self.table.AppendTextColumn("Name", width=190)
        self.table.AppendTextColumn("Saved At", width=140)
        self.table.AppendTextColumn("Scope", width=150)
        self.table.AppendTextColumn("Target Amount", width=100)
        self.table.AppendTextColumn("Target Bills", width=80)
        self.table.AppendTextColumn("Selected Bills", width=90)
        self.table.AppendTextColumn("Selected Amount", width=105)
        root.Add(self.table, 1, wx.EXPAND | wx.ALL, 8)

        buttons = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_load = wx.Button(panel, label="Load")
        self.btn_delete = wx.Button(panel, label="Delete")
        buttons.Add(self.btn_load, 0, wx.RIGHT, 6)
        buttons.Add(self.btn_delete, 0, wx.RIGHT, 6)
        buttons.AddStretchSpacer()
        buttons.Add(wx.Button(panel, id=wx.ID_CANCEL, label="Close"), 0)
        root.Add(buttons, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        panel.SetSizer(root)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(panel, 1, wx.EXPAND)
        self.SetSizer(outer)
        self.CentreOnParent()

        self.btn_load.Bind(wx.EVT_BUTTON, self._on_load)
        self.btn_delete.Bind(wx.EVT_BUTTON, self._on_delete)
        self.table.Bind(dv.EVT_DATAVIEW_ITEM_ACTIVATED, self._on_load)

        self._refresh()

    def _refresh(self) -> None:
        self.saved_items = self.repo.load_saved_remissions()
        self.table.DeleteAllItems()
        for saved in self.saved_items:
            try:
                criteria = json.loads(saved.criteria_json or "{}")
            except Exception:
                criteria = {}
            scope = criteria.get("scope") or "All Mouzas"
            saved_at = saved.created_at[:19].replace("T", " ") if saved.created_at else ""
            self.table.AppendItem([
                saved.name,
                saved_at,
                str(scope),
                f"{saved.target_amount:,.0f}",
                f"{saved.target_count:,}",
                f"{saved.selected_count:,}",
                f"{saved.selected_amount:,.0f}",
            ])

    def _selected_row_item(self) -> SavedRemission | None:
        row = self.table.GetSelectedRow()
        if row == wx.NOT_FOUND or row >= len(self.saved_items):
            return None
        return self.saved_items[row]

    def _on_load(self, event: wx.Event) -> None:
        item = self._selected_row_item()
        if item is None:
            wx.MessageBox("Select a saved remission first.", "Saved Remissions", wx.OK | wx.ICON_INFORMATION, parent=self)
            return
        self.selected_remission = item
        self.EndModal(wx.ID_OK)

    def _on_delete(self, event: wx.CommandEvent) -> None:
        item = self._selected_row_item()
        if item is None:
            wx.MessageBox("Select a saved remission first.", "Saved Remissions", wx.OK | wx.ICON_INFORMATION, parent=self)
            return
        if wx.MessageBox(
            f"Delete the saved remission '{item.name}'?",
            "Confirm Delete",
            wx.YES_NO | wx.ICON_QUESTION,
            parent=self,
        ) != wx.YES:
            return
        self.repo.delete_saved_remission(item.id)
        self._refresh()

    def get_selected_remission(self) -> SavedRemission | None:
        return self.selected_remission
