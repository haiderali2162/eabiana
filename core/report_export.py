"""ODF and PDF exports used by the remission calculator."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

import pymupdf
from odf.opendocument import OpenDocumentSpreadsheet
from odf.style import Style, TextProperties
from odf.table import Table, TableCell, TableRow
from odf.text import P

from core.fonts import resolve_font_file
from core.models import Bill
from core.numbers import to_float


def _headers(include_reason: bool = False, include_name_urdu: bool = False, include_father_urdu: bool = False) -> list[str]:
    headers = ["SR", "Mouza Name", "Consumer Name", "Father Name", "PSID Number", "Khata No", "Within Due", "After Due", "Area"]
    if include_reason:
        headers.append("Reason")
    if include_name_urdu:
        headers.append("Consumer Name (Urdu)")
    if include_father_urdu:
        headers.append("Father Name (Urdu)")
    return headers


def _row_values(
    index: int,
    bill: Bill,
    include_reason: bool = False,
    include_name_urdu: bool = False,
    include_father_urdu: bool = False,
) -> list[str]:
    values = [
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
    if include_reason:
        values.append(bill.reason or "")
    if include_name_urdu:
        values.append(bill.name_urdu or "")
    if include_father_urdu:
        values.append(bill.father_urdu or "")
    return values


# ----------------------------------------------------------------------
# ODF spreadsheet
# ----------------------------------------------------------------------
def export_bills_to_odf(
    bills: Iterable[Bill],
    output_path: str | Path,
    sheet_name: str = "Remission",
    progress: ExportProgress | None = None,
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

    include_reason = any(b.reason for b in bill_list)
    include_name_urdu = any(b.name_urdu for b in bill_list)
    include_father_urdu = any(b.father_urdu for b in bill_list)
    headers = _headers(include_reason, include_name_urdu, include_father_urdu)

    table = Table(name=(sheet_name or "Remission")[:31])
    header_row = TableRow()
    for title in headers:
        cell = TableCell(valuetype="string", stylename=header_style)
        cell.addElement(P(text=title))
        header_row.addElement(cell)
    table.addElement(header_row)

    if progress is not None:
        progress(0, len(bill_list))

    for index, bill in enumerate(bill_list, start=1):
        row = TableRow()
        for value in _row_values(index, bill, include_reason, include_name_urdu, include_father_urdu):
            cell = TableCell(valuetype="string")
            cell.addElement(P(text=value))
            row.addElement(cell)
        table.addElement(row)
        if progress is not None and (index % 25 == 0 or index == len(bill_list)):
            progress(index, len(bill_list))

    total_row = TableRow()
    total_cell = TableCell(valuetype="string", numbercolumnsspanned=max(1, len(headers) - 1), stylename=header_style)
    total_cell.addElement(P(text=f"Total ({len(bill_list)} bills)"))
    total_row.addElement(total_cell)
    total_amount_cell = TableCell(valuetype="float", value=sum(to_float(b.amount) for b in bill_list))
    total_amount_cell.addElement(P(text=f"{sum(to_float(b.amount) for b in bill_list):,.0f}"))
    total_row.addElement(total_amount_cell)
    table.addElement(total_row)

    document.spreadsheet.addElement(table)
    document.save(str(path))
    if progress is not None:
        progress(len(bill_list), len(bill_list))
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
    ("reason", "Reason", 0.12),
    ("name_urdu", "Name (Urdu)", 0.15),
    ("father_urdu", "Father (Urdu)", 0.15),
)
PDF_COLUMN_LABELS: dict[str, str] = {key: label for key, label, _ in PDF_COLUMNS}
PDF_COLUMN_WEIGHTS: dict[str, float] = {key: weight for key, _, weight in PDF_COLUMNS}
_DEFAULT_COLUMN_KEYS: tuple[str, ...] = ("sr", "mouza", "name", "father", "psid", "khata", "amount")
_DEFAULT_COLUMN_LABELS: tuple[str, ...] = tuple(PDF_COLUMN_LABELS[k] for k in _DEFAULT_COLUMN_KEYS)

PDF_FONT_FAMILIES = ("Helvetica", "Times New Roman", "Courier New")

ExportProgress = Callable[[int, int], None]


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
    title_font: str = "Helvetica"
    header_font: str = "Helvetica"
    body_font: str = "Helvetica"
    title_font_size: float = 14.0
    header_font_size: float = 9.0
    body_font_size: float = 8.0
    title_on_all_pages: bool = False
    table_header_on_all_pages: bool = True


@dataclass(slots=True)
class _FontSpec:
    name: str
    file: Path | None
    face: pymupdf.Font | None

    def measure(self, text: str, size: float) -> float:
        if self.face is not None:
            return self.face.text_length(text, size)
        return pymupdf.get_text_length(text, fontname=self.name, fontsize=size)


def _font_pair(family: str) -> tuple[str, str]:
    mapping = {
        "Helvetica": ("helv", "hebo"),
        "Times New Roman": ("tiro", "tibo"),
        "Courier New": ("cour", "cobo"),
    }
    return mapping.get(family, mapping["Helvetica"])


def _font_spec(family: str, bold: bool) -> _FontSpec:
    file = resolve_font_file(family, bold) or resolve_font_file(family, False)
    if file is not None:
        name = "F" + hashlib.md5(str(file).encode("utf-8")).hexdigest()[:10]
        try:
            face = pymupdf.Font(fontfile=str(file))
        except Exception:
            face = None
        return _FontSpec(name=name, file=file, face=face)
    normal, bold_name = _font_pair(family)
    name = bold_name if bold else normal
    try:
        face = pymupdf.Font(fontname=name)
    except Exception:
        face = None
    return _FontSpec(name=name, file=None, face=face)


def _clean_text(text: object, spec: _FontSpec) -> str:
    value = str(text or "")
    if spec.file is None:
        return value.encode("latin-1", "replace").decode("latin-1")
    return value


def _fit(text: object, width: float, size: float, spec: _FontSpec) -> str:
    value = _clean_text(text, spec)
    if spec.measure(value, size) <= width:
        return value
    while value and spec.measure(value + "...", size) > width:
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
    progress: ExportProgress | None = None,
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

    title_spec = _font_spec(opts.title_font, bold=True)
    header_spec = _font_spec(opts.header_font, bold=True)
    body_spec = _font_spec(opts.body_font, bold=False)
    body_bold_spec = _font_spec(opts.body_font, bold=True)

    title_size = min(40.0, max(8.0, float(opts.title_font_size or 14.0)))
    header_size = min(24.0, max(5.0, float(opts.header_font_size or 9.0)))
    body_size = min(18.0, max(5.0, float(opts.body_font_size or 8.0)))
    row_h = max(10.0, body_size * 1.9)
    summary_size = body_size + 0.5
    total_size = body_size + 2
    page_size = max(6.0, body_size - 1)

    document = pymupdf.open()

    def new_page(first: bool) -> tuple[pymupdf.Page, float]:
        page = document.new_page(width=page_w, height=page_h)
        registered: set[str] = set()
        for spec in (title_spec, header_spec, body_spec, body_bold_spec):
            if spec.file is not None and spec.name not in registered:
                try:
                    page.insert_font(fontname=spec.name, fontfile=str(spec.file))
                except Exception:
                    pass
                registered.add(spec.name)

        y = margin
        if first or opts.title_on_all_pages:
            y += title_size
            page.insert_text(
                (margin, y),
                _fit(opts.title or "Abiana Bills", usable, title_size, title_spec),
                fontsize=title_size,
                fontname=title_spec.name,
            )
            y += title_size + 6

        if first and opts.show_summary:
            for line in opts.summary_lines:
                if not str(line).strip():
                    continue
                page.insert_text((margin, y), _clean_text(line, body_spec), fontsize=summary_size, fontname=body_spec.name)
                y += summary_size + 4
            y += 2

        if first or opts.table_header_on_all_pages:
            y += 4
            page.draw_line(pymupdf.Point(margin, y), pymupdf.Point(page_w - margin, y))
            y += max(header_size, summary_size) + 6

            x = margin
            for label, width in zip(labels, widths):
                page.insert_text(
                    (x, y),
                    _fit(label, width - 4, header_size, header_spec),
                    fontsize=header_size,
                    fontname=header_spec.name,
                )
                x += width
            y += 5
            page.draw_line(pymupdf.Point(margin, y), pymupdf.Point(page_w - margin, y))
            y += max(2.0, header_size * 0.4)
        else:
            y += 6
        return page, y + row_h

    page, y = new_page(True)
    if progress is not None:
        progress(0, len(bill_list))

    for index, bill in enumerate(bill_list, start=1):
        if y > page_h - margin - row_h:
            page, y = new_page(False)

        x = margin
        for key, width in zip(column_keys, widths):
            value = _cell_value(key, index, bill)
            page.insert_text(
                (x, y),
                _fit(value, width - 4, body_size, body_spec),
                fontsize=body_size,
                fontname=body_spec.name,
            )
            x += width
        page.draw_line(pymupdf.Point(margin, y + 3), pymupdf.Point(page_w - margin, y + 3))
        y += row_h
        if progress is not None and (index % 25 == 0 or index == len(bill_list)):
            progress(index, len(bill_list))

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
            _clean_text(f"{total_label}: {len(bill_list):,} bills", body_bold_spec),
            fontsize=total_size,
            fontname=body_bold_spec.name,
        )
        amount_text = f"{total_amount:,.0f}"
        amount_width = body_bold_spec.measure(amount_text, total_size)
        page.insert_text(
            (page_w - margin - amount_width, y),
            amount_text,
            fontsize=total_size,
            fontname=body_bold_spec.name,
        )

    if opts.footer_note:
        page.insert_text(
            (margin, page_h - margin - 6),
            _clean_text(opts.footer_note, body_spec),
            fontsize=body_size,
            fontname=body_spec.name,
        )

    if opts.show_page_numbers:
        for page_index, pdf_page in enumerate(document, start=1):
            text = f"Page {page_index}/{document.page_count}"
            text_width = body_spec.measure(text, page_size)
            pdf_page.insert_text(
                (page_w - margin - text_width, page_h - 18),
                text,
                fontsize=page_size,
                fontname=body_spec.name,
            )

    document.save(str(path))
    document.close()
    if progress is not None:
        progress(len(bill_list), len(bill_list))
    return path.resolve()
