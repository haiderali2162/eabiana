"""Excel export for extracted bills (Mouza Name is always included)."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Iterable

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from core.models import Bill


_HEADER_FILL = PatternFill("solid", fgColor="0D6EFD")
_HEADER_FONT = Font(bold=True, color="FFFFFF", size=11)
_THIN_BORDER = Border(
    left=Side(style="thin", color="D0D7DE"),
    right=Side(style="thin", color="D0D7DE"),
    top=Side(style="thin", color="D0D7DE"),
    bottom=Side(style="thin", color="D0D7DE"),
)


def _sanitize_sheet_title(name: str) -> str:
    cleaned = "".join(ch for ch in str(name or "") if ch not in "\\/?*[]:")
    cleaned = " ".join(cleaned.split()).strip()
    return (cleaned or "AbianaData")[:31]


def export_bills_to_excel(
    bills: Iterable[Bill],
    output_path: str | Path,
    sheet_name: str = "AbianaData",
    include_area: bool = True,
    include_status: bool = False,
    progress: Callable[[int, int], None] | None = None,
) -> Path:
    """Write bills to ``output_path`` and return the resolved path.

    The Mouza Name column is always written, even when the caller hides the
    Area column. Year/Season columns are added when the bills carry them.
    """
    bill_list = list(bills)
    if not bill_list:
        raise ValueError("No bills to export")

    include_year = any(b.year for b in bill_list)
    include_season = any(b.season for b in bill_list)
    include_reason = any(b.reason for b in bill_list)
    include_name_urdu = any(b.name_urdu for b in bill_list)
    include_father_urdu = any(b.father_urdu for b in bill_list)

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    wb = Workbook()
    ws = wb.active
    ws.title = _sanitize_sheet_title(sheet_name)

    headers = [
        "SR",
        "Mouza Name",
        "Consumer Name",
        "Father Name",
        "PSID Number",
        "Khata No",
        "Within Due",
        "After Due",
    ]
    if include_area:
        headers.append("Area")
    if include_year:
        headers.append("Year")
    if include_season:
        headers.append("Season")
    if include_status:
        headers.append("Status")
    if include_reason:
        headers.append("Reason")
    if include_name_urdu:
        headers.append("Consumer Name (Urdu)")
    if include_father_urdu:
        headers.append("Father Name (Urdu)")

    ws.append(headers)
    for cell in ws[1]:
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = _THIN_BORDER

    if progress is not None:
        progress(0, len(bill_list))

    for index, bill in enumerate(bill_list, start=1):
        row = [
            index,
            bill.mouza or "",
            bill.name or "",
            bill.father or "",
            bill.psid or "",
            bill.khata or "",
            bill.amount or "0",
            bill.late or "0",
        ]
        if include_area:
            row.append(bill.area or "")
        if include_year:
            row.append(bill.year or "")
        if include_season:
            row.append(bill.season or "")
        if include_status:
            row.append(bill.status or "UNPAID")
        if include_reason:
            row.append(bill.reason or "")
        if include_name_urdu:
            row.append(bill.name_urdu or "")
        if include_father_urdu:
            row.append(bill.father_urdu or "")
        ws.append(row)

        # Keep 17-digit PSIDs as text so Excel never turns them into a number.
        psid_cell = ws.cell(row=index + 1, column=5)
        psid_cell.number_format = "@"

        for cell in ws[index + 1]:
            cell.border = _THIN_BORDER
            cell.alignment = Alignment(vertical="center")

        if progress is not None and (index % 25 == 0 or index == len(bill_list)):
            progress(index, len(bill_list))

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    widths = {1: 6, 2: 24, 3: 26, 4: 26, 5: 21, 6: 10, 7: 12, 8: 12, 9: 16}
    for col_index in range(1, len(headers) + 1):
        ws.column_dimensions[get_column_letter(col_index)].width = widths.get(col_index, 14)

    wb.save(path)
    if progress is not None:
        progress(len(bill_list), len(bill_list))
    return path.resolve()
