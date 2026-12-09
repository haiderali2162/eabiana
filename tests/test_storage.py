from __future__ import annotations

from pathlib import Path

from core.models import Bill
from core.storage import BillRepository


def test_repository_roundtrip(tmp_path: Path) -> None:
    repo = BillRepository(tmp_path / "bills.sqlite3")
    try:
        first = Bill(psid="11111111111111111", name="Ali", mouza="Alpha")
        second = Bill(psid="22222222222222222", name="Bilal", mouza="Beta")
        assert repo.upsert_many([first, second]) == 2

        loaded = repo.load_all()
        assert len(loaded) == 2

        repo.update_field(first.id, "mouza", "Alpha Edited")
        loaded = {b.id: b for b in repo.load_all()}
        assert loaded[first.id].mouza == "Alpha Edited"

        repo.delete(second.id)
        assert len(repo.load_all()) == 1

        repo.delete_by_mouza("Alpha Edited")
        assert repo.load_all() == []
    finally:
        repo.close()
