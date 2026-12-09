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
_PDF_MARGIN = 32.0

# key, default heading, relative width weight
PDF_COLUMNS: tuple[tuple[str, str, float], ...] = (
    ("sr", "SR", 0.05),
    ("mouza", "Mouza", 0.15),
    ("name", "Consumer Name", 0.19),
    ("father", "Father Name", 0.19),
    ("psid", "PSID Number", 0.17),
    ("khata", "Khata", 0.07),
    ("amount", "Within Due", 0.09),
    ("late", "After Due", 0.09),
    ("area", "Area", 0.10),
    ("year", "Year", 0.05),
    ("season", "Season", 0.06),
    ("status", "Status", 0.07),
)
PDF_COLUMN_LABELS: dict[str, str] = {key: label for key, label, _ in PDF_COLUMNS}
PDF_COLUMN_WEIGHTS: dict[str, float] = {key: weight for key, _, weight in PDF_COLUMNS}
_DEFAULT_COLUMN_KEYS: tuple[str, ...] = ("sr", "mouza", "name", "father", "psid", "khata", "amount")
_DEFAULT_COLUMN_LABELS: tuple[str, ...] = tuple(PDF_COLUMN_LABELS[k] for k in _DEFAULT_COLUMN_KEYS)

PDF_FONT_FAMILIES = ("Helvetica", "Times New Roman", "Courier New")


@dataclass(slots=True)
class PdfExportOptions:
    """User customisable PDF report settings."""

    title: str = "Abiana Remission Bills"
    summary_lines: tuple[str, ...] = ()
    show_summary: bool = True
    column_keys: tuple[str, ...] = _DEFAULT_COLUMN_KEYS
    column_labels: tuple[str, ...] = _DEFAULT_COLUMN_LABELS
    show_totals: bool = True
    total_label: str = "Total"
    footer_note: str = ""
    show_page_numbers: bool = True
    landscape: bool = False
    heading_font: str = "Helvetica"
    body_font: str = "Helvetica"
    heading_font_size: float = 14.0
    body_font_size: float = 8.0


def _pdf_safe(text: object) -> str:
    """The built-in PDF fonts only support Latin text; replace other glyphs."""
    return str(text or "").encode("latin-1", "replace").decode("latin-1")


def _font_pair(family: str) -> tuple[str, str]:
    mapping = {
        "Helvetica": ("helv", "hebo"),
        "Times New Roman": ("tiro", "tibo"),
        "Courier New": ("cour", "cobo"),
    }
    return mapping.get(family, mapping["Helvetica"])


def _fit(text: object, width: float, size: float, fontname: str) -> str:
    value = _pdf_safe(text)
    if pymupdf.get_text_length(value, fontname=fontname, fontsize=size) <= width:
        return value
    while value and pymupdf.get_text_length(value + "...", fontname=fontname, fontsize=size) > width:
        value = value[:-1]
    return value + "..."


def _cell_value(key: str, index: int, bill: Bill) -> str:
    if key == "sr":
        return str(index)
    value = getattr(bill, key, "")
    if key in ("amount", "late"):
        return f"{to_float(value):,.0f}"
    return str(value or "")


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

    column_keys = [key for key in (opts.column_keys or _DEFAULT_COLUMN_KEYS) if key in PDF_COLUMN_WEIGHTS]
    if not column_keys:
        column_keys = list(_DEFAULT_COLUMN_KEYS)
    labels: list[str] = []
    for index, key in enumerate(column_keys):
        custom = opts.column_labels[index] if index < len(opts.column_labels) else ""
        labels.append(str(custom).strip() or PDF_COLUMN_LABELS[key])
    raw_weights = [PDF_COLUMN_WEIGHTS[key] for key in column_keys]
    weight_total = sum(raw_weights) or 1.0
    widths = [usable * weight / weight_total for weight in raw_weights]

    body_font, body_bold = _font_pair(opts.body_font)
    heading_font, heading_bold = _font_pair(opts.heading_font)
    body_size = min(14.0, max(5.0, float(opts.body_font_size or 8.0)))
    heading_size = min(30.0, max(8.0, float(opts.heading_font_size or 14.0)))
    row_h = max(12.0, body_size * 1.9)
    summary_size = body_size + 0.5
    header_size = body_size + 1
    total_size = body_size + 2
    page_size = max(6.0, body_size - 1)

    document = pymupdf.open()

    def new_page(first: bool) -> tuple[pymupdf.Page, float]:
        page = document.new_page(width=page_w, height=page_h)
        y = margin + heading_size
        page.insert_text(
            (margin, y),
            _fit(opts.title or "Abiana Bills", usable, heading_size, heading_bold),
            fontsize=heading_size,
            fontname=heading_bold,
        )
        y += heading_size + 6

        if first and opts.show_summary:
            for line in opts.summary_lines:
                if not str(line).strip():
                    continue
                page.insert_text((margin, y), _pdf_safe(line), fontsize=summary_size, fontname=body_font)
                y += summary_size + 4
            y += 2

        y += 4
        page.draw_line(pymupdf.Point(margin, y), pymupdf.Point(page_w - margin, y))
        y += summary_size + 6

        x = margin
        for label, width in zip(labels, widths):
            page.insert_text(
                (x, y),
                _fit(label, width - 4, header_size, body_bold),
                fontsize=header_size,
                fontname=body_bold,
            )
            x += width
        y += 5
        page.draw_line(pymupdf.Point(margin, y), pymupdf.Point(page_w - margin, y))
        return page, y + row_h

    page, y = new_page(True)

    for index, bill in enumerate(bill_list, start=1):
        if y > page_h - margin - row_h:
            page, y = new_page(False)

        x = margin
        for key, width in zip(column_keys, widths):
            value = _cell_value(key, index, bill)
            page.insert_text(
                (x, y),
                _fit(value, width - 4, body_size, body_font),
                fontsize=body_size,
                fontname=body_font,
            )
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
            fontname=body_bold,
        )
        amount_text = f"{total_amount:,.0f}"
        amount_width = pymupdf.get_text_length(amount_text, fontname=body_bold, fontsize=total_size)
        page.insert_text(
            (page_w - margin - amount_width, y),
            amount_text,
            fontsize=total_size,
            fontname=body_bold,
        )

    if opts.footer_note:
        page.insert_text(
            (margin, page_h - margin - 6),
            _pdf_safe(opts.footer_note),
            fontsize=body_size,
            fontname=body_font,
        )

    if opts.show_page_numbers:
        for page_index, pdf_page in enumerate(document, start=1):
            text = f"Page {page_index}/{document.page_count}"
            text_width = pymupdf.get_text_length(text, fontname=body_font, fontsize=page_size)
            pdf_page.insert_text(
                (page_w - margin - text_width, page_h - 18),
                text,
                fontsize=page_size,
                fontname=body_font,
            )

    document.save(str(path))
    document.close()
    return path.resolve()
