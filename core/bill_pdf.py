"""Generate printable Abiana bill slips as PDF in English or Urdu."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Iterable

import arabic_reshaper
import pymupdf
from bidi.algorithm import get_display

from core.fonts import resolve_font_file
from core.models import Bill
from core.numbers import to_float


ProgressCallback = Callable[[int, int], None]

_PAGE_W = 595.0
_PAGE_H = 842.0
_MARGIN = 42.0
_FONT_HELV = "helv"
_FONT_HELV_BOLD = "hebo"


def _reshape_urdu(text: str) -> str:
    value = str(text or "")
    if not value:
        return ""
    return get_display(arabic_reshaper.reshape(value))


def _urdu_font() -> tuple[str, Path | None, pymupdf.Font | None]:
    for family in ("Nirmala UI", "Arial", "Tahoma", "Segoe UI", "Times New Roman"):
        path = resolve_font_file(family, False)
        if path is not None:
            try:
                face = pymupdf.Font(fontfile=str(path))
            except Exception:
                face = None
            return "UrduFont", path, face
    return _FONT_HELV, None, None


def _latin_face(bold: bool = False) -> tuple[str, pymupdf.Font | None]:
    name = _FONT_HELV_BOLD if bold else _FONT_HELV
    try:
        return name, pymupdf.Font(fontname=name)
    except Exception:
        return name, None


def _measure(face: pymupdf.Font | None, text: str, size: float, fallback_font: str) -> float:
    if face is not None:
        return face.text_length(text, size)
    return pymupdf.get_text_length(text, fontname=fallback_font, fontsize=size)


def _fit(face: pymupdf.Font | None, text: str, width: float, size: float, fallback_font: str) -> str:
    value = str(text or "")
    if _measure(face, value, size, fallback_font) <= width:
        return value
    while value and _measure(face, value + "...", size, fallback_font) > width:
        value = value[:-1]
    return value + "..."


def _amount(value: str) -> str:
    return f"{to_float(value):,.0f}"


def export_bills_pdf(
    bills: Iterable[Bill],
    output_path: str | Path,
    language: str = "en",
    progress: ProgressCallback | None = None,
) -> Path:
    """Write one bill slip per page.

    ``language`` is ``"en"`` (English) or ``"ur"`` (Urdu). In Urdu mode the
    stored Urdu names are used when available, otherwise the English value is
    shown.
    """
    bill_list = list(bills)
    if not bill_list:
        raise ValueError("No bills to export")

    is_urdu = str(language).lower().startswith("ur")
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    urdu_name, urdu_file, urdu_face = _urdu_font() if is_urdu else (_FONT_HELV, None, None)
    latin_name, latin_face = _latin_face(False)
    latin_bold_name, latin_bold_face = _latin_face(True)

    document = pymupdf.open()
    if progress is not None:
        progress(0, len(bill_list))

    for index, bill in enumerate(bill_list, start=1):
        page = document.new_page(width=_PAGE_W, height=_PAGE_H)
        if is_urdu and urdu_file is not None:
            try:
                page.insert_font(fontname=urdu_name, fontfile=str(urdu_file))
            except Exception:
                pass

        # Header band
        page.draw_rect(
            pymupdf.Rect(0, 0, _PAGE_W, 96),
            color=None,
            fill=(0.06, 0.32, 0.20),
        )
        if is_urdu:
            title = _reshape_urdu("محکمہ انہار پنجاب - آبیانہ بل")
            subtitle = _reshape_urdu("حکومت پنجاب")
            title_w = _measure(urdu_face, title, 18, urdu_name)
            sub_w = _measure(urdu_face, subtitle, 10, urdu_name)
            page.insert_text(((_PAGE_W - title_w) / 2, 45), title, fontsize=18, fontname=urdu_name, color=(1, 1, 1))
            page.insert_text(((_PAGE_W - sub_w) / 2, 70), subtitle, fontsize=10, fontname=urdu_name, color=(1, 1, 1))
        else:
            title = "PUNJAB IRRIGATION DEPARTMENT - ABIANA BILL"
            subtitle = "Government of the Punjab"
            title_w = _measure(latin_bold_face, title, 15, latin_bold_name)
            sub_w = _measure(latin_face, subtitle, 10, latin_name)
            page.insert_text(((_PAGE_W - title_w) / 2, 45), title, fontsize=15, fontname=latin_bold_name, color=(1, 1, 1))
            page.insert_text(((_PAGE_W - sub_w) / 2, 70), subtitle, fontsize=10, fontname=latin_name, color=(1, 1, 1))

        if is_urdu:
            rows = [
                ("موضع", bill.mouza),
                ("پی ایس آئی ڈی نمبر", bill.psid),
                ("کھاتہ نمبر", bill.khata),
                ("نام کھاتہ دار", bill.name_urdu or bill.name),
                ("ولدیت", bill.father_urdu or bill.father),
                ("مقررہ تاریخ تک رقم", _amount(bill.amount)),
                ("بعد از تاریخ رقم", _amount(bill.late)),
                ("رقبہ", bill.area or "-"),
                ("سال / فصل", f"{bill.year or '-'} / {bill.season or '-'}"),
                ("اسٹیٹس", bill.status or "UNPAID"),
            ]
        else:
            rows = [
                ("Mouza Name", bill.mouza),
                ("PSID Number", bill.psid),
                ("Khata No", bill.khata),
                ("Consumer Name", bill.name),
                ("Father Name", bill.father),
                ("Within Due", _amount(bill.amount)),
                ("After Due", _amount(bill.late)),
                ("Area", bill.area or "-"),
                ("Year / Season", f"{bill.year or '-'} / {bill.season or '-'}"),
                ("Status", bill.status or "UNPAID"),
            ]

        y = 130.0
        row_h = 30.0
        box_left = _MARGIN
        box_right = _PAGE_W - _MARGIN
        for row_index, (label, value) in enumerate(rows):
            rect = pymupdf.Rect(box_left, y, box_right, y + row_h)
            page.draw_rect(rect, color=(0.72, 0.78, 0.86), fill=(0.96, 0.98, 1.0) if row_index % 2 == 0 else (1, 1, 1))
            if is_urdu:
                line = _reshape_urdu(f"{label}: {value}")
                line = _fit(urdu_face, line, box_right - box_left - 16, 10.5, urdu_name)
                width = _measure(urdu_face, line, 10.5, urdu_name)
                page.insert_text((box_right - 8 - width, y + 20), line, fontsize=10.5, fontname=urdu_name, color=(0.05, 0.05, 0.05))
            else:
                page.insert_text((box_left + 10, y + 20), label, fontsize=9.5, fontname=latin_bold_name, color=(0.05, 0.05, 0.05))
                value_text = _fit(latin_face, str(value), (box_right - box_left) * 0.62, 10, latin_name)
                page.insert_text((box_left + (box_right - box_left) * 0.36, y + 20), value_text, fontsize=10, fontname=latin_name, color=(0.05, 0.05, 0.05))
            y += row_h

        # Footer
        footer = f"Abiana Pro - page {index}" if not is_urdu else _reshape_urdu(f"آبیانہ پرو - صفحہ {index}")
        footer_w = _measure(urdu_face if is_urdu else latin_face, footer, 8, urdu_name if is_urdu else latin_name)
        page.insert_text(((_PAGE_W - footer_w) / 2, _PAGE_H - 30), footer, fontsize=8,
                         fontname=urdu_name if is_urdu else latin_name, color=(0.4, 0.4, 0.4))

        if progress is not None:
            progress(index, len(bill_list))

    document.save(str(path))
    document.close()
    if progress is not None:
        progress(len(bill_list), len(bill_list))
    return path.resolve()
