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
    bills = _bills()
    bills[0].reason = "Flood damage"
    bills[0].name_urdu = "علی"
    progress: list[tuple[int, int]] = []
    export_bills_to_odf(bills, output, sheet_name="Remission", progress=lambda c, t: progress.append((c, t)))
    assert progress[-1] == (2, 2)
    assert output.exists() and output.stat().st_size > 0
    with zipfile.ZipFile(output) as archive:
        content = archive.read("content.xml").decode("utf-8")
    assert "Mouza Name" in content
    assert "Alpha" in content
    assert "1500" in content
    assert "Reason" in content
    assert "Flood damage" in content
    assert "علی" in content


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
        title_font="Times New Roman",
        header_font="Times New Roman",
        body_font="Courier New",
        title_font_size=18,
        header_font_size=11,
        body_font_size=10,
        title_on_all_pages=True,
        table_header_on_all_pages=False,
    )
    export_bills_to_pdf(_bills(), output, options=options)

    document = pymupdf.open(output)
    try:
        page = document.load_page(0)
        landscape = page.rect.width > page.rect.height
        text = "\n".join(p.get_text() for p in document).replace("\xa0", " ")
    finally:
        document.close()

    assert landscape is True
    assert "My Custom Report" in text
    assert "Custom detail line" in text
    assert "Village" in text and "Owner" in text and "Payment ID" in text
    assert "Prepared by test" in text
    assert "Page 1" not in text
    assert "Total" not in text


def _many_bills(count: int = 120) -> list[Bill]:
    return [
        Bill(psid=f"{i:017d}", khata=str(i), name=f"Name{i}", father="Father", amount="100", mouza="Alpha")
        for i in range(count)
    ]


def test_pdf_page_repeat_options_and_progress(tmp_path: Path) -> None:
    output = tmp_path / "repeat.pdf"
    progress: list[tuple[int, int]] = []
    export_bills_to_pdf(
        _many_bills(),
        output,
        options=PdfExportOptions(title="Repeat Title", title_on_all_pages=True, table_header_on_all_pages=False),
        progress=lambda current, total: progress.append((current, total)),
    )

    document = pymupdf.open(output)
    try:
        pages = [page.get_text() for page in document]
    finally:
        document.close()

    assert len(pages) >= 2
    assert "Repeat Title" in pages[0]
    assert "Repeat Title" in pages[1]
    assert "Mouza" in pages[0]
    assert "Mouza" not in pages[1]
    assert progress[-1] == (120, 120)

    output2 = tmp_path / "repeat2.pdf"
    export_bills_to_pdf(
        _many_bills(),
        output2,
        options=PdfExportOptions(title="Only First Page", title_on_all_pages=False, table_header_on_all_pages=True),
    )
    document = pymupdf.open(output2)
    try:
        pages2 = [page.get_text() for page in document]
    finally:
        document.close()
    assert "Only First Page" in pages2[0]
    assert "Only First Page" not in pages2[1]
    assert "Mouza" in pages2[1]


def test_pdf_export_reason_and_urdu_columns(tmp_path: Path) -> None:
    output = tmp_path / "reason.pdf"
    bills = _bills()
    bills[0].reason = "Flood damage"
    bills[0].name_urdu = "Ali Urdu"
    options = PdfExportOptions(
        column_keys=("sr", "name", "reason", "name_urdu"),
        column_labels=("SR", "Name", "Reason", "Urdu Name"),
        body_font="Arial",
    )
    export_bills_to_pdf(bills, output, options=options)

    document = pymupdf.open(output)
    try:
        text = "\n".join(p.get_text() for p in document).replace("\xa0", " ")
    finally:
        document.close()
    assert "Reason" in text
    assert "Flood damage" in text
    assert "Urdu Name" in text
    assert "Ali Urdu" in text
