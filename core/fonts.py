"""System font discovery (Windows registry) for the PDF exporter."""

from __future__ import annotations

import os
import re
import sys
from functools import lru_cache
from pathlib import Path


_STYLE_WORDS = {
    "regular", "bold", "italic", "oblique", "light", "semibold", "demibold",
    "black", "thin", "medium", "extralight", "ultralight", "heavy",
    "condensed", "narrow", "book", "roman", "normal",
}


@lru_cache(maxsize=1)
def _font_records() -> tuple[tuple[str, str, bool, bool], ...]:
    """Return (family, file path, bold, italic) for installed Windows fonts."""
    if sys.platform != "win32":
        return ()
    import winreg

    fonts_dir = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    keys = (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"),
    )
    records: list[tuple[str, str, bool, bool]] = []
    seen: set[tuple[str, str]] = set()

    for hive, subkey in keys:
        try:
            key = winreg.OpenKey(hive, subkey)
        except OSError:
            continue
        try:
            value_count = winreg.QueryInfoKey(key)[1]
            for index in range(value_count):
                name, value, _ = winreg.EnumValue(key, index)
                if not isinstance(value, str) or not value:
                    continue
                path = Path(value)
                if not path.is_absolute():
                    path = fonts_dir / value
                if not path.exists():
                    continue
                base = re.sub(r"\s*\((TrueType|OpenType|Type 1|All res)\)\s*$", "", name, flags=re.IGNORECASE).strip()
                words = base.split()
                bold = False
                italic = False
                while words and words[-1].lower() in _STYLE_WORDS:
                    word = words.pop().lower()
                    if word in ("bold", "semibold", "demibold", "black", "heavy"):
                        bold = True
                    if word in ("italic", "oblique"):
                        italic = True
                if not words:
                    continue
                family = " ".join(words)
                key_tuple = (family.lower(), str(path).lower())
                if key_tuple in seen:
                    continue
                seen.add(key_tuple)
                records.append((family, str(path), bold, italic))
        finally:
            winreg.CloseKey(key)
    return tuple(records)


def list_system_fonts() -> list[str]:
    """Return unique installed font family names, sorted alphabetically."""
    families: dict[str, str] = {}
    for family, _, _, _ in _font_records():
        families.setdefault(family.lower(), family)
    return sorted(families.values(), key=str.lower)


def resolve_font_file(family: str, bold: bool = False) -> Path | None:
    """Find the font file for a family, preferring the requested weight."""
    target = (family or "").strip().lower()
    if not target:
        return None
    records = _font_records()
    wanted_bold = (True, False) if bold else (False, True)
    for want_bold in wanted_bold:
        for fam, path, is_bold, is_italic in records:
            if fam.lower() == target and is_bold == want_bold and not is_italic:
                return Path(path)
    for fam, path, _, is_italic in records:
        if fam.lower() == target and not is_italic:
            return Path(path)
    return None
