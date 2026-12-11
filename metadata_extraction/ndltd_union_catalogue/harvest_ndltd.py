#!/usr/bin/env python3
"""Find Tamil-related thesis records in the NDLTD Union Catalog.

Runs every term in search_terms.json against the catalog's search API,
merges the results into one list of candidate records, notes for each record
which terms found it and in which field the term is visible, and writes the
list to output/ndltd_candidates.json. With --fetch-items it also saves the
full metadata of each candidate.

The strategy behind the terms and tiers is in
Search_strategy_ndltd_union_catalogue.md.

Usage:
    harvest_ndltd.py [--tiers ID[,ID...]] [--fetch-items] [--limit N] [--refresh]

    --tiers        Tiers to run, by id (e.g. 1-name,2-topic). Default: the
                   tiers marked "default" in search_terms.json.
    --fetch-items  Also fetch the full record of each candidate into cache/items/,
                   except those matched only on a person's or institution's name.
    --limit        With --fetch-items, fetch at most N records not yet cached.
    --refresh      Ignore cached search pages and ask the catalog again.
"""
import argparse
import hashlib
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
TERMS_FILE = HERE / "search_terms.json"
CACHE_DIR = HERE / "cache"
OUTPUT_DIR = HERE / "output"

SEARCH_API = "https://search.ndltd.org/api/search"
ITEM_BASE = "https://search.ndltd.org"
USER_AGENT = "Open Tamil Theses"
PAGE_SIZE = 100
DELAY_SECONDS = 1.0
RETRIES = 4

# Fields of a search result in which a term can be seen, strongest first.
TEXT_FIELDS = ("title", "description")
NAME_FIELDS = ("creators", "institution")


def fetch_json(url):
    """GET a URL and decode JSON, retrying on throttling and server errors."""
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    wait = 5.0
    for attempt in range(1, RETRIES + 1):
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                data = json.load(response)
            time.sleep(DELAY_SECONDS)
            return data
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == RETRIES:
                raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == RETRIES:
                raise
        time.sleep(wait)
        wait *= 2
    raise RuntimeError("unreachable")


def cache_path(kind, key):
    digest = hashlib.sha1(key.encode("utf-8")).hexdigest()
    return CACHE_DIR / kind / f"{digest}.json"


def cached_fetch(kind, key, url, refresh=False):
    """Fetch through the cache. Returns (data, came_from_cache)."""
    path = cache_path(kind, key)
    if path.exists() and not refresh:
        return json.loads(path.read_text(encoding="utf-8")), True
    data = fetch_json(url)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data, False


def search_all(term, refresh=False):
    """Return (total reported by the catalog, every item) for one term."""
    items = []
    page = 1
    total = 0
    while True:
        query = urllib.parse.urlencode(
            {"q": term, "page_size": PAGE_SIZE, "page": page, "sort": "date"}
        )
        data, _ = cached_fetch(
            "search", f"{term}|{PAGE_SIZE}|{page}", f"{SEARCH_API}?{query}", refresh
        )
        total = data.get("total") or 0
        batch = data.get("items") or []
        items.extend(batch)
        if not batch or page * PAGE_SIZE >= total:
            return total, items
        page += 1


def item_url(repo_id, oai_identifier):
    """Address of a record's item page.

    The identifier is percent-encoded. The catalog's own links leave it bare,
    which fails for identifiers that contain "//" (SOAS and other Worktribe
    repositories).
    """
    return (f"{ITEM_BASE}/etd/{urllib.parse.quote(str(repo_id), safe='')}/"
            f"{urllib.parse.quote(str(oai_identifier), safe='')}")


def fold(text):
    """Lower-case and strip accents, so 'Pondichéry' matches 'pondichery'."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def term_patterns(term):
    """Turn a search term into regexes that must all match a field's text."""
    patterns = []
    for phrase, word in re.findall(r'"([^"]+)"|(\S+)', fold(term)):
        if phrase:
            body = r"\W+".join(re.escape(w) for w in phrase.split())
        else:
            body = re.escape(word).replace(r"\*", r"\w*")
        patterns.append(re.compile(r"(?<!\w)" + body + r"(?!\w)"))
    return patterns


def fields_showing(term, item):
    """Fields of a search result in which the whole term is visible."""
    patterns = term_patterns(term)
    shown = []
    for field in TEXT_FIELDS + NAME_FIELDS:
        value = item.get(field)
        if isinstance(value, list):
            value = " ; ".join(str(v) for v in value)
        if value and all(p.search(fold(str(value))) for p in patterns):
            shown.append(field)
    return shown


def match_class(fields):
    """Where the evidence for a record lies.

    text   the term is in the title or abstract
    name   the term is only in an author's or institution's name
    other  the term is in neither; the catalog matched it in a field the
           search result does not carry (subjects, or a second abstract)
    """
    if any(f in TEXT_FIELDS for f in fields):
        return "text"
    if any(f in NAME_FIELDS for f in fields):
        return "name"
    return "other"


def load_tiers(wanted):
    tiers = json.loads(TERMS_FILE.read_text(encoding="utf-8"))["tiers"]
    if wanted:
        known = {t["id"] for t in tiers}
        missing = [w for w in wanted if w not in known]
        if missing:
            sys.exit(f"Unknown tier(s): {', '.join(missing)}. Known: {', '.join(sorted(known))}")
        return [t for t in tiers if t["id"] in wanted]
    return [t for t in tiers if t.get("default")]


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--tiers", default="")
    parser.add_argument("--fetch-items", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()

    tiers = load_tiers([t for t in args.tiers.split(",") if t])
    rank = {"text": 0, "other": 1, "name": 2}
    records = {}
    term_report = []

    for tier in tiers:
        for term in tier["terms"]:
            total, items = search_all(term, args.refresh)
            new = 0
            for item in items:
                key = (item.get("repo_id"), item.get("oai_identifier"))
                fields = fields_showing(term, item)
                record = records.get(key)
                if record is None:
                    new += 1
                    record = records[key] = {
                        "repo_id": item.get("repo_id"),
                        "oai_identifier": item.get("oai_identifier"),
                        "item_url": item_url(item.get("repo_id"), item.get("oai_identifier")),
                        "title": item.get("title"),
                        "creators": item.get("creators"),
                        "institution": item.get("institution"),
                        "year": item.get("year"),
                        "degree_level": item.get("degree_level"),
                        "languages": item.get("languages"),
                        "tier": tier["id"],
                        "match_class": None,
                        "matches": [],
                    }
                record["matches"].append(
                    {"tier": tier["id"], "term": term, "fields": fields}
                )
            term_report.append(
                {"tier": tier["id"], "term": term, "total": total,
                 "retrieved": len(items), "new": new}
            )
            print(f"{tier['id']:<10} {total:>6} found {new:>6} new   {term}")

    # A record's class is the strongest evidence among the matches of its
    # first (most specific) tier.
    for record in records.values():
        own = [m for m in record["matches"] if m["tier"] == record["tier"]]
        record["match_class"] = min(
            (match_class(m["fields"]) for m in own), key=rank.__getitem__
        )

    ordered = sorted(
        records.values(),
        key=lambda r: (r["tier"], rank[r["match_class"]], str(r["repo_id"]), str(r["oai_identifier"])),
    )

    if args.fetch_items:
        fetched = 0
        for index, record in enumerate(ordered, 1):
            url = record["item_url"] + "?format=json"
            key = f"{record['repo_id']}|{record['oai_identifier']}"
            if record["match_class"] == "name":
                record["item_cache"] = None
                continue
            if args.limit and fetched >= args.limit and not cache_path("items", key).exists():
                record["item_cache"] = None
                continue
            try:
                _, from_cache = cached_fetch("items", key, url)
            except (urllib.error.URLError, TimeoutError) as error:
                print(f"  could not fetch {record['item_url']}: {error}")
                record["item_cache"] = None
                continue
            fetched += 0 if from_cache else 1
            record["item_cache"] = str(cache_path("items", key).relative_to(HERE))
            if index % 50 == 0:
                print(f"  items: {index}/{len(ordered)}")
        print(f"Fetched {fetched} item records; the rest were already cached.")

    OUTPUT_DIR.mkdir(exist_ok=True)
    out = OUTPUT_DIR / "ndltd_candidates.json"
    out.write_text(
        json.dumps(
            {
                "source": "NDLTD Union Catalog",
                "search_api": SEARCH_API,
                "retrieved_on": time.strftime("%Y-%m-%d"),
                "tiers_run": [t["id"] for t in tiers],
                "terms": term_report,
                "record_count": len(ordered),
                "records": ordered,
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )

    print(f"\n{len(ordered)} candidate records written to {out.relative_to(HERE)}")
    print(f"{'tier':<10} {'text':>6} {'other':>6} {'name':>6} {'all':>6}")
    for tier in tiers:
        counts = {c: 0 for c in rank}
        for record in ordered:
            if record["tier"] == tier["id"]:
                counts[record["match_class"]] += 1
        print(f"{tier['id']:<10} {counts['text']:>6} {counts['other']:>6} "
              f"{counts['name']:>6} {sum(counts.values()):>6}")


if __name__ == "__main__":
    main()
