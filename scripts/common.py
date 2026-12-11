"""Shared paths and helpers for the pipeline stages (SRD.md section 5).

Layout, relative to the project root:

    data/sources.csv              registry of sources, with their combining order
    data/vocabularies/            degrees, institutions, subjects (hand-kept)
    data/mappings/                printed value -> normalised value (hand-kept)
    data/decisions/               duplicate decisions made by a person (hand-kept)
    data/translations/            translation map and per-record overrides (hand-kept)
    data/generated/               everything the scripts write; safe to delete
"""
from __future__ import annotations

import csv
import json
import os
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SOURCES_FILE = DATA / "sources.csv"
VOCAB = DATA / "vocabularies"
MAPPINGS = DATA / "mappings"
DECISIONS_FILE = DATA / "decisions" / "duplicates.csv"
TRANSLATION_MAP = DATA / "translations" / "translation_map.csv"
TRANSLATION_OVERRIDES = DATA / "translations" / "overrides.csv"
GENERATED = DATA / "generated"
NORMALISED = GENERATED / "normalised"
REPORTS = GENERATED / "reports"
WORKS_JSON = GENERATED / "works.json"
WORKS_CSV = GENERATED / "works.csv"
WORKS_BILINGUAL_JSON = GENERATED / "works_bilingual.json"
TRANSLATION_USAGE = GENERATED / "translation_usage.csv"

# Work fields carried from a source extraction into the master data records
# (SRD 4.1), plus "publication", which only some sources give.
WORK_FIELDS = [
    "title", "author", "supervisor", "thesis_committee_members", "contributors", "date", "subjects_keywords",
    "additional_keywords",
    "abstract_description", "discipline_department", "institution_publisher", "degree",
    "language", "pages", "table_of_contents", "url", "publication",
]
# Fields where a further, different value from a later source is added rather
# than reported as a disagreement.
MULTI_VALUE_FIELDS = {"subjects_keywords", "additional_keywords", "institution_publisher", "language", "url"}
# The roles a person can have on a work (SRD 4.3); each is a Work field holding a name.
RESEARCHER_ROLES = ("author", "supervisor", "thesis_committee_members", "contributors")


# --- files -----------------------------------------------------------------

def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, columns: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Written beside the file and then moved into place, so that a reader never
    # sees a half-written file and an interrupted run leaves the old one whole.
    partial = path.with_name(f".{path.name}.{os.getpid()}.partial")
    with partial.open("w", encoding="utf-8-sig", newline="") as f:  # BOM so spreadsheets detect UTF-8
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    os.replace(partial, path)


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def load_sources() -> list[dict]:
    """The registered sources, in combining order."""
    sources = read_csv(SOURCES_FILE)
    for s in sources:
        s["combining_order"] = int(s["combining_order"])
    orders = [s["combining_order"] for s in sources]
    if len(set(orders)) != len(orders):
        raise SystemExit(f"{SOURCES_FILE}: two sources have the same combining_order")
    return sorted(sources, key=lambda s: s["combining_order"])


# --- text ------------------------------------------------------------------

def clean(text: str) -> str:
    """Unicode NFC, whitespace collapsed. Used wherever text is a lookup key."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text or "")).strip()


def split_values(text: str) -> list[str]:
    """The values of a multi-value field of a source extraction, which are
    separated by ";". Blanks and repeats are dropped; the order is kept."""
    values: list[str] = []
    for part in (text or "").split(";"):
        part = clean(part)
        if part and part not in values:
            values.append(part)
    return values


def has_tamil(text: str) -> bool:
    return any("஀" <= ch <= "௿" for ch in text)


def script(text: str) -> str:
    """'Taml' if the text has Tamil letters, 'Latn' if it has Latin letters, else ''."""
    if has_tamil(text):
        return "Taml"
    return "Latn" if any(ch.isalpha() for ch in text) else ""


_TRANSLIT_MARKS = set("ṟḻḷṉṇṅñāīūēōṭśṣḥṁṃ")


def text_language(text: str, work_language: str = "") -> str:
    """'ta' for Tamil script, 'ta-Latn' for Tamil written in Latin script, else 'en'.

    Latin-script text counts as Tamil when it carries transliteration marks, or
    when the work itself is recorded as being in Tamil. Text with ordinary
    English words in it is English, even if it quotes a transliterated name
    ("A Descriptive analysis of Villipāratam")."""
    if has_tamil(text):
        return "ta"
    if not any(ch.isalpha() for ch in text):
        return ""
    if _ENGLISH_WORDS & set(re.findall(r"[^\W\d_]+", text.lower())):
        return "en"
    if any(ch in _TRANSLIT_MARKS for ch in text.lower()) or "tamil" in work_language.lower():
        return "ta-Latn"
    return "en"


_ENGLISH_WORDS = {"the", "of", "and", "in", "with", "on", "to", "for", "a", "an", "by", "as", "from", "its",
                  "study", "studies", "introduction", "conclusion", "bibliography", "index", "appendix"}

# --- Tamil in Latin script (ISO 15919 style) to Tamil script -----------------

_ISO_CONSONANTS = {
    "k": "க", "ṅ": "ங", "c": "ச", "ñ": "ஞ", "ṭ": "ட", "ṇ": "ண", "t": "த", "n": "ந", "p": "ப",
    "m": "ம", "y": "ய", "r": "ர", "l": "ல", "v": "வ", "ḻ": "ழ", "ḷ": "ள", "ṟ": "ற", "ṉ": "ன",
    "j": "ஜ", "ṣ": "ஷ", "s": "ஸ", "h": "ஹ", "ś": "ஶ",
}
_ISO_VOWELS = {  # vowel -> (independent letter, sign after a consonant)
    "a": ("அ", ""), "ā": ("ஆ", "ா"), "i": ("இ", "ி"), "ī": ("ஈ", "ீ"), "u": ("உ", "ு"), "ū": ("ஊ", "ூ"),
    "e": ("எ", "ெ"), "ē": ("ஏ", "ே"), "o": ("ஒ", "ொ"), "ō": ("ஓ", "ோ"), "ai": ("ஐ", "ை"), "au": ("ஔ", "ௌ"),
}


def latin_to_tamil(text: str) -> str:
    """Tamil script for Tamil written in Latin script with diacritics. The scheme
    is regular, so this is a letter-for-letter conversion, not a translation.
    Returns '' if the text has a letter the scheme does not use."""
    source = unicodedata.normalize("NFC", text).lower()
    out: list[str] = []
    after_consonant = False
    i = 0
    while i < len(source):
        two, one = source[i:i + 2], source[i]
        if two in _ISO_VOWELS or one in _ISO_VOWELS:
            vowel = two if two in _ISO_VOWELS else one
            out.append(_ISO_VOWELS[vowel][1] if after_consonant else _ISO_VOWELS[vowel][0])
            after_consonant = False
            i += len(vowel)
            continue
        if after_consonant:
            out.append("்")  # a consonant with no vowel after it
            after_consonant = False
        if one in _ISO_CONSONANTS:
            out.append(_ISO_CONSONANTS[one])
            after_consonant = True
        elif one == "ḵ":
            out.append("ஃ")
        elif one.isalpha():
            return ""
        else:
            out.append(one)
        i += 1
    if after_consonant:
        out.append("்")
    return "".join(out)


# --- match keys (SRD DD-10): for matching only, never displayed -------------

_TAMIL_CONSONANTS = {
    "க": "k", "ங": "n", "ச": "c", "ஞ": "n", "ட": "t", "ண": "n", "த": "t", "ந": "n",
    "ப": "p", "ம": "m", "ய": "", "ர": "r", "ல": "l", "வ": "v", "ழ": "l", "ள": "l",
    "ற": "r", "ன": "n", "ஜ": "c", "ஷ": "c", "ஸ": "c", "ஶ": "c", "ஹ": "",
}
_LATIN_DIGRAPHS = [("zh", "l"), ("th", "t"), ("dh", "t"), ("ch", "c"), ("sh", "c"), ("ph", "p"),
                   ("bh", "p"), ("kh", "k"), ("gh", "k")]
_LATIN_LETTERS = {
    "b": "p", "c": "c", "d": "t", "f": "p", "g": "k", "j": "c", "k": "k", "l": "l", "m": "m",
    "n": "n", "p": "p", "q": "k", "r": "r", "s": "c", "t": "t", "v": "v", "w": "v", "x": "kc",
    "z": "c",
}


def match_key(text: str) -> str:
    """A rough consonant skeleton that is the same for Tamil script, scholarly
    transliteration and common English spellings of the same words: vowels and
    'y'/'h' are dropped, voiced and unvoiced stops and all n-sounds are merged,
    and repeated letters are collapsed. Digits are kept."""
    out: list[str] = []
    latin = unicodedata.normalize("NFD", text.lower())
    latin = "".join(ch for ch in latin if not unicodedata.combining(ch) or "஀" <= ch <= "௿")
    for old, new in _LATIN_DIGRAPHS:
        latin = latin.replace(old, new)
    for ch in latin:
        if ch in _TAMIL_CONSONANTS:
            out.append(_TAMIL_CONSONANTS[ch])
        elif ch in _LATIN_LETTERS:
            out.append(_LATIN_LETTERS[ch])
        elif ch.isdigit():
            out.append(ch)
    key = "".join(out)
    return re.sub(r"(.)\1+", r"\1", key)


def author_key(author: str) -> str:
    """Match key of the surname: the part before the first comma, or the whole
    name when there is no comma. A note in brackets after the name, such as an
    affiliation, is not part of the name."""
    return match_key(re.sub(r"\([^)]*\)", " ", author).split(",")[0])
