from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from core.models import Bill
from core.storage import BillRepository


def test_repository_roundtrip(tmp_path: Path) -> None:
    repo = BillRepository(tmp_path / "bills.sqlite3")
    try:
        first = Bill(psid="11111111111111111", name="Ali", mouza="Alpha", year="2026", season="Kharif")
        first.reason = "Flood damage"
        first.name_urdu = "علی"
        first.father_urdu = "کریم"
        second = Bill(psid="22222222222222222", name="Bilal", mouza="Beta")
        assert repo.upsert_many([first, second]) == 2

        loaded = repo.load_all()
        assert len(loaded) == 2
        by_id = {b.id: b for b in loaded}
        assert by_id[first.id].year == "2026"
        assert by_id[first.id].season == "Kharif"
        assert by_id[first.id].reason == "Flood damage"
        assert by_id[first.id].name_urdu == "علی"
        assert by_id[first.id].father_urdu == "کریم"

        repo.update_field(first.id, "mouza", "Alpha Edited")
        loaded = {b.id: b for b in repo.load_all()}
        assert loaded[first.id].mouza == "Alpha Edited"

        repo.set_status_many([first.id], "PAID")
        loaded = {b.id: b for b in repo.load_all()}
        assert loaded[first.id].status == "PAID"

        repo.delete(second.id)
        assert len(repo.load_all()) == 1

        repo.delete_by_mouza("Alpha Edited")
        assert repo.load_all() == []
    finally:
        repo.close()


def test_recovery_snapshot_roundtrip(tmp_path: Path) -> None:
    repo = BillRepository(tmp_path / "bills.sqlite3")
    try:
        snapshot = repo.save_recovery_snapshot(
            mouza="Alpha", year="2026", season="Kharif",
            recovered_amount=1500.0, pending_amount=500.0,
            recovered_count=1, pending_count=1,
        )
        loaded = repo.load_recovery_snapshots()
        assert len(loaded) == 1
        assert loaded[0].id == snapshot.id
        assert loaded[0].mouza == "Alpha"
        assert loaded[0].recovered_amount == 1500.0
        assert loaded[0].pending_count == 1
    finally:
        repo.close()


def test_reasons_and_reason_assignment(tmp_path: Path) -> None:
    repo = BillRepository(tmp_path / "bills.sqlite3")
    try:
        bill = Bill(psid="111", name="Ali", mouza="Alpha")
        repo.upsert_many([bill])
        repo.add_reason("Flood damage")
        repo.add_reason("Court order")
        repo.add_reason("Flood damage")  # duplicate ignored
        assert repo.load_reasons() == ["Court order", "Flood damage"]

        repo.set_reason_many([bill.id], "Flood damage")
        assert repo.load_all()[0].reason == "Flood damage"

        repo.delete_reason("Flood damage")
        assert repo.load_reasons() == ["Court order"]
        # Deleting the reason label does not erase the bill assignment.
        assert repo.load_all()[0].reason == "Flood damage"
    finally:
        repo.close()


def test_saved_remission_roundtrip(tmp_path: Path) -> None:
    repo = BillRepository(tmp_path / "bills.sqlite3")
    try:
        saved = repo.save_remission(
            name="My Remission",
            criteria={"scope": None, "amount": "2000", "mouza_limits": {"A": {"max_bills": 5}}},
            selected_bill_ids=["id1", "id2"],
            target_amount=2000,
            target_count=2,
            selected_amount=1900,
            selected_count=2,
        )
        loaded = repo.load_saved_remissions()
        assert len(loaded) == 1
        assert loaded[0].id == saved.id
        assert loaded[0].name == "My Remission"
        assert json.loads(loaded[0].criteria_json)["amount"] == "2000"
        assert json.loads(loaded[0].selected_ids_json) == ["id1", "id2"]
        assert loaded[0].selected_amount == 1900

        repo.delete_saved_remission(saved.id)
        assert repo.load_saved_remissions() == []
    finally:
        repo.close()


def test_migration_from_old_schema(tmp_path: Path) -> None:
    db_path = tmp_path / "old.sqlite3"
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE bills (
            id TEXT PRIMARY KEY,
            psid TEXT NOT NULL DEFAULT 'N/A',
            khata TEXT NOT NULL DEFAULT 'N/A',
            name TEXT NOT NULL DEFAULT 'N/A',
            father TEXT NOT NULL DEFAULT 'N/A',
            amount TEXT NOT NULL DEFAULT '0',
            late TEXT NOT NULL DEFAULT '0',
            area TEXT NOT NULL DEFAULT '',
            mouza TEXT NOT NULL DEFAULT 'N/A',
            status TEXT NOT NULL DEFAULT 'UNPAID',
            pdf_path TEXT NOT NULL DEFAULT '',
            page_number INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "INSERT INTO bills (id, psid, khata, name, father, amount, late, area, mouza, status, pdf_path, page_number, updated_at) "
        "VALUES ('old1', '111', '1', 'Ali', 'Karim', '100', '0', '', 'Alpha', 'UNPAID', '', 1, '2026-01-01T00:00:00')"
    )
    conn.commit()
    conn.close()

    repo = BillRepository(db_path)
    try:
        bills = repo.load_all()
        assert len(bills) == 1
        assert bills[0].year == ""
        assert bills[0].season == ""
        repo.update_field("old1", "year", "2026")
        repo.update_field("old1", "season", "Rabi")
        saved = repo.load_all()[0]
        assert saved.year == "2026"
        assert saved.season == "Rabi"
    finally:
        repo.close()
