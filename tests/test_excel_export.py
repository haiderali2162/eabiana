from __future__ import annotations

from pathlib import Path

from openpyxl import load_workbook

from core.excel_export import export_bills_to_excel
from core.models import Bill


def test_excel_export_always_contains_mouza_column(tmp_path: Path) -> None:
    bills = [
        Bill(psid="12345678901234567", khata="12", name="Ali", father="Karim", amount="1500", late="1800", area="2 Acre", mouza="Alpha"),
        Bill(psid="76543210987654321", khata="13", name="Bilal", father="Rahim", amount="900", late="1000", area="", mouza="Beta"),
    ]
    output = tmp_path / "bills.xlsx"
    progress: list[tuple[int, int]] = []
    export_bills_to_excel(bills, output, sheet_name="All_Mouzas", include_area=False, progress=lambda c, t: progress.append((c, t)))
    assert progress[-1] == (2, 2)

    wb = load_workbook(output)
    ws = wb.active
    headers = [cell.value for cell in ws[1]]
    assert headers[:5] == ["SR", "Mouza Name", "Consumer Name", "Father Name", "PSID Number"]
    assert "Area" not in headers
    assert ws.cell(row=2, column=2).value == "Alpha"
    assert ws.cell(row=3, column=2).value == "Beta"
    assert ws.cell(row=2, column=5).value == "12345678901234567"
    assert ws.cell(row=2, column=5).number_format == "@"


def test_excel_export_adds_year_season_and_status_when_present(tmp_path: Path) -> None:
    bills = [
        Bill(psid="12345678901234567", khata="12", name="Ali", amount="1500", mouza="Alpha", year="2026", season="Kharif", status="PAID"),
    ]
    output = tmp_path / "season.xlsx"
    export_bills_to_excel(bills, output, include_area=False, include_status=True)

    ws = load_workbook(output).active
    headers = [cell.value for cell in ws[1]]
    assert headers == [
        "SR", "Mouza Name", "Consumer Name", "Father Name", "PSID Number",
        "Khata No", "Within Due", "After Due", "Year", "Season", "Status",
    ]
    assert ws.cell(row=2, column=9).value == "2026"
    assert ws.cell(row=2, column=10).value == "Kharif"
    assert ws.cell(row=2, column=11).value == "PAID"


def test_excel_export_includes_reason_and_urdu_names(tmp_path: Path) -> None:
    bills = [
        Bill(
            psid="12345678901234567", name="Ali", father="Karim", amount="1500", mouza="Alpha",
            reason="Flood damage", name_urdu="علی", father_urdu="کریم",
        ),
    ]
    output = tmp_path / "reason.xlsx"
    export_bills_to_excel(bills, output)

    ws = load_workbook(output).active
    headers = [cell.value for cell in ws[1]]
    assert "Reason" in headers
    assert "Consumer Name (Urdu)" in headers
    assert "Father Name (Urdu)" in headers
    row = [cell.value for cell in ws[2]]
    assert "Flood damage" in row
    assert "علی" in row
    assert "کریم" in row
