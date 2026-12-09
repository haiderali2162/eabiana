"""ODF and PDF exports used by the remission calculator."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, Sequence

import pymupdf
from odf.opendocument import OpenDocumentSpreadsheet
from odf.style import Style, TextProperties
from odf.table import Table, TableCell, TableRow
from odf.text import P

from core.models import Bill
from core.numbers import to_float


def _headers() -> list[str]:
    return ["SR", "Mouza Name", "Consumer Name", "Father Name", "PSID Number", "Khata No", "Within Due", "After Due", "Area"]


def _row_values(index: int, bill: Bill) -> list[str]:
    return [
        str(index),
        bill.mouza or "",
        bill.name or "",
        bill.father or "",
        bill.psid or "",
        bill.khata or "",
        bill.amount or "0",
        bill.late or "0",
        bill.area or "",
    ]


# ----------------------------------------------------------------------
# ODF spreadsheet
# ----------------------------------------------------------------------
def export_bills_to_odf(
    bills: Iterable[Bill],
    output_path: str | Path,
    sheet_name: str = "Remission",
) -> Path:
    bill_list = list(bills)
    if not bill_list:
        raise ValueError("No bills to export")

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    document = OpenDocumentSpreadsheet()
    header_style = Style(name="HeaderCell", family="table-cell")
    header_style.addElement(TextProperties(fontweight="bold"))
    document.automaticstyles.addElement(header_style)

    table = Table(name=(sheet_name or "Remission")[:31])
    header_row = TableRow()
    for title in _headers():
        cell = TableCell(valuetype="string", stylename=header_style)
        cell.addElement(P(text=title))
        header_row.addElement(cell)
    table.addElement(header_row)

    for index, bill in enumerate(bill_list, start=1):
        row = TableRow()
        for value in _row_values(index, bill):
            cell = TableCell(valuetype="string")
            cell.addElement(P(text=value))
            row.addElement(cell)
        table.addElement(row)

    total_row = TableRow()
    total_cell = TableCell(valuetype="string", numbercolumnsspanned=8, stylename=header_style)
    total_cell.addElement(P(text=f"Total ({len(bill_list)} bills)"))
    total_row.addElement(total_cell)
    total_amount_cell = TableCell(valuetype="float", value=sum(to_float(b.amount) for b in bill_list))
    total_amount_cell.addElement(P(text=f"{sum(to_float(b.amount) for b in bill_list):,.0f}"))
    total_row.addElement(total_amount_cell)
    table.addElement(total_row)

    document.spreadsheet.addElement(table)
    document.save(str(path))
    return path.resolve()


# ----------------------------------------------------------------------
# PDF report
# ----------------------------------------------------------------------
_PAGE_W = 595.0  # A4 portrait points
_PAGE_H = 842.0
_MARGIN = 32.0
_FONT = "helv"
_FONT_BOLD = "hebo"
_ROW_H = 15.0


def _pdf_safe(text: object) -> str:
    """Helvetica only supports Latin text; replace unsupported glyphs."""
    return str(text or "").encode("latin-1", "replace").decode("latin-1")


def _fit(text: object, width: float, size: float) -> str:
    value = _pdf_safe(text)
    if pymupdf.get_text_length(value, fontname=_FONT, fontsize=size) <= width:
        return value
    while value and pymupdf.get_text_length(value + "...", fontname=_FONT, fontsize=size) > width:
        value = value[:-1]
    return value + "..."


def export_bills_to_pdf(
    bills: Iterable[Bill],
    output_path: str | Path,
    title: str = "Abiana Remission Bills",
    summary_lines: Sequence[str] | None = None,
) -> Path:
    bill_list = list(bills)
    if not bill_list:
        raise ValueError("No bills to export")

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    columns = [
        ("SR", 28.0),
        ("Mouza", 82.0),
        ("Consumer Name", 122.0),
        ("PSID Number", 108.0),
        ("Khata", 48.0),
        ("Amount", 70.0),
    ]

    document = pymupdf.open()

    def new_page(first: bool) -> tuple[pymupdf.Page, float]:
        page = document.new_page(width=_PAGE_W, height=_PAGE_H)
        y = _MARGIN + 12
        page.insert_text((_MARGIN, y), _pdf_safe(title), fontsize=14, fontname=_FONT_BOLD)
        y += 18
        if first:
            for line in (summary_lines or []):
                page.insert_text((_MARGIN, y), _pdf_safe(line), fontsize=9, fontname=_FONT)
                y += 12
            y += 4
        y += 6
        page.draw_line(pymupdf.Point(_MARGIN, y), pymupdf.Point(_PAGE_W - _MARGIN, y))
        y += 12
        x = _MARGIN
        for label, width in columns:
            page.insert_text((x, y), label, fontsize=8, fontname=_FONT_BOLD)
            x += width
        y += 4
        page.draw_line(pymupdf.Point(_MARGIN, y), pymupdf.Point(_PAGE_W - _MARGIN, y))
        return page, y + 16

    page, y = new_page(True)

    for index, bill in enumerate(bill_list, start=1):
        if y > _PAGE_H - _MARGIN - _ROW_H:
            page, y = new_page(False)

        values = [
            str(index),
            bill.mouza or "",
            bill.name or "",
            bill.psid or "",
            bill.khata or "",
            f"{to_float(bill.amount):,.0f}",
        ]
        x = _MARGIN
        for (label, width), value in zip(columns, values):
            page.insert_text((x, y), _fit(value, width - 4, 8), fontsize=8, fontname=_FONT)
            x += width
        page.draw_line(pymupdf.Point(_MARGIN, y + 3), pymupdf.Point(_PAGE_W - _MARGIN, y + 3))
        y += _ROW_H

    total_amount = sum(to_float(b.amount) for b in bill_list)
    y += 8
    page.insert_text(
        (_MARGIN, y),
        _pdf_safe(f"Total: {len(bill_list):,} bills    Amount: {total_amount:,.0f}"),
        fontsize=10,
        fontname=_FONT_BOLD,
    )

    for page_index, pdf_page in enumerate(document, start=1):
        pdf_page.insert_text(
            (_PAGE_W - _MARGIN - 50, _PAGE_H - 18),
            f"Page {page_index}/{document.page_count}",
            fontsize=7,
            fontname=_FONT,
        )

    document.save(str(path))
    document.close()
    return path.resolve()
