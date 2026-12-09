"""Offline PDF text extraction for Punjab Abiana bills.

This is a Python port of the browser extraction engine (``js/extractor.js``).
PyMuPDF supplies word level text with bounding boxes, which are grouped into
visual lines exactly like the original pdf.js items.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

import pymupdf

from core.models import Bill


@dataclass(slots=True, frozen=True)
class TextItem:
    text: str
    x: float
    y: float
    width: float


@dataclass(slots=True, frozen=True)
class ColumnBox:
    text: str
    x_start: float
    x_end: float


ProgressCallback = Callable[[int, int], None]


_DATE_RE = re.compile(r"^\d{1,2}[\/-]\d{1,2}[\/-]\d{2,4}$")
_SEASON_RE = re.compile(r"\b(kharif|rabi)\b", re.IGNORECASE)
_GENERIC_RE = re.compile(
    r"^(paid|unpaid|pkr|rs\.?|total|within|after|due|amount|status|date|psid|khata|name|father|bill|no\.?)$",
    re.IGNORECASE,
)
_LETTER_RE = re.compile(r"[A-Za-z\u0600-\u06FF]")
_CHAK_RE = re.compile(r"^\d{1,4}[\/-]\d{1,3}[A-Za-z0-9-]*$")

_AREA_UNIT_PATTERN = (
    r"(\d+(?:\.\d+)?\s*(?:Acres?|Kanals?|Marlas?|Sarsai)"
    r"(?:\s*,?\s*\d+(?:\.\d+)?\s*(?:Acres?|Kanals?|Marlas?|Sarsai))*)"
)
_AREA_UNIT_RE = re.compile(_AREA_UNIT_PATTERN, re.IGNORECASE)
_TOTAL_AREA_RAW_RE = re.compile(r"Total\s*Area\s*:?\s*" + _AREA_UNIT_PATTERN, re.IGNORECASE)
_KANAL_MARLA_RE = re.compile(r"(\d+(?:\.\d+)?\s*Kanals?\s*,?\s*\d+(?:\.\d+)?\s*Marlas?)", re.IGNORECASE)


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _normalize_area(text: str) -> str:
    return re.sub(r"\s*,\s*", ", ", _squash(text))


def mouza_from_filename(path: str | Path) -> str:
    """Use the PDF file name (without extension) as the default Mouza name."""
    stem = Path(path).stem.strip()
    return stem or "General"


class ExtractionEngine:
    """Port of the original JavaScript ``ExtractionEngine``."""

    def __init__(self, items: Iterable[TextItem]):
        self.items: list[TextItem] = [i for i in items if i.text and i.text.strip()]
        self.lines: list[list[TextItem]] = self.group_rows(self.items)
        self.raw_text: str = " ".join(i.text for i in self.items)

    # ------------------------------------------------------------------
    # Line / column grouping
    # ------------------------------------------------------------------
    def group_rows(self, items: Iterable[TextItem]) -> list[list[TextItem]]:
        rows: dict[int, list[TextItem]] = {}
        for item in items:
            key = int(round(item.y / 8.0)) * 8
            rows.setdefault(key, []).append(item)
        # PyMuPDF y coordinates grow downwards, so ascending order is
        # top-to-bottom on the page.
        return [sorted(rows[key], key=lambda i: i.x) for key in sorted(rows.keys())]

    def cluster_line_with_boxes(self, line: list[TextItem] | None) -> list[ColumnBox]:
        items = [el for el in (line or []) if el.text and el.text.strip()]
        if not items:
            return []

        cols: list[ColumnBox] = []
        current = items[0].text.strip()
        x_start = items[0].x
        prev_end = items[0].x + items[0].width

        for index in range(1, len(items)):
            item = items[index]
            prev = items[index - 1]
            gap = item.x - prev_end
            is_new_col = (gap > 14) if prev.width > 0 else ((item.x - prev.x) > 55)
            if is_new_col:
                cols.append(ColumnBox(_squash(current), x_start, prev_end))
                current = item.text.strip()
                x_start = item.x
            else:
                current += " " + item.text.strip()
            prev_end = max(prev_end, item.x + item.width)

        if current:
            cols.append(ColumnBox(_squash(current), x_start, prev_end))
        return cols

    # ------------------------------------------------------------------
    # Mouza detection
    # ------------------------------------------------------------------
    def is_valid_mouza(self, text: str | None) -> bool:
        value = _squash(text or "")
        if not value or value == "N/A":
            return False
        if _DATE_RE.match(value):
            return False
        if _SEASON_RE.search(value):
            return False
        if _GENERIC_RE.match(value):
            return False
        has_letters = bool(_LETTER_RE.search(value))
        is_chak_code = bool(_CHAK_RE.match(value))
        return has_letters or is_chak_code

    def extract_mouza(self, base: int) -> str:
        if not self.lines:
            return "N/A"

        max_scan = min(base + 8, len(self.lines) - 1)

        # Locate "Line 1" (the row right below PSID with outlet/division data).
        line1_idx = -1
        for row in range(base + 1, min(base + 3, max_scan) + 1):
            cols = self.cluster_line_with_boxes(self.lines[row])
            if len(cols) >= 2 and re.match(r"^\d{3,}$", cols[0].text.replace(" ", "")):
                line1_idx = row
                break
        if line1_idx == -1 and base + 1 < len(self.lines):
            line1_idx = base + 1

        # Third column X start, used for wrapped consumer-name rows.
        col3_start_x: float | None = None
        if line1_idx != -1 and 0 <= line1_idx < len(self.lines):
            line1_cols = self.cluster_line_with_boxes(self.lines[line1_idx])
            if len(line1_cols) >= 3:
                col3_start_x = line1_cols[-1].x_start

        # Locate the season row (Kharif 2025 / Rabi 2025) below Line 1.
        season_idx = -1
        scan_start = line1_idx + 1 if line1_idx != -1 else base + 2
        for row in range(scan_start, max_scan + 1):
            cols = self.cluster_line_with_boxes(self.lines[row])
            if any(_SEASON_RE.search(c.text) for c in cols):
                season_idx = row
                break

        start_row = line1_idx + 1 if line1_idx != -1 else base + 2
        end_row = season_idx - 1 if season_idx != -1 else min(start_row + 1, len(self.lines) - 1)

        for row in range(start_row, end_row + 1):
            if row < 0 or row >= len(self.lines):
                continue
            row_items = self.lines[row]
            if not row_items:
                continue
            cols = self.cluster_line_with_boxes(row_items)

            # Standard 3+ column row: [Consumer Name, District, Mouza]
            if len(cols) >= 3 and not re.match(r"^\d+$", cols[0].text):
                candidate = cols[-1].text
                if self.is_valid_mouza(candidate):
                    return candidate

            # Wrapped name line: Mouza may align with column 3.
            if col3_start_x is not None:
                aligned = [c for c in cols if abs(c.x_start - col3_start_x) <= 35 or c.x_start >= col3_start_x - 20]
                if aligned:
                    candidate = _squash(" ".join(c.text for c in aligned))
                    if self.is_valid_mouza(candidate):
                        return candidate

        # Fallback: row (base + 2) directly.
        if base + 2 < len(self.lines) and (season_idx == -1 or base + 2 < season_idx):
            row_cols = self.cluster_line_with_boxes(self.lines[base + 2])
            if len(row_cols) >= 3 and not re.match(r"^\d+$", row_cols[0].text):
                candidate = row_cols[-1].text
                if self.is_valid_mouza(candidate):
                    return candidate

        # Fallback: explicit Mouza / Village label.
        for index, item in enumerate(self.items):
            low = item.text.lower()
            if "موضع" in item.text or "mouza" in low or "village" in low:
                if index + 1 < len(self.items):
                    value = self.items[index + 1].text.strip()
                    if self.is_valid_mouza(value):
                        return value
                break

        return "N/A"

    # ------------------------------------------------------------------
    # Area detection
    # ------------------------------------------------------------------
    def extract_area(self) -> str:
        for row_index, line in enumerate(self.lines):
            if not line:
                continue
            line_joined = _squash(" ".join(item.text for item in line))
            if re.search(r"total\s*area", line_joined, re.IGNORECASE):
                after_label = re.sub(
                    r"^.*?total\s*area\s*:?\s*", "", line_joined, flags=re.IGNORECASE
                ).strip()
                match = _AREA_UNIT_RE.search(after_label)
                if match:
                    return _normalize_area(match.group(1))
                if row_index + 1 < len(self.lines):
                    next_joined = _squash(" ".join(item.text for item in self.lines[row_index + 1]))
                    next_match = _AREA_UNIT_RE.search(next_joined)
                    if next_match:
                        return _normalize_area(next_match.group(1))

        raw_match = _TOTAL_AREA_RAW_RE.search(self.raw_text)
        if raw_match:
            return _normalize_area(raw_match.group(1))

        fallback = _KANAL_MARLA_RE.search(self.raw_text)
        if fallback:
            return _normalize_area(fallback.group(1))
        return ""

    # ------------------------------------------------------------------
    # Full page parsing
    # ------------------------------------------------------------------
    def parse(self) -> Bill:
        psid_match = re.search(r"\b\d{17}\b", self.raw_text) or re.search(r"\d{17}", self.raw_text)
        psid = psid_match.group(0) if psid_match else "N/A"

        base = -1
        for index, line in enumerate(self.lines):
            if any(psid and psid in item.text for item in line):
                base = index
                break
        if base == -1:
            base = 1 if len(self.lines) > 1 else 0

        mouza_name = self.extract_mouza(base)
        total_area = self.extract_area()

        left: list[str] = []
        for row in range(base + 1, len(self.lines)):
            for item in self.lines[row]:
                if item.x < 140 and item.text:
                    if item.text not in left:
                        left.append(item.text)
                    break

        numbers = [
            item.text.replace(",", "").strip()
            for item in self.items
            if re.fullmatch(r"\d+", item.text.replace(",", "").strip() or "")
            and 2 <= len(item.text.replace(",", "").strip()) <= 7
        ]

        consumer_name = "N/A"
        father_name = "N/A"
        khata_no = "N/A"

        name_idx = self._find_label_index(("نام",), ("name",))
        if name_idx != -1:
            consumer_name = self._value_after_label(name_idx) or (left[1] if len(left) > 1 else "N/A")
        elif len(left) > 1:
            consumer_name = left[1]

        father_idx = self._find_label_index(("ولدیت",), ("father",))
        if father_idx != -1:
            father_name = self._value_after_label(father_idx) or (left[2] if len(left) > 2 else "N/A")
        elif len(left) > 2:
            father_name = left[2]

        khata_idx = self._find_label_index(("کھاتہ",), ("khata",))
        if khata_idx != -1:
            khata_no = self._value_after_label(khata_idx) or (left[3] if len(left) > 3 else "N/A")
        elif len(left) > 3:
            khata_no = left[3]

        clean_khata = re.sub(r"^0+", "", khata_no if khata_no != "N/A" else (left[3] if len(left) > 3 else "N/A")) or "N/A"

        return Bill(
            psid=psid,
            khata=clean_khata,
            name=consumer_name if consumer_name != "N/A" else (left[1] if len(left) > 1 else "N/A"),
            father=father_name if father_name != "N/A" else (left[2] if len(left) > 2 else "N/A"),
            amount=numbers[-2] if len(numbers) >= 2 else (numbers[0] if numbers else "0"),
            late=numbers[-1] if numbers else "0",
            area=total_area,
            mouza=mouza_name or "N/A",
            status="UNPAID",
        )

    def _find_label_index(self, urdu_labels: tuple[str, ...], english_labels: tuple[str, ...]) -> int:
        for index, item in enumerate(self.items):
            low = item.text.lower()
            if any(label in item.text for label in urdu_labels) or any(label in low for label in english_labels):
                return index
        return -1

    def _value_after_label(self, label_index: int) -> str:
        """Join the words that follow a label on the same visual line."""
        if not (0 <= label_index < len(self.items) - 1):
            return ""
        label = self.items[label_index]
        parts: list[str] = []
        prev_end = label.x + label.width
        for item in self.items[label_index + 1:]:
            if abs(item.y - label.y) > 6:
                break
            if parts and item.x - prev_end > 25:
                break
            if not parts and item.x < label.x:
                continue
            parts.append(item.text.strip())
            prev_end = item.x + item.width
            if len(parts) >= 6:
                break
        return _squash(" ".join(p for p in parts if p))


class PdfExtractionService:
    """Extract every page of a PDF into :class:`Bill` objects."""

    def process_pdf(
        self,
        pdf_path: str | Path,
        mouza_name: str = "",
        year: str = "",
        season: str = "",
        progress: ProgressCallback | None = None,
    ) -> list[Bill]:
        path = Path(pdf_path)
        resolved = str(path.resolve())
        effective_mouza = _squash(mouza_name) or mouza_from_filename(path)
        bills: list[Bill] = []

        document = pymupdf.open(path)
        try:
            total_pages = document.page_count
            for page_index in range(total_pages):
                page = document.load_page(page_index)
                words = page.get_text("words")
                items = [
                    TextItem(
                        text=str(word[4]),
                        x=float(word[0]),
                        y=float(word[3]),
                        width=max(0.0, float(word[2]) - float(word[0])),
                    )
                    for word in words
                    if str(word[4]).strip()
                ]

                if items:
                    engine = ExtractionEngine(items)
                    bill = engine.parse()
                    bill.mouza = effective_mouza
                    bill.year = _squash(year)
                    bill.season = _squash(season)
                    bill.pdf_path = resolved
                    bill.page_number = page_index + 1
                    bills.append(bill)

                if progress is not None:
                    progress(page_index + 1, total_pages)
        finally:
            document.close()

        return bills
