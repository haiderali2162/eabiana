"""Portable SQLite persistence for extracted bills and recovery snapshots."""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Iterable

from core.models import Bill, RecoverySnapshot, SavedRemission, new_id, utc_now_iso
from core.paths import portable_data_dir


_EDITABLE_COLUMNS = {
    "psid", "khata", "name", "father", "amount", "late", "area",
    "mouza", "year", "season", "status", "pdf_path", "page_number",
    "reason", "name_urdu", "father_urdu",
}

_BILL_COLUMNS = (
    "id, psid, khata, name, father, amount, late, area, mouza, year, season, "
    "status, pdf_path, page_number, updated_at, reason, name_urdu, father_urdu"
)


class BillRepository:
    """Thread-safe SQLite repository stored inside the portable data folder."""

    def __init__(self, db_path: Path | None = None):
        self.db_path = db_path or (portable_data_dir() / "abiana_bills.sqlite3")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS bills (
                    id TEXT PRIMARY KEY,
                    psid TEXT NOT NULL DEFAULT 'N/A',
                    khata TEXT NOT NULL DEFAULT 'N/A',
                    name TEXT NOT NULL DEFAULT 'N/A',
                    father TEXT NOT NULL DEFAULT 'N/A',
                    amount TEXT NOT NULL DEFAULT '0',
                    late TEXT NOT NULL DEFAULT '0',
                    area TEXT NOT NULL DEFAULT '',
                    mouza TEXT NOT NULL DEFAULT 'N/A',
                    year TEXT NOT NULL DEFAULT '',
                    season TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'UNPAID',
                    pdf_path TEXT NOT NULL DEFAULT '',
                    page_number INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL,
                    reason TEXT NOT NULL DEFAULT '',
                    name_urdu TEXT NOT NULL DEFAULT '',
                    father_urdu TEXT NOT NULL DEFAULT ''
                )
                """
            )

            # Migration for databases created by an earlier version.
            existing = {row[1] for row in self._conn.execute("PRAGMA table_info(bills)")}
            if "year" not in existing:
                self._conn.execute("ALTER TABLE bills ADD COLUMN year TEXT NOT NULL DEFAULT ''")
            if "season" not in existing:
                self._conn.execute("ALTER TABLE bills ADD COLUMN season TEXT NOT NULL DEFAULT ''")
            if "reason" not in existing:
                self._conn.execute("ALTER TABLE bills ADD COLUMN reason TEXT NOT NULL DEFAULT ''")
            if "name_urdu" not in existing:
                self._conn.execute("ALTER TABLE bills ADD COLUMN name_urdu TEXT NOT NULL DEFAULT ''")
            if "father_urdu" not in existing:
                self._conn.execute("ALTER TABLE bills ADD COLUMN father_urdu TEXT NOT NULL DEFAULT ''")

            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_bills_mouza ON bills(mouza)")
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_bills_psid ON bills(psid)")

            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS recovery_snapshots (
                    id TEXT PRIMARY KEY,
                    mouza TEXT NOT NULL DEFAULT '',
                    year TEXT NOT NULL DEFAULT '',
                    season TEXT NOT NULL DEFAULT '',
                    recovered_amount REAL NOT NULL DEFAULT 0,
                    pending_amount REAL NOT NULL DEFAULT 0,
                    recovered_count INTEGER NOT NULL DEFAULT 0,
                    pending_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS saved_remissions (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    criteria_json TEXT NOT NULL,
                    selected_ids_json TEXT NOT NULL,
                    target_amount REAL NOT NULL DEFAULT 0,
                    target_count INTEGER NOT NULL DEFAULT 0,
                    selected_amount REAL NOT NULL DEFAULT 0,
                    selected_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS remission_reasons (
                    name TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL
                )
                """
            )
            self._conn.commit()

    # ------------------------------------------------------------------
    # Bills
    # ------------------------------------------------------------------
    def load_all(self) -> list[Bill]:
        with self._lock:
            cursor = self._conn.execute(
                f"SELECT {_BILL_COLUMNS} FROM bills "
                "ORDER BY mouza COLLATE NOCASE, name COLLATE NOCASE, id"
            )
            return [Bill.from_db_row(tuple(row)) for row in cursor.fetchall()]

    def upsert_many(self, bills: Iterable[Bill]) -> int:
        rows = [bill.to_db_tuple() for bill in bills]
        if not rows:
            return 0
        with self._lock:
            self._conn.executemany(
                """
                INSERT INTO bills (id, psid, khata, name, father, amount, late, area, mouza, year, season, status, pdf_path, page_number, updated_at, reason, name_urdu, father_urdu)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    psid=excluded.psid, khata=excluded.khata, name=excluded.name, father=excluded.father,
                    amount=excluded.amount, late=excluded.late, area=excluded.area, mouza=excluded.mouza,
                    year=excluded.year, season=excluded.season, status=excluded.status,
                    pdf_path=excluded.pdf_path, page_number=excluded.page_number, updated_at=excluded.updated_at,
                    reason=excluded.reason, name_urdu=excluded.name_urdu, father_urdu=excluded.father_urdu
                """,
                rows,
            )
            self._conn.commit()
        return len(rows)

    def update_field(self, bill_id: str, field: str, value: object) -> None:
        if field not in _EDITABLE_COLUMNS:
            raise ValueError(f"Cannot edit column: {field}")
        with self._lock:
            self._conn.execute(
                f"UPDATE bills SET {field}=?, updated_at=? WHERE id=?",
                (value, utc_now_iso(), bill_id),
            )
            self._conn.commit()

    def set_status_many(self, bill_ids: Iterable[str], status: str) -> int:
        normalized = str(status).upper()
        updated_at = utc_now_iso()
        rows = [(normalized, updated_at, str(bill_id)) for bill_id in bill_ids]
        if not rows:
            return 0
        with self._lock:
            self._conn.executemany(
                "UPDATE bills SET status=?, updated_at=? WHERE id=?",
                rows,
            )
            self._conn.commit()
        return len(rows)

    def delete(self, bill_id: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM bills WHERE id=?", (bill_id,))
            self._conn.commit()

    def delete_many(self, bill_ids: Iterable[str]) -> int:
        ids = [(str(bill_id),) for bill_id in bill_ids]
        if not ids:
            return 0
        with self._lock:
            self._conn.executemany("DELETE FROM bills WHERE id=?", ids)
            self._conn.commit()
        return len(ids)

    def delete_by_mouza(self, mouza: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM bills WHERE mouza=?", (mouza,))
            self._conn.commit()

    def clear_all(self) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM bills")
            self._conn.commit()

    # ------------------------------------------------------------------
    # Recovery snapshots
    # ------------------------------------------------------------------
    def save_recovery_snapshot(
        self,
        mouza: str,
        year: str,
        season: str,
        recovered_amount: float,
        pending_amount: float,
        recovered_count: int,
        pending_count: int,
    ) -> RecoverySnapshot:
        snapshot = RecoverySnapshot(
            id=new_id(),
            mouza=mouza or "",
            year=year or "",
            season=season or "",
            recovered_amount=float(recovered_amount),
            pending_amount=float(pending_amount),
            recovered_count=int(recovered_count),
            pending_count=int(pending_count),
            created_at=utc_now_iso(),
        )
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO recovery_snapshots
                    (id, mouza, year, season, recovered_amount, pending_amount, recovered_count, pending_count, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    snapshot.id, snapshot.mouza, snapshot.year, snapshot.season,
                    snapshot.recovered_amount, snapshot.pending_amount,
                    snapshot.recovered_count, snapshot.pending_count, snapshot.created_at,
                ),
            )
            self._conn.commit()
        return snapshot

    def load_recovery_snapshots(self) -> list[RecoverySnapshot]:
        with self._lock:
            cursor = self._conn.execute(
                "SELECT id, mouza, year, season, recovered_amount, pending_amount, recovered_count, pending_count, created_at "
                "FROM recovery_snapshots ORDER BY created_at DESC"
            )
            return [
                RecoverySnapshot(
                    id=row[0], mouza=row[1] or "", year=row[2] or "", season=row[3] or "",
                    recovered_amount=float(row[4] or 0), pending_amount=float(row[5] or 0),
                    recovered_count=int(row[6] or 0), pending_count=int(row[7] or 0),
                    created_at=row[8] or "",
                )
                for row in cursor.fetchall()
            ]

    # ------------------------------------------------------------------
    # Saved remissions
    # ------------------------------------------------------------------
    def save_remission(
        self,
        name: str,
        criteria: dict,
        selected_bill_ids: Iterable[str],
        target_amount: float,
        target_count: int,
        selected_amount: float,
        selected_count: int,
    ) -> SavedRemission:
        saved = SavedRemission(
            id=new_id(),
            name=name or "Remission",
            criteria_json=json.dumps(criteria, ensure_ascii=False),
            selected_ids_json=json.dumps(list(selected_bill_ids), ensure_ascii=False),
            target_amount=float(target_amount),
            target_count=int(target_count),
            selected_amount=float(selected_amount),
            selected_count=int(selected_count),
            created_at=utc_now_iso(),
        )
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO saved_remissions
                    (id, name, criteria_json, selected_ids_json, target_amount, target_count, selected_amount, selected_count, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    saved.id, saved.name, saved.criteria_json, saved.selected_ids_json,
                    saved.target_amount, saved.target_count, saved.selected_amount,
                    saved.selected_count, saved.created_at,
                ),
            )
            self._conn.commit()
        return saved

    def load_saved_remissions(self) -> list[SavedRemission]:
        with self._lock:
            cursor = self._conn.execute(
                "SELECT id, name, criteria_json, selected_ids_json, target_amount, target_count, selected_amount, selected_count, created_at "
                "FROM saved_remissions ORDER BY created_at DESC"
            )
            return [
                SavedRemission(
                    id=row[0], name=row[1], criteria_json=row[2], selected_ids_json=row[3],
                    target_amount=float(row[4] or 0), target_count=int(row[5] or 0),
                    selected_amount=float(row[6] or 0), selected_count=int(row[7] or 0),
                    created_at=row[8] or "",
                )
                for row in cursor.fetchall()
            ]

    def delete_saved_remission(self, remission_id: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM saved_remissions WHERE id=?", (remission_id,))
            self._conn.commit()

    # ------------------------------------------------------------------
    # Remission reasons
    # ------------------------------------------------------------------
    def load_reasons(self) -> list[str]:
        with self._lock:
            cursor = self._conn.execute("SELECT name FROM remission_reasons ORDER BY name COLLATE NOCASE")
            return [row[0] for row in cursor.fetchall()]

    def add_reason(self, name: str) -> None:
        value = str(name or "").strip()
        if not value:
            return
        with self._lock:
            self._conn.execute(
                "INSERT OR IGNORE INTO remission_reasons (name, created_at) VALUES (?, ?)",
                (value, utc_now_iso()),
            )
            self._conn.commit()

    def delete_reason(self, name: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM remission_reasons WHERE name=?", (str(name or ""),))
            self._conn.commit()

    def set_reason_many(self, bill_ids: Iterable[str], reason: str) -> int:
        updated_at = utc_now_iso()
        rows = [(str(reason or ""), updated_at, str(bill_id)) for bill_id in bill_ids]
        if not rows:
            return 0
        with self._lock:
            self._conn.executemany("UPDATE bills SET reason=?, updated_at=? WHERE id=?", rows)
            self._conn.commit()
        return len(rows)

    def close(self) -> None:
        with self._lock:
            self._conn.close()
