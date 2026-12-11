"""Main wxPython window for the offline Abiana extractor."""

from __future__ import annotations

import os
import tempfile
import threading
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import wx
import wx.dataview as dv

from core.excel_export import export_bills_to_excel
from core.bill_pdf import export_bills_pdf
from core.models import Bill, utc_now_iso
from core.numbers import area_to_marlas, to_float
from core.paths import exports_dir
from core.pdf_extractor import PdfExtractionService
from core.settings import load_settings, save_settings
from core.storage import BillRepository
from core.version import APP_TITLE, APP_VERSION
from ui.bill_dialog import BillDialog
from ui.columns_dialog import ColumnsDialog
from ui.mouza_dialog import MouzaDialog
from ui.manual_dialog import ManualDialog
from ui.pdf_preview_dialog import PdfPreviewDialog
from ui.progress import run_with_progress
from ui.recovery_dialog import RecoveryDialog
from ui.remission_dialog import RemissionDialog
from ui.scroll_guard import install_scroll_guard
from ui.translation_dialog import TranslationDialog


@dataclass(frozen=True)
class ColumnSpec:
    """One dashboard column and the bill field it displays."""

    key: str
    label: str
    width: int
    editable: bool = True


_COLUMNS: tuple[ColumnSpec, ...] = (
    ColumnSpec("__sr__", "SR", 50, editable=False),
    ColumnSpec("mouza", "Mouza Name", 150),
    ColumnSpec("name", "Consumer Name", 190),
    ColumnSpec("name_urdu", "Consumer Name (Urdu)", 190),
    ColumnSpec("father", "Father Name", 190),
    ColumnSpec("father_urdu", "Father Name (Urdu)", 190),
    ColumnSpec("psid", "PSID Number", 170),
    ColumnSpec("khata", "Khata No", 90),
    ColumnSpec("amount", "Within Due", 110),
    ColumnSpec("late", "After Due", 110),
    ColumnSpec("area", "Area", 120),
    ColumnSpec("status", "Status", 90, editable=False),
)

_URDU_KEYS = {"name_urdu", "father_urdu"}
_HIDEABLE_COLUMNS: tuple[ColumnSpec, ...] = tuple(
    spec for spec in _COLUMNS if spec.key not in _URDU_KEYS and spec.key != "__sr__"
)


class MainFrame(wx.Frame):
    def __init__(self, repository: BillRepository | None = None):
        super().__init__(None, title=APP_TITLE, size=(1320, 820))
        self.SetMinSize((1080, 660))

        self.repo = repository or BillRepository()
        self.bills: list[Bill] = self.repo.load_all()
        self.view_bills: list[Bill] = []
        self._mouza_values: list[str | None] = [None]
        self._selected_mouza: str | None = None
        self._sort_field: str | None = None
        self._sort_asc = True
        self._processing = False
        self._cancel = threading.Event()
        self._closed = False
        self._last_pdf_dir = str(Path.home())
        self._active_fields: list[ColumnSpec] = []
        self._show_urdu = True
        self._hidden_columns: set[str] = set()
        self._load_dashboard_settings()

        self._build_ui()
        self._bind_events()
        self._refresh_all()
        self.Centre()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        self._build_menu()

        panel = wx.Panel(self)
        root = wx.BoxSizer(wx.VERTICAL)

        toolbar = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_open = wx.Button(panel, label="📂 Open PDFs")
        self.btn_export = wx.Button(panel, label="📥 Export Excel")
        self.btn_clear = wx.Button(panel, label="🗑 Clear All")
        toolbar.Add(self.btn_open, 0, wx.RIGHT, 6)
        toolbar.Add(self.btn_export, 0, wx.RIGHT, 6)
        toolbar.Add(self.btn_clear, 0, wx.RIGHT, 18)

        toolbar.Add(wx.StaticText(panel, label="Search:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        self.search_ctrl = wx.TextCtrl(panel, style=wx.TE_PROCESS_ENTER)
        self.search_ctrl.SetMinSize((230, -1))
        toolbar.Add(self.search_ctrl, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 10)

        toolbar.Add(wx.StaticText(panel, label="Min Amt:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        self.min_amount_ctrl = wx.TextCtrl(panel, size=(90, -1))
        self.min_amount_ctrl.SetHint("e.g. 500")
        toolbar.Add(self.min_amount_ctrl, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 14)

        toolbar.Add(wx.StaticText(panel, label="Mouza:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        self.mouza_choice = wx.Choice(panel)
        self.mouza_choice.SetMinSize((240, -1))
        toolbar.Add(self.mouza_choice, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.btn_delete_mouza = wx.Button(panel, label="Delete Mouza")
        toolbar.Add(self.btn_delete_mouza, 0, wx.ALIGN_CENTER_VERTICAL)
        root.Add(toolbar, 0, wx.EXPAND | wx.ALL, 8)

        stats_box = wx.StaticBox(panel, label="Live Dashboard")
        stats = wx.StaticBoxSizer(stats_box, wx.HORIZONTAL)
        self.stat_total = self._add_stat(stats, stats_box, "Total Bills", "0")
        self.stat_dupes = self._add_stat(stats, stats_box, "Duplicate PSIDs", "0")
        self.stat_amount = self._add_stat(stats, stats_box, "Total Collection (Within Due)", "PKR 0")
        root.Add(stats, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

        view_bar = wx.BoxSizer(wx.HORIZONTAL)
        view_bar.Add(wx.StaticText(panel, label="Table View:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.btn_urdu = wx.ToggleButton(panel, label="Urdu Names")
        self.btn_urdu.SetValue(self._show_urdu)
        self.btn_urdu.SetToolTip("Show or hide the Urdu name columns on the dashboard.")
        view_bar.Add(self.btn_urdu, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.btn_columns = wx.Button(panel, label="⚙ Hide/Show Columns...")
        self.btn_columns.SetToolTip("Choose which dashboard columns are visible.")
        view_bar.Add(self.btn_columns, 0, wx.ALIGN_CENTER_VERTICAL)
        root.Add(view_bar, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 8)

        self.table = dv.DataViewListCtrl(
            panel,
            style=dv.DV_ROW_LINES | dv.DV_VERT_RULES | dv.DV_MULTIPLE,
        )
        self._build_table_columns()
        root.Add(self.table, 1, wx.EXPAND | wx.ALL, 8)

        actions = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_view = wx.Button(panel, label="📄 View / Print Bill")
        self.btn_delete = wx.Button(panel, label="❌ Delete Selected")
        self.btn_bills_pdf = wx.Button(panel, label="🖨 Bills PDF")
        self.btn_remission = wx.Button(panel, label="🧮 Remission Calculator")
        self.btn_recovery = wx.Button(panel, label="💰 Recovery Calculator")
        self.btn_dedupe = wx.Button(panel, label="Remove Duplicate PSIDs")
        actions.Add(self.btn_view, 0, wx.RIGHT, 6)
        actions.Add(self.btn_delete, 0, wx.RIGHT, 6)
        actions.Add(self.btn_bills_pdf, 0, wx.RIGHT, 6)
        actions.Add(self.btn_remission, 0, wx.RIGHT, 6)
        actions.Add(self.btn_recovery, 0, wx.RIGHT, 6)
        actions.Add(self.btn_dedupe, 0, wx.RIGHT, 6)
        actions.AddStretchSpacer()
        self.count_label = wx.StaticText(panel, label="Showing 0 of 0 bills")
        actions.Add(self.count_label, 0, wx.ALIGN_CENTER_VERTICAL)
        root.Add(actions, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

        bottom = wx.BoxSizer(wx.HORIZONTAL)
        self.status_text = wx.StaticText(panel, label="Ready")
        bottom.Add(self.status_text, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 10)
        self.gauge = wx.Gauge(panel, range=100)
        self.gauge.Hide()
        bottom.Add(self.gauge, 1, wx.ALIGN_CENTER_VERTICAL)
        root.Add(bottom, 0, wx.EXPAND | wx.ALL, 8)

        panel.SetSizer(root)

    def _build_menu(self) -> None:
        file_menu = wx.Menu()
        self.menu_open = file_menu.Append(wx.ID_OPEN, "&Open PDFs...\tCtrl+O")
        self.menu_export = file_menu.Append(wx.ID_SAVEAS, "&Export Excel...\tCtrl+E")
        self.menu_bills_pdf = file_menu.Append(wx.ID_ANY, "Export Bills PDF...")
        file_menu.AppendSeparator()
        menu_exit = file_menu.Append(wx.ID_EXIT, "E&xit")

        edit_menu = wx.Menu()
        self.menu_delete = edit_menu.Append(wx.ID_DELETE, "&Delete Selected\tDel")
        self.menu_clear = edit_menu.Append(wx.ID_CLEAR, "Clear &All")

        tools_menu = wx.Menu()
        self.menu_preview_pdf = tools_menu.Append(wx.ID_ANY, "Preview PDF...")
        tools_menu.AppendSeparator()
        self.menu_remission = tools_menu.Append(wx.ID_ANY, "Remission Calculator...")
        self.menu_recovery = tools_menu.Append(wx.ID_ANY, "Recovery Calculator...")
        self.menu_translate = tools_menu.Append(wx.ID_ANY, "Translate Names to Urdu...")

        help_menu = wx.Menu()
        self.menu_manual = help_menu.Append(wx.ID_ANY, "User &Guide\tF1")
        help_menu.AppendSeparator()
        self.menu_about = help_menu.Append(wx.ID_ABOUT, "&About")

        menu_bar = wx.MenuBar()
        menu_bar.Append(file_menu, "&File")
        menu_bar.Append(edit_menu, "&Edit")
        menu_bar.Append(tools_menu, "&Tools")
        menu_bar.Append(help_menu, "&Help")
        self.SetMenuBar(menu_bar)

    def _add_stat(self, sizer: wx.Sizer, parent: wx.Window, title: str, initial: str) -> wx.StaticText:
        box = wx.BoxSizer(wx.VERTICAL)
        title_lbl = wx.StaticText(parent, label=title)
        value_lbl = wx.StaticText(parent, label=initial)
        font = value_lbl.GetFont()
        font.MakeBold()
        font.SetPointSize(font.GetPointSize() + 4)
        value_lbl.SetFont(font)
        box.Add(title_lbl, 0)
        box.Add(value_lbl, 0, wx.TOP, 2)
        sizer.Add(box, 0, wx.ALL, 14)
        return value_lbl

    # ------------------------------------------------------------------
    # Events
    # ------------------------------------------------------------------
    def _bind_events(self) -> None:
        self.Bind(wx.EVT_MENU, self._on_open, self.menu_open)
        self.Bind(wx.EVT_MENU, self._on_export, self.menu_export)
        self.Bind(wx.EVT_MENU, self._on_export_bills_pdf, self.menu_bills_pdf)
        self.Bind(wx.EVT_MENU, lambda e: self.Close(), id=wx.ID_EXIT)
        self.Bind(wx.EVT_MENU, self._on_delete_selected, self.menu_delete)
        self.Bind(wx.EVT_MENU, self._on_clear_all, self.menu_clear)
        self.Bind(wx.EVT_MENU, self._on_remission, self.menu_remission)
        self.Bind(wx.EVT_MENU, self._on_recovery, self.menu_recovery)
        self.Bind(wx.EVT_MENU, self._on_preview_pdf, self.menu_preview_pdf)
        self.Bind(wx.EVT_MENU, self._on_translate_names, self.menu_translate)
        self.Bind(wx.EVT_MENU, self._on_manual, self.menu_manual)
        self.Bind(wx.EVT_MENU, self._on_about, self.menu_about)

        self.btn_open.Bind(wx.EVT_BUTTON, self._on_open)
        self.btn_export.Bind(wx.EVT_BUTTON, self._on_export)
        self.btn_clear.Bind(wx.EVT_BUTTON, self._on_clear_all)
        self.btn_delete_mouza.Bind(wx.EVT_BUTTON, self._on_delete_mouza)
        self.btn_view.Bind(wx.EVT_BUTTON, self._on_view_bill)
        self.btn_delete.Bind(wx.EVT_BUTTON, self._on_delete_selected)
        self.btn_bills_pdf.Bind(wx.EVT_BUTTON, self._on_export_bills_pdf)
        self.btn_remission.Bind(wx.EVT_BUTTON, self._on_remission)
        self.btn_recovery.Bind(wx.EVT_BUTTON, self._on_recovery)
        self.btn_dedupe.Bind(wx.EVT_BUTTON, self._on_remove_duplicates)
        self.btn_urdu.Bind(wx.EVT_TOGGLEBUTTON, self._on_toggle_urdu)
        self.btn_columns.Bind(wx.EVT_BUTTON, self._on_choose_columns)

        self.search_ctrl.Bind(wx.EVT_TEXT, lambda e: self._apply_filters())
        self.min_amount_ctrl.Bind(wx.EVT_TEXT, lambda e: self._apply_filters())
        self.mouza_choice.Bind(wx.EVT_CHOICE, self._on_mouza_changed)
        self.table.Bind(dv.EVT_DATAVIEW_ITEM_VALUE_CHANGED, self._on_value_changed)
        self.table.Bind(dv.EVT_DATAVIEW_COLUMN_HEADER_CLICK, self._on_header_click)
        self.table.Bind(dv.EVT_DATAVIEW_ITEM_CONTEXT_MENU, self._on_context_menu)
        install_scroll_guard(self.table)

        self.Bind(wx.EVT_CLOSE, self._on_close)

    # ------------------------------------------------------------------
    # Refresh / filtering
    # ------------------------------------------------------------------
    def _refresh_all(self) -> None:
        self._refresh_mouza_choices()
        self._apply_filters()

    def _refresh_mouza_choices(self) -> None:
        counts = Counter(b.mouza for b in self.bills if b.mouza)
        mouzas = sorted(counts, key=str.lower)
        self._mouza_values = [None] + mouzas
        if self._selected_mouza not in mouzas:
            self._selected_mouza = None

        labels = [f"All Mouzas ({len(self.bills):,})"]
        labels.extend(f"{m} ({counts[m]:,})" for m in mouzas)
        self.mouza_choice.Set(labels)
        self.mouza_choice.SetSelection(self._mouza_values.index(self._selected_mouza))

    def _on_mouza_changed(self, event: wx.CommandEvent) -> None:
        index = self.mouza_choice.GetSelection()
        self._selected_mouza = self._mouza_values[index] if 0 <= index < len(self._mouza_values) else None
        self._apply_filters()

    def _apply_filters(self) -> None:
        term = self.search_ctrl.GetValue().strip().lower()
        items = list(self.bills)

        if self._selected_mouza is not None:
            items = [b for b in items if b.mouza == self._selected_mouza]

        minimum = self._min_amount_filter()
        if minimum is not None:
            items = [b for b in items if to_float(b.amount) >= minimum]

        if term:
            def matches(bill: Bill) -> bool:
                haystack = (
                    bill.mouza, bill.name, bill.name_urdu, bill.father, bill.father_urdu,
                    bill.psid, bill.khata, bill.area, bill.amount, bill.late,
                )
                return any(term in str(value or "").lower() for value in haystack)

            items = [b for b in items if matches(b)]

        if self._sort_field:
            items.sort(key=self._sort_key, reverse=not self._sort_asc)
        else:
            items.sort(key=lambda b: (b.mouza.lower(), b.name.lower(), b.id))

        self.view_bills = items
        self._populate_table()
        self._update_stats()

    def _min_amount_filter(self) -> float | None:
        text = self.min_amount_ctrl.GetValue().strip().replace(",", "")
        if not text:
            return None
        try:
            return max(0.0, float(text))
        except ValueError:
            return None

    def _sort_key(self, bill: Bill):
        field = self._sort_field or ""
        if field in ("amount", "late", "khata"):
            return to_float(getattr(bill, field))
        if field == "area":
            return area_to_marlas(bill.area)
        return str(getattr(bill, field, "") or "").lower()

    # ------------------------------------------------------------------
    # Dashboard columns / settings
    # ------------------------------------------------------------------
    def _load_dashboard_settings(self) -> None:
        data = load_settings().get("dashboard")
        if not isinstance(data, dict):
            return
        hidden = data.get("hidden_columns")
        if isinstance(hidden, list):
            allowed = {spec.key for spec in _HIDEABLE_COLUMNS}
            self._hidden_columns = {str(key) for key in hidden if str(key) in allowed}
        self._show_urdu = bool(data.get("show_urdu", True))
        if len(self._hidden_columns) >= len(_HIDEABLE_COLUMNS):
            self._hidden_columns.clear()

    def _save_dashboard_settings(self) -> None:
        settings = load_settings()
        dashboard = settings.get("dashboard")
        if not isinstance(dashboard, dict):
            dashboard = {}
        dashboard["hidden_columns"] = sorted(self._hidden_columns)
        dashboard["show_urdu"] = bool(self._show_urdu)
        settings["dashboard"] = dashboard
        try:
            save_settings(settings)
        except Exception:
            pass

    def _visible_columns(self) -> list[ColumnSpec]:
        columns: list[ColumnSpec] = []
        for spec in _COLUMNS:
            if spec.key in _URDU_KEYS and not self._show_urdu:
                continue
            if spec.key in self._hidden_columns:
                continue
            columns.append(spec)
        return columns

    def _build_table_columns(self) -> None:
        self.table.Freeze()
        try:
            self.table.DeleteAllItems()
            self.table.ClearColumns()
            self._active_fields = self._visible_columns()
            for spec in self._active_fields:
                self.table.AppendTextColumn(
                    spec.label,
                    width=spec.width,
                    mode=dv.DATAVIEW_CELL_EDITABLE if spec.editable else dv.DATAVIEW_CELL_INERT,
                )
        finally:
            self.table.Thaw()

    def _rebuild_table(self) -> None:
        self._build_table_columns()
        self._populate_table()

    def _on_toggle_urdu(self, event: wx.CommandEvent) -> None:
        self._show_urdu = self.btn_urdu.GetValue()
        if self._show_urdu:
            self._hidden_columns -= _URDU_KEYS
        self._save_dashboard_settings()
        self._rebuild_table()
        self.status_text.SetLabel(
            "Urdu name columns shown." if self._show_urdu else "Urdu name columns hidden."
        )

    def _on_choose_columns(self, event: wx.CommandEvent) -> None:
        dialog = ColumnsDialog(
            self,
            [(spec.key, spec.label) for spec in _HIDEABLE_COLUMNS],
            self._hidden_columns,
        )
        try:
            if dialog.ShowModal() == wx.ID_OK:
                self._hidden_columns = dialog.hidden_columns()
                self._save_dashboard_settings()
                self._rebuild_table()
                self.status_text.SetLabel("Dashboard columns updated.")
        finally:
            dialog.Destroy()

    def _populate_table(self) -> None:
        self.table.Freeze()
        try:
            self.table.DeleteAllItems()
            for index, bill in enumerate(self.view_bills, start=1):
                values: list[str] = []
                for spec in self._active_fields:
                    if spec.key == "__sr__":
                        values.append(str(index))
                    elif spec.key == "status":
                        values.append(bill.status or "UNPAID")
                    elif spec.key in ("amount", "late"):
                        values.append(getattr(bill, spec.key) or "0")
                    else:
                        values.append(str(getattr(bill, spec.key, "") or ""))
                self.table.AppendItem(values)
        finally:
            self.table.Thaw()

    def _update_stats(self) -> None:
        total = len(self.view_bills)
        amount = sum(to_float(b.amount) for b in self.view_bills)
        recovered = sum(to_float(b.amount) for b in self.view_bills if (b.status or "").upper() == "PAID")
        seen: set[str] = set()
        duplicates = 0
        for bill in self.view_bills:
            key = bill.duplicated_psid_key()
            if not key:
                continue
            if key in seen:
                duplicates += 1
            else:
                seen.add(key)

        self.stat_total.SetLabel(f"{total:,}")
        self.stat_dupes.SetLabel(f"{duplicates:,}")
        self.stat_amount.SetLabel(f"PKR {amount:,.0f}")
        self.count_label.SetLabel(
            f"Showing {total:,} of {len(self.bills):,} bills  |  Recovered: PKR {recovered:,.0f}"
        )

    # ------------------------------------------------------------------
    # Table editing / sorting / context menu
    # ------------------------------------------------------------------
    def _on_value_changed(self, event: dv.DataViewEvent) -> None:
        item = event.GetItem()
        if not item.IsOk():
            return
        row = self.table.ItemToRow(item)
        column = event.GetColumn()
        if row == wx.NOT_FOUND or not (0 <= column < len(self._active_fields)):
            return
        spec = self._active_fields[column]
        if spec.key == "__sr__" or not spec.editable or row >= len(self.view_bills):
            return

        bill = self.view_bills[row]
        value = self.table.GetTextValue(row, column)
        setattr(bill, spec.key, value)
        bill.updated_at = utc_now_iso()
        self.repo.update_field(bill.id, spec.key, value)

        if spec.key == "mouza":
            wx.CallAfter(self._refresh_all)
        else:
            wx.CallAfter(self._update_stats)

    def _on_header_click(self, event: dv.DataViewEvent) -> None:
        column = event.GetColumn()
        if not (0 <= column < len(self._active_fields)):
            return
        field = self._active_fields[column].key
        if field == "__sr__":
            return
        if self._sort_field == field:
            self._sort_asc = not self._sort_asc
        else:
            self._sort_field = field
            self._sort_asc = True
        self._apply_filters()

    def _on_context_menu(self, event: dv.DataViewEvent) -> None:
        menu = wx.Menu()
        item_view = menu.Append(wx.ID_ANY, "View / Print Bill")
        item_delete = menu.Append(wx.ID_ANY, "Delete Selected")
        menu.Bind(wx.EVT_MENU, self._on_view_bill, item_view)
        menu.Bind(wx.EVT_MENU, self._on_delete_selected, item_delete)
        self.table.PopupMenu(menu, event.GetPosition())
        menu.Destroy()

    # ------------------------------------------------------------------
    # Open PDFs / extraction
    # ------------------------------------------------------------------
    def _on_open(self, event: wx.CommandEvent) -> None:
        if self._processing:
            return
        style = wx.FD_OPEN | wx.FD_MULTIPLE | wx.FD_FILE_MUST_EXIST
        with wx.FileDialog(
            self,
            "Select Abiana PDF file(s)",
            defaultDir=self._last_pdf_dir,
            wildcard="PDF files (*.pdf)|*.pdf",
            style=style,
        ) as dialog:
            if dialog.ShowModal() != wx.ID_OK:
                return
            paths = dialog.GetPaths()
            if paths:
                self._last_pdf_dir = str(Path(paths[0]).parent)

        if not paths:
            return

        mouza_dialog = MouzaDialog(self, paths)
        try:
            if mouza_dialog.ShowModal() != wx.ID_OK:
                return
            mouza_values = mouza_dialog.get_values()
            year = mouza_dialog.get_year()
            season = mouza_dialog.get_season()
        finally:
            mouza_dialog.Destroy()

        self._start_extraction(
            [(path, mouza_values[path]) for path in paths],
            year=year,
            season=season,
        )

    def _start_extraction(self, items: list[tuple[str, str]], year: str = "", season: str = "") -> None:
        if self._processing or not items:
            return
        self._processing = True
        self._cancel.clear()
        self._set_processing_ui(True)
        self.gauge.SetValue(0)
        self.status_text.SetLabel(f"Extracting {len(items)} PDF file(s)...")
        worker = threading.Thread(target=self._extraction_worker, args=(items, year, season), daemon=True)
        worker.start()

    def _extraction_worker(self, items: list[tuple[str, str]], year: str, season: str) -> None:
        service = PdfExtractionService()
        collected: list[Bill] = []
        errors: list[str] = []
        try:
            for file_index, (path, mouza) in enumerate(items):
                if self._cancel.is_set():
                    break
                file_name = Path(path).name

                def progress(page: int, total: int, fi: int = file_index, fn: str = file_name) -> None:
                    wx.CallAfter(self._on_progress, fi, len(items), fn, page, total)

                try:
                    collected.extend(service.process_pdf(path, mouza, year, season, progress))
                except Exception as exc:  # keep processing the remaining PDFs
                    errors.append(f"{file_name}: {exc}")
        finally:
            wx.CallAfter(self._on_extraction_finished, collected, errors)

    def _on_progress(self, file_index: int, file_count: int, file_name: str, page: int, total: int) -> None:
        if not self._processing:
            return
        ratio = (page / total) if total else 1.0
        overall = int(((file_index + ratio) / max(1, file_count)) * 100)
        self.gauge.SetValue(max(0, min(100, overall)))
        self.status_text.SetLabel(
            f"Extracting {file_name} - page {page:,}/{total:,} ({file_index + 1}/{file_count})"
        )

    def _on_extraction_finished(self, bills: list[Bill], errors: list[str]) -> None:
        self._processing = False
        self._set_processing_ui(False)
        self.gauge.SetValue(0)

        if bills:
            self.repo.upsert_many(bills)
            self.bills.extend(bills)
            mouzas = sorted({b.mouza for b in bills if b.mouza}, key=str.lower)
            if len(mouzas) == 1:
                self._selected_mouza = mouzas[0]
            self._refresh_all()
            self.status_text.SetLabel(
                f"Extracted {len(bills):,} bill(s) from {len(mouzas):,} Mouza(s)."
            )
        else:
            self.status_text.SetLabel("No bills were extracted.")

        if errors:
            wx.MessageBox(
                "Some PDF files could not be processed:\n\n" + "\n".join(errors[:12]),
                "Extraction Warning",
                wx.OK | wx.ICON_WARNING,
                parent=self,
            )

    def _set_processing_ui(self, processing: bool) -> None:
        for button in (
            self.btn_open, self.btn_export, self.btn_clear,
            self.btn_delete_mouza, self.btn_view, self.btn_delete,
            self.btn_bills_pdf, self.btn_remission, self.btn_recovery, self.btn_dedupe,
        ):
            button.Enable(not processing)
        self.search_ctrl.Enable(not processing)
        self.min_amount_ctrl.Enable(not processing)
        self.mouza_choice.Enable(not processing)
        self.table.Enable(not processing)
        self.gauge.Show(processing)
        self.Layout()

    # ------------------------------------------------------------------
    # Export / delete / view
    # ------------------------------------------------------------------
    def _on_export(self, event: wx.CommandEvent) -> None:
        if not self.view_bills:
            wx.MessageBox("There is no data to export.", "Export Excel", wx.OK | wx.ICON_INFORMATION, parent=self)
            return

        mouza = self._selected_mouza or "All_Mouzas"
        default_name = f"Abiana_{mouza}_{datetime.now():%Y%m%d_%H%M%S}.xlsx".replace(" ", "_")
        with wx.FileDialog(
            self,
            "Export bills to Excel",
            defaultDir=str(exports_dir()),
            defaultFile=default_name,
            wildcard="Excel Workbook (*.xlsx)|*.xlsx",
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
        ) as dialog:
            if dialog.ShowModal() != wx.ID_OK:
                return
            output_path = dialog.GetPath()

        def task(progress):
            return export_bills_to_excel(
                self.view_bills, output_path, sheet_name=mouza,
                include_area=True, progress=progress,
            )

        def done(saved, error):
            if error is not None:
                wx.MessageBox(f"Could not export Excel file:\n{error}", "Export Error", wx.OK | wx.ICON_ERROR, parent=self)
                return
            self.status_text.SetLabel(f"Excel saved: {saved}")
            wx.MessageBox(
                f"Excel file saved successfully with Mouza Name column:\n{saved}",
                "Export Complete",
                wx.OK | wx.ICON_INFORMATION,
                parent=self,
            )

        run_with_progress(self, "Exporting Excel", "Writing Excel file...", task, done)

    def _on_export_bills_pdf(self, event: wx.CommandEvent) -> None:
        selected_rows = sorted(self.table.ItemToRow(item) for item in self.table.GetSelections())
        bills = [self.view_bills[row] for row in selected_rows if 0 <= row < len(self.view_bills)]
        if not bills:
            bills = list(self.view_bills)
        if not bills:
            wx.MessageBox("There are no bills to export.", "Bills PDF", wx.OK | wx.ICON_INFORMATION, parent=self)
            return

        with wx.SingleChoiceDialog(
            self,
            "Choose the language for the bill PDF:",
            "Bills PDF",
            ["English", "Urdu"],
        ) as dialog:
            if dialog.ShowModal() != wx.ID_OK:
                return
            language = "en" if dialog.GetSelection() == 0 else "ur"

        fd, temp_name = tempfile.mkstemp(prefix="abiana_bills_", suffix=".pdf", dir=str(exports_dir()))
        os.close(fd)
        temp_path = Path(temp_name)
        temp_path.unlink(missing_ok=True)
        default_name = (
            f"Abiana_Bills_{'Urdu' if language == 'ur' else 'English'}_{datetime.now():%Y%m%d_%H%M%S}.pdf"
        )

        def task(progress):
            return export_bills_pdf(bills, temp_path, language=language, progress=progress)

        def done(result, error):
            if error is not None:
                wx.MessageBox(f"Bills PDF failed:\n{error}", "Export Error", wx.OK | wx.ICON_ERROR, parent=self)
                temp_path.unlink(missing_ok=True)
                return
            try:
                preview = PdfPreviewDialog(
                    self,
                    temp_path,
                    title="Bills PDF Preview",
                    allow_save=True,
                    default_save_name=default_name,
                )
                try:
                    preview.ShowModal()
                finally:
                    preview.Destroy()
            finally:
                temp_path.unlink(missing_ok=True)

        run_with_progress(self, "Generating Bills PDF", "Building bill slips...", task, done)

    def _selected_bill(self) -> Bill | None:
        row = self.table.GetSelectedRow()
        if row == wx.NOT_FOUND or row >= len(self.view_bills):
            return None
        return self.view_bills[row]

    def _on_view_bill(self, event: wx.CommandEvent) -> None:
        bill = self._selected_bill()
        if bill is None:
            wx.MessageBox("Select a bill row first.", "View Bill", wx.OK | wx.ICON_INFORMATION, parent=self)
            return
        dialog = BillDialog(self, bill)
        try:
            dialog.ShowModal()
        finally:
            dialog.Destroy()

    def _on_delete_selected(self, event: wx.CommandEvent) -> None:
        bill = self._selected_bill()
        if bill is None:
            wx.MessageBox("Select a bill row first.", "Delete Bill", wx.OK | wx.ICON_INFORMATION, parent=self)
            return
        if wx.MessageBox(
            f"Delete the selected bill?\n\n{bill.name} - {bill.psid}",
            "Confirm Delete",
            wx.YES_NO | wx.ICON_QUESTION,
            parent=self,
        ) != wx.YES:
            return
        self.repo.delete(bill.id)
        self.bills = [b for b in self.bills if b.id != bill.id]
        self._refresh_all()

    def _on_delete_mouza(self, event: wx.CommandEvent) -> None:
        mouza = self._selected_mouza
        if not mouza:
            wx.MessageBox("Select a specific Mouza in the filter first.", "Delete Mouza", wx.OK | wx.ICON_INFORMATION, parent=self)
            return
        count = sum(1 for b in self.bills if b.mouza == mouza)
        if wx.MessageBox(
            f"Delete all {count:,} record(s) of Mouza:\n{mouza}?",
            "Confirm Delete Mouza",
            wx.YES_NO | wx.ICON_WARNING,
            parent=self,
        ) != wx.YES:
            return
        self.repo.delete_by_mouza(mouza)
        self.bills = [b for b in self.bills if b.mouza != mouza]
        self._selected_mouza = None
        self._refresh_all()

    def _on_clear_all(self, event: wx.CommandEvent) -> None:
        if not self.bills:
            wx.MessageBox("There is no data to clear.", "Clear All", wx.OK | wx.ICON_INFORMATION, parent=self)
            return
        if wx.MessageBox(
            f"Delete ALL {len(self.bills):,} saved bills?\nThis cannot be undone.",
            "Confirm Clear All",
            wx.YES_NO | wx.ICON_WARNING,
            parent=self,
        ) != wx.YES:
            return
        self.repo.clear_all()
        self.bills = []
        self._selected_mouza = None
        self._refresh_all()
        self.status_text.SetLabel("All bills cleared.")

    def _on_remove_duplicates(self, event: wx.CommandEvent) -> None:
        seen: set[str] = set()
        keep: list[Bill] = []
        removed: list[Bill] = []
        for bill in self.bills:
            key = bill.duplicated_psid_key()
            if key and key in seen:
                removed.append(bill)
            else:
                keep.append(bill)
                if key:
                    seen.add(key)

        if not removed:
            wx.MessageBox("No duplicate PSIDs were found.", "Duplicates", wx.OK | wx.ICON_INFORMATION, parent=self)
            return
        if wx.MessageBox(
            f"Remove {len(removed):,} duplicate bill(s) and keep the first occurrence of each PSID?",
            "Remove Duplicates",
            wx.YES_NO | wx.ICON_QUESTION,
            parent=self,
        ) != wx.YES:
            return
        self.repo.delete_many([b.id for b in removed])
        self.bills = keep
        self._refresh_all()
        self.status_text.SetLabel(f"Removed {len(removed):,} duplicate bill(s).")

    def _on_remission(self, event: wx.CommandEvent) -> None:
        dialog = RemissionDialog(self, self.bills, self.repo)
        try:
            dialog.ShowModal()
        finally:
            dialog.Destroy()

    def _on_recovery(self, event: wx.CommandEvent) -> None:
        dialog = RecoveryDialog(self, self.repo)
        try:
            dialog.ShowModal()
        finally:
            dialog.Destroy()
        self.bills = self.repo.load_all()
        self._refresh_all()

    def _on_preview_pdf(self, event: wx.CommandEvent) -> None:
        with wx.FileDialog(
            self,
            "Open a PDF to preview",
            wildcard="PDF files (*.pdf)|*.pdf",
            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
        ) as dialog:
            if dialog.ShowModal() != wx.ID_OK:
                return
            path = dialog.GetPath()
        try:
            preview = PdfPreviewDialog(self, path, title=f"PDF Preview - {Path(path).name}")
        except Exception as exc:
            wx.MessageBox(f"Could not open PDF:\n{exc}", "PDF Preview", wx.OK | wx.ICON_ERROR, parent=self)
            return
        try:
            preview.ShowModal()
        finally:
            preview.Destroy()

    def _on_translate_names(self, event: wx.CommandEvent) -> None:
        dialog = TranslationDialog(self, self.view_bills, self.repo)
        try:
            dialog.ShowModal()
        finally:
            dialog.Destroy()
        self.bills = self.repo.load_all()
        self._refresh_all()

    def _on_about(self, event: wx.CommandEvent) -> None:
        wx.MessageBox(
            f"Abiana Pro - Offline Desktop Edition v{APP_VERSION}\n\n"
            "Punjab Abiana PDF extractor built with wxPython.\n"
            "All data stays on this computer. No login, no internet connection required.\n\n"
            "Developed by: Haider Ali\n"
            "E-Mail: haider.ali2162@yahoo.com | nhdeveloper1@gmail.com\n"
            "Phone: +92300-6593188",
            "About Abiana Pro",
            wx.OK | wx.ICON_INFORMATION,
            parent=self,
        )

    def _on_manual(self, event: wx.CommandEvent) -> None:
        dialog = ManualDialog(self)
        try:
            dialog.ShowModal()
        finally:
            dialog.Destroy()

    # ------------------------------------------------------------------
    # Close
    # ------------------------------------------------------------------
    def _on_close(self, event: wx.CloseEvent) -> None:
        if self._processing:
            answer = wx.MessageBox(
                "PDF extraction is still running. Close the application anyway?",
                "Extraction Running",
                wx.YES_NO | wx.ICON_QUESTION,
                parent=self,
            )
            if answer != wx.YES:
                event.Veto()
                return
            self._cancel.set()
        if not self._closed:
            self._closed = True
            try:
                self.repo.close()
            except Exception:
                pass
        event.Skip()
