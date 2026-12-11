#!/usr/bin/env python3
"""Stage 4: fill in the second language from the translation map (SRD 4.5, TR-1..TR-12).

The translation map (data/translations/translation_map.csv) is hand-kept and is
never regenerated. An entry is identified by its original text, the kind of
field it comes from, and whether it is a translation or a transliteration. This
script only looks entries up; it does not translate.

    python3 scripts/translate.py
        Looks up every translatable value of the master data records and of the
        institution, subject, degree and source lists. Writes
        data/generated/works_bilingual.json and, under data/generated/:
            translation_usage.csv                  where each text is used
            reports/translations_pending.csv       texts with no entry yet
            reports/translations_unused.csv        entries no longer used
            reports/translation_changes.csv        fields whose original changed
                                                   since the previous run

    python3 scripts/translate.py --import-file FILE
        Adds the rows of FILE that have a result to the translation map. FILE has
        the columns of translations_pending.csv; fill in "result" and "method"
        ("machine" or "person"). An entry made or reviewed by a person is never
        replaced by a machine one (TR-6).
"""
from __future__ import annotations

import argparse
import datetime
import fcntl
from collections import Counter
from pathlib import Path

import common as c

MAP_COLUMNS = ["original_text", "original_language", "field_kind", "kind", "result", "method", "reviewed", "date"]
OVERRIDE_COLUMNS = ["work_id", "field", "kind", "result", "method", "reviewed", "date"]

# Work field -> field kind (SRD 4.5). Fields not listed are not translated.
FIELD_KINDS = {
    "title": "Title",
    "author": "Person name",
    "supervisor": "Person name",
    "thesis_committee_members": "Person name",
    "contributors": "Person name",
    "additional_keywords": "Subject",
    "abstract_description": "Description",
    "discipline_department": "Discipline",
    "table_of_contents": "Contents item",
}
CONTENTS_SEPARATOR = " - "   # a table of contents is translated item by item (TR-9)


def wanted_kinds(field_kind: str, language: str) -> list[str]:
    """What a value needs in order to be shown in both languages."""
    if field_kind == "Person name":
        return ["transliteration"]
    if language == "ta-Latn":
        # Tamil that a source gives in Latin script is shown as it stands on the
        # English side. The Tamil side is the same text in Tamil script.
        return ["transliteration"]
    return ["translation"]


def map_key(text: str, field_kind: str, kind: str) -> tuple[str, str, str]:
    return (c.clean(text), field_kind, kind)


def load_map() -> dict[tuple[str, str, str], dict]:
    entries = {}
    for row in c.read_csv(c.TRANSLATION_MAP):
        entries[map_key(row["original_text"], row["field_kind"], row["kind"])] = row
    return entries


def protected(entry: dict) -> bool:
    # "manual" is accepted as another word for "person".
    return entry["method"].strip().lower() in ("person", "manual") or entry["reviewed"].strip().lower() == "yes"


def import_file(path: Path, quiet: bool = False) -> None:
    # Several machine_translate.py runs can import at the same time. Each reads
    # the whole map, adds to it and writes it back, so only one may do that at a
    # time, or one run's entries would be lost or the file damaged.
    c.GENERATED.mkdir(parents=True, exist_ok=True)
    with (c.GENERATED / "translation_map.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        _import_file(path, quiet)


def _import_file(path: Path, quiet: bool) -> None:
    entries = load_map()
    today = datetime.date.today().isoformat()
    added = replaced = kept = skipped = 0
    for row in c.read_csv(path):
        result, method = c.clean(row.get("result", "")), row.get("method", "").strip().lower()
        if not result:
            skipped += 1
            continue
        if method == "manual":
            method = "person"
        if method not in ("machine", "person"):
            raise SystemExit(f"{path}: method must be 'machine' or 'person' for '{row['original_text'][:40]}'")
        key = map_key(row["original_text"], row["field_kind"], row["kind"])
        existing = entries.get(key)
        if existing and protected(existing) and method == "machine":
            kept += 1
            continue
        if existing and c.clean(existing["result"]) == result and existing["method"] == method:
            continue
        added, replaced = added + (existing is None), replaced + (existing is not None)
        entries[key] = {
            "original_text": key[0], "original_language": row.get("original_language", ""),
            "field_kind": key[1], "kind": key[2], "result": result, "method": method,
            "reviewed": row.get("reviewed", "").strip().lower() or ("yes" if method == "person" else "no"),
            "date": today,
        }
    c.write_csv(c.TRANSLATION_MAP, MAP_COLUMNS, list(entries.values()))
    if quiet:
        return
    print(f"Translation map: {added} added, {replaced} replaced, {kept} left alone because a person made or "
          f"reviewed them, {skipped} rows without a result skipped. {len(entries)} entries in all.")


def split_contents(text: str) -> list[str]:
    return [part for part in (p.strip() for p in text.split(CONTENTS_SEPARATOR)) if part]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--import-file", type=Path, help="CSV of translations to add to the map.")
    parser.add_argument("--remove-unused-machine", action="store_true",
                        help="Delete from the map the machine-made, unreviewed entries that nothing uses "
                             "(for example the results of a run made with the wrong settings). "
                             "Entries made or reviewed by a person are always kept.")
    args = parser.parse_args()
    if args.import_file:
        import_file(args.import_file)
        return

    if not c.WORKS_JSON.exists():
        raise SystemExit(f"{c.WORKS_JSON} is missing; run scripts/combine.py first")
    works = c.read_json(c.WORKS_JSON)
    entries = load_map()
    overrides = {(r["work_id"], r["field"], r["kind"]): r for r in c.read_csv(c.TRANSLATION_OVERRIDES)}
    previous = {(r["record_id"], r["field"], r["kind"]): r for r in c.read_csv(c.TRANSLATION_USAGE)}

    usage: list[dict] = []
    pending: dict[tuple, dict] = {}
    used_keys: set[tuple] = set()
    counts: Counter = Counter()

    def resolve(record_id: str, field: str, field_kind: str, text: str, language: str, known: dict) -> list[dict]:
        """The second-language values of one text. `known` holds values that a
        source itself gives ({'transliteration' or 'translation': text})."""
        results = []
        for kind in wanted_kinds(field_kind, language):
            key = map_key(text, field_kind, kind)
            usage.append({"original_text": key[0], "original_language": language, "field_kind": field_kind,
                          "kind": kind, "record_id": record_id, "field": field})
            override = overrides.get((record_id, field, kind))
            if override:
                found, origin = override, "override"
            elif kind in known:
                found, origin = {"result": known[kind], "method": "source", "reviewed": "yes"}, "source"
            else:
                found, origin = entries.get(key), "map"
                # An entry made when the text was taken to be in another language
                # goes the wrong way (English for English) and is not used.
                if found and field_kind != "Person name" and found["original_language"] not in ("", language):
                    found = None
                if found:
                    used_keys.add(key)
                elif kind == "transliteration" and language == "ta-Latn" and field_kind != "Person name":
                    # Tamil in Latin script converts to Tamil script by rule. An
                    # entry in the map, if there is one, has already taken precedence.
                    converted = c.latin_to_tamil(text)
                    if converted:
                        found, origin = {"result": converted, "method": "rule", "reviewed": "no"}, "rule"
            if found and c.clean(found["result"]):
                counts[origin] += 1
                results.append({"kind": kind, "text": c.clean(found["result"]), "method": found["method"],
                                "reviewed": found["reviewed"], "from": origin})
            else:
                counts["pending"] += 1
                item = pending.setdefault(key, {
                    "original_text": key[0], "original_language": language, "field_kind": field_kind,
                    "kind": kind, "result": "", "method": "", "reviewed": "", "uses": 0, "example": f"{record_id} {field}"})
                item["uses"] += 1
        return results

    for work in works:
        second: dict[str, list] = {}
        work_language = " ".join(work["fields"].get("language", []))
        for field, field_kind in FIELD_KINDS.items():
            text = work["fields"].get(field)
            if not text:
                continue
            if isinstance(text, list):
                # A multi-value field is translated value by value (TR-9).
                second[field] = [resolve(work["id"], f"{field}[{n}]", field_kind, item,
                                         c.text_language(item, work_language), {})
                                 for n, item in enumerate(text, start=1)]
                continue
            language = c.text_language(text, work_language)
            # The same value as another source writes it (SRD DM-9): Tamil script
            # beside Latin script. For a name that is its transliteration; for
            # other text it is one only when both are Tamil.
            known = {}
            for other in work["other_script"].get(field, []):
                other_language = c.text_language(other["value"], work_language)
                if field_kind == "Person name" or {language, other_language} == {"ta", "ta-Latn"}:
                    known["transliteration"] = other["value"]
                elif {language, other_language} == {"ta", "en"}:
                    known["translation"] = other["value"]
            if field == "table_of_contents" and CONTENTS_SEPARATOR in text:
                items = split_contents(text)
                second[field] = [resolve(work["id"], f"{field}[{n}]", field_kind, item, language, {})
                                 for n, item in enumerate(items, start=1)]
            else:
                second[field] = resolve(work["id"], field, field_kind, text, language, known)
        work["second_language"] = second

    # The lists that works refer to. A name the list gives in both languages
    # needs no entry; a missing one is looked up like any other text.
    vocabularies = {}
    for name, field_kind in (("degrees", None), ("languages", None), ("institutions", "Institution name"),
                             ("subjects", "Subject")):
        rows = c.read_csv(c.VOCAB / f"{name}.csv")
        for row in rows:
            for have, need, language in (("name_ta", "name_en", "ta"), ("name_en", "name_ta", "en")):
                if row.get(have) and not row.get(need) and field_kind:
                    found = resolve(f"{name}:{row['id']}", "name", field_kind, row[have], language, {})
                    if found:
                        row[need], row[need + "_method"] = found[0]["text"], found[0]["method"]
            if row.get("location"):
                row["location_second_language"] = resolve(f"{name}:{row['id']}", "location", "Place", row["location"],
                                                          c.text_language(row["location"]), {})
        vocabularies[name] = rows
    sources = []
    for source in c.load_sources():
        entry = {k: source[k] for k in ("id", "combining_order", "name", "description", "url")}
        entry["second_language"] = {
            "name": resolve(f"sources:{source['id']}", "name", "Source name", source["name"],
                            c.text_language(source["name"]), {}),
            "description": resolve(f"sources:{source['id']}", "description", "Source description",
                                   source["description"], c.text_language(source["description"]), {}),
        } if source["name"] else {}
        sources.append(entry)

    c.write_json(c.WORKS_BILINGUAL_JSON, {"works": works, "sources": sources, **vocabularies})

    # Fields whose original text changed since the previous run (TR-7, TR-11).
    changes = []
    for item in usage:
        before = previous.get((item["record_id"], item["field"], item["kind"]))
        if before and before["original_text"] != item["original_text"]:
            old = entries.get(map_key(before["original_text"], before["field_kind"], before["kind"]))
            changes.append({"record_id": item["record_id"], "field": item["field"], "kind": item["kind"],
                            "previous_text": before["original_text"], "new_text": item["original_text"],
                            "previous_result": old["result"] if old else "",
                            "previous_made_or_reviewed_by_a_person": "yes" if old and protected(old) else "no"})
    unused = [e for key, e in entries.items() if key not in used_keys]
    if args.remove_unused_machine:
        removed = [e for e in unused if not protected(e)]
        kept = [e for key, e in entries.items() if key in used_keys or protected(e)]
        c.write_csv(c.TRANSLATION_MAP, MAP_COLUMNS, kept)
        c.write_csv(c.REPORTS / "translations_removed.csv", MAP_COLUMNS, removed)
        print(f"Removed {len(removed)} unused machine entries from the translation map "
              f"(listed in reports/translations_removed.csv); {len(kept)} entries remain.")
        unused = [e for e in unused if protected(e)]

    c.write_csv(c.TRANSLATION_USAGE, ["original_text", "original_language", "field_kind", "kind", "record_id", "field"], usage)
    c.write_csv(c.REPORTS / "translations_pending.csv",
                [*MAP_COLUMNS[:-1], "uses", "example"],
                sorted(pending.values(), key=lambda p: (p["field_kind"], -p["uses"], p["original_text"])))
    c.write_csv(c.REPORTS / "translations_unused.csv", MAP_COLUMNS, unused)
    c.write_csv(c.REPORTS / "translation_changes.csv",
                ["record_id", "field", "kind", "previous_text", "new_text", "previous_result",
                 "previous_made_or_reviewed_by_a_person"], changes)

    print(f"{len(works)} works written to {c.WORKS_BILINGUAL_JSON.relative_to(c.ROOT)}")
    print(f"Second-language values: {counts['map']} from the map, {counts['rule']} converted by rule, {counts['source']} given by a source, "
          f"{counts['override']} from overrides, {counts['pending']} still wanted "
          f"({len(pending)} distinct texts in reports/translations_pending.csv).")
    by_kind = Counter(p["field_kind"] + " " + p["kind"] for p in pending.values())
    for name, n in sorted(by_kind.items()):
        print(f"  wanted: {n:5d}  {name}")
    print(f"Map entries no longer used: {len(unused)}. Fields whose original changed since the last run: {len(changes)}.")


if __name__ == "__main__":
    main()
