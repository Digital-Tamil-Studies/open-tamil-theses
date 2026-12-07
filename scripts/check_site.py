#!/usr/bin/env python3
"""Check the built site: every internal link resolves, and every work has a
page in both languages.

Usage: python3 scripts/check_site.py
"""
from __future__ import annotations

import json
import re
import sys
from urllib.parse import unquote, urlsplit

import common as c

SITE = c.ROOT / "site"
LINK = re.compile(r'(?:href|src)="([^"]+)"')


def main() -> None:
    if not SITE.exists():
        sys.exit("site/ does not exist; run scripts/build_site.py first")
    pages = sorted(SITE.rglob("*.html"))
    broken: list[str] = []
    checked = 0
    for page in pages:
        if page.name == "404.html":
            continue  # its links are set by script, because it is served at any address
        for target in LINK.findall(page.read_text(encoding="utf-8")):
            parts = urlsplit(target)
            if parts.scheme or target.startswith(("#", "//", "mailto:")):
                continue
            checked += 1
            path = (page.parent / unquote(parts.path)).resolve()
            if not path.is_file():
                broken.append(f"{page.relative_to(SITE)} -> {target}")

    rows = json.loads((SITE / "data" / "works.json").read_text(encoding="utf-8"))
    missing = [f"{lang}/work/{row['i']}.html" for row in rows for lang in ("ta", "en")
               if not (SITE / lang / "work" / f"{row['i']}.html").is_file()]

    print(f"{len(pages)} pages, {checked} internal links checked, {len(rows)} works in the data file.")
    for line in broken[:20] + missing[:20]:
        print("  PROBLEM:", line)
    if broken or missing:
        sys.exit(f"{len(broken)} broken links, {len(missing)} missing work pages")
    print("No broken links; every work has a page in both languages.")


if __name__ == "__main__":
    main()
