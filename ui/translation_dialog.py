"""Translate consumer/father names to Urdu and apply them to bills."""

from __future__ import annotations

import threading
import urllib.parse

import wx
import wx.dataview as dv

from core.models import Bill
from core.storage import BillRepository
from core.urdu_translator import (
    WARNING_TEXT,
    TranslationSettings,
    load_translation_settings,
    make_translator,
    save_translation_settings,
)
from ui.translation_settings_dialog import TranslationSettingsDialog


class TranslationDialog(wx.Dialog):
    def __init__(self, parent: wx.Window, bills: list[Bill], repository: BillRepository):
        super().__init__(
            parent,
            title="Translate Names to Urdu",
            size=(1160, 780),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.bills = list(bills)
        self.repo = repository
        self.settings: TranslationSettings = load_translation_settings()
        self.translations: dict[str, tuple[str, str]] = {}
        for bill in self.bills:
            if bill.name_urdu or bill.father_urdu:
                self.translations[bill.id] = (bill.name_urdu, bill.father_urdu)
        self._row_by_id: dict[str, int] = {}
        self._translating = False
        self._alive = True
        self._cancel = threading.Event()

        panel = wx.Panel(self)
        root = wx.BoxSizer(wx.VERTICAL)

        warning = wx.StaticText(panel, label="⚠ " + WARNING_TEXT)
        warning.SetForegroundColour(wx.Colour(176, 42, 55))
        root.Add(warning, 0, wx.ALL, 8)

        mode_row = wx.BoxSizer(wx.HORIZONTAL)
        self.mode_label = wx.StaticText(panel, label="")
        mode_row.Add(self.mode_label, 1, wx.ALIGN_CENTER_VERTICAL)
        self.btn_settings = wx.Button(panel, label="⚙ Translation Settings...")
        mode_row.Add(self.btn_settings, 0)
        root.Add(mode_row, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        actions = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_selected = wx.Button(panel, label="🌐 Translate Selected")
        self.btn_all = wx.Button(panel, label="🌐 Translate All")
        self.btn_apply = wx.Button(panel, label="💾 Save Urdu Names to DB")
        actions.Add(self.btn_selected, 0, wx.RIGHT, 6)
        actions.Add(self.btn_all, 0, wx.RIGHT, 6)
        actions.Add(self.btn_apply, 0, wx.RIGHT, 6)
        root.Add(actions, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
        storage_note = wx.StaticText(
            panel,
            label="Saved Urdu names are stored in data\\abiana_bills.sqlite3 (name_urdu / father_urdu).",
        )
        storage_note.SetForegroundColour(wx.Colour(108, 117, 125))
        root.Add(storage_note, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        self.table = dv.DataViewListCtrl(panel, style=dv.DV_ROW_LINES | dv.DV_VERT_RULES | dv.DV_MULTIPLE)
        self.table.AppendTextColumn("Mouza", width=140)
        self.table.AppendTextColumn("Consumer Name", width=210)
        self.table.AppendTextColumn("Urdu Name (editable)", width=200, mode=dv.DATAVIEW_CELL_EDITABLE)
        self.table.AppendTextColumn("Father Name", width=210)
        self.table.AppendTextColumn("Urdu Father (editable)", width=200, mode=dv.DATAVIEW_CELL_EDITABLE)
        self._populate_table()
        root.Add(self.table, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

        bottom = wx.BoxSizer(wx.HORIZONTAL)
        self.gauge = wx.Gauge(panel, range=100)
        self.gauge.Hide()
        bottom.Add(self.gauge, 1, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        self.status = wx.StaticText(panel, label="")
        bottom.Add(self.status, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        bottom.Add(wx.Button(panel, id=wx.ID_CANCEL, label="Close"), 0)
        root.Add(bottom, 0, wx.EXPAND | wx.ALL, 8)

        panel.SetSizer(root)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(panel, 1, wx.EXPAND)
        self.SetSizer(outer)
        self.CentreOnParent()

        self.btn_settings.Bind(wx.EVT_BUTTON, self._on_settings)
        self.btn_selected.Bind(wx.EVT_BUTTON, lambda e: self._start_translation(self._selected_bills()))
        self.btn_all.Bind(wx.EVT_BUTTON, lambda e: self._start_translation(self.bills))
        self.btn_apply.Bind(wx.EVT_BUTTON, self._on_apply)
        self.table.Bind(dv.EVT_DATAVIEW_ITEM_VALUE_CHANGED, self._on_table_value_changed)
        self.Bind(wx.EVT_CLOSE, self._on_close)

        self.btn_apply.Enable(bool(self.translations))
        self._update_mode_label()

    # ------------------------------------------------------------------
    def _populate_table(self) -> None:
        self.table.DeleteAllItems()
        self._row_by_id = {}
        for row_index, bill in enumerate(self.bills):
            name_urdu, father_urdu = self.translations.get(bill.id, ("", ""))
            self.table.AppendItem([
                bill.mouza or "",
                bill.name or "",
                name_urdu,
                bill.father or "",
                father_urdu,
            ])
            self._row_by_id[bill.id] = row_index

    def _update_mode_label(self) -> None:
        if self.settings.mode == "online":
            host = urllib.parse.urlparse(self.settings.url_template).netloc or self.settings.url_template
            self.mode_label.SetLabel(f"Mode: Online API ({host})")
        else:
            self.mode_label.SetLabel("Mode: Offline (built-in dictionary + transliteration)")

    def _selected_bills(self) -> list[Bill]:
        rows = sorted(self.table.ItemToRow(item) for item in self.table.GetSelections())
        return [self.bills[row] for row in rows if 0 <= row < len(self.bills)]

    # ------------------------------------------------------------------
    def _on_settings(self, event: wx.CommandEvent) -> None:
        dialog = TranslationSettingsDialog(self, self.settings)
        try:
            if dialog.ShowModal() == wx.ID_OK:
                self.settings = dialog.get_settings()
                save_translation_settings(self.settings)
                self._update_mode_label()
        finally:
            dialog.Destroy()

    def _start_translation(self, targets: list[Bill]) -> None:
        if self._translating:
            return
        if not targets:
            wx.MessageBox("Select one or more bills first.", "Translate", wx.OK | wx.ICON_INFORMATION, parent=self)
            return
        if self.settings.mode == "online":
            host = urllib.parse.urlparse(self.settings.url_template).netloc or self.settings.url_template
            answer = wx.MessageBox(
                f"{len(targets):,} bill(s) will be sent to:\n{host}\n\nContinue with online translation?",
                "Online Translation",
                wx.YES_NO | wx.ICON_WARNING,
                parent=self,
            )
            if answer != wx.YES:
                return

        self._translating = True
        self._cancel.clear()
        self.btn_selected.Enable(False)
        self.btn_all.Enable(False)
        self.btn_apply.Enable(False)
        self.btn_settings.Enable(False)
        self.gauge.Show()
        self.gauge.SetValue(0)
        self.status.SetLabel(f"Translating {len(targets):,} bill(s)...")
        self.Layout()

        worker = threading.Thread(
            target=self._translation_worker,
            args=(targets, self.settings),
            daemon=True,
        )
        worker.start()

    def _translation_worker(self, targets: list[Bill], settings: TranslationSettings) -> None:
        translator = make_translator(settings)
        results: dict[str, tuple[str, str]] = {}
        errors: list[str] = []
        for index, bill in enumerate(targets, start=1):
            if self._cancel.is_set():
                break
            try:
                name_urdu = translator.translate(bill.name or "")
                father_urdu = translator.translate(bill.father or "")
                results[bill.id] = (name_urdu, father_urdu)
            except Exception as exc:
                errors.append(f"{bill.name}: {exc}")
                break
            wx.CallAfter(self._on_progress, index, len(targets))
        wx.CallAfter(self._on_translation_done, results, errors)

    def _on_progress(self, current: int, total: int) -> None:
        if not self._alive:
            return
        self.gauge.SetValue(int((current / total) * 100) if total else 0)
        self.status.SetLabel(f"Translated {current:,} / {total:,}")

    def _on_translation_done(self, results: dict[str, tuple[str, str]], errors: list[str]) -> None:
        if not self._alive:
            return
        self._translating = False
        self.btn_selected.Enable(True)
        self.btn_all.Enable(True)
        self.btn_settings.Enable(True)
        self.gauge.Hide()
        self.Layout()

        for bill_id, (name_urdu, father_urdu) in results.items():
            self.translations[bill_id] = (name_urdu, father_urdu)
            row = self._row_by_id.get(bill_id)
            if row is not None:
                self.table.SetTextValue(name_urdu, row, 2)
                self.table.SetTextValue(father_urdu, row, 4)

        self.btn_apply.Enable(bool(self.translations))
        if errors:
            self.status.SetLabel("Finished with errors.")
            wx.MessageBox(
                "Translation stopped:\n\n" + "\n".join(errors[:6]),
                "Translation Error",
                wx.OK | wx.ICON_WARNING,
                parent=self,
            )
        else:
            self.status.SetLabel(f"Translated {len(results):,} bill(s). Review and apply.")

    def _on_table_value_changed(self, event: dv.DataViewEvent) -> None:
        row = self.table.ItemToRow(event.GetItem())
        column = event.GetColumn()
        if row == wx.NOT_FOUND or not (0 <= row < len(self.bills)):
            return
        if column not in (2, 4):
            return
        bill = self.bills[row]
        current = self.translations.get(bill.id, ("", ""))
        if column == 2:
            self.translations[bill.id] = (self.table.GetTextValue(row, 2), current[1])
        else:
            self.translations[bill.id] = (current[0], self.table.GetTextValue(row, 4))
        self.btn_apply.Enable(True)

    def _on_apply(self, event: wx.CommandEvent) -> None:
        applied: list[Bill] = []
        for bill in self.bills:
            if bill.id not in self.translations:
                continue
            name_urdu, father_urdu = self.translations[bill.id]
            bill.name_urdu = name_urdu
            bill.father_urdu = father_urdu
            applied.append(bill)
        if not applied:
            wx.MessageBox("There are no Urdu names to apply.", "Apply", wx.OK | wx.ICON_INFORMATION, parent=self)
            return
        self.repo.upsert_many(applied)
        self.status.SetLabel(f"Saved {len(applied):,} Urdu name(s) to database.")
        wx.MessageBox(
            f"{len(applied):,} bill(s) saved with Urdu names in the local database.",
            "Saved",
            wx.OK | wx.ICON_INFORMATION,
            parent=self,
        )

    def _on_close(self, event: wx.CloseEvent) -> None:
        self._alive = False
        self._cancel.set()
        event.Skip()
