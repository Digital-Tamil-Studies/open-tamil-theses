#!/usr/bin/env python3
"""Stage 5: build the static portal (SRD section 6).

Reads data/generated/works_bilingual.json and researchers.json and writes the
site to site/: every page in Tamil (site/ta/) and in English (site/en/), the
data file the browse page searches, and the assets from site_src/. All links
are relative, so the site works at any address, including a GitHub Pages
project path.

Usage: python3 scripts/build_site.py
"""
from __future__ import annotations

import html
import json
import re
import shutil
from collections import defaultdict

import common as c

SITE = c.ROOT / "site"
SRC = c.ROOT / "site_src"
RESEARCHERS_JSON = c.GENERATED / "researchers.json"
LANGS = ("ta", "en")
MARKER = ".generated-by-build-site"   # only a folder holding this file is ever deleted
ROLES = (("author", "works_as_author"), ("supervisor", "works_as_supervisor"),
         ("thesis_committee_members", "works_as_committee_member"), ("contributors", "works_as_contributor"))

esc = html.escape


def slug(identifier: str) -> str:
    """A file-name-safe form of an id; non-ASCII characters become their code point."""
    return re.sub(r"[^a-z0-9-]", lambda m: f"-u{ord(m.group(0)):x}", identifier.lower())


def other(lang: str) -> str:
    return "en" if lang == "ta" else "ta"


def text_lang(text: str) -> str:
    """The lang attribute for a piece of text."""
    return "ta" if c.has_tamil(text) else "en"


class Site:
    def __init__(self) -> None:
        data = c.read_json(c.WORKS_BILINGUAL_JSON)
        people = c.read_json(RESEARCHERS_JSON)
        self.works = data["works"]
        self.sources = data["sources"]
        self.vocab = {name: {row["id"]: row for row in data[name]}
                      for name in ("degrees", "languages", "institutions", "subjects")}
        self.researchers = {r["id"]: r for r in people["researchers"]}
        self.work_researchers = people["work_researchers"]
        self.strings = {lang: json.loads((SRC / "i18n" / f"{lang}.json").read_text(encoding="utf-8")) for lang in LANGS}
        missing = set(self.strings["ta"]) ^ set(self.strings["en"])
        if missing:
            raise SystemExit(f"Interface text missing in one language: {sorted(missing)}")
        self.by_id = {w["id"]: w for w in self.works}
        self.pages = 0

    # --- text -----------------------------------------------------------------

    def t(self, lang: str, key: str, **values) -> str:
        text = self.strings[lang][key]
        for name, value in values.items():
            text = text.replace("{" + name + "}", str(value))
        return text

    def label(self, kind: str, identifier: str, lang: str) -> str:
        row = self.vocab[kind].get(identifier, {})
        return row.get(f"name_{lang}") or row.get(f"name_{other(lang)}") or identifier

    def source_name(self, source: dict, lang: str) -> str:
        second = source.get("second_language", {}).get("name", [])
        if second and text_lang(source["name"]) != lang:
            return second[0]["text"]
        return source["name"]

    def both(self, work: dict, field: str) -> dict | None:
        """A field's value in each language: {'ta', 'en', 'orig', 'note'}. 'orig'
        is the side the source printed; 'note' says how the other side was made
        ('machine', 'rule' or '')."""
        text = work["fields"].get(field)
        if not text or isinstance(text, list):
            return None
        orig = text_lang(text)
        value = {"ta": "", "en": "", "orig": orig, "note": ""}
        value[orig] = text
        second = work.get("second_language", {}).get(field) or []
        second = [s for s in second if isinstance(s, dict) and s.get("text")]
        if second:
            first = second[0]
            value[other(orig)] = first["text"]
            if first["method"] == "rule":
                value["note"] = "rule"
            elif first["method"] == "machine" and first["reviewed"] != "yes":
                value["note"] = "machine"
        return value

    @staticmethod
    def show(value: dict | None, lang: str) -> str:
        return (value[lang] or value[other(lang)]) if value else ""

    def researcher_name(self, researcher: dict, lang: str) -> str:
        names = researcher["names"] + researcher["transliterations"]
        for name in names:
            if text_lang(name) == lang:
                return name
        return names[0]

    # --- page shell -----------------------------------------------------------

    def page(self, lang: str, path: str, title: str, body: str, nav: str = "", scripts: str = "",
             skip_key: str = "skip_to_content") -> None:
        """Write one page at site/<lang>/<path>."""
        depth = path.count("/") + 1
        root = "../" * depth
        home = "../" * (depth - 1)
        name = self.t(lang, "site_name")

        def item(key: str, href: str, current: bool) -> str:
            mark = ' aria-current="page"' if current else ""
            return f'<a href="{home}{href}"{mark}>{esc(self.t(lang, key))}</a>'

        document = f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} · {esc(name)}</title>
<link rel="stylesheet" href="{root}assets/style.css">
<link rel="alternate" hreflang="{other(lang)}" href="{root}{other(lang)}/{path}">
</head>
<body>
<a class="skip" href="#main">{esc(self.t(lang, skip_key))}</a>
<header class="masthead">
  <div class="brand-block">
    <a class="brand" href="{home}index.html">{esc(name)}</a>
    <p class="byline">{esc(self.t(lang, "site_tagline"))}</p>
  </div>
  <nav aria-label="{esc(name)}">
    {item("nav_browse", "index.html", nav == "browse")}
    {item("nav_sources", "sources.html", nav == "sources")}
    {item("nav_about", "about.html", nav == "about")}
  </nav>
  <a class="language" id="language-switch" href="{root}{other(lang)}/{path}" lang="{other(lang)}" hreflang="{other(lang)}" aria-label="{esc(self.t(lang, "switch_language_label"))}">{esc(self.t(lang, "switch_language"))}</a>
</header>
<main id="main" tabindex="-1">
{body}
</main>
<footer class="colophon"><p>{esc(self.t(lang, "footer_note"))}</p></footer>
<script src="{root}assets/site.js"></script>
{scripts}
</body>
</html>
"""
        target = SITE / lang / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(document, encoding="utf-8")
        self.pages += 1

    # --- pieces ---------------------------------------------------------------

    def work_link(self, work: dict, lang: str, prefix: str) -> str:
        """One row of a list of works on an entity page."""
        title = self.both(work, "title")
        author = self.show(self.both(work, "author"), lang) or self.t(lang, "no_author")
        shown = self.show(title, lang)
        meta = " · ".join(filter(None, [author, work["normalised"]["year"]]))
        return (f'<li><a href="{prefix}work/{slug(work["id"])}.html" lang="{text_lang(shown)}">{esc(shown)}</a>'
                f'<span class="meta">{esc(meta)}</span></li>')

    def work_list(self, ids: list[str], lang: str, prefix: str) -> str:
        works = sorted((self.by_id[i] for i in ids), key=lambda w: self.show(self.both(w, "title"), lang).casefold())
        return '<ol class="worklist">' + "\n".join(self.work_link(w, lang, prefix) for w in works) + "</ol>"

    def note(self, lang: str, kind: str) -> str:
        return f' <span class="note">{esc(self.t(lang, kind))}</span>' if kind else ""

    def pair(self, value: dict, lang: str, link: str = "") -> str:
        """A value in the page's language, with the other-language form beneath
        it, the original identified and a machine-made form marked (FR-11, TR-5)."""
        first = value[lang] or value[other(lang)]
        second = value[other(lang)] if value[lang] and value[other(lang)] else ""
        first_is_original = text_lang(first) == value["orig"]
        shown = f'<a href="{link}">{esc(first)}</a>' if link else esc(first)
        out = f'<span lang="{text_lang(first)}">{shown}</span>'
        if not first_is_original:
            out += self.note(lang, value["note"])
        if second:
            mark = (f' <span class="note">{esc(self.t(lang, "original"))}</span>' if first_is_original is False
                    else self.note(lang, value["note"]))
            out += f'<span class="second" lang="{text_lang(second)}">{esc(second)}{mark}</span>'
        return out

    # --- pages ----------------------------------------------------------------

    def work_page(self, work: dict, lang: str) -> None:
        t = lambda key, **v: esc(self.t(lang, key, **v))  # noqa: E731
        fields, normal = work["fields"], work["normalised"]
        people = self.work_researchers.get(work["id"], {})
        title = self.both(work, "title")
        heading = self.show(title, lang)
        rows: list[tuple[str, str]] = []

        def printed(text: str) -> str:
            return f'<span class="second" lang="{text_lang(text)}">{t("as_printed")}: {esc(text)}</span>'

        for field, key in (("author", "field_author"), ("supervisor", "field_supervisor"),
                           ("thesis_committee_members", "field_committee"), ("contributors", "field_contributors")):
            value = self.both(work, field)
            if value:
                rows.append((t(key), self.pair(value, lang, f'../researcher/{people[field]}.html')))
        if not fields.get("author"):
            rows.insert(0, (t("field_author"), f'<span class="absent">{t("not_stated")}</span>'))

        if normal["degree_id"] or fields.get("degree"):
            group = (f'<a href="../index.html?degree={normal["degree_id"]}">{esc(self.label("degrees", normal["degree_id"], lang))}</a>'
                     if normal["degree_id"] else "")
            rows.append((t("field_degree"), group + (printed(fields["degree"]) if fields.get("degree") else "")))
        if normal["institution_ids"] or fields.get("institution_publisher"):
            names = ", ".join(f'<a href="../institution/{i}.html">{esc(self.label("institutions", i, lang))}</a>'
                              for i in normal["institution_ids"])
            rows.append((t("field_institution"),
                         names + "".join(printed(s) for s in fields.get("institution_publisher", []))))
        if fields.get("date"):
            year = normal["year"]
            shown = (f'<a href="../index.html?from={year}&amp;to={year}">{esc(year)}</a>' if year else "")
            rows.append((t("field_date"), shown + (printed(fields["date"]) if fields["date"] != year else "")))
        else:
            rows.append((t("field_date"), f'<span class="absent">{t("not_stated")}</span>'))
        if normal["language_ids"]:
            names = ", ".join(f'<a href="../index.html?language={i}">{esc(self.label("languages", i, lang))}</a>'
                              for i in normal["language_ids"])
            rows.append((t("field_language"), names + (self.note(lang, "assumed") if normal["language_assumed"] else "")))
        if normal["subject_ids"] or fields.get("subjects_keywords"):
            names = ", ".join(f'<a href="../index.html?subject={i}">{esc(self.label("subjects", i, lang))}</a>'
                              for i in normal["subject_ids"])
            rows.append((t("field_subjects"), names + "".join(printed(s) for s in fields.get("subjects_keywords", []))))
        if fields.get("additional_keywords"):
            second = work.get("second_language", {}).get("additional_keywords") or []
            items = []
            for position, keyword in enumerate(fields["additional_keywords"]):
                translated = second[position][0]["text"] if position < len(second) and second[position] else ""
                extra = f'<span class="second" lang="{text_lang(translated)}">{esc(translated)}</span>' if translated else ""
                items.append(f'<span lang="{text_lang(keyword)}">{esc(keyword)}</span>{extra}')
            rows.append((t("field_additional_keywords"), ", ".join(items)))
        if fields.get("pages"):
            rows.append((t("field_pages"), esc(fields["pages"])))

        contents = fields.get("table_of_contents")
        if contents:
            second = work.get("second_language", {}).get("table_of_contents") or []
            if second and isinstance(second[0], list):
                items = [p.strip() for p in contents.split(" - ") if p.strip()]
                lines = []
                for position, item in enumerate(items):
                    translated = second[position][0]["text"] if position < len(second) and second[position] else ""
                    extra = f'<span class="second" lang="{text_lang(translated)}">{esc(translated)}</span>' if translated else ""
                    lines.append(f'<li><span lang="{text_lang(item)}">{esc(item)}</span>{extra}</li>')
                rows.append((t("field_contents"), '<ol class="contents">' + "".join(lines) + "</ol>"))
            else:
                rows.append((t("field_contents"), self.pair(self.both(work, "table_of_contents"), lang)))
        if fields.get("abstract_description"):
            rows.append((t("field_description"), self.pair(self.both(work, "abstract_description"), lang)))
        if fields.get("publication"):
            rows.append((t("field_publication"), f'<span lang="{text_lang(fields["publication"])}">{esc(fields["publication"])}</span>'))
        for url in fields.get("url", []):
            rows.append((t("field_url"), f'<a href="{esc(url)}" rel="noopener">{esc(url)}</a>'))

        listed = []
        for ref in work["sources"]:
            source = next(s for s in self.sources if s["id"] == ref["source"])
            parts = [f'<a href="../source/{source["id"]}.html">{esc(self.source_name(source, lang))}</a>']
            if ref["source_index"]:
                parts.append(t("source_entry", n=ref["source_index"]))
            if ref["printed_page"]:
                parts.append(t("source_page", n=ref["printed_page"]))
            listed.append("<li>" + ", ".join(parts) + "</li>")

        second_title = ""
        if title[lang] and title[other(lang)]:
            page_is_original = title["orig"] == lang
            mark = self.note(lang, title["note"]) if page_is_original else f' <span class="note">{t("original")}</span>'
            second_title = f'<p class="title-second" lang="{text_lang(title[other(lang)])}">{esc(title[other(lang)])}{mark}</p>'
            if not page_is_original and title["note"]:
                second_title += f'<p class="title-note">{t(title["note"])}</p>'
        details = "\n".join(f"<div><dt>{name}</dt><dd>{value}</dd></div>" for name, value in rows)
        body = f"""<article class="record">
<p class="back"><a href="../index.html" data-back>{t("back_to_results")}</a></p>
<h1 lang="{text_lang(heading)}">{esc(heading)}</h1>
{second_title}
<dl class="details">
{details}
</dl>
<section class="listed" aria-labelledby="listed-heading">
<h2 id="listed-heading">{t("field_sources")}</h2>
<ul>{"".join(listed)}</ul>
</section>
</article>"""
        self.page(lang, f'work/{slug(work["id"])}.html', heading, body, nav="browse")

    def entity_page(self, lang: str, path: str, kind_key: str, name: str, intro: str, sections: list[tuple[str, list[str]]],
                    filter_link: str = "") -> None:
        t = lambda key, **v: esc(self.t(lang, key, **v))  # noqa: E731
        parts = []
        for heading, ids in sections:
            if ids:
                more = (f' <a class="filter-link" href="{filter_link}">{t("filter_these")}</a>' if filter_link else "")
                parts.append(f'<section><h2>{esc(heading)} <span class="count">{t("works_count", n=len(ids))}</span></h2>'
                             f'{more}{self.work_list(ids, lang, "../")}</section>')
        body = f"""<article class="entity">
<p class="kind">{t(kind_key)}</p>
<h1 lang="{text_lang(name)}">{esc(name)}</h1>
{intro}
{"".join(parts)}
</article>"""
        self.page(lang, path, name, body)

    def build(self) -> None:
        if SITE.exists():
            if not (SITE / MARKER).exists():
                raise SystemExit(f"{SITE} exists but was not made by this script; remove it by hand first.")
            shutil.rmtree(SITE)
        SITE.mkdir()
        (SITE / MARKER).write_text("This folder is generated by scripts/build_site.py. Do not edit.\n")
        (SITE / ".nojekyll").write_text("")
        shutil.copytree(SRC / "assets", SITE / "assets")

        by_institution, by_source = defaultdict(list), defaultdict(list)
        for work in self.works:
            for institution in work["normalised"]["institution_ids"]:
                by_institution[institution].append(work["id"])
            for ref in work["sources"]:
                by_source[ref["source"]].append(work["id"])

        for lang in LANGS:
            t = lambda key, **v: esc(self.t(lang, key, **v))  # noqa: E731
            self.browse_page(lang)
            for work in self.works:
                self.work_page(work, lang)
            for identifier, ids in by_institution.items():
                self.entity_page(lang, f"institution/{identifier}.html", "institution_heading",
                                 self.label("institutions", identifier, lang), "",
                                 [(self.t(lang, "works_of_institution"), ids)],
                                 filter_link=f"../index.html?institution={identifier}")
            for source in self.sources:
                description = f'<p class="lede" lang="{text_lang(source["description"])}">{esc(source["description"])}</p>'
                if source["url"]:
                    description += f'<p><a href="{esc(source["url"])}">{esc(source["url"])}</a></p>'
                self.entity_page(lang, f'source/{source["id"]}.html', "source_heading", self.source_name(source, lang),
                                 description, [(self.t(lang, "works_of_source"), by_source[source["id"]])],
                                 filter_link=f'../index.html?source={source["id"]}')
            for researcher in self.researchers.values():
                name = self.researcher_name(researcher, lang)
                others = [n for n in researcher["names"] + researcher["transliterations"] if n != name]
                intro = f'<p class="lede">{t("researcher_note")}</p>'
                if others:
                    intro += (f'<p class="also">{t("also_written")}: '
                              + ", ".join(f'<span lang="{text_lang(n)}">{esc(n)}</span>' for n in others) + "</p>")
                self.entity_page(lang, f'researcher/{researcher["id"]}.html', "researcher_heading", name, intro,
                                 [(self.t(lang, key), researcher["works"][role]) for role, key in ROLES])
            listing = "".join(
                f'<li><a href="source/{s["id"]}.html">{esc(self.source_name(s, lang))}</a>'
                f'<span class="meta">{t("works_count", n=len(by_source[s["id"]]))}</span>'
                f'<p lang="{text_lang(s["description"])}">{esc(s["description"])}</p></li>' for s in self.sources)
            self.page(lang, "sources.html", self.t(lang, "sources_title"),
                      f'<article class="prose"><h1>{t("sources_title")}</h1><p class="lede">{t("sources_intro")}</p>'
                      f'<ul class="sourcelist">{listing}</ul></article>', nav="sources")
            sections = "".join(
                f'<h2>{t(f"help_s{n}_h")}</h2>' + "".join(
                    f"<p>{t(key)}</p>" for key in sorted(self.strings[lang]) if key.startswith(f"help_s{n}_p"))
                for n in range(1, 6))
            self.page(lang, "help.html", self.t(lang, "help_title"),
                      f'<article class="prose"><p class="back"><a href="index.html" data-back>{t("back_to_results")}</a></p>'
                      f'<h1>{t("help_title")}</h1><p class="lede">{t("help_intro")}</p>{sections}</article>', nav="browse")
            self.page(lang, "about.html", self.t(lang, "about_title"),
                      f'<article class="prose"><h1>{t("about_title")}</h1><p class="lede">{t("about_p1")}</p>'
                      f'<p>{t("about_p2")}</p><p>{t("about_p3")}</p></article>', nav="about")

        self.data_file()
        self.root_pages()
        print(f"{self.pages} pages written to {SITE.relative_to(c.ROOT)}/ "
              f"({len(self.works)} works, {len(self.researchers)} researchers, in {len(LANGS)} languages)")

    def browse_page(self, lang: str) -> None:
        t = lambda key, **v: esc(self.t(lang, key, **v))  # noqa: E731
        labels = {
            "subject": {i: self.label("subjects", i, lang) for i in self.vocab["subjects"]},
            "institution": {i: self.label("institutions", i, lang) for i in self.vocab["institutions"]},
            "degree": {i: self.label("degrees", i, lang) for i in self.vocab["degrees"]},
            "language": {i: self.label("languages", i, lang) for i in self.vocab["languages"]},
            "source": {s["id"]: self.source_name(s, lang) for s in self.sources},
        }
        meta = {"lang": lang, "strings": self.strings[lang], "labels": labels, "data": "../data/works.json",
                "fulltext": "../data/fulltext.json"}
        body = f"""<div class="finder">
<section class="search" aria-labelledby="search-label">
  <h1 class="visually-hidden">{t("site_name")}</h1>
  <form id="search-form" role="search" autocomplete="off">
    <label id="search-label" for="q">{t("search_label")}</label>
    <div class="searchbox">
      <input id="q" name="q" type="search" placeholder="{t("search_placeholder")}" enterkeyhint="search">
      <a class="help" href="help.html" title="{t("help_link")}">
        <svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9.5"/><path d="M9.3 9.4a2.8 2.8 0 0 1 5.4 1c0 1.9-2.7 2.3-2.7 4.1"/><circle cx="12" cy="17.6" r="0.6" fill="currentColor"/></svg>
        <span class="visually-hidden">{t("help_link")}</span>
      </a>
    </div>
  </form>
</section>
<div class="workspace">
  <aside id="filters" class="filters" aria-label="{t("filters")}">
    <div class="filters-head">
      <h2>{t("filters")}</h2>
      <button type="button" id="filters-close" class="plain">{t("filters_close")}</button>
    </div>
    <div id="facets"></div>
    <button type="button" id="filters-apply" class="primary"></button>
  </aside>
  <section class="results" aria-labelledby="count">
    <div class="toolbar">
      <p id="count" class="count" role="status" aria-live="polite">{t("loading")}</p>
      <button type="button" id="filters-open" class="plain" aria-controls="filters" aria-expanded="false">{t("filters_open")}</button>
      <label class="sort">{t("sort_label")} <select id="sort"></select></label>
    </div>
    <div id="chips" class="chips"></div>
    <ol id="results" class="resultlist"></ol>
    <div id="more" class="more"></div>
    <noscript><p class="notice">{t("noscript")} <a href="sources.html">{t("nav_sources")}</a></p></noscript>
  </section>
</div>
</div>"""
        scripts = (f'<script id="ott-meta" type="application/json">{json.dumps(meta, ensure_ascii=False).replace("</", "<\\/")}</script>\n'
                   f'<script src="../assets/app.js"></script>')
        self.page(lang, "index.html", self.t(lang, "nav_browse"), body, nav="browse", scripts=scripts,
                  skip_key="skip_to_results")

    @staticmethod
    def second_texts(second) -> list[str]:
        """Every second-language text of a field, however its values are nested."""
        if isinstance(second, dict):
            return [second["text"]] if second.get("text") else []
        return [text for item in second or [] for text in Site.second_texts(item)]

    def data_file(self) -> None:
        """The compact records the browse page searches and filters, and beside
        them the long texts (description and table of contents), which the page
        loads only once someone searches."""
        rows = []
        fulltext = {}
        for work in self.works:
            normal = work["normalised"]
            title, author, supervisor = (self.both(work, f) for f in ("title", "author", "supervisor"))
            row = {
                "i": slug(work["id"]),
                "t": [self.show(title, "ta"), self.show(title, "en")],
                "a": [self.show(author, "ta"), self.show(author, "en")],
                "y": int(normal["year"]) if normal["year"] else 0,
                "d": normal["degree_id"], "n": normal["institution_ids"],
                "j": normal["subject_ids"], "l": normal["language_ids"],
                "r": sorted({ref["source"] for ref in work["sources"]}),
            }
            if supervisor:
                row["s"] = [self.show(supervisor, "ta"), self.show(supervisor, "en")]
            committee = self.both(work, "thesis_committee_members")
            if committee:
                row["m"] = [self.show(committee, "ta"), self.show(committee, "en")]
            long_texts = []
            for field in ("abstract_description", "table_of_contents"):
                if work["fields"].get(field):
                    long_texts.append(work["fields"][field])
                    long_texts += self.second_texts(work.get("second_language", {}).get(field))
            if long_texts:
                fulltext[row["i"]] = " \n ".join(long_texts)
            keywords = work["fields"].get("subjects_keywords", []) + work["fields"].get("additional_keywords", [])
            keywords += [s[0]["text"] for s in work.get("second_language", {}).get("additional_keywords", []) if s]
            if keywords:
                row["k"] = " ".join(keywords)
            rows.append(row)
        target = SITE / "data" / "works.json"
        target.parent.mkdir(parents=True)
        target.write_text(json.dumps(rows, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        (SITE / "data" / "fulltext.json").write_text(
            json.dumps(fulltext, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    def root_pages(self) -> None:
        names = " · ".join(self.strings[lang]["site_name"] for lang in LANGS)
        (SITE / "index.html").write_text(f"""<!doctype html>
<html lang="ta">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(names)}</title>
<script>
(function () {{
  var lang = "ta";
  try {{ if (localStorage.getItem("ott-lang") === "en") lang = "en"; }} catch (e) {{}}
  location.replace(lang + "/index.html" + location.search);
}})();
</script>
<noscript><meta http-equiv="refresh" content="0; url=ta/index.html"></noscript>
<link rel="stylesheet" href="assets/style.css">
</head>
<body>
<main class="prose"><h1>{esc(names)}</h1>
<p><a href="ta/index.html" lang="ta">{esc(self.strings["ta"]["site_name"])}</a></p>
<p><a href="en/index.html" lang="en">{esc(self.strings["en"]["site_name"])}</a></p></main>
</body>
</html>
""", encoding="utf-8")
        blocks = "".join(
            f'<section lang="{lang}"><h1>{esc(self.strings[lang]["not_found_title"])}</h1>'
            f'<p>{esc(self.strings[lang]["not_found_text"])}</p>'
            f'<p><a data-home="{lang}/index.html" href="/">{esc(self.strings[lang]["site_name"])}</a></p></section>'
            for lang in LANGS)
        # A 404 page is served at any address, so it finds the site's root itself.
        (SITE / "404.html").write_text(f"""<!doctype html>
<html lang="ta">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(self.strings["ta"]["not_found_title"])} · {esc(self.strings["en"]["not_found_title"])}</title>
<style>body{{font:1.05rem/1.7 system-ui,"Noto Sans Tamil",sans-serif;max-width:40rem;margin:12vh auto;padding:0 1.25rem;color:#1b2440}}a{{color:#2a3fa3}}section{{margin-bottom:3rem}}</style>
</head>
<body>
<main>{blocks}</main>
<script>
(function () {{
  var parts = location.pathname.split("/"), at = -1;
  for (var i = 0; i < parts.length; i++) if (parts[i] === "ta" || parts[i] === "en") {{ at = i; break; }}
  var root = at > 0 ? parts.slice(0, at).join("/") + "/"
    : (/\\.github\\.io$/.test(location.hostname) && parts.length > 2 ? "/" + parts[1] + "/" : "/");
  document.querySelectorAll("[data-home]").forEach(function (a) {{ a.href = root + a.getAttribute("data-home"); }});
}})();
</script>
</body>
</html>
""", encoding="utf-8")


if __name__ == "__main__":
    Site().build()
