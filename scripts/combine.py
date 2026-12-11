#!/usr/bin/env python3
"""Stage 3: combine the normalised sources into master data records
(SRD CB-1..CB-6, DD-1..DD-11).

Sources are taken in their combining order. Each entry is compared with the
master data records built so far, which include the earlier entries of its own
source. An entry that is the same work as an existing record is merged into it,
append only: empty fields are filled, the Source / Source Index pair is added,
and nothing already present is changed. Everything else becomes a new record.

Writes, under data/generated/:
    works.json                         the master data records
    works.csv                          the same, flattened for reading
    reports/duplicates_merged.csv      entries merged into an existing record
    reports/duplicates_uncertain.csv   pairs a person should decide
    reports/differences.csv            values of a later source that disagree

A person's decision goes in data/decisions/duplicates.csv and is applied on
every run.

Usage: python3 scripts/combine.py
"""
from __future__ import annotations

import difflib
from collections import Counter, defaultdict

import common as c

# --- duplicate detection thresholds (similarity of match keys, 0-1) ---------
TITLE_SAME = 0.90         # at or above: the titles are taken to be the same
TITLE_POSSIBLE = 0.80     # at or above: worth a person's look
AUTHOR_SAME = 0.80
AUTHOR_POSSIBLE = 0.60
YEAR_TOLERANCE = 2        # submission and award years of one thesis can differ by this much
SHORT_TITLE = 8          # a title key shorter than this must match exactly
CANDIDATES = 12           # how many of the most similar records are compared
GRAM = 3


def similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b).ratio() if a and b else 0.0


def keys_of(fields: dict, normalised: dict) -> dict:
    return {
        "title": c.match_key(fields.get("title", "")),
        "author": c.author_key(fields.get("author", "")),
        "year": normalised.get("year", ""),
        # The exact degree where the mapping gives one, else the facet value.
        "degree_id": normalised.get("degree_match", "") or normalised.get("degree_id", ""),
        "institution_id": normalised.get("institution_id", ""),
    }


def classify(a: dict, b: dict) -> tuple[str, float, str]:
    """The one duplicate-detection function (SRD DD-11). a and b are the match
    keys of two entries. Returns 'same', 'different' or 'uncertain', the title
    similarity, and the reason."""
    title = similarity(a["title"], b["title"])
    if title < TITLE_POSSIBLE:
        return "different", title, "titles differ"
    if a["degree_id"] and b["degree_id"] and a["degree_id"] != b["degree_id"]:
        return "different", title, "different degrees"
    author = similarity(a["author"], b["author"]) if a["author"] and b["author"] else None
    if author is not None and author < AUTHOR_POSSIBLE:
        return "different", title, "researchers differ"
    if min(len(a["title"]), len(b["title"])) < SHORT_TITLE and a["title"] != b["title"]:
        return "different", title, "short titles that differ"

    other_institution = bool(a["institution_id"] and b["institution_id"] and a["institution_id"] != b["institution_id"])
    # Many theses share a pattern of title ("... - ஓர் ஆய்வு"). A rough title
    # match counts only when the researcher clearly agrees, and a missing
    # researcher only when the title clearly agrees at the same institution.
    if title < TITLE_SAME and (author is None or author < AUTHOR_SAME):
        return "different", title, "titles only roughly alike, researcher not confirmed"
    if author is None and other_institution:
        return "different", title, "no researcher to compare, different institutions"

    doubts = []
    if other_institution:
        doubts.append("institutions differ")
    if a["year"] and b["year"] and abs(int(a["year"]) - int(b["year"])) > YEAR_TOLERANCE:
        doubts.append("years differ")
    if author is None:
        doubts.append("a researcher's name is missing")
    elif author < AUTHOR_SAME:
        doubts.append("researchers' names only roughly alike")
    if title < TITLE_SAME:
        doubts.append("titles only roughly alike")
    if doubts:
        return "uncertain", title, "; ".join(doubts)
    return "same", title, "title and researcher agree"


def load_decisions() -> dict[tuple[str, str], str]:
    """{(entry key, entry key): 'same' | 'different'}, both ways round. An entry
    key is '<source id>:<record key>'."""
    decisions = {}
    for row in c.read_csv(c.DECISIONS_FILE):
        decision = row["decision"].strip().lower()
        if decision not in ("same", "different"):
            raise SystemExit(f"{c.DECISIONS_FILE}: decision must be 'same' or 'different', not '{row['decision']}'")
        a = f"{row['source_a'].strip()}:{row['record_key_a'].strip()}"
        b = f"{row['source_b'].strip()}:{row['record_key_b'].strip()}"
        decisions[(a, b)] = decisions[(b, a)] = decision
    return decisions


def new_record(entry_key: str, source_id: str, row: dict, normalised: dict) -> dict:
    fields = {f: field_value(f, row) for f in c.WORK_FIELDS if field_value(f, row)}
    return {
        # Derived from the first source that has the work and its index there,
        # so the id is the same after every regeneration (SRD DM-1).
        "id": entry_key.replace(":", "-"),
        "fields": fields,
        "field_sources": {f: source_id for f in fields},          # which source each value came from (DD-7)
        "other_script": {},                                       # the same value as another source writes it
        "normalised": {
            "year": normalised["year"],
            "degree_id": normalised["degree_id"],
            "institution_ids": [s for s in normalised["institution_ids"].split(";") if s],
            "subject_ids": [s for s in normalised["subject_ids"].split(";") if s],
            "language_ids": [s for s in normalised["language_ids"].split(";") if s],
            "language_assumed": normalised["language_assumed"] == "yes",
        },
        "sources": [source_ref(source_id, row)],
        "entries": [entry_key],
    }


def field_value(field: str, row: dict):
    """A Work field of a source entry: a list for a multi-value field, else text."""
    if field in c.MULTI_VALUE_FIELDS:
        return c.split_values(row.get(field, ""))
    return c.clean(row.get(field, ""))


def source_ref(source_id: str, row: dict) -> dict:
    return {"source": source_id, "source_index": c.clean(row.get("source_index_number", "")),
            "record_key": row["record_key"], "printed_page": row.get("source_printed_page", ""),
            "pdf_page": row.get("source_pdf_page", "")}


def merge(record: dict, entry_key: str, source_id: str, row: dict, normalised: dict, differences: list) -> None:
    """Add an entry to a record that is the same work. Append only (SRD CB-4):
    nothing already in the record is changed."""
    record["sources"].append(source_ref(source_id, row))
    record["entries"].append(entry_key)

    def differs(field: str, existing: str, new: str) -> None:
        differences.append({"work_id": record["id"], "field": field, "existing_value": existing,
                            "existing_source": record["field_sources"].get(field, ""),
                            "new_value": new, "new_source": source_id, "new_entry": entry_key})

    for field in c.WORK_FIELDS:
        new = field_value(field, row)
        if not new:
            continue
        old = record["fields"].get(field)
        if not old:
            record["fields"][field] = new
            record["field_sources"][field] = source_id
        elif field in c.MULTI_VALUE_FIELDS:
            old.extend(value for value in new if value not in old)
        elif c.match_key(old) == c.match_key(new) and c.script(old) == c.script(new):
            pass  # the same value, give or take punctuation
        elif c.script(old) != c.script(new):
            # The same thing written in the other script is a second original
            # (SRD DM-9), not a disagreement.
            others = record["other_script"].setdefault(field, [])
            if all(o["value"] != new for o in others):
                others.append({"value": new, "source": source_id})
        else:
            differs(field, old, new)

    held = record["normalised"]
    for institution in filter(None, normalised["institution_ids"].split(";")):
        if institution not in held["institution_ids"]:
            held["institution_ids"].append(institution)
    for field in ("year", "degree_id"):
        if normalised[field] and not held[field]:
            held[field] = normalised[field]
        elif normalised[field] and normalised[field] != held[field] and field != "year":  # "date" reports the year
            differs(field + " (normalised)", held[field], normalised[field])
    # A language that a source only assumes gives way to one that a source states.
    assumed = normalised["language_assumed"] == "yes"
    if not assumed and held["language_assumed"] and normalised["language_ids"]:
        held["language_ids"], held["language_assumed"] = [], False
    stated_already = bool(held["language_ids"]) and not held["language_assumed"]
    for language in filter(None, normalised["language_ids"].split(";")):
        if not (assumed and stated_already) and language not in held["language_ids"]:
            held["language_ids"].append(language)
            held["language_assumed"] = assumed
    for subject in filter(None, normalised["subject_ids"].split(";")):
        if subject not in held["subject_ids"]:
            held["subject_ids"].append(subject)


def grams(key: str) -> set[str]:
    return {key[i:i + GRAM] for i in range(max(1, len(key) - GRAM + 1))}


def main() -> None:
    decisions = load_decisions()
    used_decisions: set[tuple[str, str]] = set()
    records: list[dict] = []
    record_keys: list[dict] = []                 # match keys of each record, as first created
    by_entry: dict[str, int] = {}                # entry key -> position of its record
    index: dict[str, set[int]] = defaultdict(set)  # title gram -> records having it
    merged, uncertain, differences = [], [], []

    for source in c.load_sources():
        sid = source["id"]
        rows = c.read_csv(c.NORMALISED / f"{sid}.csv")
        if not rows:
            raise SystemExit(f"{c.NORMALISED / (sid + '.csv')} is missing; run scripts/normalise.py first")
        new_count = 0
        for row in rows:
            entry_key = f"{sid}:{row['record_key']}"
            normalised = {f: row.get(f, "") for f in ("year", "degree_id", "degree_match", "institution_id",
                                                     "institution_ids", "subject_ids",
                                                     "language_ids", "language_assumed")}
            keys = keys_of(row, normalised)

            # Records to compare with: the ones a person has ruled on, and the
            # ones whose titles share most with this entry's.
            ruled = {by_entry[b]: d for (a, b), d in decisions.items() if a == entry_key and b in by_entry}
            shared = Counter(i for g in grams(keys["title"]) for i in index.get(g, ()))
            # Ties are broken by position, so that every run compares the same records.
            closest = sorted(shared, key=lambda i: (-shared[i], i))[:CANDIDATES]
            candidates = sorted(ruled) + [i for i in closest if i not in ruled]

            target, how, doubtful = None, "", []
            for i in candidates:
                if i in ruled:
                    verdict, score, reason = ruled[i], 1.0, "decision in data/decisions/duplicates.csv"
                    used_decisions.update((entry_key, e) for e in records[i]["entries"])
                else:
                    verdict, score, reason = classify(keys, record_keys[i])
                if verdict == "same" and target is None:
                    target, how = i, f"{reason} (title similarity {score:.2f})"
                elif verdict == "uncertain":
                    doubtful.append((i, score, reason))

            if target is not None:
                record = records[target]
                merged.append({"work_id": record["id"], "merged_entry": entry_key, "why": how,
                               "work_title": record["fields"].get("title", ""), "entry_title": row.get("title", ""),
                               "work_author": record["fields"].get("author", ""), "entry_author": row.get("author", "")})
                merge(record, entry_key, sid, row, normalised, differences)
                by_entry[entry_key] = target
                continue

            record = new_record(entry_key, sid, row, normalised)
            records.append(record)
            record_keys.append(keys)
            position = len(records) - 1
            by_entry[entry_key] = position
            for g in grams(keys["title"]):
                index[g].add(position)
            new_count += 1
            for i, score, reason in doubtful:
                other = records[i]
                uncertain.append({
                    "source_a": other["entries"][0].split(":")[0], "record_key_a": other["entries"][0].split(":", 1)[1],
                    "source_b": sid, "record_key_b": row["record_key"], "decision": "",
                    "title_similarity": f"{score:.2f}", "why_uncertain": reason,
                    "title_a": other["fields"].get("title", ""), "title_b": row.get("title", ""),
                    "author_a": other["fields"].get("author", ""), "author_b": row.get("author", ""),
                    "degree_a": other["fields"].get("degree", ""), "degree_b": row.get("degree", ""),
                    "institution_a": "; ".join(other["fields"].get("institution_publisher", [])),
                    "institution_b": row.get("institution_publisher", ""),
                    "date_a": other["fields"].get("date", ""), "date_b": row.get("date", ""),
                })
        print(f"{sid}: {len(rows)} entries, {new_count} new records, {len(rows) - new_count} merged into existing records")

    c.write_json(c.WORKS_JSON, records)
    flat = []
    for r in records:
        line = {f: ("; ".join(v) if isinstance(v, list) else v) for f, v in r["fields"].items()}
        line.update(id=r["id"], year=r["normalised"]["year"], degree_id=r["normalised"]["degree_id"],
                    institution_ids="; ".join(r["normalised"]["institution_ids"]),
                    subject_ids="; ".join(r["normalised"]["subject_ids"]),
                    language_ids="; ".join(r["normalised"]["language_ids"]),
                    sources="; ".join(f"{s['source']}:{s['source_index']}" for s in r["sources"]),
                    other_script="; ".join(f"{f}: {o['value']}" for f, os in r["other_script"].items() for o in os))
        flat.append(line)
    c.write_csv(c.WORKS_CSV, ["id", *c.WORK_FIELDS, "year", "degree_id", "institution_ids", "subject_ids", "language_ids",
                              "sources", "other_script"], flat)
    c.write_csv(c.REPORTS / "duplicates_merged.csv",
                ["work_id", "merged_entry", "why", "work_title", "entry_title", "work_author", "entry_author"], merged)
    c.write_csv(c.REPORTS / "duplicates_uncertain.csv",
                ["source_a", "record_key_a", "source_b", "record_key_b", "decision", "title_similarity",
                 "why_uncertain", "title_a", "title_b", "author_a", "author_b", "degree_a", "degree_b",
                 "institution_a", "institution_b", "date_a", "date_b"], uncertain)
    c.write_csv(c.REPORTS / "differences.csv",
                ["work_id", "field", "existing_value", "existing_source", "new_value", "new_source", "new_entry"],
                differences)

    unused = {tuple(sorted(pair)) for pair in decisions} - {tuple(sorted(pair)) for pair in used_decisions}
    print(f"{len(records)} master data records written to {c.WORKS_JSON.relative_to(c.ROOT)}")
    print(f"Merged: {len(merged)}. Uncertain pairs to decide: {len(uncertain)}. "
          f"Differing values reported: {len(differences)}.")
    if unused:
        print(f"{len(unused)} decisions in {c.DECISIONS_FILE.relative_to(c.ROOT)} matched no pair of entries: "
              + ", ".join(" / ".join(p) for p in sorted(unused)))


if __name__ == "__main__":
    main()
