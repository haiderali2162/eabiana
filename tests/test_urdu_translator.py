from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from core.settings import load_settings, save_settings
from core.urdu_translator import (
    LocalUrduTranslator,
    OnlineUrduTranslator,
    TranslationSettings,
    _extract_translation_text,
    clean_urdu_text,
    expand_patwari_abbreviations,
    get_json_path,
    load_translation_settings,
)


def test_local_translation_known_words() -> None:
    translator = LocalUrduTranslator()
    assert translator.translate("Muhammad Ali") == "محمد علی"
    assert translator.translate("Ghulam Hussain") == "غلام حسین"


def test_local_translation_keeps_urdu_text() -> None:
    translator = LocalUrduTranslator()
    assert translator.translate("محمد علی") == "محمد علی"


def test_abbreviation_expansion() -> None:
    assert expand_patwari_abbreviations("W/O Karim") == "Wife of Karim"
    assert expand_patwari_abbreviations("S/O Rahim") == "Son of Rahim"


def test_json_path() -> None:
    data = {"data": {"items": [{"text": "محمد علی"}]}}
    assert get_json_path(data, "data.items.0.text") == "محمد علی"
    assert get_json_path(data, "data.missing") is None


def test_extract_translation_text_cleans_json_artifacts() -> None:
    assert _extract_translation_text(["", None, "محمد علی"]) == "محمد علی"
    assert _extract_translation_text('["", null, "محمد علی"]') == "محمد علی"
    assert _extract_translation_text("['', None, 'محمد علی']") == "محمد علی"
    assert _extract_translation_text({"translatedText": "محمد علی"}) == "محمد علی"
    assert _extract_translation_text(None) == ""
    assert _extract_translation_text(["null", "", []]) == ""


def test_clean_urdu_text_removes_english_metadata() -> None:
    bad = "عابد Abaid 3 bb93a879d26edf943ed8e0c574850bff tea_IndoAryanA_en2bngumrnepapssdur_2021q3.md en"
    assert clean_urdu_text(bad) == "عابد"
    assert clean_urdu_text("رحمت Rehmat 3 bb93a879d26edf943ed8e0c574850bff tea_IndoAryanA_en2bngumrnepapssdur_2021q3.md en") == "رحمت"
    assert clean_urdu_text("محمد علی") == "محمد علی"
    assert clean_urdu_text("") == ""


def test_google_settings_get_default_json_path(monkeypatch) -> None:
    monkeypatch.setattr(
        "core.urdu_translator.load_settings",
        lambda: {
            "translation": {
                "mode": "online",
                "url_template": "https://translate.googleapis.com/translate_a/single?q={text}",
                "json_path": "",
            }
        },
    )
    settings = load_translation_settings()
    assert settings.json_path == "0.0.0"


def test_settings_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    save_settings({"translation": {"mode": "online", "url_template": "http://example/{text}"}}, path)
    loaded = load_settings(path)
    assert loaded["translation"]["mode"] == "online"


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        payload = json.dumps({"data": {"translation": ["", None, "محمد علی"]}}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        pass


def test_online_translator_with_local_api() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        settings = TranslationSettings(
            mode="online",
            url_template=f"http://127.0.0.1:{port}/translate?q={{text}}",
            json_path="data.translation",
        )
        assert OnlineUrduTranslator(settings).translate("Muhammad Ali") == "محمد علی"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


class _GoogleHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        payload = json.dumps([[["عابد", "Abaid", None, None, 10]], None, "en"]).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        pass


def test_online_translator_auto_detects_google_shape() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _GoogleHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        settings = TranslationSettings(
            mode="online",
            url_template=f"http://127.0.0.1:{port}/translate?q={{text}}",
            json_path="",
        )
        assert OnlineUrduTranslator(settings).translate("Abaid") == "عابد"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
