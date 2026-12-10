from __future__ import annotations

from pathlib import Path

import pymupdf

from core.bill_pdf import export_bills_pdf
from core.models import Bill


def _bills() -> list[Bill]:
    return [
        Bill(psid="12345678901234567", khata="12", name="Muhammad Ali", father="Karim Bakhsh", amount="1500", late="1800", area="2 Acre", mouza="Alpha", year="2026", season="Kharif"),
        Bill(psid="76543210987654321", khata="13", name="Ghulam Hussain", father="Rahim", amount="900", late="1000", mouza="Beta", year="2026", season="Rabi"),
    ]


def test_english_bills_pdf(tmp_path: Path) -> None:
    output = tmp_path / "bills_en.pdf"
    progress: list[tuple[int, int]] = []
    export_bills_pdf(_bills(), output, language="en", progress=lambda c, t: progress.append((c, t)))

    assert progress[-1] == (2, 2)
    document = pymupdf.open(output)
    try:
        assert document.page_count == 2
        text = "\n".join(page.get_text() for page in document)
    finally:
        document.close()
    assert "Consumer Name" in text
    assert "Muhammad Ali" in text
    assert "PSID Number" in text


def test_urdu_bills_pdf(tmp_path: Path) -> None:
    bills = _bills()
    bills[0].name_urdu = "محمد علی"
    bills[0].father_urdu = "کریم بخش"
    output = tmp_path / "bills_ur.pdf"
    export_bills_pdf(bills, output, language="ur")

    document = pymupdf.open(output)
    try:
        assert document.page_count == 2
        page = document.load_page(0)
        text = page.get_text()
        fonts = page.get_fonts()
    finally:
        document.close()
    assert text.strip()
    assert fonts
