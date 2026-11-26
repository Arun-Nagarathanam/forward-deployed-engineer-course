#!/usr/bin/env python3
"""Practice answer checker.

Compares a drafts file with an answers file that lives in a DIFFERENT folder,
and prints only counts per field: right, wrong, missing. Never an answer, never
a draft value, never which row was wrong.

Both files are CSV (UTF-8) with one row per item and a key column that names
the item, for example an invoice id. Standard library only.

Example:
    python3 check_answers.py --drafts my-project/drafts.csv \
        --answers ../answer-checker-answers/answers.csv --key invoice_id

Optional confidence check: if the drafts file has a column "<field>_confidence"
for a field, add --confidence-line 0.9 and the report also counts the readings
that were wrong while the model claimed at least that much confidence.
"""
import argparse
import csv
import json
import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

MIN_ROWS_WARNING = 20


def read_rows(path):
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError("no header row")
        header = [h.strip() for h in reader.fieldnames]
        rows = []
        for raw in reader:
            rows.append({(k or "").strip(): (v or "") for k, v in raw.items()})
    return header, rows


def same_value(draft, answer, exact):
    d, a = draft.strip(), answer.strip()
    if exact:
        return d == a
    if d.casefold() == a.casefold():
        return True
    # Numbers: 1,200.00 and 1200 count as the same figure.
    try:
        dn = Decimal(re.sub(r"[,\s]", "", d))
        an = Decimal(re.sub(r"[,\s]", "", a))
        return dn == an
    except (InvalidOperation, ValueError):
        return False


def is_inside(child, parent):
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def to_number(text):
    try:
        return float(text)
    except ValueError:
        return None


def main():
    p = argparse.ArgumentParser(description="Count right and wrong per field, never show answers.")
    p.add_argument("--drafts", required=True, help="CSV of the draft readings (your project folder)")
    p.add_argument("--answers", required=True, help="CSV of the correct answers (a different folder)")
    p.add_argument("--key", required=True, help="column that names each item, such as invoice_id")
    p.add_argument("--fields", help="comma-separated fields to check; default is every column both files share")
    p.add_argument("--exact", action="store_true", help="compare text exactly (default ignores case and spacing, and treats 1,200.00 as 1200)")
    p.add_argument("--confidence-line", type=float, help="count wrong readings whose <field>_confidence is at or above this")
    p.add_argument("--json", action="store_true", help="print the counts as JSON")
    p.add_argument("--allow-same-folder", action="store_true", help="skip the check that the answers are kept elsewhere (practice only)")
    args = p.parse_args()

    drafts_path, answers_path = Path(args.drafts), Path(args.answers)
    for label, path in (("drafts", drafts_path), ("answers", answers_path)):
        if not path.is_file():
            print(f"Cannot find the {label} file.", file=sys.stderr)
            return 2

    # The whole point: the answers must not sit where the builder can read them.
    if not args.allow_same_folder:
        if is_inside(answers_path, drafts_path.resolve().parent) or is_inside(answers_path, Path.cwd()) \
                or is_inside(drafts_path, answers_path.resolve().parent):
            print("Stopped: the answers file is inside the drafts folder or the folder you are working in.\n"
                  "Keep answers in a separate folder outside the project, then run this again.", file=sys.stderr)
            return 2

    try:
        d_header, d_rows = read_rows(drafts_path)
        a_header, a_rows = read_rows(answers_path)
    except (ValueError, UnicodeDecodeError, csv.Error) as exc:
        print(f"Could not read a file as CSV: {exc}", file=sys.stderr)
        return 2

    key = args.key.strip()
    for label, header in (("drafts", d_header), ("answers", a_header)):
        if key not in header:
            print(f"The {label} file has no column called {key!r}.", file=sys.stderr)
            return 2

    if args.fields:
        fields = [f.strip() for f in args.fields.split(",") if f.strip()]
    else:
        fields = [h for h in d_header if h in a_header and h != key and not h.endswith("_confidence")]
    missing_cols = [f for f in fields if f not in d_header or f not in a_header]
    if missing_cols:
        print("These fields are not in both files: " + ", ".join(missing_cols), file=sys.stderr)
        return 2
    if not fields:
        print("No shared fields to check.", file=sys.stderr)
        return 2

    answers = {}
    duplicate_keys = 0
    for row in a_rows:
        k = row[key].strip()
        if k in answers:
            duplicate_keys += 1
        answers[k] = row
    drafts = {}
    for row in d_rows:
        k = row[key].strip()
        if k in drafts:
            duplicate_keys += 1
        drafts[k] = row

    report = {"items_in_answers": len(answers), "items_in_drafts": len(drafts),
              "items_with_no_draft": len([k for k in answers if k not in drafts]),
              "drafts_not_in_answers": len([k for k in drafts if k not in answers]),
              "duplicate_keys": duplicate_keys, "fields": {}}

    for field in fields:
        conf_col = f"{field}_confidence" if f"{field}_confidence" in d_header else None
        right = wrong = missing = confident_wrong = 0
        for k, ans in answers.items():
            draft = drafts.get(k)
            if draft is None or draft[field].strip() == "":
                missing += 1
                continue
            if same_value(draft[field], ans[field], args.exact):
                right += 1
            else:
                wrong += 1
                if args.confidence_line is not None and conf_col:
                    c = to_number(draft[conf_col].strip())
                    if c is not None and c >= args.confidence_line:
                        confident_wrong += 1
        entry = {"right": right, "wrong": wrong, "missing": missing}
        if args.confidence_line is not None:
            entry["confident_wrong"] = confident_wrong if conf_col else None
        report["fields"][field] = entry

    total_right = sum(f["right"] for f in report["fields"].values())
    total_cells = len(answers) * len(fields)
    report["all_fields"] = {"right": total_right, "cells": total_cells}

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        width = max(len(f) for f in fields)
        print(f"Items in the answers file: {report['items_in_answers']}")
        if report["items_with_no_draft"]:
            print(f"Items with no draft row: {report['items_with_no_draft']} (their fields count as missing)")
        if duplicate_keys:
            print(f"Duplicate keys found: {duplicate_keys} (the last row for a key was used)")
        print()
        head = f"{'field':<{width}}  right  wrong  missing"
        if args.confidence_line is not None:
            head += f"  confident-wrong(>={args.confidence_line})"
        print(head)
        for field, e in report["fields"].items():
            line = f"{field:<{width}}  {e['right']:>5}  {e['wrong']:>5}  {e['missing']:>7}"
            if args.confidence_line is not None:
                cw = e["confident_wrong"]
                line += f"  {('no confidence column' if cw is None else cw):>12}"
            print(line)
        print()
        print(f"All fields: {total_right} right out of {total_cells}")
    if len(answers) < MIN_ROWS_WARNING:
        print(f"\nNote: only {len(answers)} items. Counts on a small set can give the answers away "
              f"if you re-run after every change. Use at least {MIN_ROWS_WARNING} items for real work "
              "and run this only when you are ready to be scored.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
