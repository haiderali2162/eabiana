"""Offline Urdu transliteration plus an optional user supplied online API."""

from __future__ import annotations

import ast
import json
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Protocol

from core.settings import load_settings, save_settings


WARNING_TEXT = (
    "Machine translation is not perfect. Names may be transliterated incorrectly. "
    "Please review every Urdu name before applying it."
)

GOOGLE_FREE_URL = (
    "https://translate.googleapis.com/translate_a/single"
    "?client=gtx&sl=en&tl=ur&dt=t&q={text}"
)
GOOGLE_FREE_JSON_PATH = "0.0.0"


# ======================================================================
# Local dictionary / transliteration (port of the browser fallback)
# ======================================================================
URDU_WORD_DICTIONARY: dict[str, str] = {
    "muhammad": "محمد", "mohammad": "محمد", "mahmood": "محمود", "mehmood": "محمود",
    "ahmad": "احمد", "ahmed": "احمد", "ali": "علی", "hussain": "حسین", "husain": "حسین",
    "hassan": "حسن", "hasan": "حسن", "ghulam": "غلام", "abdul": "عبدال", "allah": "اللہ",
    "rasheed": "رشید", "rashid": "رشید", "ramzan": "رمضان", "arshad": "ارشد", "ashraf": "اشرف",
    "akbar": "اکبر", "akber": "اکبر", "abbas": "عباس", "iqbal": "اقبال", "irshad": "ارشاد",
    "rasool": "رسول", "rasul": "رسول", "bakhsh": "بخش", "sadiq": "صادق", "sadeeq": "صادق",
    "saddique": "صدیق", "shafi": "شفیع", "shafiq": "شفیق", "farooq": "فاروق", "tariq": "طارق",
    "sajjad": "سجاد", "sajad": "سجاد", "altaf": "الطاف", "nawaz": "نواز", "sarwar": "سرور",
    "sarwer": "سرور", "mushtaq": "مشتاق", "mulazim": "ملازم", "faqeer": "فقیر", "faqir": "فقیر",
    "shehzada": "شہزادہ", "shahzada": "شہزادہ", "khaliq": "خالق", "aziz": "عزیز", "yousaf": "یوسف",
    "yousef": "یوسف", "yousuf": "یوسف", "imran": "عمران", "kamran": "کامران", "zafar": "ظفر",
    "zaffar": "ظفر", "imtiaz": "امتیاز", "imteyaz": "امتیاز", "naeem": "نعیم", "ullah": "اللہ",
    "wahid": "واحد", "faiz": "فیض", "peer": "پیر", "pir": "پیر", "saeed": "سعید", "saheed": "سعید",
    "muneer": "منیر", "munir": "منیر", "rana": "رانا", "mai": "مائی", "bibi": "بی بی",
    "musamat": "مسمات", "ruqiya": "رقیہ", "ruqaiya": "رقیہ", "razia": "رضیہ", "hajran": "ہاجراں",
    "majeed": "مجید", "majid": "مجید", "khalid": "خالد", "zahid": "زاہد", "shahid": "شاہد",
    "aslam": "اسلم", "akram": "اکرم", "azram": "اعظم", "azam": "اعظم", "anwar": "انور",
    "asghar": "اصغر", "ashfaq": "اشفاق", "ayub": "ایوب", "ayaz": "ایاز", "babu": "بابو",
    "bashir": "بشیر", "basheer": "بشیر", "bilal": "بلال", "fayyaz": "فیاض", "fiaz": "فیاض",
    "fida": "فدا", "haider": "حیدر", "haq": "حق", "haroon": "ہارون", "hayat": "حیات",
    "ibrahim": "ابراہیم", "idrees": "ادریس", "ijaz": "اعجاز", "ilyas": "الیاس", "inam": "انعام",
    "ismail": "اسماعیل", "javed": "جاوید", "javaid": "جاوید", "karim": "کریم", "kareem": "کریم",
    "khadim": "خادم", "khizar": "خضر", "khuda": "خدا", "latif": "لطیف", "lateef": "لطیف",
    "liaqat": "لیاقت", "maqbool": "مقبول", "manzoor": "منظور", "mazhar": "مظہر", "mukhtar": "مختار",
    "mumtaz": "ممتاز", "murid": "مرید", "mureed": "مرید", "nazar": "نظر", "nazir": "نذیر",
    "nazeer": "نذیر", "nisar": "نثار", "noor": "نور", "qadar": "قادر", "qadir": "قادر",
    "qasim": "قاسم", "rab": "رب", "rafiq": "رفیق", "rafique": "رفیق", "rahim": "رحیم",
    "raheem": "رحیم", "rehman": "رحمان", "rahman": "رحمان", "riaz": "ریاض", "riyaz": "ریاض",
    "sagheer": "صغیر", "saghir": "صغیر", "saleem": "سلیم", "salim": "سلیم", "shabbir": "شبیر",
    "shabir": "شبیر", "shafqat": "شفقت", "shakoor": "شکور", "shareef": "شریف", "sharif": "شریف",
    "siddique": "صدیق", "siddiq": "صدیق", "sultan": "سلطان", "tahir": "طاہر", "talib": "طالب",
    "umar": "عمر", "umer": "عمر", "usman": "عثمان", "waheed": "وحید", "wali": "ولی",
    "waseem": "وسیم", "wasaya": "وسایا", "yasin": "یاسین", "yaseen": "یاسین", "zahoor": "ظہور",
    "zubair": "زبیر", "atta": "عطا", "ur": "ال", "din": "الدین", "deen": "دین", "khan": "خان",
    "malik": "ملک", "chaudhry": "چوہدری", "choudhary": "چوہدری", "sardar": "سردار", "mian": "میاں",
    "syed": "سید", "shah": "شاہ", "haji": "حاجی", "lal": "لال", "mahi": "ماہی", "fazal": "فضل",
    "sher": "شیر", "gul": "گل", "jan": "جان", "bakht": "بخت", "kausar": "کوثر", "fatima": "فاطمہ",
    "khadija": "خدیجہ", "aisha": "عائشہ", "zainab": "زینب", "sakina": "سکینہ", "sughra": "صغریٰ",
    "kulsom": "کلثوم", "kalsoom": "کلثوم", "nasreen": "نسرین", "parveen": "پروین", "shamim": "شمیم",
    "wife": "زوجہ", "daughter": "دختر", "son": "ولد", "widow": "بیوہ", "of": "", "etc": "وغیرہ",
}


def is_urdu_script_text(text: str) -> bool:
    value = re.sub(r"\s+", " ", str(text or "")).strip()
    return bool(re.search(r"[\u0600-\u06FF]", value)) and not re.search(r"[A-Za-z]", value)


def expand_patwari_abbreviations(raw_text: str) -> str:
    value = re.sub(r"\s+", " ", str(raw_text or "")).strip()
    if not value:
        return ""
    value = re.sub(r"\.", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    replacements = (
        (r"\bW\s*/\s*O\b", "Wife of"),
        (r"\bWo\b", "Wife of"),
        (r"\bWd\s*/\s*O\b", "Widow of"),
        (r"\bWdo\b", "Widow of"),
        (r"\bD\s*/\s*O\b", "Daughter of"),
        (r"\bDo\b", "Daughter of"),
        (r"\bS\s*/\s*O\b", "Son of"),
        (r"\bSo\b", "Son of"),
        (r"\b(M|Mohd|Md|Muhd|Mhd)\b", "Muhammad"),
        (r"\b(Gh|Ghlm)\b", "Ghulam"),
        (r"\bMst\b", "Musamat"),
        (r"\bBb\b", "Bibi"),
        (r"\bAhmd\b", "Ahmad"),
        (r"\bHuss\b", "Hussain"),
        (r"\bHsn\b", "Hassan"),
        (r"\bBux\b", "Bakhsh"),
        (r"\bRehm\b", "Rehman"),
        (r"\bKhl\b", "Khaliq"),
    )
    for pattern, replacement in replacements:
        value = re.sub(pattern, replacement, value, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", value).strip()


def transliterate_word_fallback(word: str) -> str:
    if not word:
        return ""
    lower = word.lower()
    if lower in URDU_WORD_DICTIONARY:
        return URDU_WORD_DICTIONARY[lower]
    if not re.search(r"[a-zA-Z]", word):
        return word

    out: list[str] = []
    index = 0
    while index < len(lower):
        two = lower[index:index + 2]
        char = lower[index]
        if two == "sh":
            out.append("ش"); index += 2; continue
        if two == "ch":
            out.append("چ"); index += 2; continue
        if two == "kh":
            out.append("خ"); index += 2; continue
        if two == "gh":
            out.append("غ"); index += 2; continue
        if two == "th":
            out.append("تھ"); index += 2; continue
        if two == "ph":
            out.append("ف"); index += 2; continue
        if two == "dh":
            out.append("دھ"); index += 2; continue
        if two == "bh":
            out.append("بھ"); index += 2; continue
        if two in ("ee", "ea"):
            out.append("ی"); index += 2; continue
        if two in ("oo", "ou"):
            out.append("و"); index += 2; continue
        if two in ("ai", "ay"):
            out.append("ی"); index += 2; continue
        if two == "aa":
            out.append("ا"); index += 2; continue

        mapping = {
            "a": "ا", "b": "ب", "c": "ک", "d": "د", "e": "ا" if index == 0 else "ی",
            "f": "ف", "g": "گ", "h": "ہ", "i": "ا" if index == 0 else "ی", "j": "ج",
            "k": "ک", "l": "ل", "m": "م", "n": "ن", "o": "و", "p": "پ", "q": "ق",
            "r": "ر", "s": "س", "t": "ت", "u": "ع" if index == 0 else "و", "v": "و",
            "w": "و", "x": "کس", "y": "ی", "z": "ز",
        }
        out.append(mapping.get(char, char))
        index += 1
    return "".join(out)


class LocalUrduTranslator:
    """Fully offline dictionary + rule based transliterator."""

    def translate(self, text: str) -> str:
        expanded = expand_patwari_abbreviations(text)
        if not expanded:
            return ""
        if is_urdu_script_text(expanded):
            return expanded
        words = expanded.split()
        mapped = [transliterate_word_fallback(word) for word in words]
        result = " ".join(part for part in mapped if part)
        result = re.sub(r"عبدال\s+", "عبدال", result)
        return result.strip() or expanded


# ======================================================================
# Online API (optional, user supplied)
# ======================================================================
@dataclass(slots=True)
class TranslationSettings:
    mode: str = "local"
    url_template: str = GOOGLE_FREE_URL
    json_path: str = GOOGLE_FREE_JSON_PATH
    api_key: str = ""

    def to_dict(self) -> dict:
        return {
            "mode": self.mode,
            "url_template": self.url_template,
            "json_path": self.json_path,
            "api_key": self.api_key,
        }

    @classmethod
    def from_dict(cls, data: dict | None) -> "TranslationSettings":
        data = data or {}
        return cls(
            mode=str(data.get("mode") or "local"),
            url_template=str(data.get("url_template") or GOOGLE_FREE_URL),
            json_path=str(data.get("json_path") or ""),
            api_key=str(data.get("api_key") or ""),
        )


def load_translation_settings() -> TranslationSettings:
    settings = TranslationSettings.from_dict(load_settings().get("translation"))
    if (
        settings.mode == "online"
        and "translate.googleapis.com" in settings.url_template
        and not settings.json_path.strip()
    ):
        settings.json_path = GOOGLE_FREE_JSON_PATH
    return settings


def save_translation_settings(settings: TranslationSettings) -> None:
    all_settings = load_settings()
    all_settings["translation"] = settings.to_dict()
    save_settings(all_settings)


def get_json_path(data: object, path: str) -> object:
    current = data
    try:
        for part in str(path or "").split("."):
            if not part:
                continue
            if isinstance(current, list):
                current = current[int(part)]
            elif isinstance(current, dict):
                current = current[part]
            else:
                return None
    except (KeyError, IndexError, TypeError, ValueError):
        return None
    return current


def _extract_translation_text(value: object) -> str:
    """Pull clean text out of nested JSON values.

    Online APIs often return things like ``["", null, "محمد علی"]`` or a
    string containing that JSON. Empty values, nulls, brackets, quotes and
    commas are dropped, while real text is kept.
    """
    if value is None:
        return ""
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return ""
        if text.lower() in ("null", "none", "undefined", "nan"):
            return ""
        if text[0] in "[{" and text[-1] in "]}":
            parsed: object | None = None
            try:
                parsed = json.loads(text)
            except Exception:
                try:
                    parsed = ast.literal_eval(text)
                except Exception:
                    parsed = None
            if parsed is not None and not isinstance(parsed, str):
                return _extract_translation_text(parsed)
        if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
            text = text[1:-1].strip()
        return re.sub(r"\s+", " ", text).strip()
    if isinstance(value, dict):
        for key in ("translatedText", "translation", "text", "result", "translated_text", "value"):
            if key in value:
                return _extract_translation_text(value[key])
        parts = [_extract_translation_text(item) for item in value.values()]
        return re.sub(r"\s+", " ", " ".join(part for part in parts if part)).strip()
    if isinstance(value, (list, tuple)):
        parts = [_extract_translation_text(item) for item in value]
        return re.sub(r"\s+", " ", " ".join(part for part in parts if part)).strip()
    return re.sub(r"\s+", " ", str(value)).strip()


_URDU_RANGES = "\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF"


def clean_urdu_text(value: object) -> str:
    """Keep only the Urdu-script part of a value.

    Some online responses append the English source name, a hash, a file name
    such as ``... .md`` and a language code such as ``en``. Those Latin
    fragments are removed while the Urdu name is preserved.
    """
    text = str(value or "").strip()
    if not text:
        return ""
    segments = re.findall(f"[{_URDU_RANGES}]+(?:[\\s]+[{_URDU_RANGES}]+)*", text)
    if segments:
        cleaned = " ".join(segment.strip() for segment in segments if segment.strip())
        return re.sub(r"\s+", " ", cleaned).strip()
    return re.sub(r"\s+", " ", text).strip()


_AUTO_TRANSLATION_PATHS = (
    "0.0.0",
    "data.translation",
    "data.translatedText",
    "translation",
    "translatedText",
    "result",
    "data.result",
    "message",
    "text",
)


def _auto_translate_from_json(data: object) -> str:
    """Find the translation in a JSON response when no path is configured."""
    for path in _AUTO_TRANSLATION_PATHS:
        value = get_json_path(data, path)
        text = clean_urdu_text(_extract_translation_text(value))
        if text:
            return text
    if isinstance(data, str):
        return clean_urdu_text(_extract_translation_text(data))
    if isinstance(data, list) and all(not isinstance(item, (list, dict)) for item in data):
        return clean_urdu_text(_extract_translation_text(data))
    return ""


class UrduTranslator(Protocol):
    def translate(self, text: str) -> str: ...


class OnlineUrduTranslator:
    """Calls a user supplied URL template such as ``https://...?q={text}``."""

    def __init__(self, settings: TranslationSettings):
        self.settings = settings

    def translate(self, text: str) -> str:
        template = (self.settings.url_template or "").strip()
        if not template:
            raise ValueError("No online API URL is configured.")
        url = template.replace("{text}", urllib.parse.quote(str(text or "")))
        url = url.replace("{api_key}", urllib.parse.quote(self.settings.api_key or ""))

        request = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AbianaPro"},
        )
        with urllib.request.urlopen(request, timeout=20) as response:
            raw = response.read()
            charset = response.headers.get_content_charset() or "utf-8"
        body = raw.decode(charset, errors="replace")

        path = (self.settings.json_path or "").strip()
        if not path:
            try:
                data = json.loads(body)
            except json.JSONDecodeError:
                translated = clean_urdu_text(_extract_translation_text(body))
            else:
                translated = _auto_translate_from_json(data)
            if not translated:
                raise ValueError(
                    "Could not find the translation text in the API response. "
                    "Set a JSON response path in Translation Settings."
                )
            return translated

        try:
            data = json.loads(body)
        except json.JSONDecodeError as exc:
            raise ValueError("The API did not return valid JSON.") from exc
        try:
            value = get_json_path(data, path)
        except (KeyError, IndexError, ValueError) as exc:
            raise ValueError(f"JSON path '{path}' was not found in the API response.") from exc
        if value is None:
            raise ValueError(f"JSON path '{path}' was not found in the API response.")
        translated = clean_urdu_text(_extract_translation_text(value))
        if not translated:
            raise ValueError("The API returned an empty translation.")
        return translated


def make_translator(settings: TranslationSettings) -> UrduTranslator:
    if settings.mode == "online":
        return OnlineUrduTranslator(settings)
    return LocalUrduTranslator()
