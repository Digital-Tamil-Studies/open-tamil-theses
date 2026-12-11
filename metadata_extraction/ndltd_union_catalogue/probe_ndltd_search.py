#!/usr/bin/env python3
"""Probe the NDLTD Union Catalog search API.

Prints the number of records each query returns, and optionally the first few
titles. Used to learn how the search behaves and to size search terms before
they go into the search strategy.

Usage:
    probe_ndltd_search.py [--titles N] [--param key=value ...] [--suffix TEXT]
                          QUERY [QUERY ...]

--suffix appends TEXT to every query; with a negative clause such as
"-tamil*" it shows how many records a term adds beyond the core terms.

Examples:
    probe_ndltd_search.py tamil tamils "tamil nadu"
    probe_ndltd_search.py --titles 5 --param language=fr tamoul
"""
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://search.ndltd.org/api/search"
USER_AGENT = "Open Tamil Theses"
DELAY_SECONDS = 1.0


def search(query, **params):
    """Run one search and return the decoded JSON response, or {'error': ...}."""
    merged = {"q": query, "page_size": 1}
    merged.update(params)
    url = API + "?" + urllib.parse.urlencode(merged)
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        return {"error": f"HTTP {error.code}"}
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
        return {"error": str(error)}


def main(argv):
    titles = 0
    extra = {}
    queries = []
    suffix = ""
    args = list(argv)
    while args:
        arg = args.pop(0)
        if arg == "--titles":
            titles = int(args.pop(0))
        elif arg == "--suffix":
            suffix = " " + args.pop(0)
        elif arg == "--param":
            key, value = args.pop(0).split("=", 1)
            extra[key] = value
        else:
            queries.append(arg)
    if not queries:
        print(__doc__)
        return 2
    for query in queries:
        query = query + suffix
        result = search(query, **{**extra, "page_size": max(titles, 1)})
        if "error" in result:
            print(f"{'ERR':>7}  {query}   [{result['error']}]")
        else:
            print(f"{result.get('total'):>7}  {query}")
            for item in result.get("items", [])[:titles]:
                title = str(item.get("title"))[:110]
                print(f"           - [{item.get('repo_id')}] {item.get('year')} {title}")
        time.sleep(DELAY_SECONDS)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
