#!/usr/bin/env python3
"""Run the confidence chain on the working scans. Resumable. Haiku reads the whole page first (reader/), Claude Sonnet is the
second read of fields under 0.9, Opus is the third-read fallback when the second read disagrees.

  python3 chain/run_chain.py                 # all 150 scans
  python3 chain/run_chain.py AP-001 AP-005   # just these
  python3 chain/run_chain.py --second-only   # stop after stage 2

Reader drafts (drafts/raw/*.json) are the first read. Per-scan state, with every call's
answers, goes to drafts/chain/state/ (not committed; it holds bank values). The call log
(drafts/chain/calls.jsonl) holds no answers. Never prints keys or bank digits."""
import argparse, json, re, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import readers
from decide import after_second, after_opus, needs_second_read
from normalize import FIELDS, READER_KEY

ROOT = Path(__file__).resolve().parent.parent
import os
# CHAIN_DRAFTS_DIR points the chain at another drafts folder (raw/ in, chain/ out). Default: drafts/.
_D = Path(os.environ.get("CHAIN_DRAFTS_DIR") or ROOT / "drafts")
RAW = _D / "raw"
OUT = _D / "chain"
STATE = OUT / "state"
CALLS = OUT / "calls.jsonl"
CAP_USD = float(os.environ.get("CHAIN_CAP_USD") or 1.40)   # paid-spend stop; nothing in the chain is paid per call any more (claude -p), kept as a guard
SECOND_WORKERS = 4
OPUS_WORKERS = 3


def load_state(scan):
    p = STATE / f"{scan}.json"
    if p.exists():
        return json.loads(p.read_text())
    raw = json.loads((RAW / f"{scan}.json").read_text())
    reader = {f: {"value": raw["fields"][READER_KEY[f]]["value"],
                  "confidence": raw["fields"][READER_KEY[f]]["confidence"]} for f in FIELDS}
    return {"scan": scan, "reader_status": raw.get("status"), "reader": reader, "calls": []}


def save_state(st):
    STATE.mkdir(parents=True, exist_ok=True)
    (STATE / f"{st['scan']}.json").write_text(json.dumps(st, indent=1))


def clean_err(e):
    return re.sub(r"\d{6,}", "[digits]", e) if e else e


def log_calls(recs):
    OUT.mkdir(parents=True, exist_ok=True)
    with CALLS.open("a") as f:
        for r in recs:
            slim = {k: v for k, v in r.items() if k != "result"}
            slim["error"] = clean_err(slim.get("error"))
            slim["fields_answered"] = sorted((r.get("result") or {}).keys())
            slim["at"] = time.strftime("%Y-%m-%d %H:%M:%S")
            f.write(json.dumps(slim) + "\n")


def paid_so_far():
    if not CALLS.exists():
        return 0.0
    t = 0.0
    for line in CALLS.read_text().splitlines():
        r = json.loads(line)
        if r.get("paid") and r.get("cost_usd"):
            t += r["cost_usd"]
    return t


def second_state(st):
    g = [c for c in st["calls"] if c["stage"] == "second"]
    if any(c["ok"] for c in g):
        return "done"
    return "failed" if len(g) >= 2 else "todo"


def second_task(st):
    """Claude Sonnet reads the doubted fields on the whole page. One retry if the call or its reply is broken."""
    fields = [f for f in FIELDS if needs_second_read(st["reader"][f])]
    out = []
    for _ in range(2):
        rec = readers.second_call(st["scan"], fields)
        out.append(rec)
        if rec["ok"]:
            break
    return st["scan"], out


def run_second(scans, states):
    todo = [s for s in scans if second_state(states[s]) == "todo"
            and any(needs_second_read(states[s]["reader"][f]) for f in FIELDS)]
    print(f"Stage 2: {len(todo)} scans to send to the second reader (Sonnet), {SECOND_WORKERS} at a time", flush=True)
    for i in range(0, len(todo), SECOND_WORKERS):
        wave = todo[i:i + SECOND_WORKERS]
        with ThreadPoolExecutor(SECOND_WORKERS) as ex:
            results = list(ex.map(lambda s: second_task(states[s]), wave))
        recs = [r for _, rs in results for r in rs]
        for r in recs:
            r["paid"] = False   # claude -p, subscription: nothing paid per call
        for scan, rs in results:
            states[scan]["calls"].extend(rs)
            save_state(states[scan])
        log_calls(recs)
        ok = sum(1 for _, rs in results if any(r["ok"] for r in rs))
        print(f"  wave {i // SECOND_WORKERS + 1}: {ok}/{len(wave)} scans read", flush=True)
    return True


def reading_from(call, f):
    """A reading from a call record, or None if that call did not give this field."""
    e = (call.get("result") or {}).get(f) if call and call["ok"] else None
    return {"value": e["answer"], "confidence": e["confidence"], "reason": e["reason"]} if e else None


def second_reading(st, f):
    for c in st["calls"]:
        if c["stage"] == "second" and c["ok"]:
            r = reading_from(c, f)
            if r:
                r["route"] = c["route"]
            return r
    return None


def opus_fields(st):
    out = []
    for f in FIELDS:
        rd = st["reader"][f]
        if needs_second_read(rd) and second_state(st) == "done":
            if after_second(f, rd, second_reading(st, f))[0] == "opus":
                out.append(f)
    return out


def opus_state(st):
    return "done" if any(c["stage"] == "opus" for c in st["calls"]) else "todo"


def run_opus(scans, states):
    todo = [s for s in scans if opus_state(states[s]) == "todo" and opus_fields(states[s])]
    n_fields = sum(len(opus_fields(states[s])) for s in todo)
    print(f"Stage 3: {len(todo)} scans, {n_fields} fields to Opus, {OPUS_WORKERS} at a time", flush=True)
    for i in range(0, len(todo), OPUS_WORKERS):
        wave = todo[i:i + OPUS_WORKERS]
        with ThreadPoolExecutor(OPUS_WORKERS) as ex:
            recs = list(ex.map(lambda s: readers.opus_call(s, opus_fields(states[s])), wave))
        for r in recs:
            r["paid"] = False
        for s, r in zip(wave, recs):
            states[s]["calls"].append(r)
            save_state(states[s])
        log_calls(recs)
        print(f"  wave {i // OPUS_WORKERS + 1}: {sum(r['ok'] for r in recs)}/{len(wave)} ok", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scans", nargs="*")
    ap.add_argument("--second-only", action="store_true")
    a = ap.parse_args()
    scans = a.scans or sorted(p.stem for p in RAW.glob("*.json"))
    STATE.mkdir(parents=True, exist_ok=True)
    states = {s: load_state(s) for s in scans}
    if not run_second(scans, states):
        return 2
    if not a.second_only:
        run_opus(scans, states)
    print(f"Done. Paid spend in the ledger: {paid_so_far():.4f} USD", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
