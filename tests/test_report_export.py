from __future__ import annotations

import zipfile
from pathlib import Path

import pymupdf

from core.models import Bill
from core.report_export import PdfExportOptions, export_bills_to_odf, export_bills_to_pdf


def _bills() -> list[Bill]:
    return [
        Bill(psid="12345678901234567", khata="12", name="Ali", father="Karim", amount="1500", late="1800", area="2 Acre", mouza="Alpha", year="2026", season="Kharif"),
        Bill(psid="76543210987654321", khata="13", name="Bilal", father="Rahim", amount="900", late="1000", mouza="Beta", year="2026", season="Rabi"),
    ]


def test_odf_export(tmp_path: Path) -> None:
    output = tmp_path / "remission.ods"
    export_bills_to_odf(_bills(), output, sheet_name="Remission")
    assert output.exists() and output.stat().st_size > 0
    with zipfile.ZipFile(output) as archive:
        content = archive.read("content.xml").decode("utf-8")
    assert "Mouza Name" in content
    assert "Alpha" in content
    assert "1500" in content


def test_pdf_export(tmp_path: Path) -> None:
    output = tmp_path / "remission.pdf"
    export_bills_to_pdf(
        _bills(),
        output,
        options=PdfExportOptions(
            title="Abiana Remission Bills",
            summary_lines=("Target: 2 bills", "Selected: 2 bills"),
        ),
    )
    assert output.exists() and output.stat().st_size > 0
    document = pymupdf.open(output)
    try:
        text = "\n".join(page.get_text() for page in document)
    finally:
        document.close()
    assert "Abiana Remission Bills" in text
    assert "Ali" in text
    assert "Mouza" in text
    assert "Father Name" in text
    assert "Karim" in text


def test_pdf_export_custom_options(tmp_path: Path) -> None:
    output = tmp_path / "custom.pdf"
    options = PdfExportOptions(
        title="My Custom Report",
        summary_lines=("Custom detail line",),
        column_keys=("sr", "mouza", "name", "psid", "khata", "amount"),
        column_labels=("No", "Village", "Owner", "Payment ID", "Account", "Rupees"),
        show_totals=False,
        footer_note="Prepared by test",
        show_page_numbers=False,
        landscape=True,
        heading_font="Times New Roman",
        body_font="Courier New",
        heading_font_size=18,
        body_font_size=10,
    )
    export_bills_to_pdf(_bills(), output, options=options)

    document = pymupdf.open(output)
    try:
        page = document.load_page(0)
        landscape = page.rect.width > page.rect.height
        text = "\n".join(p.get_text() for p in document)
    finally:
        document.close()

    assert landscape is True
    assert "My Custom Report" in text
    assert "Custom detail line" in text
    assert "Village" in text and "Owner" in text and "Payment ID" in text
    assert "Prepared by test" in text
    assert "Page 1" not in text
    assert "Total" not in text
