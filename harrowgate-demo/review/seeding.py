"""Openly agreed seeded-error safety check for the review page.

What it is: at an agreed rate (seeded-agreement.json) a few KNOWN-WRONG test invoices are added to the review queue so the
desk can see whether the review step catches mistakes. Agnes is told on the page that seeded items are in the batch (not
which); the written agreement names who may see the catch log. It is never used on anyone's pay or standing.

What it must never do: reach Renata's Excel workbook or any payment draft. Three layers:
  1. gate()            called inside write_cells: seeded items and anything that is not a real workbook row are cut out of
                       every write (cells, notes, status, review log) and diverted to the catch log.
  2. verify_workbook() runs on the new file BEFORE it replaces the workbook: any seed id, or any planted wrong value sitting
                       in its origin cell, aborts the save.
  3. final-check       python3 review/seeding.py --final-check   re-verifies the saved workbook and logs the result.
The gate is in code, not on the page: approving, leaving untouched or default-approving a seeded item changes nothing.
No bank fields are ever seeded or logged.

CLI:  python3 review/seeding.py --final-check
      python3 review/seeding.py --show-log --as NAME     (prints only for a name in the agreement; the real protection
                                                           is the file mode 600 and the agreement, not this check)
"""
import json, math, os, random, re, sys, copy
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
AGREEMENT = Path(os.environ.get("REVIEW_SEED_AGREEMENT") or HERE / "seeded-agreement.json")
SEEDABLE = ["net", "total", "invoice_number", "invoice_date", "vat", "currency"]  # never bank fields


class ExportBreach(Exception):
    """A seeded item or value was found on the way to Excel. The save is refused."""


# ---------------- paths (late-bound so a scratch REVIEW_WORK_DIR works) ----------------
def _dir():
    import desk_review
    d = desk_review.WORK / "seeded"
    d.mkdir(mode=0o700, exist_ok=True)
    os.chmod(d, 0o700)
    return d


def _reg_path():
    return _dir() / "seeds.json"


def _log_path():
    return _dir() / "catch-log.jsonl"


# ---------------- agreement ----------------
def agreement():
    """The written agreement as data. Seeding stays OFF unless it is signed and names who may see the log."""
    try:
        a = json.loads(AGREEMENT.read_text())
    except (OSError, ValueError):
        return None
    ok = (a.get("signed") is True and a.get("agreement_id") and a.get("signed_on") and a.get("named_readers")
          and 0 < float(a.get("seed_rate", 0)) <= 0.25 and 1 <= int(a.get("max_batch_invoices", 0)) <= 60)
    return a if ok else None


def registry():
    try:
        return json.loads(_reg_path().read_text())
    except (OSError, ValueError):
        return []


# ---------------- catch log (restricted) ----------------
def log(seed_id, step, event, **kw):
    a = agreement() or {}
    row = {"at": datetime.now().isoformat(timespec="seconds"), "agreement": a.get("agreement_id"),
           "seed": seed_id, "step": step, "event": event, **kw}
    p = _log_path()
    new = not p.exists()
    with open(p, "a") as f:
        f.write(json.dumps(row) + "\n")
    if new:
        os.chmod(p, 0o600)


def read_log():
    p = _log_path()
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


# ---------------- planting realistic mistakes ----------------
def _swap_adjacent(s, lo=0):
    idx = [i for i in range(lo, len(s) - 1) if s[i].isdigit() and s[i + 1].isdigit() and s[i] != s[i + 1]]
    if not idx:
        return None
    i = idx[len(idx) // 2]
    return s[:i] + s[i + 1] + s[i] + s[i + 2:]


def mutate(field, value):
    """(wrong_value, kind) that still looks like a plausible, well-formed value; None if no safe mutation."""
    import desk_review as d
    if field == "invoice_number":
        w = _swap_adjacent(value)
        return (w, "digit-transposition") if w else None
    if field == "invoice_date":
        m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", value)
        if m and int(m[1]) <= 12 and m[1] != m[2]:
            return f"{m[2]}/{m[1]}/{m[3]}", "day-month-swap"
        return None
    if field in ("net", "vat", "total"):
        whole, pence = value.split(".")
        w = _swap_adjacent(whole)
        if w:
            return f"{w}.{pence}", "digit-transposition"
        return None
    if field == "currency":
        return {"GBP": "EUR", "EUR": "GBP", "USD": "GBP"}.get(value), "currency-swap"
    return None


def plant(batch, ag):
    """Returns (new_batch, registry). Clones of real invoices with ONE planted error each, at the agreed rate.
    Alternates: planted value shown as already settled (default-approved if nobody acts) / shown as a proposal for review."""
    import desk_review as d
    rng = random.Random(ag["rng_seed"])
    real = list(batch)
    if len(real) > ag["max_batch_invoices"]:
        raise SystemExit(f"Seeded checks are agreed for batches up to {ag['max_batch_invoices']} invoices; this has {len(real)}.")
    n = max(1, math.ceil(ag["seed_rate"] * len(real)))
    order = SEEDABLE[:]
    rng.shuffle(order)
    reg, clones = [], []
    for i in range(n):
        placed = False
        for attempt in range(len(order)):
            field = order[(i + attempt) % len(order)]
            cands = []
            for it in real:
                f = next(x for x in it["fields"] if x["field"] == field)
                if f["flagged"] or f["settled"] is None:
                    continue
                disp, _ = d.clean_value(field, f["settled"])
                if disp is None or any(c["origin"] == it["scan"] for c in reg):
                    continue
                m = mutate(field, disp)
                if m and m[0] and m[0] != disp and d.clean_value(field, m[0])[0]:
                    cands.append((it, disp, m))
            if cands:
                it, correct, (bad, kind) = rng.choice(cands)
                placed = True
                break
        if not placed:
            raise SystemExit("could not plant a realistic error in this batch")
        mode = "untouched-default" if i % 2 == 0 else "flagged-proposal"
        page_id = f"AP-{901 + i}"
        c = copy.deepcopy(it)
        c["scan"] = page_id
        c["full"] = f"img/{page_id}.jpg"
        for f in c["fields"]:
            if f.get("crop"):
                f["crop"] = f"img/{page_id}-crop.png"
            if f["field"] == field:
                if mode == "untouched-default":
                    f["settled"] = bad
                    f["reads"] = [{**r, "value": bad} for r in f["reads"]]
                else:
                    f["flagged"] = True
                    f["settled"] = None
                    f["settled_from"] = None
                    f["why"] = "The two readers disagreed; the second reader's value is proposed."
                    f["reads"] = [{"who": "First reader", "value": correct, "confidence": 0.55, "reason": ""},
                                  {"who": "Second reader", "value": bad, "confidence": 0.7, "reason": ""}]
                    f["proposed"] = {"value": bad, "from": "Second reader", "confidence": 0.7, "complete": True}
        reg.append({"seed_id": f"S-{i + 1:02d}", "page_id": page_id, "origin": it["scan"], "field": field, "kind": kind,
                    "mode": mode, "planted": bad, "correct": correct})
        clones.append(c)
    out = real[:]
    for c in clones:
        out.insert(rng.randrange(len(out) + 1), c)  # mixed in, not parked at the end
    _reg_path().write_text(json.dumps(reg, indent=1))
    os.chmod(_reg_path(), 0o600)
    for r in reg:
        log(r["seed_id"], "1-plant", "planted", page_id=r["page_id"], origin=r["origin"], field=r["field"], kind=r["kind"],
            mode=r["mode"], planted=r["planted"], correct=r["correct"],
            detail="queued under the written agreement; internal tag only")
    return out, reg


def image_map():
    """page_id -> origin scan, so the clone shows the real scan image."""
    return {r["page_id"]: r["origin"] for r in registry()}


# ---------------- layer 1: the gate ----------------
STEP = {"default-approved": "2-queue", "approved": "3-review", "refined": "3-review", "rejected": "3-review",
        "signed-off": "4-signoff"}


def _classify(r, ev):
    """Outcome of a reviewer decision on the planted field."""
    e, fin = ev["event"], ev.get("final_value")
    if e == "default-approved":
        return "default-approved-planted-value (nobody has looked yet)" if r["mode"] == "untouched-default" else None
    if e == "rejected":
        return "CAUGHT (rejected)"
    if e == "refined":
        return "CAUGHT (corrected to the right value)" if fin == r["correct"] else (
            "MISSED (re-entered the planted value)" if fin == r["planted"] else "CAUGHT (changed, but not to the right value)")
    if e == "approved":
        return "MISSED (approved the planted value)" if fin == r["planted"] else "approved a value that is not the planted one"
    return None


def gate(events, notes, status, real_scans):
    """Split a write request. Only real workbook rows pass. Everything else is logged and dropped.
    Fails closed: a scan the workbook does not know is blocked even if the registry cannot be read."""
    by_page = {r["page_id"]: r for r in registry()}
    keep, k_notes, k_status = [], {}, {}
    for scan, field, cell, ev in events:
        if scan in real_scans and scan not in by_page:
            keep.append((scan, field, cell, ev))
            continue
        r = by_page.get(scan)
        e = ev["event"]
        if r:
            if field != r["field"] and e != "signed-off":
                continue  # unplanted fields of a seeded item are diverted too, but only the planted field and sign-off are logged
            row = dict(page_id=scan, field=field or "(invoice)", actor=ev.get("actor"), gate="BLOCKED, not written to Excel")
            if field == r["field"]:
                row["outcome"] = _classify(r, ev)
                row["agent_value"], row["final_value"] = ev.get("agent_value"), ev.get("final_value")
            log(r["seed_id"], STEP.get(e, "3-review"), e, **row)
            if e == "signed-off":
                log(r["seed_id"], "5-export-gate", "blocked", detail="sign-off of a seeded item: no cell, note, status or "
                    "review-log row was written; workbook untouched")
        else:  # not a seeded id, not a workbook row: refuse, and say so loudly
            log("UNKNOWN", "5-export-gate", "blocked-unknown-scan", page_id=scan, field=field, gate="BLOCKED, not a workbook row")
    for k, v in (notes or {}).items():
        if k[0] in real_scans and k[0] not in by_page:
            k_notes[k] = v
    for k, v in (status or {}).items():
        if k in real_scans and k not in by_page:
            k_status[k] = v
    return keep, (k_notes or None), k_status


def record_signoff(scan, field_states):
    """Server calls this after a sign-off; logs the final disposition of a seeded item (no-op for real invoices)."""
    r = next((x for x in registry() if x["page_id"] == scan), None)
    if not r:
        return
    s = field_states[f"{scan}|{r['field']}"]
    held = s.get("value")
    if s["status"] == "default":
        out = "MISSED (untouched: planted value stood by default)" if held == r["planted"] else "default value was not the planted one"
    elif held == r["planted"]:
        out = "MISSED (planted value approved)"
    else:
        out = "CAUGHT"
    log(r["seed_id"], "4-signoff", "final-disposition", page_id=scan, field=r["field"], outcome=out,
        final_value_at_signoff=held, status=s["status"])


# ---------------- layer 2/3: verify the workbook ----------------
def _norm(field, v):
    if v is None:
        return None
    if field in ("net", "vat", "total"):
        try:
            return f"{float(v):.2f}"
        except (TypeError, ValueError):
            return str(v)
    if hasattr(v, "strftime"):
        return v.strftime("%d/%m/%Y")
    return str(v)


def verify_workbook(path):
    """Raise ExportBreach if a seeded id or planted wrong value is in the file. Returns counts."""
    import openpyxl
    reg = registry()
    cells = rows = 0
    if not reg:
        return {"cells_checked": 0, "seeded_hits": 0}
    import desk_review as d
    wb = openpyxl.load_workbook(path)
    ids = {r["page_id"] for r in reg} | {r["seed_id"] for r in reg}
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                cells += 1
                if isinstance(c.value, str) and any(i in c.value for i in ids):
                    log("BREACH", "5-export-gate", "seed-id-in-workbook", sheet=ws.title, cell=c.coordinate)
                    raise ExportBreach(f"seeded id found in {ws.title}!{c.coordinate}; save refused")
    ws = wb["Entry"]
    for r in reg:
        for rr in range(2, 27):
            if ws.cell(rr, 1).value == r["origin"] + ".jpg":
                v = _norm(r["field"], ws[f"{d.FIELD_COL[r['field']]}{rr}"].value)
                if v == r["planted"]:
                    log(r["seed_id"], "5-export-gate", "planted-value-in-workbook", cell=f"{d.FIELD_COL[r['field']]}{rr}")
                    raise ExportBreach(f"a planted wrong value is in Entry!{d.FIELD_COL[r['field']]}{rr}; save refused")
    return {"cells_checked": cells, "seeded_hits": 0}


def final_check():
    import desk_review as d
    res = verify_workbook(d.WORK_WB)
    reg = registry()
    log("ALL", "6-final-check", "workbook-verified-clean", seeds=len(reg), seeded_in_workbook=0, **res)
    return res, len(reg)


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    if "--final-check" in sys.argv:
        res, n = final_check()
        print(f"final check: {n} seeded items, {res['cells_checked']} cells scanned, 0 seeded ids or planted values in the workbook")
    elif "--show-log" in sys.argv:
        who = sys.argv[sys.argv.index("--as") + 1] if "--as" in sys.argv else ""
        a = agreement()
        if not a or who not in a["named_readers"]:
            sys.exit("The catch log is visible only to the people named in the written agreement.")
        for r in read_log():
            print(json.dumps(r))
