from __future__ import annotations

from pathlib import Path

import pymupdf

from core.pdf_extractor import ExtractionEngine, PdfExtractionService, TextItem, mouza_from_filename


def _build_sample_pdf(path: Path) -> None:
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)

    def put(x: float, y: float, text: str) -> None:
        page.insert_text((x, y), text, fontsize=10)

    put(40, 80, "12345678901234567")
    put(40, 100, "00003822")
    put(200, 100, "Lahore")
    put(400, 100, "Sanawan")
    put(40, 120, "Muhammad Ali")
    put(200, 120, "Lahore")
    put(400, 120, "Sanawan")
    put(40, 140, "Kharif 2025")
    put(40, 180, "Name: Muhammad Ali")
    put(40, 200, "Father: Karim Bakhsh")
    put(40, 220, "Khata: 00123")
    put(40, 260, "Total Area: 24 Kanal, 0 Marla")
    put(40, 300, "1500")
    put(40, 320, "1800")

    doc.save(path)
    doc.close()


def _words(pdf_path: Path) -> list[TextItem]:
    doc = pymupdf.open(pdf_path)
    try:
        page = doc.load_page(0)
        return [
            TextItem(
                text=str(w[4]),
                x=float(w[0]),
                y=float(w[3]),
                width=max(0.0, float(w[2]) - float(w[0])),
            )
            for w in page.get_text("words")
            if str(w[4]).strip()
        ]
    finally:
        doc.close()


def test_mouza_from_filename() -> None:
    assert mouza_from_filename("Chak_542.pdf") == "Chak_542"
    assert mouza_from_filename(Path("/tmp/Sanawan.PDF")) == "Sanawan"
    assert mouza_from_filename("") == "General"


def test_engine_parses_synthetic_bill(tmp_path: Path) -> None:
    pdf = tmp_path / "Sanawan.pdf"
    _build_sample_pdf(pdf)
    engine = ExtractionEngine(_words(pdf))
    bill = engine.parse()

    assert bill.psid == "12345678901234567"
    assert bill.mouza == "Sanawan"
    assert bill.name == "Muhammad Ali"
    assert bill.father == "Karim Bakhsh"
    assert bill.khata == "123"
    assert bill.amount == "1500"
    assert bill.late == "1800"
    assert "24 Kanal" in bill.area


def test_service_uses_filename_as_mouza(tmp_path: Path) -> None:
    pdf = tmp_path / "My_Mouza_Name.pdf"
    _build_sample_pdf(pdf)
    service = PdfExtractionService()
    progress: list[tuple[int, int]] = []
    bills = service.process_pdf(pdf, mouza_name="", progress=lambda p, t: progress.append((p, t)))

    assert len(bills) == 1
    assert bills[0].mouza == "My_Mouza_Name"
    assert bills[0].page_number == 1
    assert bills[0].pdf_path.endswith("My_Mouza_Name.pdf")
    assert progress == [(1, 1)]


def test_service_uses_custom_mouza(tmp_path: Path) -> None:
    pdf = tmp_path / "anything.pdf"
    _build_sample_pdf(pdf)
    bills = PdfExtractionService().process_pdf(pdf, mouza_name="Edited Mouza", year="2026", season="Kharif")
    assert bills[0].mouza == "Edited Mouza"
    assert bills[0].year == "2026"
    assert bills[0].season == "Kharif"
