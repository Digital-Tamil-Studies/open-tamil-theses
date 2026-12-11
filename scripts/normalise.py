#!/usr/bin/env python3
"""Stage 2: give Date, Degree, Institution and Subject a normalised value (SRD NM-1..NM-9).

Reads each source extraction named in data/sources.csv and writes
data/generated/normalised/<source id>.csv: the extraction's own columns, unchanged,
plus record_key, year, degree_id, institution_id, institution_ids, subject_ids and language_ids.

Printed values are mapped with the hand-kept files in data/mappings/. A printed
value with no mapping is not guessed: it is listed in
data/generated/reports/unmapped_values.csv, to be added to the mapping file.

Usage: python3 scripts/normalise.py
"""
from __future__ import annotations

import re
from collections import Counter

import common as c

# Which year stands for a range such as "1986-87": "first" or "last".
RANGE_YEAR = "last"

NORMALISED_COLUMNS = ["record_key", "year", "degree_id", "degree_match", "institution_id", "institution_ids", "subject_ids", "language_ids", "language_assumed"]


def load_mapping(name: str, id_column: str, vocabulary: set[str]) -> dict[tuple[str, str], str]:
    """(source id or '*', printed value) -> normalised id(s). An empty id means
    'deliberately no value' and is still a mapping."""
    path = c.MAPPINGS / name
    mapping = {}
    for row in c.read_csv(path):
        ids = c.clean(row[id_column])
        for one in filter(None, ids.split(";")):
            if one not in vocabulary:
                raise SystemExit(f"{path}: '{one}' is not an id in data/vocabularies/")
        mapping[(row["source_id"].strip() or "*", c.clean(row["printed"]))] = ids
    return mapping


def lookup(mapping: dict, source_id: str, printed: str) -> str | None:
    printed = c.clean(printed)
    for key in ((source_id, printed), ("*", printed)):
        if key in mapping:
            return mapping[key]
    return None


def normalise_year(printed: str, year_min: int, year_max: int) -> tuple[str, str]:
    """(year, problem). The year is '' when the printed date cannot be trusted."""
    printed = c.clean(printed)
    if not printed:
        return "", ""
    single = re.fullmatch(r"(\d{4})", printed)
    span = re.fullmatch(r"(\d{4})\s*[-–/]\s*(\d{2}|\d{4})", printed)
    if single:
        year = int(single.group(1))
    elif span:
        first = int(span.group(1))
        last = int(span.group(2)) if len(span.group(2)) == 4 else first // 100 * 100 + int(span.group(2))
        year = first if RANGE_YEAR == "first" else last
    else:
        found = re.search(r"\b(1[89]\d\d|20\d\d)\b", printed)
        if not found:
            return "", "not a year"
        year = int(found.group(1))
    if not year_min <= year <= year_max:
        return "", f"outside {year_min}-{year_max} for this source; probably a misprint"
    return str(year), ""


def main() -> None:
    degrees = {r["id"] for r in c.read_csv(c.VOCAB / "degrees.csv")}
    institutions = {r["id"] for r in c.read_csv(c.VOCAB / "institutions.csv")}
    subjects = {r["id"] for r in c.read_csv(c.VOCAB / "subjects.csv")}
    degree_map = load_mapping("degree_map.csv", "degree_id", degrees)
    degree_match = {c.clean(r["printed"]): r.get("match_degree", "").strip()
                    for r in c.read_csv(c.MAPPINGS / "degree_map.csv")}
    institution_map = load_mapping("institution_map.csv", "institution_id", institutions)
    subject_map = load_mapping("subject_map.csv", "subject_ids", subjects)
    languages = {r["id"] for r in c.read_csv(c.VOCAB / "languages.csv")}
    language_map = load_mapping("language_map.csv", "language_ids", languages)

    unmapped: Counter = Counter()
    date_problems: list[dict] = []
    for source in c.load_sources():
        sid = source["id"]
        rows = c.read_csv(c.ROOT / source["extraction_csv"])
        if not rows:
            raise SystemExit(f"No rows in {source['extraction_csv']} (source '{sid}')")
        seen: Counter = Counter()
        for position, row in enumerate(rows, start=1):
            # A stable key for the entry within its source. A number the source
            # prints twice gets a suffix (SRD DM-1).
            index = c.clean(row.get("source_index_number", "")) or f"row{position}"
            seen[index] += 1
            row["record_key"] = index if seen[index] == 1 else f"{index}-{seen[index]}"

            row["year"], problem = normalise_year(row.get("date", ""), int(source["year_min"]), int(source["year_max"]))
            if problem:
                date_problems.append({"source_id": sid, "record_key": row["record_key"],
                                      "printed": row.get("date", ""), "problem": problem})

            # The institution is looked up by its printed name, or by the printed
            # abbreviation when the extraction could not expand it.
            printed_institution = row.get("institution_publisher", "") or row.get("institution_code", "")
            for column, mapping, printed in (
                ("degree_id", degree_map, row.get("degree", "")),
                ("language_ids", language_map, row.get("language", "")),
            ):
                value = lookup(mapping, sid, printed) if c.clean(printed) else ""
                if value is None:
                    unmapped[(column, sid, c.clean(printed))] += 1
                    value = ""
                row[column] = value
            # Institution and subject can hold several values, separated by ";".
            # Each is mapped on its own, and the ids are gathered in order.
            for column, mapping, printed in (
                ("institution_ids", institution_map, printed_institution),
                ("subject_ids", subject_map, row.get("subjects_keywords", "")),
            ):
                ids: list[str] = []
                for one in c.split_values(printed):
                    value = lookup(mapping, sid, one)
                    if value is None:
                        unmapped[(column, sid, one)] += 1
                        continue
                    ids += [i for i in filter(None, value.split(";")) if i not in ids]
                row[column] = ";".join(ids)
            # The first institution is the one works are compared on (SRD DD-11).
            row["institution_id"] = row["institution_ids"].split(";")[0]
            # A source that prints no language can name the one its works are
            # taken to be in (default_language in data/sources.csv). The value
            # is marked as assumed, and the printed field stays empty.
            row["language_assumed"] = ""
            default = source.get("default_language", "").strip()
            if default and not c.clean(row.get("language", "")):
                if default not in languages:
                    raise SystemExit(f"{c.SOURCES_FILE}: default_language '{default}' is not in languages.csv")
                # A work with an English title is taken to be in English instead.
                if "en" in languages and c.text_language(row.get("title", "")) == "en":
                    default = "en"
                row["language_ids"], row["language_assumed"] = default, "yes"
            # The exact degree, for telling works apart only. An M.Phil. and an
            # M.Litt. are both "masters" in the facet but are different works.
            row["degree_match"] = degree_match.get(c.clean(row.get("degree", "")), "")
        columns = [k for k in rows[0] if k not in NORMALISED_COLUMNS] + NORMALISED_COLUMNS
        c.write_csv(c.NORMALISED / f"{sid}.csv", columns, rows)
        print(f"{sid}: {len(rows)} entries normalised")

    c.write_csv(c.REPORTS / "unmapped_values.csv", ["field", "source_id", "printed", "entries"],
                [{"field": f, "source_id": s, "printed": p, "entries": n}
                 for (f, s, p), n in sorted(unmapped.items(), key=lambda kv: (kv[0][0], -kv[1]))])
    c.write_csv(c.REPORTS / "date_problems.csv", ["source_id", "record_key", "printed", "problem"], date_problems)
    print(f"Printed values with no mapping: {len(unmapped)} ({sum(unmapped.values())} entries); "
          f"dates left without a year: {len(date_problems)}. See {c.REPORTS.relative_to(c.ROOT)}/")


if __name__ == "__main__":
    main()
