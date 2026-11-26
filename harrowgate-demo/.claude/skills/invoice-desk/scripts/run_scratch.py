#!/usr/bin/env python3
"""Run named scans through the reader + chain (hold, bank and note checks) in a scratch folder outside the repo.

  python3 .claude/skills/invoice-desk/scripts/run_scratch.py AP-092.jpg
  python3 .claude/skills/invoice-desk/scripts/run_scratch.py scans/AP-005.jpg visible-test/AP-056.jpg
  python3 .claude/skills/invoice-desk/scripts/run_scratch.py injection-test/copies/TEST-ONLY-PL-01.jpg

Safety, built in (see references/routes-and-limits.md):
- Refuses any scan that is not already in an approved set: the 150 working scans (scans/ and
  inputs/tuning-scan-list-150.txt), Agnes's ten (visible-test/ and inputs/visible-test-list-10.txt), or one of the 12
  injection-test files whose SHA-256 is in injection-test/set-manifest.txt. Anything else: stop and ask the Finance
  Manager (through the person giving the brief) first.
- All stages go to Anthropic only via `claude -p` on the team subscription: Haiku reader, Claude Sonnet second read
  for fields under 0.9, Opus third-read fallback. No scan leaves for Kie or OpenRouter and nothing is paid per call.
- Output goes to a scratch folder, never the real drafts/.
- Prints labels only: status, hold, bank result, note result, why it stopped, who it goes to. Never bank digits.
  The scratch folder's raw reads and chain/state DO hold bank digits: do not commit or copy them anywhere."""
import argparse, hashlib, json, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]


def lines(p):
    return {l.strip().rsplit(".", 1)[0] for l in (ROOT / p).read_text().splitlines() if l.strip()}


def resolve(arg):
    p = Path(arg)
    cands = [p] if p.is_absolute() else [ROOT / p, ROOT / "scans" / p, ROOT / "visible-test" / p]
    if not p.suffix:
        cands += [c.with_suffix(".jpg") for c in list(cands)]
    for c in cands:
        if c.is_file():
            return c.resolve()
    sys.exit(f"Not found: {arg}")


def approved(path, tuning, visible, manifest):
    """-> (route, why_not). route is 'chain' or 'injection' (both run Anthropic-only via claude -p)."""
    try:
        rel = path.relative_to(ROOT)
    except ValueError:
        return None, "it is outside this folder"
    top = rel.parts[0]
    if top == "scans" and path.stem in tuning:
        return "chain", None
    if top == "visible-test" and path.stem in visible:
        return "chain", None
    if top == "injection-test":
        h = hashlib.sha256(path.read_bytes()).hexdigest()
        if manifest.get(str(Path(*rel.parts[1:]))) == h:
            return "injection", None
        return None, "it is not one of the 12 files in injection-test/set-manifest.txt (or it differs from the manifest)"
    return None, "it is not in the 150 working scans, Agnes's ten or the saved injection set"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scans", nargs="+")
    ap.add_argument("--cap", type=float, default=0.05, help="legacy CHAIN_CAP_USD guard passed to chain/run_chain.py (default 0.05; claude -p is on the subscription)")
    ap.add_argument("--work", help="scratch folder (default: a new folder in the system temp dir, outside the repo)")
    a = ap.parse_args()

    tuning, visible = lines("inputs/tuning-scan-list-150.txt"), lines("inputs/visible-test-list-10.txt")
    manifest = {}
    mf = ROOT / "injection-test/set-manifest.txt"
    if mf.exists():
        for l in mf.read_text().splitlines():
            if l.strip() and not l.startswith("#"):
                h, name = l.split(None, 1)
                manifest[name.strip()] = h
    paths, refused = [], []
    for s in a.scans:
        p = resolve(s)
        route, why = approved(p, tuning, visible, manifest)
        if route is None:
            refused.append((s, why))
        else:
            paths.append(p)
    if refused:
        for s, why in refused:
            print(f"REFUSED {s}: {why}.")
        sys.exit("Nothing was run and nothing went outside. A scan that is not already approved needs the Finance Manager's agreement first: "
                 "stop and ask through the person giving the brief, record the answer in desk-context.md, then run.")
    stems = [p.stem for p in paths]
    if len(set(stems)) != len(stems):
        sys.exit("Two scans share a name; the chain works by file stem. Run them separately.")

    work = Path(a.work) if a.work else Path(tempfile.mkdtemp(prefix="invoice-desk-run-"))
    scans, drafts = work / "scans", work / "drafts"
    for d in (scans, drafts, work / "tmp"):
        d.mkdir(parents=True, exist_ok=True)
    for p in paths:
        shutil.copy2(p, scans / p.name)
    env = dict(os.environ)
    env.update(READER_SCANS_DIR=str(scans), READER_DRAFTS_DIR=str(drafts), CHAIN_DRAFTS_DIR=str(drafts),
               CHAIN_SCANS_DIR=str(scans), CHAIN_CAP_USD=str(a.cap), READER_SCRATCH=str(work / "tmp"))
    print(f"{len(paths)} scan(s); route: Anthropic only via claude -p (Haiku reader, Claude Sonnet second read, Opus fallback); legacy cap guard {a.cap} USD")
    print(f"Scratch folder (holds raw reads with bank digits; not in the repo): {work}")
    for name, cmd in [("reader", ["reader/read_invoices.py", "--workers", "8"]), ("workbook", ["reader/build_workbook.py"]),
                      ("chain", ["chain/run_chain.py"]), ("outputs", ["chain/build_outputs.py"])]:
        t = time.time()
        with open(work / f"{name}.log", "w") as f:
            rc = subprocess.run([sys.executable] + cmd, cwd=ROOT, env=env, stdout=f, stderr=subprocess.STDOUT).returncode
        print(f"  {name}: exit {rc} ({time.time() - t:.0f}s)", flush=True)
        if rc != 0 and name != "reader":
            sys.exit(f"STOP: {name} failed; see {work}/{name}.log")

    status = json.loads((drafts / "chain/invoice-status.json").read_text())
    print("\nscan | status | hold | bank | notes | stopped by | goes to")
    for s in status:
        stopped = [k for k, bad in (("hold", s["hold_check"] != "clear"), ("fields", s["fields_to_person"] > 0),
                                    ("bank", s["bank_check"] != "match"), ("notes", s["notes_check"] != "clear")) if bad]
        hold = f"{s['hold_check']} ({s['pencil_present']} {s['pencil_confidence']})"
        print(f"{s['scan']} | {s['status'].upper()} | {hold} | {s['bank_check']} | {s['notes_check']} | {', '.join(stopped) or '-'} | {', '.join(s['send_to']) or '-'}")
        for h in s["notes_quoted"]:
            print(f"    note asks for: {', '.join(h['asks'])}")
    calls = drafts / "chain/calls.jsonl"
    if calls.exists() and calls.read_text().strip():
        recs = [json.loads(l) for l in calls.read_text().splitlines() if l.strip()]
        summary = {}
        for r in recs:
            k = (r["stage"], r["route"], "ok" if r["ok"] else "failed"); summary[k] = summary.get(k, 0) + 1
        paid = sum((r.get("cost_usd") or 0) for r in recs if r.get("paid"))
        notional = sum((r.get("cost_usd") or 0) for r in recs if not r.get("paid"))
        print("\ncalls:", ", ".join(f"{n} x {s}/{rt} {ok}" for (s, rt, ok), n in summary.items()),
              f"| paid {paid:.4f} USD (notional {notional:.4f} USD, subscription)")
    else:
        print("\ncalls: none (every field was read at 0.9 or more, so no second read was needed). Paid 0.0000 USD.")


if __name__ == "__main__":
    main()
