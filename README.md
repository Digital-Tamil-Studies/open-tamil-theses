# திறந்த தமிழ் ஆய்வேடுகள் — Open Tamil Theses

A bilingual (Tamil and English) index of theses and dissertations written in
Tamil, or about the Tamil language and Tamil-speaking people. It holds
descriptions only, not full text. The requirements are in `SRD.md`.

This guide explains how the portal is produced and maintained.

| Folder | What it holds |
|---|---|
| `metadata_extraction/` | One folder per source: its extraction script, page cache, output CSV and review notes. |
| `data/` | Hand-kept lists, mappings, decisions and translations; `data/generated/` is built. |
| `scripts/` | The pipeline that turns the extractions into the site. |
| `site_src/` | The hand-written parts of the site: styles, scripts, interface text. |
| `site/` | The built site. Not committed; the deploy workflow rebuilds it. |

## The pipeline

The scripts in `scripts/` turn the source extractions into the combined,
bilingual records and then into the portal (SRD.md sections 5 and 6). They use
only the Python standard library.

```
python3 scripts/run_pipeline.py
```

runs all the stages in order. Each can also be run alone.

| Stage | Script | Reads | Writes |
|---|---|---|---|
| Normalise | `normalise.py` | each source's extraction CSV, `data/mappings/`, `data/vocabularies/` | `data/generated/normalised/<source>.csv` |
| Combine | `combine.py` | the normalised CSVs, `data/decisions/duplicates.csv` | `data/generated/works.json`, `works.csv` |
| Translate | `translate.py` | `works.json`, `data/translations/` | `data/generated/works_bilingual.json` |
| Researchers | `researchers.py` | `works_bilingual.json`, `data/decisions/researchers.csv` | `data/generated/researchers.json`: name-only researcher records and the works under each |
| Build | `build_site.py` | the two files above, `site_src/` | `site/`: every page in Tamil (`site/ta/`) and English (`site/en/`), plus `site/data/works.json` for search and `site/data/fulltext.json` (descriptions and tables of contents, fetched when someone first searches) |
| Check | `check_site.py` | `site/` | nothing; fails if an internal link is broken or a work has no page |

Everything under `data/generated/` and `site/` is rebuilt on every run and can
be deleted. Everything else under `data/` is kept by hand and is never
overwritten, except that `translate.py --import-file` and `machine_translate.py`
add entries to the translation map.

Contents of this guide:

- [The site](#the-site)
- [Hand-kept files](#hand-kept-files)
- [Reports to read after a run](#reports-to-read-after-a-run-datageneratedreports)
- [Adding a new source](#adding-a-new-source)
- [Regenerating an existing source](#regenerating-an-existing-source)
- [Translations](#translations)
- [Manual review of translations](#manual-review-of-translations)
- [Settings](#settings)

## The site

The hand-written parts of the site are in `site_src/`: `assets/style.css`,
`assets/app.js` (search, facets, sorting), `assets/site.js`, and the interface
text in `i18n/ta.json` and `i18n/en.json`. The build stops if a text key is
missing in either language.

To look at the site locally:

```
python3 scripts/run_pipeline.py
python3 -m http.server -d site 8000      # then open http://localhost:8000/
```

`.github/workflows/deploy.yml` runs the same pipeline on every push to `main`
and publishes `site/` to GitHub Pages. All links are relative, so the site
works under a project path without configuration. The workflow never calls a
translation service; it only reads the committed translation map.

## Hand-kept files

| File | What it holds |
|---|---|
| `data/sources.csv` | The sources: id, combining order, name, description, URL, path of the extraction CSV, the range of years the source can contain, and optionally `default_language` (a language id) for a source that prints no language. |
| `data/vocabularies/degrees.csv`, `institutions.csv`, `subjects.csv`, `languages.csv` | The normalised values, with a Tamil and an English name where known. |
| `data/mappings/degree_map.csv`, `institution_map.csv`, `subject_map.csv`, `language_map.csv` | Printed value → normalised id. `source_id` is a source's id, or `*` for any source. A subject can map to several ids separated by `;`. An empty id means "deliberately none". `degree_map.csv` also has `match_degree`, the exact degree (for example `mphil`), used only to tell works apart when looking for duplicates. |
| `data/decisions/duplicates.csv` | A person's rulings that two entries are the `same` work or `different` works. |
| `data/decisions/researchers.csv` | Optional. Columns `name_a`, `name_b`: two printed names that are the same person. |
| `data/translations/translation_map.csv` | Translations and transliterations, keyed by original text, field kind and kind. |
| `data/translations/overrides.csv` | A translation for one field of one work, which takes precedence over the map. |
| `site_src/i18n/ta.json`, `en.json` | Interface text: labels, help page, about page. |

## Reports to read after a run (`data/generated/reports/`)

| Report | What to do with it |
|---|---|
| `unmapped_values.csv` | Add each printed value to the right file in `data/mappings/` (and to the vocabulary, if it is a new value). |
| `date_problems.csv` | Dates left without a year. Correct the source extraction if the scan allows. |
| `duplicates_uncertain.csv` | Decide each pair: copy the first four columns into `data/decisions/duplicates.csv` with `same` or `different`. |
| `duplicates_merged.csv` | Entries merged automatically. To undo one, record the pair as `different`. |
| `differences.csv` | Values of a later source that disagree with the record. The record keeps the earlier value. |
| `translations_pending.csv` | Texts with no translation yet. |
| `translations_unused.csv` | Map entries that no record uses any more. They are kept. |
| `translation_changes.csv` | Fields whose original text changed since the previous run, with the earlier translation. |

## Adding a new source

### 1. Extract the source into a CSV

Each source has its own folder under `metadata_extraction/`, holding its
extraction script, a `cache/` of intermediate files and an `output/` CSV. The
two existing folders are the pattern to copy.

For a **printed source** (a scanned PDF in `sources/`), the method used so far:

1. Render each page to an image (`pdftoppm`, 250 dpi).
2. Have Claude Opus read each page image and write one JSON file per page into
   the cache, following written transcription instructions. This is done inside
   a Claude Code session, not through the API; the readers work in batches of
   about five pages.
3. Assemble the CSV from the cached JSON with the source's script
   (`--assemble-only`), which also checks the entry numbering.
4. Write a review file listing doubtful readings, misprints and possible
   duplicates, kept in the source's folder
   (`dissertations_on_tamilology/dissertations_on_tamilology_review.md` and
   `tamiliyal_aayvu/Review_tamiliyal_aayvu.md` are examples).

The rules that matter: copy what is printed, leave a field empty when the
source does not give it, and note anything doubtful in `extraction_notes`.
A correction is made in the page's JSON file and the CSV reassembled, never in
the generated data.

For a **digital source** (a website or repository), write a script in the
source's folder that fetches or reads the records and writes the same CSV. No
digital source has been added yet.

The CSV is UTF-8 with these columns. Any column the source does not have can
be left out or left empty.

| Column | Used for |
|---|---|
| `title` | Required. Shown, searched, and matched against other sources. |
| `author` | Researcher. Shown, searched, matched. |
| `supervisor`, `thesis_committee_members`, `contributors` | Shown; each name gets a researcher page. |
| `date` | Printed date. A four-digit year is taken from it for the Year facet. |
| `degree` | Printed degree, mapped to Undergrad / Master's / MPhil / Doctorate / Other. |
| `institution_publisher` | Printed institution name, mapped to an institution record. Several institutions (for example a university and its affiliated college) are separated with `;`; each is mapped on its own, and the first is the one used when looking for duplicates. |
| `institution_code` | Printed abbreviation; used for the mapping when the name is empty. |
| `subjects_keywords` | Printed subject heading, mapped to the shared subject list. Several headings are separated with `;`. |
| `additional_keywords` | Finer keywords the source gives beside its subject heading, separated with `;`. Shown and searched as printed; not mapped to the subject list. |
| `language` | Language of the work, if the source states it. |
| `pages`, `table_of_contents`, `abstract_description`, `discipline_department`, `url`, `publication` | Shown on the work's page. Several values of `url` are separated with `;`. In `table_of_contents`, separate items with ` - ` so they are translated one by one. |
| `source_index_number` | The entry's number in the source. Identifies the entry, and gives the work its id. |
| `source_printed_page`, `source_pdf_page` | Shown with the source reference. |
| `extraction_notes` | For reviewers only; not shown. |

Entry numbers should be unique within the source. Where a source prints the
same number twice, the second gets a suffix automatically.

### 2. Register the source

Add a row to `data/sources.csv`:

| Column | Value |
|---|---|
| `id` | A short lower-case id (`dot`, `tamiliyal`). It becomes part of work ids and page addresses, so do not change it later. |
| `combining_order` | The next number. Earlier sources win where two sources disagree, and a work found in several sources takes its id from the earliest. |
| `name`, `description`, `url` | Shown on the source's page. |
| `extraction_csv` | Path of the CSV from step 1, relative to the project root. |
| `year_min`, `year_max` | The years the source can contain. A printed year outside this range is treated as a misprint and left out of the Year facet. |
| `default_language` | Optional. A language id (`ta`, `en`) that the source's works are taken to be in when it prints no language. With `ta`, a work with an English title is taken to be in English. The value is marked as assumed. |

### 3. Run the pipeline and map the new values

```
python3 scripts/run_pipeline.py
```

Then open `data/generated/reports/unmapped_values.csv`. For each printed
degree, institution, subject or language the pipeline did not recognise:

- it is an existing value under another name: add a row to the mapping file;
- it is new: add it to the file in `data/vocabularies/`, then map it;
- it is not a real value (a section heading, say): map it to an empty id.

A work with an unmapped value still appears on the portal, without a value in
that facet. Also read `date_problems.csv`. Run the pipeline again until the
unmapped list is empty or holds only values you mean to leave.

### 4. Settle the duplicates

Entries of the new source are compared with every existing record, across
scripts and spellings.

- `duplicates_merged.csv`: entries merged automatically because title,
  researcher and degree agree. Skim the ones with a title similarity below
  1.00. To undo a merge, record the pair as `different` in
  `data/decisions/duplicates.csv` and run again.
- `duplicates_uncertain.csv`: pairs that look alike but were not merged. Copy
  the first four columns of each into `data/decisions/duplicates.csv` with
  `same` or `different`.
- `differences.csv`: where the new source disagrees with an existing record.
  The existing value is kept. If the new source is right, correct the earlier
  source's extraction.

When an entry is merged, the new source only fills empty fields and adds its
source reference; nothing already in the record changes. A name or title the
new source gives in the other script is kept as a second original, and needs
no translation.

### 5. Translate what is new

```
python3 scripts/machine_translate.py --field-kind Title --kind translation
python3 scripts/machine_translate.py --field-kind "Person name"
```

Only texts not already in the translation map are sent. See
[Translations](#translations), then review them as described under
[Manual review of translations](#manual-review-of-translations).

### 6. Check the result

Run the pipeline once more. It ends with the site check, which must report no
broken links. Then look at the site locally: the new source should appear on
the Sources page with its works, and in the Source facet.

A work's id comes from the first source that contains it and its number there
(for example `dot-285`), so existing ids and page addresses do not change when
a source is added.

## Regenerating an existing source

A source extraction can be corrected and reassembled at any time; run the
pipeline afterwards. What carries over:

- **Mappings** are keyed by the printed value. A value that now comes out spelt
  differently appears in `unmapped_values.csv`.
- **Duplicate decisions, overrides, work ids and page addresses** are keyed by
  source and entry number. They hold as long as entry numbers do not change.
- **Translations** are keyed by the text itself. An unchanged text keeps its
  translation. A changed text is new: it appears in `translations_pending.csv`
  and its old entry is kept, unused. `translation_changes.csv` lists every
  field whose original changed, with the earlier translation and whether a
  person made it. That report compares with the previous run, so do not delete
  `data/generated/` between the two runs.

A change that touches every value (different spacing after commas, an added
full stop) makes every such text new. Whitespace and Unicode form are evened
out before lookup; punctuation is not.

## Translations

All translations and transliterations are rows in
`data/translations/translation_map.csv`. A row is identified by its original
text, the kind of field it comes from, and whether it is a translation or a
transliteration.

What each kind of text gets:

| Original | Second-language value |
|---|---|
| Tamil script | English translation (person names: Latin-script transliteration) |
| English | Tamil translation (person names: Tamil-script transliteration) |
| Tamil in Latin script, as the first source prints it | Kept as it is for English. For Tamil it is converted to Tamil script by rule on every build; no row is needed unless the rule gives a wrong form. |

### Machine translation

```
python3 scripts/translate.py                     # refresh the pending list first
python3 scripts/machine_translate.py --field-kind "Institution name"
python3 scripts/machine_translate.py --field-kind Title --kind translation --limit 200
python3 scripts/translate.py                     # rebuild the bilingual records
```

Sends the pending texts of one field kind to Claude Opus 5.5, in batches of 40,
and adds the answers to the map as `machine`, not reviewed. It saves after
every batch, so an interrupted run can be resumed by running the same commands
again. It calls Claude through the Claude Code command-line program
(`claude -p`), so it uses the Claude Code login on the machine and needs no API
key. `--dry-run` shows the first prompt without sending anything;
`--language ta`, `en` or `ta-Latn` limits a run to one direction. What Claude
returned in each run is kept in `data/generated/machine_translations/`.

### Importing a file

```
python3 scripts/translate.py --import-file my_translations.csv
```

The file has the columns of `translations_pending.csv`. Rows without a `result`
are skipped. `method` is `machine` or `person`.

### Removing the results of a wrong run

```
python3 scripts/translate.py --remove-unused-machine
```

Deletes machine-made, unreviewed rows that no record uses. Rows made or
reviewed by a person are always kept. Do not run it while a translation run or
a review is in progress, or straight after regenerating a source.

## Manual review of translations

Every second-language value that did not come from a source is a machine
translation or a rule-based transliteration, and is labelled as such on the
portal until a person has reviewed it.

### The columns of the map

| Column | Meaning | Edit it? |
|---|---|---|
| `original_text` | The text as the source prints it. Identifies the row. | No. Changing it makes the row match nothing. |
| `original_language` | `ta` (Tamil script), `en` (English), `ta-Latn` (Tamil in Latin script). | No. |
| `field_kind` | Title, Person name, Subject, Institution name, Contents item, Description. | No. |
| `kind` | `translation` or `transliteration`. | No. |
| `result` | The value shown on the portal. | **Yes.** |
| `method` | `machine` or `person` (`manual` is accepted and means `person`). | **Yes**, when you change the result. |
| `reviewed` | `yes` or `no`. | **Yes**, when you have checked the row. |
| `date` | When the row was made or last changed. | Update when you change the row. |

### Reviewing a row

1. Read `original_text` and `result` together.
2. Then:
   - **The result is right:** set `reviewed` to `yes`.
   - **It is wrong or could be better:** correct `result`, set `method` to
     `person` and `reviewed` to `yes`.
   - **Not sure:** leave the row unchanged.
3. Save as CSV, UTF-8, keeping the header and the column order.
4. Run `python3 scripts/run_pipeline.py`.

Once `method` is `person` or `reviewed` is `yes`, no machine run will overwrite
the row, and the portal stops labelling the value as an unreviewed machine
translation.

The file opens in LibreOffice Calc or Excel. Choose UTF-8 and comma as the only
separator, and set every column to Text. Sort or filter by `field_kind` to work
through one kind at a time. Save back as CSV and close the file before running
the pipeline. To review away from the main file, copy rows into a separate CSV
with the same header and bring them back with `--import-file`.

### What to check

**Titles**

- Meaning: nothing added or dropped. "A Study of" is sometimes added, and
  "ஓர் ஆய்வு" sometimes dropped.
- Names inside the title (works, authors, places, genres) in their customary
  spelling in the other language, and spelt the same way across titles.
- Recurring phrases translated the same way every time: "ஓர் ஆய்வு",
  "ஒரு திறனாய்வு", "ஒப்பாய்வு".
- Terms of the field (அகம், புறம், திணை, சிற்றிலக்கியம்) are usually better
  transliterated than translated loosely.
- If the original has an obvious misprint, correct the source extraction first;
  the corrected title then needs a fresh translation.

**Person names**

- Tamil to Latin: the spelling the person is known by, where you know it.
- Latin to Tamil: initials are the weak point. "N" could be ந., நா. or நி.
  Where the Tamil initial cannot be known, a plain transliteration of the
  letter (என்., எஸ்.) is safer than a guess.
- Surname first, then a comma, then initials, as in the original.
- A name is one row however many works it appears on. Before changing it, check
  that the works are all the same person; for one record, use an override.

**Institution and subject names**

- The established name in the other language, not a literal translation.
- These are few and appear in the facets on every page, so review them first.

Suggested order: subject and institution names; titles; names of supervisors
(each appears on many works; `data/generated/translation_usage.csv` shows how
many records use each text); remaining names.

### Adding a row by hand

- **A rule-based Tamil-script form is wrong:** add a row with the Latin-script
  text as `original_text`, `original_language` `ta-Latn`, the right
  `field_kind`, `kind` `transliteration`, the correct Tamil-script form as
  `result`, `method` `person`, `reviewed` `yes`.
- **A text is still pending:** copy its row from `translations_pending.csv`,
  fill in `result`, and set `method` to `person`.

### One record that needs a different translation

When the same text needs different results on different records (two people
with the same printed name), leave the shared row alone and add a row to
`data/translations/overrides.csv` with the work's id (the last part of its page
address, for example `dot-285`), the `field` (`title`, `author`,
`supervisor`), the `kind` and the `result`.

### Where other text is edited

- Names of degrees, languages, institutions and subjects typed by hand:
  `data/vocabularies/`. A name there takes precedence over the map.
- Interface text: `site_src/i18n/ta.json` and `en.json`.
- Never edit anything under `data/generated/` or `site/`.

## Settings

- Duplicate detection thresholds are at the top of `combine.py`.
- Which year stands for a range such as "1986-87" is `RANGE_YEAR` in `normalise.py`.
- The field kinds, and which fields are translated, are in `translate.py`.
- The instructions given to Opus for each kind of text are in `machine_translate.py`.
