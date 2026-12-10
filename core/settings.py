"""Tiny JSON settings store inside the portable data directory."""

from __future__ import annotations

import json
from pathlib import Path

from core.paths import portable_data_dir


def settings_path() -> Path:
    return portable_data_dir() / "settings.json"


def load_settings(path: Path | None = None) -> dict:
    target = path or settings_path()
    try:
        if target.exists():
            data = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def save_settings(settings: dict, path: Path | None = None) -> Path:
    target = path or settings_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")
    return target
