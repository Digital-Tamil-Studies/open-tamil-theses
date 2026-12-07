#!/usr/bin/env python3
"""Extract thesis metadata from "தமிழியல் ஆய்வு" into a CSV file.

Source: sources/TVA_BOK_0025745_தமிழியல்_ஆய்வு.pdf, a scanned book published by
Madurai Kamaraj University. It lists M.Phil. and Ph.D. research in Tamil studies,
arranged by subject.

Layout of the book (PDF page = printed page + 8):

  PDF page 5        Abbreviations of university names (சுருக்கக் குறியீட்டு விளக்கம்).
  PDF pages 84-131  M.Phil. list, entries 1-869. Each entry: number, researcher,
                    title, university abbreviation, and sometimes the year.
  PDF pages 132-224 Ph.D. list, entries 870-2138. As above, plus sometimes the
                    supervisor and an indented paragraph listing the contents.
  PDF pages 225-231 Appendix I, published theses (அச்சேறிய ஆய்வேடுகள்), numbered
                    1-102. Each entry: researcher, title, publication details.
                    These are not new theses. Each is attached to the thesis entry
                    it belongs to, in the "publication" column.
  PDF pages 232-234 Appendix II, a list of libraries. Not extracted.

How it works:

  1. Each page is rendered to a greyscale JPEG with pdftoppm.
  2. Each page image is read and transcribed into one JSON file per page in the
     cache folder. This is done by Claude reading the images inside a Claude Code
     session, following the instructions printed by --print-instructions. This
     script does not call any API.
  3. All cached pages are assembled, in page order, into one CSV.

Usage:

    python extract_tamiliyal_aayvu.py                      # render, report, assemble
    python extract_tamiliyal_aayvu.py --render-only        # only make the page images
    python extract_tamiliyal_aayvu.py --print-instructions # transcription instructions
    python extract_tamiliyal_aayvu.py --assemble-only      # rebuild the CSV from cache
    python extract_tamiliyal_aayvu.py --first-page 84 --last-page 90

Requires pdftoppm (poppler-utils). No Python packages beyond the standard library.
"""

import argparse
import csv
import difflib
import json
import re
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_PDF = SCRIPT_DIR.parent.parent / "sources" / "TVA_BOK_0025745_தமிழியல்_ஆய்வு.pdf"
DEFAULT_OUTPUT = SCRIPT_DIR / "output" / "tamiliyal_aayvu.csv"
DEFAULT_CACHE = SCRIPT_DIR / "cache" / "TVA_BOK_0025745"

SOURCE_NAME = "தமிழியல் ஆய்வு (TVA_BOK_0025745)"
BOOK_TITLE = "தமிழியல் ஆய்வு"  # printed as the running head on left-hand pages
PRINTED_PAGE_OFFSET = 8  # PDF page 85 is printed page 77

# The lists in the book: first PDF page, last PDF page, name, degree, and the
# entry numbers expected. An entry belongs to the page on which it begins, and
# every list starts at the top of a page, so the page decides the list.
THESIS_LISTS = [
    {"first": 84, "last": 131, "name": "எம்.பில்.", "degree": "எம்.பில்.", "numbers": (1, 869)},
    {"first": 132, "last": 224, "name": "பிஎச்.டி.", "degree": "பிஎச்.டி.", "numbers": (870, 2138)},
]
# The second list changes degree twice near its end: a centred degree line is
# printed above these entries (PDF page, entry number), and holds from there on.
DEGREE_LINES = {
    (219, "2069"): "எம்.லிட்.",
    (223, "2130"): "டி.லிட்.",
}
PUBLISHED_LIST = {"first": 225, "last": 231, "name": "இணைப்பு-I அச்சேறிய ஆய்வேடுகள்", "numbers": (1, 102)}
# Appendix I is divided by centred degree lines: its entry numbers, and the
# degrees of the thesis entries they can belong to.
PUBLISHED_DEGREES = {
    (1, 77): ("பிஎச்.டி.", "டி.லிட்."),
    (78, 88): ("எம்.லிட்.",),
    (89, 102): ("எம்.பில்.",),
}
# Title similarity (0-1) needed to attach a published thesis to an entry by the
# same researcher when the titles differ.
SAME_RESEARCHER_TITLE_THRESHOLD = 0.6
FIRST_PAGE = THESIS_LISTS[0]["first"]
LAST_PAGE = PUBLISHED_LIST["last"]

# University abbreviations, from the table on PDF page 5.
UNIVERSITIES = {
    "அ.ப.": "அண்ணாமலைப் பல்கலைக்கழகம்",
    "அ.தெ.ம.ப.": "அன்னை தெரசா மகளிர் பல்கலைக்கழகம்",
    "அ.மு.ப.": "அலிகார் முசுலீம் பல்கலைக்கழகம்",
    "அழ.ப.": "அழகப்பா பல்கலைக்கழகம்",
    "ஆ.ப.": "ஆந்திரப் பல்கலைக்கழகம்",
    "உ.ப.": "உசுமானியா பல்கலைக்கழகம்",
    "உ.த.நி.": "உலகத் தமிழாராய்ச்சி நிறுவனம்",
    "உ.பூ.ப.": "உதயப்பூர் பல்கலைக்கழகம்",
    "க.ப.": "கல்கத்தா பல்கலைக்கழகம்",
    "கே.ப.": "கேரளப் பல்கலைக்கழகம்",
    "கோ.ப.": "கோழிக்கோடு பல்கலைக்கழகம்",
    "ச.ப.ப.": "சர்தார் பட்டேல் பல்கலைக்கழகம்",
    "ச.பூ.ப.": "சபல்பூர் பல்கலைக்கழகம்",
    "செ.ப.": "சென்னைப் பல்கலைக்கழகம்",
    "தி.ப.": "தில்லிப் பல்கலைக்கழகம்",
    "திரு.வே.ப.": "திருவேங்கடவன் பல்கலைக்கழகம்",
    "ப.இ.ப.": "பனாரஸ் இந்துப் பல்கலைக்கழகம்",
    "ப.ப.": "பகல்பூர் பல்கலைக்கழகம்",
    "பா.ப.": "பாரதியார் பல்கலைக்கழகம்",
    "பா.தா.ப.": "பாரதிதாசன் பல்கலைக்கழகம்",
    "ம.கா.ப.": "மதுரை காமராசர் பல்கலைக்கழகம்",
    "மீ.ப.": "மீராட் பல்கலைக்கழகம்",
}

# Abbreviations used in the entries but missing from the table on PDF page 5.
# The expansion is ours, not the book's, and each use is flagged in the notes.
UNIVERSITIES_NOT_IN_TABLE = {
    "த.ப.": "தமிழ்ப் பல்கலைக்கழகம்",  # e.g. entries 2134-2138
}

CSV_COLUMNS = [
    # Work fields from SRD.md section 4.1
    "title",
    "author",
    "supervisor",
    "contributors",
    "date",
    "subjects_keywords",
    "abstract_description",
    "discipline_department",
    "institution_publisher",
    "degree",
    "language",
    "pages",
    "table_of_contents",
    "url",
    "source",
    "source_index_number",
    # Extra columns for checking the extraction
    "institution_code",
    "publication",
    "publication_index_number",
    "source_printed_page",
    "source_pdf_page",
    "extraction_notes",
]

UNMATCHED_COLUMNS = [
    "publication_index_number",
    "author",
    "title",
    "publication",
    "source_printed_page",
    "source_pdf_page",
    "closest_thesis_entry",
    "extraction_notes",
]

ENTRY_FIELDS = [
    "index_number",
    "heading_above",
    "author",
    "title",
    "university_code",
    "year",
    "supervisor",
    "table_of_contents",
    "publication",
    "notes",
]

INSTRUCTIONS = f"""\
Transcribe pages of the scanned Tamil book "தமிழியல் ஆய்வு" into JSON, one file per page.

For PDF page P, read the images page_PPP_250dpi.jpg and the following page (needed
only to finish an entry that runs over). Write page_PPP.json into the cache folder.
Do not use the PDF's text layer: its OCR is unreliable. Read the images.

File format (UTF-8, 2-space indent, literal Tamil characters, keys in this order):

{{
  "pdf_page": P,
  "model": "<model name> (read in a Claude Code session, not via the API)",
  "printed_page_number": "<number printed at the top of the page, or empty>",
  "running_head": "<text printed beside the page number, or empty>",
  "entries": [ {{ {", ".join(f'"{f}": ""' for f in ENTRY_FIELDS)} }} ]
}}

Every entry field is a string. A field the book does not print is "".

Which entries belong to a page: those whose number is printed on that page. An
entry that starts on page P and continues onto P+1 belongs to P and is completed
from P+1. The tail of an entry begun on the previous page is not transcribed.

The three kinds of page:

1. PDF pages {THESIS_LISTS[0]["first"]}-{THESIS_LISTS[0]["last"]}, M.Phil. list. An entry reads
       <number> <researcher>, <title>, <university abbreviation>, <year>.
   The year is often absent, and sometimes the abbreviation is too.

2. PDF pages {THESIS_LISTS[1]["first"]}-{THESIS_LISTS[1]["last"]}, Ph.D. list. An entry reads
       <number> <researcher>, <title>, <university abbreviation>, <year>, <supervisor>,
   often followed by an indented paragraph of topics separated by dashes. That
   paragraph goes into table_of_contents, with the dashes written as " - ".
   Year, supervisor and the paragraph are each often absent.

3. PDF pages {PUBLISHED_LIST["first"]}-{PUBLISHED_LIST["last"]}, Appendix I, published theses. An entry reads
       <number> <researcher>, <title>, <publisher, place, year, pages>.
   Everything after the title goes into publication, as printed. university_code,
   year, supervisor and table_of_contents stay "".

Fields:

- index_number: as printed, including a letter suffix such as "4அ" or "22அ".
- heading_above: a centred subject heading printed directly above this entry
  (for example "சங்க இலக்கியம்"), otherwise "". Do not put the degree line
  ("எம்.பில்." / "பிஎச்.டி.") or the list title here, and do not repeat a heading
  on later entries.
- author: the researcher's name with initials, as printed, for example
  "அப்துல் சத்தார், க." or "கலைச்செல்வி அன்பரசு". Names are printed surname
  first, then a comma, then initials; some have no initials.
- title: the title as printed. Titles may be in Tamil or in English. A title can
  contain commas; the university abbreviation marks where it ends.
- university_code: the abbreviation as printed, for example "செ.ப." or "ம.கா.ப.".
  Known abbreviations: {", ".join(list(UNIVERSITIES) + list(UNIVERSITIES_NOT_IN_TABLE))}.
  If the print drops or misplaces a dot ("ம காப", "செ.ப") and it is plainly one of
  these, write the standard form and say so in notes. Otherwise copy it exactly.
- year: four digits as printed.
- supervisor: as printed, for example "சுந்தரம், மெ." or "மெ.சுந்தரம்".
- notes: anything doubtful, such as an unclear character, a field that could be
  read two ways, a number out of sequence, or a correction you made. Otherwise "".

Rules:

- Copy what is printed. Do not correct spelling, translate, or complete a name.
- Join words that are split across a line break. Tamil text here is broken
  mid-word without a hyphen ("சிந்" / "தனைகள்" is "சிந்தனைகள்").
- Do not include zero-width characters in the text.
- Introductory prose at the start of a list is not an entry.
- When a character cannot be read with confidence, enlarge that part of the
  image, and if it is still uncertain give the best reading and say so in notes.
  When several agents work at once, each keeps its enlargements in its own folder.
"""


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def image_path(cache_dir: Path, page: int, dpi: int) -> Path:
    return cache_dir / "images" / f"page_{page:03d}_{dpi}dpi.jpg"


def cache_path(cache_dir: Path, page: int) -> Path:
    return cache_dir / f"page_{page:03d}.json"


def render_pages(pdf: Path, cache_dir: Path, pages: list[int], dpi: int) -> None:
    """Render each page that has no image yet. One page past the end is rendered
    too, because the last entry on a page may finish on the next."""
    (cache_dir / "images").mkdir(parents=True, exist_ok=True)
    made = 0
    for page in pages + [pages[-1] + 1]:
        target = image_path(cache_dir, page, dpi)
        if target.exists():
            continue
        subprocess.run(
            ["pdftoppm", "-f", str(page), "-l", str(page), "-r", str(dpi), "-cropbox",
             "-gray", "-jpeg", "-singlefile", str(pdf), str(target.with_suffix(""))],
            check=True,
        )
        made += 1
    print(f"Rendered {made} page images into {cache_dir / 'images'}.")


# ---------------------------------------------------------------------------
# Assembly
# ---------------------------------------------------------------------------


def code_key(code: str) -> str:
    """An abbreviation with dots, commas, spaces and zero-width characters removed,
    so that "ம.கா.ப", "ம. கா. ப." and "ம.கா.ப." compare equal."""
    return re.sub(r"[\s.,​-‍]", "", code)


CODE_LOOKUP = {code_key(c): (c, name, True) for c, name in UNIVERSITIES.items()}
CODE_LOOKUP.update({code_key(c): (c, name, False) for c, name in UNIVERSITIES_NOT_IN_TABLE.items()})


def match_key(text: str) -> str:
    """Text reduced to letters and digits, for comparing names and titles."""
    return "".join(ch for ch in text.casefold() if ch.isalnum() or "஀" <= ch <= "௿")


def load_page(cache_dir: Path, page: int) -> dict | None:
    path = cache_path(cache_dir, page)
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    for entry in data["entries"]:
        missing = [f for f in ENTRY_FIELDS if f not in entry]
        if missing:
            sys.exit(f"{path.name}: entry {entry.get('index_number', '?')} lacks {missing}")
    return data


def check_numbers(name: str, numbers: list[str], expected: tuple[int, int]) -> None:
    """Report gaps and repeats in the printed entry numbers of one list."""
    found = [int(m.group()) for n in numbers if (m := re.match(r"\d+", n))]
    # A number outside the list's range is a misprint (the book prints "228" for 928).
    plain = [n for n in found if expected[0] <= n <= expected[1]]
    outside = [n for n in found if not expected[0] <= n <= expected[1]]
    if not plain:
        return
    seen = set(plain)
    gaps = [n for n in range(min(plain), max(plain) + 1) if n not in seen]
    repeats = sorted({n for n in numbers if numbers.count(n) > 1})
    print(f"{name}: {len(numbers)} entries, numbered {min(plain)} to {max(plain)} "
          f"(the full list runs {expected[0]} to {expected[1]}).")
    if gaps:
        print(f"  Numbers not found: {compact(gaps)}")
    if outside:
        print(f"  Numbers printed outside the list's range (misprints): {outside}")
    if repeats:
        print(f"  Numbers found more than once: {repeats}")
    unnumbered = [n for n in numbers if not re.match(r"\d+", n)]
    if unnumbered:
        print(f"  Entries without a usable number: {unnumbered}")


def thesis_rows(cache_dir: Path, pages: list[int], missing_pages: list[int]) -> list[dict]:
    rows: list[dict] = []
    for book_list in THESIS_LISTS:
        subject = ""
        degree = book_list["degree"]
        numbers: list[str] = []
        for page in (p for p in pages if book_list["first"] <= p <= book_list["last"]):
            # Set from the page as well, so that a partial run starts with the right degree.
            for (line_page, _), line_degree in DEGREE_LINES.items():
                if page > line_page:
                    degree = line_degree
            data = load_page(cache_dir, page)
            if data is None:
                missing_pages.append(page)
                subject = ""  # a heading may have been printed on the missing page
                continue
            head = data.get("running_head", "").strip()
            for entry in data["entries"]:
                notes = [entry["notes"].strip()] if entry["notes"].strip() else []
                degree = DEGREE_LINES.get((page, entry["index_number"].strip()), degree)
                if entry["heading_above"].strip():
                    subject = entry["heading_above"].strip()
                elif not subject and head and head != BOOK_TITLE:
                    subject = head
                    notes.append("Subject taken from the running head of the page.")
                printed_code = entry["university_code"].strip()
                code, institution, in_table = CODE_LOOKUP.get(code_key(printed_code), (printed_code, "", True))
                if printed_code and not institution:
                    notes.append(f"Unknown university abbreviation '{printed_code}'.")
                elif not in_table:
                    notes.append(f"'{code}' is not in the book's abbreviation table; expansion supplied.")
                numbers.append(entry["index_number"].strip())
                rows.append(
                    {
                        "title": entry["title"].strip(),
                        "author": entry["author"].strip(),
                        "supervisor": entry["supervisor"].strip(),
                        "contributors": "",  # not given in this source
                        "date": entry["year"].strip(),
                        "subjects_keywords": subject,
                        "abstract_description": "",  # not given in this source
                        "discipline_department": "",  # not given in this source
                        "institution_publisher": institution,
                        "degree": degree,
                        "language": "",  # not stated in this source
                        "pages": "",  # not given in this source
                        # The closing full stop of the paragraph is not part of the contents.
                        "table_of_contents": entry["table_of_contents"].strip().rstrip(".").rstrip(),
                        "url": "",  # not given in this source
                        "source": SOURCE_NAME,
                        "source_index_number": entry["index_number"].strip(),
                        "institution_code": code,
                        "publication": "",
                        "publication_index_number": "",
                        "source_printed_page": page - PRINTED_PAGE_OFFSET,
                        "source_pdf_page": page,
                        "extraction_notes": " ".join(notes),
                    }
                )
        check_numbers(book_list["name"], numbers, book_list["numbers"])
    return rows


def similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b).ratio()


def find_thesis(entry: dict, pool: list[dict], threshold: float) -> tuple[list[dict], str]:
    """The thesis entries in pool that an Appendix I entry belongs to, and how
    they were found ("" for an exact match). More than one entry is returned
    only when the book lists the same thesis twice."""
    author, title = match_key(entry["author"]), match_key(entry["title"])

    def same_as(best: dict) -> list[dict]:
        return [r for r in pool if (r["_author"], r["_title"]) == (best["_author"], best["_title"])]

    found = [r for r in pool if (r["_author"], r["_title"]) == (author, title)]
    if found:
        return found, ""
    found = [r for r in pool if r["_title"] == title]
    if found and len({r["_author"] for r in found}) == 1:
        return found, "matched on title only"
    # Researcher and title together, allowing for small differences in spelling.
    key = author + "|" + title
    scored = [(similarity(key, r["_author"] + "|" + r["_title"]), r) for r in pool]
    score, best = max(scored, key=lambda s: s[0], default=(0.0, None))
    if best and score >= threshold:
        return same_as(best), f"matched approximately (similarity {score:.2f}); check"
    # A thesis is often published under a changed title: same researcher, similar title.
    scored = [(similarity(title, r["_title"]), r) for r in pool if r["_author"] == author]
    score, best = max(scored, key=lambda s: s[0], default=(0.0, None))
    if best and score >= SAME_RESEARCHER_TITLE_THRESHOLD:
        return same_as(best), f"same researcher, similar title (similarity {score:.2f}); check"
    return [], ""


def attach_publications(
    rows: list[dict], cache_dir: Path, pages: list[int], missing_pages: list[int], threshold: float
) -> list[dict]:
    """Add each Appendix I entry to the thesis entry it belongs to. Returns the
    appendix entries for which no thesis entry was found."""
    for row in rows:
        row["_author"], row["_title"] = match_key(row["author"]), match_key(row["title"])

    unmatched: list[dict] = []
    numbers: list[str] = []
    exact = loose = 0
    for page in (p for p in pages if PUBLISHED_LIST["first"] <= p <= PUBLISHED_LIST["last"]):
        data = load_page(cache_dir, page)
        if data is None:
            missing_pages.append(page)
            continue
        for entry in data["entries"]:
            number = entry["index_number"].strip()
            numbers.append(number)
            # The appendix is divided by degree; look only among theses of that degree.
            degrees = next(
                (d for (low, high), d in PUBLISHED_DEGREES.items() if number.isdigit() and low <= int(number) <= high),
                None,
            )
            pool = [r for r in rows if degrees is None or r["degree"] in degrees]
            found, how = find_thesis(entry, pool, threshold)
            exact, loose = exact + (bool(found) and not how), loose + (bool(found) and bool(how))
            if len(found) > 1:
                how = "; ".join(filter(None, [how, "the thesis is listed more than once, as "
                                              + ", ".join(r["source_index_number"] for r in found)]))
            for row in found:
                # A thesis can be published more than once; keep every statement.
                row["publication"] = " | ".join(filter(None, [row["publication"], entry["publication"].strip()]))
                row["publication_index_number"] = " | ".join(filter(None, [row["publication_index_number"], number]))
                extra = [f"Publication {number}: {how}." if how else "",
                         "" if entry["publication"].strip()
                         else f"Publication {number}: listed in Appendix I without publication details.",
                         f"Publication {number}: {entry['notes'].strip()}" if entry["notes"].strip() else ""]
                row["extraction_notes"] = " ".join(filter(None, [row["extraction_notes"], *extra]))
            if not found:
                key = match_key(entry["author"]) + "|" + match_key(entry["title"])
                score, near = max(
                    ((similarity(key, r["_author"] + "|" + r["_title"]), r) for r in rows),
                    key=lambda s: s[0], default=(0.0, None),
                )
                unmatched.append(
                    {
                        "publication_index_number": number,
                        "author": entry["author"].strip(),
                        "title": entry["title"].strip(),
                        "publication": entry["publication"].strip(),
                        "source_printed_page": page - PRINTED_PAGE_OFFSET,
                        "source_pdf_page": page,
                        "closest_thesis_entry": (
                            f"{near['source_index_number']} ({near['degree']}) {near['author']}, {near['title']} "
                            f"(similarity {score:.2f})" if near else ""
                        ),
                        "extraction_notes": entry["notes"].strip(),
                    }
                )
    for row in rows:
        del row["_author"], row["_title"]
    check_numbers(PUBLISHED_LIST["name"], numbers, PUBLISHED_LIST["numbers"])
    if numbers:
        print(f"  Attached to a thesis entry: {exact} exactly, {loose} loosely. Not matched: {len(unmatched)}.")
    return unmatched


def write_csv(path: Path, columns: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # utf-8-sig so spreadsheet programs detect the encoding.
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def assemble(args: argparse.Namespace, pages: list[int]) -> None:
    """Build the CSV from the cached pages and report anything that looks wrong."""
    missing_pages: list[int] = []
    rows = thesis_rows(args.cache_dir, pages, missing_pages)
    unmatched = attach_publications(rows, args.cache_dir, pages, missing_pages, args.match_threshold)

    write_csv(args.output, CSV_COLUMNS, rows)
    print(f"Wrote {len(rows)} entries to {args.output}")
    unmatched_path = args.output.with_name(args.output.stem + "_unmatched_publications.csv")
    if unmatched:
        write_csv(unmatched_path, UNMATCHED_COLUMNS, unmatched)
        print(f"Wrote {len(unmatched)} published theses with no matching entry to {unmatched_path}")
    elif unmatched_path.exists():
        unmatched_path.unlink()

    if missing_pages:
        print(f"{len(missing_pages)} pages are not transcribed yet: {compact(missing_pages)}")
    flagged = sum(1 for r in rows if r["extraction_notes"])
    print(f"{flagged} entries have extraction_notes to review.")


def compact(pages: list[int]) -> str:
    """[84, 85, 86, 90] -> '84-86, 90'."""
    runs: list[list[int]] = []
    for p in sorted(pages):
        if runs and p == runs[-1][1] + 1:
            runs[-1][1] = p
        else:
            runs.append([p, p])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in runs)


# ---------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--pdf", type=Path, default=DEFAULT_PDF, help="The scanned book.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="CSV file to write.")
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE,
                        help="Folder holding page images and per-page JSON.")
    parser.add_argument("--first-page", type=int, default=FIRST_PAGE, help="First PDF page (default %(default)s).")
    parser.add_argument("--last-page", type=int, default=LAST_PAGE, help="Last PDF page (default %(default)s).")
    parser.add_argument("--dpi", type=int, default=250, help="Resolution of the page images.")
    parser.add_argument("--match-threshold", type=float, default=0.85,
                        help="Similarity (0-1) needed to attach a published thesis to an entry "
                             "when researcher and title do not match exactly.")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--render-only", action="store_true", help="Make the page images and stop.")
    action.add_argument("--assemble-only", action="store_true", help="Rebuild the CSV from the cache.")
    action.add_argument("--print-instructions", action="store_true",
                        help="Print the instructions for transcribing a page and stop.")
    args = parser.parse_args()

    if args.print_instructions:
        print(INSTRUCTIONS)
        return
    if not FIRST_PAGE <= args.first_page <= args.last_page <= LAST_PAGE:
        parser.error(f"pages must lie within {FIRST_PAGE}-{LAST_PAGE}")
    pages = list(range(args.first_page, args.last_page + 1))

    if not args.assemble_only:
        if not args.pdf.exists():
            sys.exit(f"PDF not found: {args.pdf}")
        render_pages(args.pdf, args.cache_dir, pages, args.dpi)
        if args.render_only:
            return
    assemble(args, pages)


if __name__ == "__main__":
    main()
