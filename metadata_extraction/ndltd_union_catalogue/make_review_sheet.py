#!/usr/bin/env python3
"""Build the manual review sheet for the NDLTD candidates.

Reads output/ndltd_candidates.json and the full records in cache/items/, and
writes review/ndltd_review.csv: one row per candidate, with a suggestion and
two columns for the reviewer, `decision` and `notes`.

Running it again keeps whatever the reviewer has entered in `decision` and
`notes` (rows are matched on repo_id and oai_identifier), so the sheet can be
rebuilt after a new harvest without losing work. A reviewed row that a new
harvest no longer returns stays in the sheet, marked "no longer found".

How the sheet is read by later steps:
    decision = accept or reject   the reviewer's word, always followed
    decision blank                the suggestion is followed; a row whose
                                  suggestion is "review" stays undecided and
                                  does not go forward

Usage:
    make_review_sheet.py
"""
import csv
import json
import re
import sys
from pathlib import Path

from harvest_ndltd import HERE, OUTPUT_DIR, cache_path

CANDIDATES = OUTPUT_DIR / "ndltd_candidates.json"
REVIEW_DIR = HERE / "review"
SHEET = REVIEW_DIR / "ndltd_review.csv"
CONTEXT = 160  # characters of abstract shown on each side of the matched word

COLUMNS = [
    "decision", "notes", "suggested", "tier", "match_class", "terms",
    "title", "creators", "institution", "year", "degree", "languages",
    "subjects", "advisors", "context", "item_url", "repo_id", "oai_identifier",
]
CLASS_ORDER = {"text": 0, "other": 1, "name": 2}


def suggestion(record):
    """accept, reject, or review, from the tier and where the term was seen."""
    if record["match_class"] == "name":
        return "reject"
    if record["tier"] == "1-name":
        return "accept"
    return "review"


def term_regex(term):
    """A loose regex for showing a term in context (first word or phrase)."""
    phrase, word = re.findall(r'"([^"]+)"|(\S+)', term)[0]
    if phrase:
        body = r"\W+".join(re.escape(w) for w in phrase.split())
    else:
        body = re.escape(word).replace(r"\*", r"\w*")
    return re.compile(r"(?<!\w)" + body, re.IGNORECASE)


def context(text, terms):
    """The stretch of text around the first matched term, or its opening."""
    text = " ".join((text or "").split())
    if not text:
        return ""
    for term in terms:
        found = term_regex(term).search(text)
        if found:
            start = max(found.start() - CONTEXT, 0)
            end = min(found.end() + CONTEXT, len(text))
            return ("…" if start else "") + text[start:end] + ("…" if end < len(text) else "")
    return text[: 2 * CONTEXT] + ("…" if len(text) > 2 * CONTEXT else "")


def join(values):
    return "; ".join(str(v) for v in values or [] if v)


def load_item(record):
    path = cache_path("items", f"{record['repo_id']}|{record['oai_identifier']}")
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8")).get("display") or {}
    return {}


def load_existing():
    """Rows of the existing sheet, keyed by record."""
    if not SHEET.exists():
        return {}
    with SHEET.open(encoding="utf-8-sig", newline="") as handle:
        return {
            (row["repo_id"], row["oai_identifier"]): row
            for row in csv.DictReader(handle)
        }


def main():
    if not CANDIDATES.exists():
        sys.exit(f"{CANDIDATES} not found. Run harvest_ndltd.py first.")
    records = json.loads(CANDIDATES.read_text(encoding="utf-8"))["records"]
    existing = load_existing()

    rows = []
    without_item = 0
    for record in records:
        key = (str(record["repo_id"]), str(record["oai_identifier"]))
        old = existing.pop(key, {})
        decision, notes = old.get("decision", ""), old.get("notes", "")
        terms = sorted({m["term"] for m in record["matches"] if m["tier"] == record["tier"]})
        item = load_item(record)
        if not item and record["match_class"] != "name":
            without_item += 1
        rows.append({
            "decision": decision,
            "notes": notes,
            "suggested": suggestion(record),
            "tier": record["tier"],
            "match_class": record["match_class"],
            "terms": "; ".join(terms),
            "title": record["title"],
            "creators": join(record["creators"]),
            "institution": record["institution"] or "",
            "year": record["year"] or "",
            "degree": item.get("degree_name") or record["degree_level"] or "",
            "languages": join(record["languages"]),
            "subjects": join(item.get("subjects")),
            "advisors": join(item.get("advisors")),
            "context": context(item.get("abstract"), terms),
            "item_url": record["item_url"],
            "repo_id": key[0],
            "oai_identifier": key[1],
        })

    # A reviewed row that the harvest no longer returns is kept, not lost.
    orphans = [
        {**{c: row.get(c, "") for c in COLUMNS}, "suggested": "no longer found"}
        for row in existing.values()
        if (row.get("decision") or "").strip() or (row.get("notes") or "").strip()
    ]
    rows.extend(orphans)

    rows.sort(key=lambda r: (r["tier"], CLASS_ORDER.get(r["match_class"], 9), r["terms"], r["title"] or ""))

    REVIEW_DIR.mkdir(exist_ok=True)
    with SHEET.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    print(f"{len(rows)} rows written to {SHEET.relative_to(HERE)}")
    counts = {}
    for row in rows:
        effective = row["decision"].strip().lower() or row["suggested"]
        counts[effective] = counts.get(effective, 0) + 1
    for name in sorted(counts):
        print(f"  {name:<8} {counts[name]}")
    kept = sum(1 for r in rows if r["decision"].strip())
    print(f"  ({kept} rows carry a reviewer decision)")
    if without_item:
        print(f"  {without_item} rows have no full record yet; run harvest_ndltd.py --fetch-items")
    if orphans:
        print(f"  {len(orphans)} reviewed rows are no longer returned by the harvest; "
              'kept, marked "no longer found"')

if __name__ == "__main__":
    main()
