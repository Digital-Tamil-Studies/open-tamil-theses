# NDLTD Union Catalog — access methods and search strategy

Findings from exploring the catalog on 2026-12-07, and the strategy for retrieving records about Tamil, the Tamil language, and Tamil-speaking people.

## 1. The catalog

- 4,290,169 public thesis records from 469 source repositories.
- **No Indian or Sri Lankan repository is among them** (Shodhganga is not included). The Tamil-related records come from universities elsewhere: SOAS, the French national thesis index (STAR), McGill, NUS, Nanyang, OhioLINK and others. This source therefore complements the printed bibliographies; it does not overlap much with them.
- All interfaces are read-only and need no key or registration. The terms of service ask that use not degrade the service and that each record's own rights statement be respected when its metadata or abstract is reused.

## 2. Ways to get records

| Interface | Address | What it gives | Use here |
|---|---|---|---|
| Search API | `https://search.ndltd.org/api/search?q=…` | JSON. Per record: title, abstract, authors, institution, year, degree level, languages, rights, links. Up to 100 per page; deep paging works. | **Finding** records. |
| Item record | `https://search.ndltd.org/etd/<repo>/<oai-identifier>?format=json` (or `jsonld`) | The full record: everything above plus advisors, committee chairs and members, degree name, discipline, department, subjects, identifiers (handle, DOI, OCLC), rights, and every source statement with its Dublin Core key. | **Extracting** each record found. |
| OAI-PMH | `https://union.ndltd.org/oai-pmh/` | XML, `oai_dc` only, 100 per page. Sets per repository (`repo:<id>`), `from`/`until` dates, deleted-record tombstones. | Later, for **updates**. Not for finding. |
| MCP | `POST https://search.ndltd.org/mcp` | Tools `search_etds`, `get_etd`, `list_repositories`. Same data as the two JSON interfaces; page size capped at 50. | Only for the repository list. |
| RSS, sitemaps | `https://union.ndltd.org/rss/`, `https://search.ndltd.org/sitemap.xml` | Recent additions; every item URL. | Not needed. |

Why not OAI-PMH for the main work: it has no search, so finding Tamil records means harvesting all 4.3 million (about 43,000 requests), and `oai_dc` flattens the record — an advisor arrives as an unlabelled `dc:description` beside the abstract. The item record keeps the advisor, committee, degree, and identifier fields apart, which is what the Work entity needs (Identifier, Rights, Thesis Committee Members).

OAI-PMH is the right tool afterwards: `ListIdentifiers` with `from=<last harvest>` shows what changed or was deleted. Note the catalog's earliest datestamp is 2026-11-16, so it was rebuilt recently and totals may still be moving.

## 3. How the search behaves

Tested with `probe_ndltd_search.py`. Counts are from 2026-12-07.

| Behaviour | Evidence |
|---|---|
| Searches title, abstract, authors, institution, and subjects together. Field-specific queries (`title:tamil`) return nothing. | An author named Tamilselvan matches `tamil*`. |
| Case does not matter. | `tamil`, `Tamil`, `TAMIL`: 618 each. |
| **No stemming.** Each word form is separate. | `tamil` 618, `tamils` 72, `tamoul` 20, `tamoule` 16. |
| Trailing wildcard works. | `tamil*` 694. |
| Leading wildcard works but is useless here. | `*tamil*` adds 159 records, nearly all "glutamil" (Spanish/Portuguese biochemistry). |
| Several words mean AND. | `tamil nadu` 226. |
| Quotes make a phrase. | `"sri lankan tamil"` 34, against 579 unquoted. |
| `-word` and `NOT word` exclude. | `tamil -nadu` 392 = 618 − 226. |
| **A plain `OR` is treated as AND.** It works only inside a required group: `+(a OR b)`. | `tamil OR tamils` 57 (same as AND); `+(tamil OR tamils)` 633. |
| Fuzzy `~` is far too loose. | `tamil~1` 11,270. |
| Other scripts are searchable, but Tamil script finds nothing. | `中国` 1,006; `タミル*` 3; `தமிழ*` 0. |
| The `language` filter matches the source's raw label, not a normalised code. | `en`, `eng`, `English`, `en_US` are separate values; `language=ta` gives 1 record. Do not filter by language. |
| `degree_level` is empty for most records. | 351 of 618 "tamil" records are "unspecified". Do not filter by degree. |

Consequences for the strategy: every word form has to be covered by a wildcard or listed; filters cannot be trusted to narrow by language or degree; and it is simpler and safer to send one query per term and merge the results ourselves than to build long OR queries — it also records which term found each record.

## 4. Search strategy

### Terms, in four tiers

The terms are in `search_terms.json`. Each is its own query.

| Tier | What it is | Terms | Records found | Run by default |
|---|---|---|---|---|
| 1 — Name | The word Tamil in any language or script: `tamil*` (covers Tamil, Tamils, Tamilnadu, Tamilian, tamilisch, tamilština), `tamoul*` (French), `tâmil*`, `tamiḻ*`, `tamizh*`, `thamizh*`, `thamil*`, `タミル*`, `ταμίλ*`, and Russian, Chinese, Arabic, Korean, and Tamil-script forms that find nothing today. | 16 | 729 | Yes |
| 2 — Topic | Subjects that are Tamil whether or not the record says so: Eelam, LTTE, Jaffna and the other northern and eastern Sri Lankan districts, Dravidian, Sangam literature and named works, Saiva Siddhanta, Siddha, Bharatanatyam, Carnatic, Chola, Pallava, Periyar, DMK, Murugan, Chettiar, and so on. | 48 | 319 more | Yes |
| 3 — Place | Places in Tamil Nadu and Puducherry: Chennai, Madras, Madurai, Coimbatore, Pondicherry, Kaveri, and so on. | 32 | 379 more | Yes |
| 4 — Context | Sri Lanka, Ceylon, Sinhala, South India, Indian diaspora, Malaysian and Singapore Indians, indenture. | 12 | not run (about 2,500) | No |

Left out on purpose: `tamul*` (scorpion species, a river in El Salvador, a chemical), `damil*` (French and Spanish surnames), `*tamil*` (glutamil), `alvar*` (8,957 Spanish names), `erode`, `salem`, `nadar*`, `pandya*`, `vanni` — all tested and almost entirely noise.

### Sorting what comes back

The search also matches authors' and institutions' names, so each record is checked locally for where its term is visible:

| Class | Meaning | Tier 1 | Tier 2 | Tier 3 |
|---|---|---|---|---|
| text | The term is in the title or abstract. | 640 | 184 | 267 |
| other | The term is in neither, nor in a name: the catalog matched it in the subjects or a second abstract. | 27 | 14 | 3 |
| name | The term is only in an author's or institution's name. | 62 | 121 | 109 |

What a sample of each group showed:

- **Tier 1, text and other (667 records): accept.** These are about Tamil, Tamils, or Tamil Nadu. The "other" records are relevant too — the word is in their subject headings.
- **Tier 1, name (62): set aside.** An author called Tamilselvan writing on clutch design, or Tamila writing on spinal injury. Not about Tamil.
- **Tier 2, text and other (198): review each one.** Mixed. Carnatic music, Bharatanatyam, Jaffna, Eelam are good; but `ltte` also finds an astronomy abbreviation, `dmk` a kinase, `kolam` the Indonesian word for pond, `chola` a Latin American term, `siddha` general yoga.
- **Tier 3, text and other (270): review each one.** These mention a Tamil Nadu place. Some are plainly about the region (the Madras Presidency, tsunami reconstruction in Nagapattinam); others only passed through (a theology conference held in Madras, a clinical trial site in Vellore).
- **Tiers 2 and 3, name (230): set aside.** Authors called Murugan, Chidambaram, Madras.
- **Tier 4: do not harvest wholesale.** The Sri Lankan and diaspora theses that concern Tamils already say "Tamil" and are in tier 1. The rest would need each of about 2,500 records read to find a few.

### Steps

1. **Find** — `python3 harvest_ndltd.py` runs tiers 1 to 3, merges by repository and OAI identifier, classifies, and writes `output/ndltd_candidates.json` (1,427 records). Search pages are cached in `cache/search/`.
2. **Fetch** — `python3 harvest_ndltd.py --fetch-items` saves the full item record of each candidate in `cache/items/`, except the name-only ones. One request a second.
3. **Review** — `python3 make_review_sheet.py` writes `review/ndltd_review.csv`, one row per candidate. **Nothing goes further until this sheet has been reviewed by a person** (see below).
4. **Extract** — map the accepted item records to Work, Researcher, Institution fields. Not written yet; waits on the review.
5. **Update** — re-run steps 1 to 3 with `--refresh` from time to time. New records show up as new rows; decisions already entered are kept.

### Manual review

`review/ndltd_review.csv` opens in a spreadsheet. Each row has the title, authors, institution, year, degree, subjects, advisors, the stretch of abstract around the matched word, and a link to the record. The reviewer fills in two columns:

| Column | Use |
|---|---|
| `decision` | `accept` or `reject`. Leave blank to follow the suggestion. |
| `notes` | Anything worth recording about the decision. |

The `suggested` column is the script's advice:

| Suggested | Given to | Rows | If `decision` is left blank |
|---|---|---|---|
| accept | Tier 1, term in the title, abstract, or subjects | 667 | Goes forward. |
| review | Tiers 2 and 3, term in the title, abstract, or subjects | 468 | Stays undecided and does **not** go forward. |
| reject | Any tier, term only in a person's or institution's name | 292 | Left out. |

So the least the review needs is a decision on the 468 "review" rows, and a look over the other two groups for anything to overturn. Rows are sorted by tier, then by matched term, so that all the `ltte` or `madras` rows sit together.

Rebuilding the sheet keeps the `decision` and `notes` already entered. A reviewed row that a later harvest no longer returns stays in the sheet, marked "no longer found".

### Known limits

- **Records with no Tamil word in title, abstract, subjects, or names are not found.** A thesis on a Tamil author that never says "Tamil" and names nothing on the tier 2 list will be missed. Tier 2 can be extended as such gaps are noticed.
- **Works written in Tamil cannot be found by language**, because the language filter is unreliable. Only two records carry a Tamil language label, and both are found by tier 1 anyway.
- **Duplicates.** 69 groups of candidates share a title and author — the same thesis held by two repositories, or listed twice by one. The portal's de-duplication handles these when the source is combined.
- **Rights.** Each record's rights statement comes with it and governs reuse of its abstract; statements range from open licences to "all rights reserved".

## 5. Scope

Decided 2026-12-07: tiers 1, 2, and 3 are all harvested, and every candidate passes through manual review before anything is extracted. Whether a tier 3 record belongs — a thesis on groundwater in Chennai concerns a Tamil-speaking region but not the Tamil language, literature, or people as such — is settled row by row in the review sheet. Tier 4 is not harvested.

## 6. Files

| File | Purpose |
|---|---|
| `probe_ndltd_search.py` | Prints result counts and sample titles for any queries. Used for section 3 and to test new terms. |
| `search_terms.json` | The terms, by tier. |
| `harvest_ndltd.py` | Steps 1 and 2. |
| `make_review_sheet.py` | Step 3. |
| `cache/` | Saved responses from the catalog. |
| `output/ndltd_candidates.json` | The candidate list, with the term report. |
| `review/ndltd_review.csv` | The review sheet, holding the reviewer's decisions. |

All requests identify themselves only as `Open Tamil Theses`.
