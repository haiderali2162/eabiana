"""ODF and PDF exports used by the remission calculator."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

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
_PDF_FONT = "helv"
_PDF_FONT_BOLD = "hebo"
_PDF_MARGIN = 32.0
_DEFAULT_COLUMN_LABELS = ("SR", "Mouza", "Consumer Name", "PSID Number", "Khata", "Amount")
_COLUMN_WEIGHTS = (0.07, 0.19, 0.28, 0.25, 0.10, 0.11)


@dataclass(slots=True)
class PdfExportOptions:
    """User customisable PDF report settings."""

    title: str = "Abiana Remission Bills"
    summary_lines: tuple[str, ...] = ()
    show_summary: bool = True
    column_labels: tuple[str, ...] = _DEFAULT_COLUMN_LABELS
    show_totals: bool = True
    total_label: str = "Total"
    footer_note: str = ""
    show_page_numbers: bool = True
    landscape: bool = False
    font_size: float = 8.0


def _pdf_safe(text: object) -> str:
    """Helvetica only supports Latin text; replace unsupported glyphs."""
    return str(text or "").encode("latin-1", "replace").decode("latin-1")


def _fit(text: object, width: float, size: float) -> str:
    value = _pdf_safe(text)
    if pymupdf.get_text_length(value, fontname=_PDF_FONT, fontsize=size) <= width:
        return value
    while value and pymupdf.get_text_length(value + "...", fontname=_PDF_FONT, fontsize=size) > width:
        value = value[:-1]
    return value + "..."


def export_bills_to_pdf(
    bills: Iterable[Bill],
    output_path: str | Path,
    options: PdfExportOptions | None = None,
) -> Path:
    opts = options or PdfExportOptions()
    bill_list = list(bills)
    if not bill_list:
        raise ValueError("No bills to export")

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    page_w, page_h = (842.0, 595.0) if opts.landscape else (595.0, 842.0)
    margin = _PDF_MARGIN
    usable = page_w - (2 * margin)
    widths = [usable * weight for weight in _COLUMN_WEIGHTS]

    labels = list(opts.column_labels or _DEFAULT_COLUMN_LABELS)[:6]
    while len(labels) < 6:
        labels.append(_DEFAULT_COLUMN_LABELS[len(labels)])

    font_size = min(12.0, max(6.0, float(opts.font_size or 8.0)))
    row_h = max(12.0, font_size * 1.9)
    title_size = 16.0 if opts.landscape else 14.0
    summary_size = font_size + 1
    total_size = font_size + 2

    document = pymupdf.open()

    def new_page(first: bool) -> tuple[pymupdf.Page, float]:
        page = document.new_page(width=page_w, height=page_h)
        y = margin + title_size
        page.insert_text((margin, y), _pdf_safe(opts.title or "Abiana Bills"), fontsize=title_size, fontname=_PDF_FONT_BOLD)
        y += title_size + 6

        if first and opts.show_summary:
            for line in opts.summary_lines:
                if not str(line).strip():
                    continue
                page.insert_text((margin, y), _pdf_safe(line), fontsize=summary_size, fontname=_PDF_FONT)
                y += summary_size + 4
            y += 2

        y += 4
        page.draw_line(pymupdf.Point(margin, y), pymupdf.Point(page_w - margin, y))
        y += summary_size + 6

        x = margin
        for label, width in zip(labels, widths):
            page.insert_text((x, y), _fit(label, width - 4, font_size + 1), fontsize=font_size + 1, fontname=_PDF_FONT_BOLD)
            x += width
        y += 5
        page.draw_line(pymupdf.Point(margin, y), pymupdf.Point(page_w - margin, y))
        return page, y + row_h

    page, y = new_page(True)

    for index, bill in enumerate(bill_list, start=1):
        if y > page_h - margin - row_h:
            page, y = new_page(False)

        values = [
            str(index),
            bill.mouza or "",
            bill.name or "",
            bill.psid or "",
            bill.khata or "",
            f"{to_float(bill.amount):,.0f}",
        ]
        x = margin
        for width, value in zip(widths, values):
            page.insert_text((x, y), _fit(value, width - 4, font_size), fontsize=font_size, fontname=_PDF_FONT)
            x += width
        page.draw_line(pymupdf.Point(margin, y + 3), pymupdf.Point(page_w - margin, y + 3))
        y += row_h

    if opts.show_totals:
        if y > page_h - margin - (row_h * 3):
            page, y = new_page(False)
        y += 6
        page.draw_line(pymupdf.Point(margin, y), pymupdf.Point(page_w - margin, y))
        y += total_size + 8
        total_amount = sum(to_float(b.amount) for b in bill_list)
        total_label = opts.total_label or "Total"
        page.insert_text(
            (margin, y),
            _pdf_safe(f"{total_label}: {len(bill_list):,} bills"),
            fontsize=total_size,
            fontname=_PDF_FONT_BOLD,
        )
        amount_text = f"{total_amount:,.0f}"
        amount_width = pymupdf.get_text_length(amount_text, fontname=_PDF_FONT_BOLD, fontsize=total_size)
        page.insert_text(
            (page_w - margin - amount_width, y),
            amount_text,
            fontsize=total_size,
            fontname=_PDF_FONT_BOLD,
        )

    if opts.footer_note:
        page.insert_text(
            (margin, page_h - margin - 6),
            _pdf_safe(opts.footer_note),
            fontsize=font_size,
            fontname=_PDF_FONT,
        )

    if opts.show_page_numbers:
        for page_index, pdf_page in enumerate(document, start=1):
            text = f"Page {page_index}/{document.page_count}"
            text_width = pymupdf.get_text_length(text, fontname=_PDF_FONT, fontsize=7)
            pdf_page.insert_text(
                (page_w - margin - text_width, page_h - 18),
                text,
                fontsize=7,
                fontname=_PDF_FONT,
            )

    document.save(str(path))
    document.close()
    return path.resolve()
