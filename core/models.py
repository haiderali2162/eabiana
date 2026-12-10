"""Data model shared by the extraction, storage and UI layers."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone


def new_id() -> str:
    return uuid.uuid4().hex


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(slots=True)
class Bill:
    """A single Abiana bill extracted from one PDF page."""

    id: str = field(default_factory=new_id)
    psid: str = "N/A"
    khata: str = "N/A"
    name: str = "N/A"
    father: str = "N/A"
    amount: str = "0"
    late: str = "0"
    area: str = ""
    mouza: str = "N/A"
    year: str = ""
    season: str = ""
    status: str = "UNPAID"
    pdf_path: str = ""
    page_number: int = 0
    updated_at: str = field(default_factory=utc_now_iso)
    reason: str = ""
    name_urdu: str = ""
    father_urdu: str = ""

    def to_db_tuple(self) -> tuple:
        return (
            self.id,
            self.psid,
            self.khata,
            self.name,
            self.father,
            self.amount,
            self.late,
            self.area,
            self.mouza,
            self.year,
            self.season,
            self.status,
            self.pdf_path,
            self.page_number,
            self.updated_at,
            self.reason,
            self.name_urdu,
            self.father_urdu,
        )

    @classmethod
    def from_db_row(cls, row: tuple) -> "Bill":
        return cls(
            id=row[0],
            psid=row[1] or "N/A",
            khata=row[2] or "N/A",
            name=row[3] or "N/A",
            father=row[4] or "N/A",
            amount=row[5] or "0",
            late=row[6] or "0",
            area=row[7] or "",
            mouza=row[8] or "N/A",
            year=row[9] or "",
            season=row[10] or "",
            status=row[11] or "UNPAID",
            pdf_path=row[12] or "",
            page_number=int(row[13] or 0),
            updated_at=row[14] or utc_now_iso(),
            reason=row[15] or "",
            name_urdu=row[16] or "",
            father_urdu=row[17] or "",
        )

    def duplicated_psid_key(self) -> str:
        psid = str(self.psid or "").replace(" ", "").strip()
        return "" if psid in ("", "N/A", "-") else psid


@dataclass(slots=True)
class RecoverySnapshot:
    """Saved recovery totals for one Mouza / year / season scope."""

    id: str
    mouza: str
    year: str
    season: str
    recovered_amount: float
    pending_amount: float
    recovered_count: int
    pending_count: int
    created_at: str


@dataclass(slots=True)
class SavedRemission:
    """A saved remission criteria/result set."""

    id: str
    name: str
    criteria_json: str
    selected_ids_json: str
    target_amount: float
    target_count: int
    selected_amount: float
    selected_count: int
    created_at: str
