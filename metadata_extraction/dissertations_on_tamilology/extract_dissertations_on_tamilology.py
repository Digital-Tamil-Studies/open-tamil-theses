#!/usr/bin/env python3
"""Extract thesis records from "Dissertations on Tamilology" into a CSV.

Source: sources/TVA_BOK_0008971_Dissertations_on_Tamilology.pdf, a scanned book
with no text layer. The numbered entries are on PDF pages 10-245 (printed pages
1-236). Each page image is sent to Claude Opus 5.5, which transcribes the
entries; the script then maps them to the Work fields in SRD.md.

Each entry in the book looks like this:

    265  Āṟṟuppaṭaiyil iyaṟkaip piṉṉaṇi T          <- index number, title, language
         Ayisha Begam, M.S MA 1972 K 2 + 114        <- author, degree, year, university, pages
         1 Muṉṉurai 2 Tamiḻ ilakkiyam ...           <- contents list or abstract

How it works:
  1. Each page is rendered to a JPEG with `pdftoppm` (poppler-utils).
  2. The page is sent to the model together with the following page, so an
     entry that runs over a page break can be completed.
  3. The model's answer for each page is cached as JSON. Re-running the script
     only processes pages that are not cached yet.
  4. All cached pages are assembled, in page order, into one CSV.

Usage:
    pip install -r requirements.txt
    export ANTHROPIC_API_KEY=...
    python extract_dissertations_on_tamilology.py                              # all pages
    python extract_dissertations_on_tamilology.py --first-page 10 --last-page 12   # trial run
    python extract_dissertations_on_tamilology.py --assemble-only              # rebuild CSV from cache
"""

import argparse
import base64
import csv
import json
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import anthropic
from pydantic import BaseModel, Field

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_PDF = SCRIPT_DIR.parent.parent / "sources" / "TVA_BOK_0008971_Dissertations_on_Tamilology.pdf"
DEFAULT_OUTPUT = SCRIPT_DIR / "output" / "dissertations_on_tamilology.csv"
DEFAULT_CACHE = SCRIPT_DIR / "cache" / "TVA_BOK_0008971"

MODEL = "claude-opus-5-5"
SOURCE_NAME = "Dissertations on Tamilology (TVA_BOK_0008971)"

# The numbered entries run from PDF page 10 (printed page 1) to PDF page 245
# (printed page 236).
ENTRIES_FIRST_PAGE = 10
ENTRIES_LAST_PAGE = 245
PRINTED_PAGE_OFFSET = 9  # pdf page = printed page + 9

# From the book's "Abbreviations" page (PDF page 9).
UNIVERSITIES = {
    "Ar": "Aligar",
    "Ad": "Allahabad",
    "A": "Annamalai",
    "B": "Banaras Hindu",
    "Ba": "Baroda, M. S. University",
    "Ca": "Calcutta",
    "C": "Calicut",
    "Cn": "Ceylon",
    "Co": "Chicago",
    "D": "Delhi",
    "K": "Kerala",
    "Ld": "Leningrad",
    "L": "London",
    "Lw": "Lucknow",
    "Ms": "Madras",
    "Mi": "Madurai",
    "M": "Malaya",
    "Mw": "Moscow",
    "O": "Oxford",
    "P": "Poona",
    "SL": "Sri Lanka",
    "SV": "Sri Venkateswara",
    "U": "USSR Academy of Sciences, Institute of Oriental Studies",
}
LANGUAGES = {"T": "Tamil", "R": "Russian"}
# The book marks only Tamil (T) and Russian (R) titles; unmarked titles are in English.
UNMARKED_LANGUAGE = "English"

# From the book's "Contents" page (PDF page 8): (first printed page, section, group).
# Used to label entries when no section heading has been seen yet, e.g. when
# only a range of pages is extracted.
SECTIONS = [
    (1, "Dialects", "Grammar and Linguistics"),
    (12, "Grammar", "Grammar and Linguistics"),
    (23, "Language", "Grammar and Linguistics"),
    (41, "Problem", "Grammar and Linguistics"),
    (41, "Review", "Grammar and Linguistics"),
    (42, "Speech", "Grammar and Linguistics"),
    (43, "Tamil and other Languages", "Grammar and Linguistics"),
    (44, "Teaching", "Grammar and Linguistics"),
    (45, "Ancient literature", "Literature"),
    (88, "Commentaries", "Literature"),
    (89, "Devotional literature", "Literature"),
    (99, "Didactic Literature", "Literature"),
    (108, "Epics", "Literature"),
    (144, "Folk Literature", "Literature"),
    (145, "Literary History", "Literature"),
    (149, "Literary Varieties", "Literature"),
    (174, "Modern", "Literature"),
    (206, "Art and Culture", "Other Studies"),
    (215, "History and politics", "Other Studies"),
    (227, "Philosophy and Religion", "Other Studies"),
    (233, "Supplement", ""),
]

# Section headings that are misspelled in the body of the book, mapped to the
# spelling on the Contents page. Keys are casefolded.
HEADING_MISPRINTS = {
    "literary varities": "literary varieties",  # printed page 149, above entry 779
}

# SRD Work fields first, in SRD order, then provenance and review columns.
CSV_COLUMNS = [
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
    "institution_code",
    "subject_group",
    "source_printed_page",
    "source_pdf_page",
    "extraction_notes",
]


class Entry(BaseModel):
    index_number: str = Field(description="The entry's serial number, e.g. '265'.")
    heading_above: str = Field(
        description="Section heading printed directly above this entry on this page "
        "(e.g. 'DIALECTS'), or empty if there is none."
    )
    title: str = Field(description="Title exactly as printed, without the trailing language letter.")
    language_marker: str = Field(
        description="The single capital letter printed after the title: 'T' or 'R'. Empty if none."
    )
    author: str = Field(description="Author name as printed, e.g. 'Palani, N'. Empty if not given.")
    degree: str = Field(description="Degree as printed, e.g. 'MA', 'MLitt', 'PhD'. Empty if not given.")
    year: str = Field(description="Four-digit year. Empty if not given.")
    university_code: str = Field(description="University abbreviation as printed, e.g. 'A', 'Mi'.")
    pages: str = Field(description="Page count as printed, e.g. '131', 'xv + 255'. Empty if not given.")
    abstract: str = Field(description="The annotation, if it is prose describing the work. Else empty.")
    table_of_contents: str = Field(
        description="The annotation, if it is a list of chapters or contents. Else empty."
    )
    notes: str = Field(
        description="Anything a reviewer should check: illegible or doubtful readings, "
        "damaged text, unusual layout. Empty if nothing."
    )


class PageExtraction(BaseModel):
    printed_page_number: str = Field(
        description="Page number printed on the first image, or empty if none is visible."
    )
    entries: list[Entry]


SYSTEM_PROMPT = f"""\
You are transcribing a scanned printed bibliography, "Dissertations on Tamilology", \
into structured records. Your output feeds a catalogue of Tamil theses, so each field \
must match the printed page exactly; people will trace records back to the book.

Layout of an entry:
- Line 1 (bold): a serial number, then the title. The title may wrap over several lines. \
A single capital letter after the title marks the language of the thesis: T = Tamil, \
R = Russian. No letter means the title is in English.
- Line 2 (indented): author, degree, year, university abbreviation, number of pages, in that \
order, e.g. "Ayisha Begam, M.S MA 1972 K 2 + 114". Any of these can be missing; for example \
"MA Mi 54" has no author and no year, and "Palani, N MA 1975 A" has no page count.
- Then, optionally, an indented annotation: either a prose summary of the work, or a list of \
its chapters/contents (often numbered: "1 Phonology 2 Morphophonemics ...").

University abbreviations used in the book: {", ".join(f"{k} = {v}" for k, v in UNIVERSITIES.items())}. \
Use this list to tell the university code apart from author initials and page counts, and to \
read a code that is faint. Return the code, not the name.

A section heading in capitals (for example "DIALECTS") sometimes appears above an entry.

You are given two images: the page to transcribe, then the page that follows it.
- Return every entry whose serial number and title begin on the first image, in order.
- If the last entry on the first image is cut off at the bottom, finish it using the top of \
the second image. Do not return any entry that begins on the second image; the second image \
may also be unrelated material.
- Text at the top of the first image that belongs to an entry begun on an earlier page is \
not a new entry. Leave it out.

Transcription rules:
- Copy the text as printed. Tamil titles are printed in Roman transliteration with diacritics \
(ā ī ū ē ō, ṭ ṇ ṉ ṟ ḷ ḻ ṅ ñ); reproduce the diacritics in Unicode. Do not convert to Tamil \
script, translate, or correct spelling.
- Join words hyphenated across a line break, and join wrapped lines with a single space.
- If a field is not printed, return an empty string. Never fill a gap from general knowledge.
- Put the annotation in `abstract` if it is prose, in `table_of_contents` if it is a list of \
contents. Use only one of the two for a given entry.
- The scans show bleed-through from the reverse side and occasional handwritten marks. \
Ignore both.
- When a reading is doubtful, give your best reading and describe the doubt in `notes`.
"""

USER_PROMPT = (
    "The first image is PDF page {page}; the second is PDF page {next_page}. "
    "Transcribe the entries that begin on the first image."
)
USER_PROMPT_LAST = (
    "This image is PDF page {page}, the last page of entries. "
    "Transcribe the entries that begin on it."
)


def render_page(pdf: Path, page: int, dpi: int, image_dir: Path) -> Path:
    """Render one PDF page to a greyscale JPEG, reusing an existing render."""
    target = image_dir / f"page_{page:03d}_{dpi}dpi.jpg"
    if not target.exists():
        subprocess.run(
            [
                # -cropbox: the scans sit inside a larger blank media box.
                "pdftoppm", "-r", str(dpi), "-cropbox", "-gray", "-jpeg", "-singlefile",
                "-f", str(page), "-l", str(page),
                str(pdf), str(target.with_suffix("")),
            ],
            check=True,
        )
    return target


def image_block(path: Path) -> dict:
    data = base64.standard_b64encode(path.read_bytes()).decode("ascii")
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}}


def extract_page(
    client: anthropic.Anthropic, pdf: Path, page: int, dpi: int, effort: str, cache_dir: Path
) -> dict:
    """Send one page (plus the next) to the model and cache the parsed result."""
    image_dir = cache_dir / "images"
    content = [image_block(render_page(pdf, page, dpi, image_dir))]
    if page < ENTRIES_LAST_PAGE:
        content.append(image_block(render_page(pdf, page + 1, dpi, image_dir)))
        content.append({"type": "text", "text": USER_PROMPT.format(page=page, next_page=page + 1)})
    else:
        content.append({"type": "text", "text": USER_PROMPT_LAST.format(page=page)})

    response = client.messages.parse(
        model=MODEL,
        max_tokens=16000,
        output_config={"effort": effort},
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": content}],
        output_format=PageExtraction,
    )
    if response.stop_reason != "end_turn" or response.parsed_output is None:
        raise RuntimeError(f"incomplete response (stop_reason={response.stop_reason})")

    result = {
        "pdf_page": page,
        "model": response.model,
        "usage": {
            "input_tokens": response.usage.input_tokens,
            "output_tokens": response.usage.output_tokens,
        },
        **response.parsed_output.model_dump(),
    }
    tmp = cache_path(cache_dir, page).with_suffix(".tmp")
    tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(cache_path(cache_dir, page))
    return result


def cache_path(cache_dir: Path, page: int) -> Path:
    return cache_dir / f"page_{page:03d}.json"


def run_extraction(args: argparse.Namespace, pages: list[int]) -> list[int]:
    """Extract every page that is not cached. Returns the pages that failed."""
    todo = [p for p in pages if args.force or not cache_path(args.cache_dir, p).exists()]
    print(f"{len(pages) - len(todo)} pages already cached, {len(todo)} to extract.")
    if not todo:
        return []
    if shutil.which("pdftoppm") is None:
        sys.exit("pdftoppm not found. Install poppler-utils.")
    (args.cache_dir / "images").mkdir(parents=True, exist_ok=True)

    client = anthropic.Anthropic(max_retries=5)
    failed: list[int] = []
    tokens_in = tokens_out = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {
            pool.submit(extract_page, client, args.pdf, p, args.dpi, args.effort, args.cache_dir): p
            for p in todo
        }
        for done, future in enumerate(as_completed(futures), start=1):
            page = futures[future]
            try:
                result = future.result()
            except anthropic.AuthenticationError:
                pool.shutdown(cancel_futures=True)
                sys.exit("Authentication failed. Set ANTHROPIC_API_KEY.")
            except anthropic.RateLimitError as e:
                failed.append(page)
                print(f"[{done}/{len(todo)}] page {page}: rate limited ({e.message})", file=sys.stderr)
            except anthropic.APIStatusError as e:
                failed.append(page)
                print(f"[{done}/{len(todo)}] page {page}: API error {e.status_code} ({e.message})", file=sys.stderr)
            except anthropic.APIConnectionError as e:
                failed.append(page)
                print(f"[{done}/{len(todo)}] page {page}: connection error ({e})", file=sys.stderr)
            except (RuntimeError, subprocess.CalledProcessError) as e:
                failed.append(page)
                print(f"[{done}/{len(todo)}] page {page}: {e}", file=sys.stderr)
            else:
                tokens_in += result["usage"]["input_tokens"]
                tokens_out += result["usage"]["output_tokens"]
                print(f"[{done}/{len(todo)}] page {page}: {len(result['entries'])} entries")
    print(f"Tokens used this run: {tokens_in:,} input, {tokens_out:,} output.")
    return sorted(failed)


def section_for_printed_page(printed_page: int) -> tuple[str, str]:
    """Section in force at the top of a printed page, from the contents table."""
    current = ("", "")
    for start, section, group in SECTIONS:
        if start < printed_page:
            current = (section, group)
    return current


def match_section(heading: str) -> tuple[str, str]:
    """Match a printed heading to the contents table; keep it as printed if unknown."""
    wanted = " ".join(heading.casefold().split())
    wanted = HEADING_MISPRINTS.get(wanted, wanted)
    for _, name, group in SECTIONS:
        if name.casefold() == wanted:
            return name, group
    return heading, ""


def assemble(args: argparse.Namespace, pages: list[int]) -> None:
    """Build the CSV from the cached pages and report anything that looks wrong."""
    rows: list[dict] = []
    missing_pages: list[int] = []
    section, group = section_for_printed_page(pages[0] - PRINTED_PAGE_OFFSET)

    for page in pages:
        path = cache_path(args.cache_dir, page)
        if not path.exists():
            missing_pages.append(page)
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        for entry in data["entries"]:
            heading = entry["heading_above"].strip()
            if heading:
                section, group = match_section(heading)
            code = entry["university_code"].strip()
            marker = entry["language_marker"].strip()
            notes = [entry["notes"].strip()] if entry["notes"].strip() else []
            if code and code not in UNIVERSITIES:
                notes.append(f"Unknown university code '{code}'.")
            if marker and marker not in LANGUAGES:
                notes.append(f"Unknown language marker '{marker}'.")
            rows.append(
                {
                    "title": entry["title"].strip(),
                    "author": entry["author"].strip(),
                    "supervisor": "",  # not given in this source
                    "contributors": "",  # not given in this source
                    "date": entry["year"].strip(),
                    "subjects_keywords": section,
                    "abstract_description": entry["abstract"].strip(),
                    "discipline_department": "",  # not given in this source
                    "institution_publisher": UNIVERSITIES.get(code, ""),
                    "degree": entry["degree"].strip(),
                    "language": LANGUAGES.get(marker, "" if marker else UNMARKED_LANGUAGE),
                    "pages": entry["pages"].strip(),
                    "table_of_contents": entry["table_of_contents"].strip(),
                    "url": "",  # not given in this source
                    "source": SOURCE_NAME,
                    "source_index_number": entry["index_number"].strip(),
                    "institution_code": code,
                    "subject_group": group,
                    "source_printed_page": page - PRINTED_PAGE_OFFSET,
                    "source_pdf_page": page,
                    "extraction_notes": " ".join(notes),
                }
            )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    # utf-8-sig so spreadsheet programs detect the encoding and show diacritics.
    with args.output.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} entries to {args.output}")

    if missing_pages:
        print(f"WARNING: {len(missing_pages)} pages not extracted: {missing_pages}", file=sys.stderr)
    report_numbering(rows)
    flagged = sum(1 for r in rows if r["extraction_notes"])
    if flagged:
        print(f"{flagged} entries have extraction_notes to review.")


def report_numbering(rows: list[dict]) -> None:
    """The book numbers entries consecutively, so gaps and repeats point to errors."""
    numbers = []
    for row in rows:
        if row["source_index_number"].isdigit():
            numbers.append(int(row["source_index_number"]))
        else:
            print(
                f"WARNING: non-numeric index '{row['source_index_number']}' on PDF page "
                f"{row['source_pdf_page']}",
                file=sys.stderr,
            )
    if not numbers:
        return
    seen = set(numbers)
    duplicates = sorted({n for n in numbers if numbers.count(n) > 1})
    gaps = [n for n in range(min(numbers), max(numbers) + 1) if n not in seen]
    print(f"Index numbers run from {min(numbers)} to {max(numbers)}.")
    if duplicates:
        print(f"WARNING: duplicate index numbers: {duplicates}", file=sys.stderr)
    if gaps:
        print(f"WARNING: missing index numbers: {gaps}", file=sys.stderr)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--pdf", type=Path, default=DEFAULT_PDF, help="Source PDF.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="CSV file to write.")
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE,
                        help="Where per-page results and page images are kept.")
    parser.add_argument("--first-page", type=int, default=ENTRIES_FIRST_PAGE,
                        help=f"First PDF page to extract (default {ENTRIES_FIRST_PAGE}).")
    parser.add_argument("--last-page", type=int, default=ENTRIES_LAST_PAGE,
                        help=f"Last PDF page to extract (default {ENTRIES_LAST_PAGE}).")
    parser.add_argument("--dpi", type=int, default=250, help="Resolution for page images.")
    parser.add_argument("--effort", default="medium",
                        choices=["low", "medium", "high", "xhigh", "max"],
                        help="Model effort level. Higher is slower and costs more.")
    parser.add_argument("--workers", type=int, default=4, help="Pages processed in parallel.")
    parser.add_argument("--force", action="store_true", help="Re-extract pages that are already cached.")
    parser.add_argument("--assemble-only", action="store_true",
                        help="Do not call the model; rebuild the CSV from the cache.")
    args = parser.parse_args()
    if not ENTRIES_FIRST_PAGE <= args.first_page <= args.last_page <= ENTRIES_LAST_PAGE:
        parser.error(f"pages must be within {ENTRIES_FIRST_PAGE}-{ENTRIES_LAST_PAGE}")
    return args


def main() -> None:
    args = parse_args()
    pages = list(range(args.first_page, args.last_page + 1))
    failed: list[int] = []
    if not args.assemble_only:
        if not args.pdf.exists():
            sys.exit(f"PDF not found: {args.pdf}")
        failed = run_extraction(args, pages)
    assemble(args, pages)
    if failed:
        sys.exit(f"{len(failed)} pages failed: {failed}. Re-run to retry them.")


if __name__ == "__main__":
    main()
