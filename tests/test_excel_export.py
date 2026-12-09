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
    export_bills_to_excel(bills, output, sheet_name="All_Mouzas", include_area=False)

    wb = load_workbook(output)
    ws = wb.active
    headers = [cell.value for cell in ws[1]]
    assert headers[:5] == ["SR", "Mouza Name", "Consumer Name", "Father Name", "PSID Number"]
    assert "Area" not in headers
    assert ws.cell(row=2, column=2).value == "Alpha"
    assert ws.cell(row=3, column=2).value == "Beta"
    assert ws.cell(row=2, column=5).value == "12345678901234567"
    assert ws.cell(row=2, column=5).number_format == "@"
