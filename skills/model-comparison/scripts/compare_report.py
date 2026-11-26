#!/usr/bin/env python3
"""Score saved runs of several models and write a comparison report.

It never opens the answers file. It calls check_answers.py, which prints counts only.

Usage:
    python3 .claude/skills/model-comparison/scripts/compare_report.py --config comparison.json --runs comparisons/2026-11-18 --out comparisons/2026-11-18/report.md

Runs folder layout (one CSV per run, written by the runner script):
    <runs>/<model-name>/run1.csv, run2.csv, ...
Each CSV has the key column, one column per field, and an optional "<field>_confidence" column.
Optional <runs>/<model-name>/run1.meta.json: {"seconds": 41.2, "failed_calls": 0}
"""
import argparse
import json
import statistics
import subprocess
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent


def slug(name):
    return "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in name)


def check(drafts, cfg):
    cmd = [sys.executable, str(HERE / "check_answers.py"), "--drafts", str(drafts),
           "--answers", cfg["answers_file"], "--key", cfg["key_column"], "--json",
           "--confidence-line", str(cfg["confidence_line"])]
    if cfg.get("fields"):
        cmd += ["--fields", ",".join(cfg["fields"])]
    done = subprocess.run(cmd, capture_output=True, text=True)
    if done.returncode != 0:
        raise SystemExit(f"The checker stopped for {drafts.name}: {done.stderr.strip()}")
    return json.loads(done.stdout)


def money(x):
    return f"{x:,.2f}"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--config", required=True)
    p.add_argument("--runs", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    cfg = json.load(open(a.config))
    for need in ("answers_file", "key_column", "confidence_line", "items_per_year", "models"):
        if need not in cfg:
            raise SystemExit(f"comparison.json is missing {need!r}")
    runs_root = Path(a.runs)
    rows, details = [], []
    for m in cfg["models"]:
        folder = runs_root / slug(m["name"])
        files = sorted(folder.glob("run*.csv"))
        if not files:
            rows.append({"name": m["name"], "status": "not run (no run files found)"})
            continue
        per_run = []
        for f in files:
            res = check(f, cfg)
            r = sum(v["right"] for v in res["fields"].values())
            w = sum(v["wrong"] for v in res["fields"].values())
            miss = sum(v["missing"] for v in res["fields"].values())
            cw = sum((v.get("confident_wrong") or 0) for v in res["fields"].values())
            cells = res["all_fields"]["cells"]
            meta = {}
            mf = f.with_suffix(".meta.json")
            if mf.exists():
                meta = json.load(open(mf))
            per_run.append({"right": r, "wrong": w, "missing": miss, "cw": cw, "cells": cells,
                            "fields": res["fields"], "seconds": meta.get("seconds"),
                            "failed": meta.get("failed_calls")})
        acc = [x["right"] / x["cells"] if x["cells"] else 0.0 for x in per_run]
        share = m.get("share_of_items", 1)
        calls = m.get("calls_per_item", 1)
        price = m.get("price_per_call")
        yearly = None if price is None else cfg["items_per_year"] * share * calls * price
        secs = [x["seconds"] for x in per_run if x["seconds"] is not None]
        failed = [x["failed"] for x in per_run if x["failed"] is not None]
        rows.append({"name": m["name"], "status": "ok", "runs": len(per_run),
                     "acc_mean": statistics.mean(acc), "acc_min": min(acc), "acc_max": max(acc),
                     "cw_mean": statistics.mean(x["cw"] for x in per_run), "cw_max": max(x["cw"] for x in per_run),
                     "missing_mean": statistics.mean(x["missing"] for x in per_run),
                     "yearly": yearly, "price": price, "checked": m.get("price_checked_on"),
                     "seconds": statistics.mean(secs) if secs else None,
                     "failed": sum(failed) if failed else None, "cells": per_run[0]["cells"]})
        fields = per_run[0]["fields"].keys()
        details.append((m["name"], {fl: statistics.mean(x["fields"][fl]["right"] for x in per_run) for fl in fields},
                        {fl: statistics.mean((x["fields"][fl].get("confident_wrong") or 0) for x in per_run) for fl in fields}))

    out = []
    out.append(f"# Model comparison: {cfg.get('name', 'untitled')}\n")
    out.append(f"Report written {date.today().isoformat()}. Scored by the separate answer checker: counts only, no answer was read.\n")
    out.append(f"Confident means a confidence of {cfg['confidence_line']} or more. Items per year used for cost: {cfg['items_per_year']:,}.\n")
    out.append("| Model | Runs | Accuracy (all fields, mean) | Range across runs | Confident and wrong (mean, worst run) | Missing (mean) | Estimated cost per year |")
    out.append("|---|---|---|---|---|---|---|")
    for r in rows:
        if r["status"] != "ok":
            out.append(f"| {r['name']} | | {r['status']} | | | | |")
            continue
        cost = "no price entered" if r["yearly"] is None else f"{money(r['yearly'])} (price {r['price']}, checked {r['checked'] or 'date not given'})"
        out.append(f"| {r['name']} | {r['runs']} | {r['acc_mean']:.1%} | {r['acc_min']:.1%} to {r['acc_max']:.1%} | {r['cw_mean']:.1f}, worst {r['cw_max']} | {r['missing_mean']:.1f} | {cost} |")
    out.append("")
    out.append("## Right readings per field (mean across runs)\n")
    for name, right, cwm in details:
        out.append(f"**{name}**: " + "; ".join(f"{fl} {v:.1f} right, {cwm[fl]:.1f} confident-wrong" for fl, v in right.items()))
        out.append("")
    ok = [r for r in rows if r["status"] == "ok"]
    out.append("## What this shows\n")
    if ok:
        if all(r["cells"] == 0 for r in ok):
            out.append("- Note: the answers file has 0 data rows, so accuracy is reported as 0.0% and models cannot be compared on accuracy.")
        else:
            scored = [r for r in ok if r["cells"] > 0]
            best = max(scored, key=lambda r: r["acc_mean"])
            safest = min(scored, key=lambda r: r["cw_mean"])
            out.append(f"- Highest accuracy on this sample: {best['name']} at {best['acc_mean']:.1%}.")
            out.append(f"- Fewest confident-wrong readings: {safest['name']}, {safest['cw_mean']:.1f} on average. These are the readings that pass without a person looking, so they matter most.")
        priced = [r for r in ok if r["yearly"] is not None]
        if priced:
            cheap = min(priced, key=lambda r: r["yearly"])
            out.append(f"- Lowest estimated yearly cost: {cheap['name']}, {money(cheap['yearly'])}, from the prices you entered.")
    out.append("- A small sample can show a difference. It cannot prove a winner. These results describe these models on the date above, so run the comparison again when a model changes.")
    out.append("- The cost line is items per year times the share of items that reach the step, times calls per item, times price per call. It leaves out building, your time, and the cost of a wrong answer getting through.")
    Path(a.out).write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
