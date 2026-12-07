#!/usr/bin/env python3
"""Derive researcher records from the names on the works (SRD 4.3).

The sources give nothing about a person but a name, so a researcher record is a
name and the works listed under it. Works are grouped under one researcher only
on evidence:

  - the name is the same once spacing and punctuation are evened out;
  - a work found in two sources gives the name in both scripts, which shows the
    two spellings are one person;
  - a person has recorded that two names are the same, in
    data/decisions/researchers.csv (columns name_a, name_b).

Names that merely look alike are never joined.

Reads data/generated/works_bilingual.json; writes data/generated/researchers.json.

Usage: python3 scripts/researchers.py
"""
from __future__ import annotations

import hashlib
import re

import common as c

RESEARCHERS_JSON = c.GENERATED / "researchers.json"
DECISIONS = c.DATA / "decisions" / "researchers.csv"
ROLES = ("author", "supervisor", "contributors")


def name_key(name: str) -> str:
    """The name with spacing, dots and commas evened out, for exact comparison."""
    return re.sub(r"[\s.,]+", " ", c.clean(name)).strip().casefold()


def main() -> None:
    works = c.read_json(c.WORKS_BILINGUAL_JSON)["works"]
    parent: dict[str, str] = {}
    display: dict[str, str] = {}        # key -> the name as first printed

    def find(key: str) -> str:
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    def add(name: str) -> str:
        key = name_key(name)
        parent.setdefault(key, key)
        display.setdefault(key, c.clean(name))
        return key

    def join(a: str, b: str) -> None:
        a, b = find(add(a)), find(add(b))
        if a != b:
            parent[max(a, b)] = min(a, b)

    for work in works:
        for role in ROLES:
            name = work["fields"].get(role)
            if not name:
                continue
            add(name)
            for other in work["other_script"].get(role, []):
                join(name, other["value"])
    for row in c.read_csv(DECISIONS):
        join(row["name_a"], row["name_b"])

    groups: dict[str, dict] = {}
    for key in sorted(parent):
        root = find(key)
        group = groups.setdefault(root, {
            # Derived from the name, so the id is the same after every regeneration.
            "id": "r" + hashlib.sha1(root.encode("utf-8")).hexdigest()[:10],
            "names": [], "transliterations": [], "works": {role: [] for role in ROLES},
        })
        group["names"].append(display[key])

    for work in works:
        work_researchers = {}
        for role in ROLES:
            name = work["fields"].get(role)
            if not name:
                continue
            group = groups[find(name_key(name))]
            group["works"][role].append(work["id"])
            work_researchers[role] = group["id"]
            for second in work.get("second_language", {}).get(role, []):
                if second["text"] not in group["transliterations"] and second["text"] not in group["names"]:
                    group["transliterations"].append(second["text"])
        work["researchers"] = work_researchers

    c.write_json(RESEARCHERS_JSON, {
        "researchers": list(groups.values()),
        "work_researchers": {w["id"]: w["researchers"] for w in works},
    })
    several = sum(1 for g in groups.values() if len(g["names"]) > 1)
    print(f"{len(groups)} researcher records from {len(parent)} distinct names; "
          f"{several} records join more than one spelling.")


if __name__ == "__main__":
    main()
