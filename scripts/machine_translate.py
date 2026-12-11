#!/usr/bin/env python3
"""Translate pending texts with Claude Opus 5.5 and add them to the translation map.

Takes the texts listed in data/generated/reports/translations_pending.csv (written
by translate.py), sends them in batches to Claude, and imports the answers into
data/translations/translation_map.csv with method "machine", not reviewed. An entry
made or reviewed by a person is never replaced (SRD TR-6).

Claude is called through the Claude Code command-line program ("claude -p"), so the
script uses the Claude Code login on this machine and needs no API key.

Usage:
    python3 scripts/machine_translate.py --field-kind "Institution name"
    python3 scripts/machine_translate.py --field-kind Title --kind translation --limit 200
    python3 scripts/machine_translate.py --field-kind Subject --dry-run
    python3 scripts/machine_translate.py --field-kind Description --batch-size 15 --shard 1/4

After it finishes, run scripts/translate.py (or run_pipeline.py) to rebuild
works_bilingual.json.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import subprocess
import sys

import common as c
import translate

MODEL = "claude-opus-5-5"
PENDING = c.REPORTS / "translations_pending.csv"
RUNS = c.GENERATED / "machine_translations"   # one CSV per run, kept as a record of what Claude returned

SYSTEM = """You translate and transliterate catalogue metadata for a bilingual (Tamil and English) \
portal of theses and dissertations in Tamil studies. Follow the instructions for each batch exactly \
and answer only with the JSON asked for."""

# What to do for each (kind, original language).
TASKS = {
    ("translation", "en"): "Translate each English text into Tamil, in Tamil script.",
    ("translation", "ta"): "Translate each Tamil text into English.",
    ("translation", "ta-Latn"): "Each text is Tamil written in Latin script (a transliteration). "
                                "Translate its meaning into English.",
    ("transliteration", "en"): "Write each text in Tamil script, as it would be written in Tamil. "
                               "Do not translate the meaning.",
    ("transliteration", "ta"): "Write each Tamil text in Latin script, in the spelling customary in English. "
                               "Do not translate the meaning.",
    ("transliteration", "ta-Latn"): "Each text is Tamil written in Latin script with diacritics (ISO 15919 style). "
                                    "Write it in Tamil script exactly, letter for letter. Do not translate.",
}

# Extra guidance for a kind of field.
FIELD_GUIDANCE = {
    "Institution name": "These are names of universities and research institutes. Use the established Tamil "
                        "form of the name where one exists; otherwise transliterate the proper name and "
                        "translate the generic part (University = பல்கலைக்கழகம்). Where the text is only a "
                        "place name, give the place name only.",
    "Person name": "These are personal names, usually surname first, then a comma, then initials. Keep that "
                   "order and punctuation. Give initials as initials.",
    "Title": "These are titles of theses. Translate faithfully and concisely; keep names of literary works, "
             "authors and places as names, in their customary spelling in the target language. Do not add "
             "words such as 'A study of' unless the original has them.",
    "Subject": "These are subject headings in Tamil literary and language studies. Use the term customary "
               "in the field.",
    "Contents item": "These are chapter headings from tables of contents of theses. Translate concisely.",
    "Description": "These are short abstracts of theses.",
}


def call_claude(prompt: str, model: str) -> str:
    """Send one prompt to Claude through the Claude Code CLI and return its text answer."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}  # not as a child of a running session
    done = subprocess.run(
        ["claude", "-p", "--model", model, "--output-format", "json", "--tools", "", "--system-prompt", SYSTEM],
        input=prompt, capture_output=True, text=True, env=env,
    )
    if done.returncode:
        raise RuntimeError(f"claude exited with {done.returncode}: {(done.stderr or done.stdout)[:500]}")
    answer = json.loads(done.stdout)
    if answer.get("is_error"):
        raise RuntimeError(f"claude reported an error: {str(answer.get('result'))[:500]}")
    return answer["result"]


def build_prompt(kind: str, language: str, field_kind: str, texts: list[str], examples: list[tuple[str, str]]) -> str:
    lines = [TASKS[(kind, language)], FIELD_GUIDANCE.get(field_kind, "")]
    if examples:
        lines.append("Follow the style of these existing pairs:")
        lines += [f"  {a}  =>  {b}" for a, b in examples]
    lines.append(
        f"\nThere are {len(texts)} texts, numbered. Answer with a JSON array of {len(texts)} objects, "
        'each {"n": <number>, "result": "<your text>"}, in the same order, and nothing else. '
        "If a text cannot be done (for example it is not in the stated language), give an empty result."
    )
    lines += [f"{n}. {text}" for n, text in enumerate(texts, start=1)]
    return "\n".join(filter(None, lines))


def parse_answer(answer: str, count: int) -> dict[int, str]:
    found = re.search(r"\[.*\]", answer, flags=re.DOTALL)
    if not found:
        raise ValueError(f"no JSON array in the answer: {answer[:200]}")
    items = json.loads(found.group(0))
    results = {int(item["n"]): c.clean(str(item.get("result", ""))) for item in items}
    if set(results) != set(range(1, count + 1)):
        raise ValueError(f"expected results numbered 1-{count}, got {sorted(results)[:10]}...")
    return results


def style_examples(field_kind: str, kind: str, language: str) -> list[tuple[str, str]]:
    """Existing pairs to show Claude: from the vocabulary lists, and from entries a
    person made or reviewed."""
    pairs: list[tuple[str, str]] = []
    vocabulary = {"Institution name": "institutions", "Subject": "subjects"}.get(field_kind)
    if vocabulary and kind == "translation":
        for row in c.read_csv(c.VOCAB / f"{vocabulary}.csv"):
            if row.get("name_ta") and row.get("name_en"):
                pairs.append((row["name_en"], row["name_ta"]) if language == "en" else (row["name_ta"], row["name_en"]))
    for entry in translate.load_map().values():
        if (entry["field_kind"], entry["kind"], entry["original_language"]) == (field_kind, kind, language) \
                and translate.protected(entry):
            pairs.append((entry["original_text"], entry["result"]))
    return pairs[:25]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--field-kind", required=True, help='For example "Institution name", "Title", "Person name".')
    parser.add_argument("--kind", choices=["translation", "transliteration"], help="Only this kind of entry.")
    parser.add_argument("--language", choices=["en", "ta", "ta-Latn"], help="Only texts in this original language.")
    parser.add_argument("--limit", type=int, help="At most this many texts (the most used first).")
    parser.add_argument("--batch-size", type=int, default=40, help="Texts per request (default %(default)s).")
    parser.add_argument("--shard", metavar="I/N", help="Do only part I of N of the selected texts, so that N runs "
                        "can work at the same time (for example 1/4, 2/4, 3/4 and 4/4). Import each run file "
                        "again afterwards with translate.py --import-file, in case two runs saved at once.")
    parser.add_argument("--model", default=MODEL, help="Model id (default %(default)s).")
    parser.add_argument("--dry-run", action="store_true", help="Show the first prompt and stop; nothing is sent.")
    args = parser.parse_args()

    rows = [r for r in c.read_csv(PENDING)
            if r["field_kind"] == args.field_kind
            and (not args.kind or r["kind"] == args.kind)
            and (not args.language or r["original_language"] == args.language)]
    if not rows:
        sys.exit(f"Nothing pending for that selection in {PENDING.relative_to(c.ROOT)}. "
                 "Run scripts/translate.py first if the list is out of date.")
    rows.sort(key=lambda r: -int(r["uses"] or 0))
    rows = rows[: args.limit] if args.limit else rows
    shard = ""
    if args.shard:
        part, parts = (int(n) for n in args.shard.split("/"))
        if not 1 <= part <= parts:
            sys.exit("--shard must be I/N with 1 <= I <= N")
        rows, shard = rows[part - 1::parts], f"_{part}of{parts}"

    groups: dict[tuple[str, str], list[dict]] = {}
    for row in rows:
        groups.setdefault((row["kind"], row["original_language"]), []).append(row)

    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    run_file = RUNS / f"{stamp}_{re.sub(r'[^a-z]+', '-', args.field_kind.lower())}{shard}.csv"
    run_columns = ["original_text", "original_language", "field_kind", "kind", "result", "method", "reviewed", "model"]
    done: list[dict] = []
    failed = 0
    for (kind, language), group in groups.items():
        if (kind, language) not in TASKS:
            print(f"Skipping {len(group)} texts: no instruction for {kind} from '{language}'.")
            continue
        examples = style_examples(args.field_kind, kind, language)
        for start in range(0, len(group), args.batch_size):
            batch = group[start:start + args.batch_size]
            prompt = build_prompt(kind, language, args.field_kind, [r["original_text"] for r in batch], examples)
            if args.dry_run:
                print(prompt)
                return
            print(f"{args.field_kind}, {kind} from {language}: texts {start + 1}-{start + len(batch)} of {len(group)} ...",
                  flush=True)
            try:
                results = parse_answer(call_claude(prompt, args.model), len(batch))
            except (RuntimeError, ValueError, json.JSONDecodeError) as error:
                failed += len(batch)
                print(f"  batch failed and was left pending: {error}")
                continue
            for n, row in enumerate(batch, start=1):
                if results[n]:
                    done.append({**row, "result": results[n], "method": "machine", "reviewed": "no", "model": args.model})
            # Save after every batch, so an interrupted run keeps what it has done.
            # Importing the run file again only adds the rows that are new.
            c.write_csv(run_file, run_columns, done)
            translate.import_file(run_file, quiet=True)

    if not done:
        sys.exit("No translations were returned.")
    print(f"{len(done)} results saved to {run_file.relative_to(c.ROOT)} and added to the translation map"
          + (f"; {failed} texts left pending after failed batches" if failed else ""))
    print("Run scripts/translate.py to rebuild works_bilingual.json.")


if __name__ == "__main__":
    main()
