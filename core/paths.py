"""Portable path helpers for the Abiana Pro desktop app.

The same code must work when running from source and when frozen inside a
PyInstaller one-file executable.  Bundled read-only resources live in
``sys._MEIPASS`` while writable data must stay next to the executable.
"""

from __future__ import annotations

import sys
from pathlib import Path


def resource_path(relative_path: str) -> Path:
    """Return the absolute path of a bundled read-only resource."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / relative_path


def portable_data_dir() -> Path:
    """Return the writable data directory next to the executable/source tree."""
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
    else:
        base = Path(__file__).resolve().parent.parent
    data_dir = base / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def exports_dir() -> Path:
    out = portable_data_dir() / "exports"
    out.mkdir(parents=True, exist_ok=True)
    return out
