#!/usr/bin/env python3
"""Reshape the raw tamilaivugal.org extraction towards the portal's Work fields.

Reads the raw CSV and writes a processed CSV beside it; the raw file is never
modified, so the script can be run again at any time.

What it does:
  - contributors       -> thesis_committee_members
  - affiliated_college -> appended to institution_publisher as a further value
  - record_type        -> degree
  - listing_page_url   -> appended to url as a further value
  - subcategory        -> additional_keywords
  - a supervisor value that only says no name is given ("பெயர் இல்லை ...") is
    emptied, and the printed text is kept in extraction_notes

Values are otherwise copied as the source gives them. Multi-value fields are
joined with "; ", as in data/generated/works.csv.

Usage:
  python3 process_tamilaivugal.py [INPUT_CSV] [OUTPUT_CSV]
"""

import argparse
import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_INPUT = HERE / "tamilaivugal_theses.csv"
DEFAULT_OUTPUT = HERE / "output" / "tamilaivugal.csv"

SEPARATOR = "; "
NO_NAME = "பெயர் இல்லை"

# Plain renames: raw column -> output column.
RENAMES = {
    "contributors": "thesis_committee_members",
    "record_type": "degree",
    "subcategory": "additional_keywords",
}

# Raw columns folded into another column as a further value: raw -> target.
MERGES = {
    "affiliated_college": "institution_publisher",
    "listing_page_url": "url",
}

OUTPUT_COLUMNS = [
    "title",
    "author",
    "supervisor",
    "thesis_committee_members",
    "date",
    "subjects_keywords",
    "additional_keywords",
    "abstract_description",
    "discipline_department",
    "institution_publisher",
    "degree",
    "table_of_contents",
    "url",
    "source",
    "source_index_number",
    "source_record_id",
    "institution_city",
    "institution_district",
    "author_city",
    "extraction_notes",
]


def add_value(existing: str, extra: str) -> str:
    """Append `extra` to a multi-value field, skipping blanks and repeats."""
    existing, extra = existing.strip(), extra.strip()
    if not extra:
        return existing
    values = [v for v in existing.split(SEPARATOR) if v]
    if extra not in values:
        values.append(extra)
    return SEPARATOR.join(values)


def process_row(raw: dict) -> dict:
    row = {RENAMES.get(column, column): value for column, value in raw.items()}
    for column, target in MERGES.items():
        row[target] = add_value(row.get(target, ""), row.pop(column, ""))
    # The site prints "பெயர் இல்லை" (no name) where it has no supervisor.
    if row.get("supervisor", "").strip().startswith(NO_NAME):
        note = f'supervisor printed as "{row["supervisor"].strip()}"'
        row["extraction_notes"] = "; ".join(filter(None, [row.get("extraction_notes", "").strip(), note]))
        row["supervisor"] = ""
    return {column: row.get(column, "") for column in OUTPUT_COLUMNS}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("input", nargs="?", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("output", nargs="?", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    csv.field_size_limit(sys.maxsize)
    with args.input.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        expected = set(RENAMES) | set(MERGES) | set(MERGES.values())
        missing = sorted(expected - set(reader.fieldnames or []))
        if missing:
            print(f"error: {args.input} lacks column(s): {', '.join(missing)}", file=sys.stderr)
            return 1
        raw_rows = list(reader)

    # A separator already inside a value would later be read as two values.
    for column in list(MERGES) + list(MERGES.values()):
        clashes = [r["source_index_number"] for r in raw_rows if ";" in r[column]]
        if clashes:
            print(f"warning: ';' inside {column} for {len(clashes)} record(s): "
                  f"{', '.join(clashes[:10])}", file=sys.stderr)

    rows = [process_row(raw) for raw in raw_rows]

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    two_institutions = sum(SEPARATOR in r["institution_publisher"] for r in rows)
    college_only = sum(
        bool(raw["affiliated_college"].strip()) and not raw["institution_publisher"].strip()
        for raw in raw_rows
    )
    print(f"read    {len(raw_rows)} records from {args.input}")
    print(f"wrote   {len(rows)} records to {args.output}")
    print(f"institution_publisher: {two_institutions} with university and college, "
          f"{college_only} with college only")
    print(f"supervisor: {sum('supervisor printed as' in r['extraction_notes'] for r in rows)} placeholders emptied")
    print(f"thesis_committee_members: {sum(bool(r['thesis_committee_members']) for r in rows)} filled")
    print(f"additional_keywords: {sum(bool(r['additional_keywords']) for r in rows)} filled")
    return 0


if __name__ == "__main__":
    sys.exit(main())
