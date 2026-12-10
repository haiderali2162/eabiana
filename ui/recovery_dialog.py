"""Recovery calculator.

Collects the bills of a Mouza (optionally filtered by year and crop season),
lets the user mark bills as collected (PAID) or pending (UNPAID), shows the
recovered / pending amounts and can save the calculation in SQLite.
"""

from __future__ import annotations

from datetime import datetime

import wx
import wx.dataview as dv

from core.excel_export import export_bills_to_excel
from core.models import Bill
from core.numbers import to_float
from core.paths import exports_dir
from core.storage import BillRepository
from ui.progress import run_with_progress


_STATUS_OPTIONS = [("All statuses", None), ("Pending (UNPAID)", "UNPAID"), ("Collected (PAID)", "PAID")]


class RecoveryDialog(wx.Dialog):
    def __init__(self, parent: wx.Window, repository: BillRepository):
        super().__init__(
            parent,
            title="Recovery Calculator",
            size=(1200, 800),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.repo = repository
        self.bills: list[Bill] = self.repo.load_all()
        self.view_bills: list[Bill] = []
        self._mouza_values: list[str | None] = [None]
        self._year_values: list[str | None] = [None]
        self._season_values: list[str | None] = [None]

        root = wx.BoxSizer(wx.VERTICAL)
        self.notebook = wx.Notebook(self)
        self.recovery_page = wx.Panel(self.notebook)
        self.snapshots_page = wx.Panel(self.notebook)
        self.notebook.AddPage(self.recovery_page, "Recovery")
        self.notebook.AddPage(self.snapshots_page, "Saved Calculations")
        root.Add(self.notebook, 1, wx.EXPAND | wx.ALL, 6)

        self._build_recovery_page()
        self._build_snapshots_page()

        close_row = wx.BoxSizer(wx.HORIZONTAL)
        close_row.AddStretchSpacer()
        close_row.Add(wx.Button(self, id=wx.ID_CANCEL, label="Close"), 0)
        root.Add(close_row, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
        self.SetSizer(root)
        self.CentreOnParent()

        self._refresh_filter_choices()
        self._apply_filters()
        self._refresh_snapshots()

    # ------------------------------------------------------------------
    # Recovery tab
    # ------------------------------------------------------------------
    def _build_recovery_page(self) -> None:
        page = self.recovery_page
        root = wx.BoxSizer(wx.VERTICAL)

        filters = wx.BoxSizer(wx.HORIZONTAL)
        filters.Add(wx.StaticText(page, label="Mouza:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        self.mouza_choice = wx.Choice(page)
        self.mouza_choice.SetMinSize((200, -1))
        filters.Add(self.mouza_choice, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 12)
        filters.Add(wx.StaticText(page, label="Year:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        self.year_choice = wx.Choice(page)
        self.year_choice.SetMinSize((100, -1))
        filters.Add(self.year_choice, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 12)
        filters.Add(wx.StaticText(page, label="Crop Season:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        self.season_choice = wx.Choice(page)
        self.season_choice.SetMinSize((130, -1))
        filters.Add(self.season_choice, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 12)
        filters.Add(wx.StaticText(page, label="Status:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        self.status_choice = wx.Choice(page, choices=[label for label, _ in _STATUS_OPTIONS])
        self.status_choice.SetSelection(0)
        filters.Add(self.status_choice, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 12)
        filters.Add(wx.StaticText(page, label="Min Amount:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        self.min_amount_ctrl = wx.TextCtrl(page, size=(90, -1))
        filters.Add(self.min_amount_ctrl, 0, wx.ALIGN_CENTER_VERTICAL)
        root.Add(filters, 0, wx.EXPAND | wx.ALL, 8)

        summary_box = wx.StaticBox(page, label="Recovery Summary (current Mouza / Year / Season scope)")
        summary = wx.StaticBoxSizer(summary_box, wx.VERTICAL)
        grid = wx.FlexGridSizer(cols=3, vgap=6, hgap=24)
        self.summary_labels: dict[str, wx.StaticText] = {}
        for key, caption in (
            ("total", "Total bills:"),
            ("total_amount", "Total amount:"),
            ("recovered", "Recovered (collected):"),
            ("recovered_amount", "Recovered amount:"),
            ("pending", "Pending (unpaid):"),
            ("pending_amount", "Pending amount:"),
        ):
            cell = wx.BoxSizer(wx.HORIZONTAL)
            cell.Add(wx.StaticText(summary_box, label=caption), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
            value = wx.StaticText(summary_box, label="0")
            font = value.GetFont()
            font.MakeBold()
            value.SetFont(font)
            cell.Add(value, 1, wx.ALIGN_CENTER_VERTICAL)
            self.summary_labels[key] = value
            grid.Add(cell, 1, wx.EXPAND)
        summary.Add(grid, 1, wx.EXPAND | wx.ALL, 8)
        root.Add(summary, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

        self.table = dv.DataViewListCtrl(page, style=dv.DV_ROW_LINES | dv.DV_VERT_RULES | dv.DV_MULTIPLE)
        for label, width in (
            ("Mouza", 150), ("Consumer Name", 190), ("Father Name", 170),
            ("PSID", 160), ("Khata", 90), ("Amount", 100),
            ("Status", 90), ("Year", 70), ("Season", 80),
        ):
            self.table.AppendTextColumn(label, width=width)
        root.Add(self.table, 1, wx.EXPAND | wx.ALL, 8)

        actions = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_mark_paid = wx.Button(page, label="✅ Mark Selected Collected (Paid)")
        self.btn_mark_unpaid = wx.Button(page, label="⏳ Mark Selected Pending (Unpaid)")
        self.btn_save_snapshot = wx.Button(page, label="💾 Save Calculation")
        self.btn_export = wx.Button(page, label="📥 Export Excel")
        actions.Add(self.btn_mark_paid, 0, wx.RIGHT, 6)
        actions.Add(self.btn_mark_unpaid, 0, wx.RIGHT, 6)
        actions.Add(self.btn_save_snapshot, 0, wx.RIGHT, 6)
        actions.Add(self.btn_export, 0, wx.RIGHT, 6)
        root.Add(actions, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        page.SetSizer(root)

        self.mouza_choice.Bind(wx.EVT_CHOICE, self._on_filter_changed)
        self.year_choice.Bind(wx.EVT_CHOICE, self._on_filter_changed)
        self.season_choice.Bind(wx.EVT_CHOICE, self._on_filter_changed)
        self.status_choice.Bind(wx.EVT_CHOICE, self._on_filter_changed)
        self.min_amount_ctrl.Bind(wx.EVT_TEXT, self._on_filter_changed)
        self.btn_mark_paid.Bind(wx.EVT_BUTTON, lambda e: self._mark_selected("PAID"))
        self.btn_mark_unpaid.Bind(wx.EVT_BUTTON, lambda e: self._mark_selected("UNPAID"))
        self.btn_save_snapshot.Bind(wx.EVT_BUTTON, self._on_save_snapshot)
        self.btn_export.Bind(wx.EVT_BUTTON, self._on_export_excel)

    # ------------------------------------------------------------------
    # Snapshots tab
    # ------------------------------------------------------------------
    def _build_snapshots_page(self) -> None:
        page = self.snapshots_page
        root = wx.BoxSizer(wx.VERTICAL)
        info = wx.StaticText(
            page,
            label="Saved recovery calculations. Bills themselves are already stored in the local database.",
        )
        root.Add(info, 0, wx.ALL, 8)

        self.snapshot_table = dv.DataViewListCtrl(page, style=dv.DV_ROW_LINES | dv.DV_VERT_RULES)
        for label, width in (
            ("Date", 160), ("Mouza", 160), ("Year", 70), ("Season", 80),
            ("Recovered Amount", 130), ("Pending Amount", 130),
            ("Recovered Bills", 100), ("Pending Bills", 100),
        ):
            self.snapshot_table.AppendTextColumn(label, width=width)
        root.Add(self.snapshot_table, 1, wx.EXPAND | wx.ALL, 8)

        self.btn_refresh_snapshots = wx.Button(page, label="🔄 Refresh")
        root.Add(self.btn_refresh_snapshots, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
        page.SetSizer(root)
        self.btn_refresh_snapshots.Bind(wx.EVT_BUTTON, lambda e: self._refresh_snapshots())

    # ------------------------------------------------------------------
    # Filters
    # ------------------------------------------------------------------
    def _refresh_filter_choices(self) -> None:
        mouzas = sorted({b.mouza for b in self.bills if b.mouza}, key=str.lower)
        years = sorted({b.year for b in self.bills if b.year})
        seasons = sorted({b.season for b in self.bills if b.season})

        self._mouza_values = [None] + mouzas
        self._year_values = [None] + years
        self._season_values = [None] + seasons

        self.mouza_choice.Set(["All Mouzas"] + mouzas)
        self.year_choice.Set(["All Years"] + years)
        self.season_choice.Set(["All Seasons"] + seasons)
        self.mouza_choice.SetSelection(0)
        self.year_choice.SetSelection(0)
        self.season_choice.SetSelection(0)

    def _selected_value(self, choice: wx.Choice, values: list[str | None]) -> str | None:
        index = choice.GetSelection()
        return values[index] if 0 <= index < len(values) else None

    def _scope_bills(self) -> list[Bill]:
        mouza = self._selected_value(self.mouza_choice, self._mouza_values)
        year = self._selected_value(self.year_choice, self._year_values)
        season = self._selected_value(self.season_choice, self._season_values)
        minimum = self._min_amount()
        return [
            b for b in self.bills
            if (mouza is None or (b.mouza or "N/A") == mouza)
            and (year is None or b.year == year)
            and (season is None or b.season == season)
            and (minimum is None or to_float(b.amount) >= minimum)
        ]

    def _min_amount(self) -> float | None:
        text = self.min_amount_ctrl.GetValue().strip().replace(",", "")
        if not text:
            return None
        try:
            return max(0.0, float(text))
        except ValueError:
            return None

    def _on_filter_changed(self, event: wx.CommandEvent) -> None:
        self._apply_filters()

    def _apply_filters(self) -> None:
        scope = self._scope_bills()
        status_index = self.status_choice.GetSelection()
        status = _STATUS_OPTIONS[status_index][1] if 0 <= status_index < len(_STATUS_OPTIONS) else None
        self.view_bills = [b for b in scope if status is None or (b.status or "UNPAID").upper() == status]

        self.table.Freeze()
        try:
            self.table.DeleteAllItems()
            for bill in self.view_bills:
                self.table.AppendItem([
                    bill.mouza or "", bill.name or "", bill.father or "",
                    bill.psid or "", bill.khata or "", bill.amount or "0",
                    bill.status or "UNPAID", bill.year or "", bill.season or "",
                ])
        finally:
            self.table.Thaw()

        recovered = [b for b in scope if (b.status or "UNPAID").upper() == "PAID"]
        pending = [b for b in scope if (b.status or "UNPAID").upper() != "PAID"]
        self.summary_labels["total"].SetLabel(f"{len(scope):,}")
        self.summary_labels["total_amount"].SetLabel(f"PKR {sum(to_float(b.amount) for b in scope):,.0f}")
        self.summary_labels["recovered"].SetLabel(f"{len(recovered):,}")
        self.summary_labels["recovered_amount"].SetLabel(f"PKR {sum(to_float(b.amount) for b in recovered):,.0f}")
        self.summary_labels["pending"].SetLabel(f"{len(pending):,}")
        self.summary_labels["pending_amount"].SetLabel(f"PKR {sum(to_float(b.amount) for b in pending):,.0f}")

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def _selected_bills(self) -> list[Bill]:
        selected_rows = [self.table.ItemToRow(item) for item in self.table.GetSelections()]
        return [self.view_bills[row] for row in selected_rows if 0 <= row < len(self.view_bills)]

    def _mark_selected(self, status: str) -> None:
        selected = self._selected_bills()
        if not selected:
            wx.MessageBox("Select one or more bill rows first.", "Recovery", wx.OK | wx.ICON_INFORMATION, parent=self)
            return
        self.repo.set_status_many([b.id for b in selected], status)
        for bill in selected:
            bill.status = status
        self.status_choice.SetSelection(0)
        self._apply_filters()

    def _scope_text(self) -> tuple[str, str, str]:
        mouza = self._selected_value(self.mouza_choice, self._mouza_values) or "All Mouzas"
        year = self._selected_value(self.year_choice, self._year_values) or ""
        season = self._selected_value(self.season_choice, self._season_values) or ""
        return mouza, year, season

    def _on_save_snapshot(self, event: wx.CommandEvent) -> None:
        scope = self._scope_bills()
        if not scope:
            wx.MessageBox("There are no bills in this scope.", "Recovery", wx.OK | wx.ICON_INFORMATION, parent=self)
            return
        mouza, year, season = self._scope_text()
        recovered = [b for b in scope if (b.status or "UNPAID").upper() == "PAID"]
        pending = [b for b in scope if (b.status or "UNPAID").upper() != "PAID"]
        snapshot = self.repo.save_recovery_snapshot(
            mouza=mouza,
            year=year,
            season=season,
            recovered_amount=sum(to_float(b.amount) for b in recovered),
            pending_amount=sum(to_float(b.amount) for b in pending),
            recovered_count=len(recovered),
            pending_count=len(pending),
        )
        self._refresh_snapshots()
        wx.MessageBox(
            f"Calculation saved.\n\nMouza: {snapshot.mouza}\nYear: {snapshot.year or 'All'}\n"
            f"Season: {snapshot.season or 'All'}\nRecovered: PKR {snapshot.recovered_amount:,.0f}\n"
            f"Pending: PKR {snapshot.pending_amount:,.0f}",
            "Saved",
            wx.OK | wx.ICON_INFORMATION,
            parent=self,
        )

    def _on_export_excel(self, event: wx.CommandEvent) -> None:
        scope = self._scope_bills()
        if not scope:
            wx.MessageBox("There are no bills in this scope.", "Export Excel", wx.OK | wx.ICON_INFORMATION, parent=self)
            return
        mouza, year, season = self._scope_text()
        name = f"Recovery_{mouza}_{year or 'All'}_{season or 'All'}_{datetime.now():%Y%m%d_%H%M%S}.xlsx".replace(" ", "_")
        with wx.FileDialog(
            self,
            "Export recovery bills to Excel",
            defaultDir=str(exports_dir()),
            defaultFile=name,
            wildcard="Excel Workbook (*.xlsx)|*.xlsx",
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
        ) as dialog:
            if dialog.ShowModal() != wx.ID_OK:
                return
            path = dialog.GetPath()

        selected = list(scope)

        def task(progress):
            return export_bills_to_excel(
                selected, path, sheet_name=mouza,
                include_area=True, include_status=True, progress=progress,
            )

        def done(result, error):
            if error is not None:
                wx.MessageBox(f"Excel export failed:\n{error}", "Export Error", wx.OK | wx.ICON_ERROR, parent=self)
                return
            wx.MessageBox(f"Excel file saved:\n{path}", "Export Complete", wx.OK | wx.ICON_INFORMATION, parent=self)

        run_with_progress(self, "Exporting Excel", "Writing recovery bills to Excel...", task, done)

    def _refresh_snapshots(self) -> None:
        snapshots = self.repo.load_recovery_snapshots()
        self.snapshot_table.DeleteAllItems()
        for snapshot in snapshots:
            created = snapshot.created_at[:19].replace("T", " ") if snapshot.created_at else ""
            self.snapshot_table.AppendItem([
                created,
                snapshot.mouza or "All Mouzas",
                snapshot.year or "All",
                snapshot.season or "All",
                f"{snapshot.recovered_amount:,.0f}",
                f"{snapshot.pending_amount:,.0f}",
                f"{snapshot.recovered_count:,}",
                f"{snapshot.pending_count:,}",
            ])
