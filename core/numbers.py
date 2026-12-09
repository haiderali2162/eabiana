"""Numeric helpers shared by the desktop app."""

from __future__ import annotations

import re


def to_float(value: object) -> float:
    try:
        return float(str(value or "0").replace(",", "").strip() or 0)
    except ValueError:
        return 0.0


def area_to_marlas(value: str) -> float:
    text = str(value or "")
    total = 0.0
    for pattern, factor in (
        (r"([\d.]+)\s*Acre", 160.0),
        (r"([\d.]+)\s*Kanal", 20.0),
        (r"([\d.]+)\s*Marla", 1.0),
        (r"([\d.]+)\s*Sarsai", 1.0 / 9.0),
    ):
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            total += float(match.group(1)) * factor
    return total
