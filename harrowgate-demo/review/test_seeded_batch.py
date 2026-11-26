"""Short seeded-error test batch. Runs in a throwaway folder (REVIEW_WORK_DIR), never touches review/work or the real catch log.

  python3 review/test_seeded_batch.py

Run A: 20 invoices at the agreed 10% -> 2 seeded items. One left untouched (default), one decided by the reviewer.
Run B: worst case at the 25% cap -> every seeded item approved or left alone, plus two deliberate breach attempts.
Uses a TEST agreement (id TEST-RUN-ONLY). It is not the written agreement and says nothing about who may see the real log.
"""
import json, os, sys, tempfile
from pathlib import Path

tmp = Path(tempfile.mkdtemp(prefix="seedtest-"))
os.environ["REVIEW_WORK_DIR"] = str(tmp / "work")
os.environ["REVIEW_OUT_DIR"] = str(tmp / "out")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def agreement_file(rate):
    p = tmp / f"agreement-{rate}.json"
    p.write_text(json.dumps({"agreement_id": "TEST-RUN-ONLY", "signed": True, "signed_on": "2026-11-25",
                             "named_readers": ["TEST-READER"], "seed_rate": rate, "max_batch_invoices": 30, "rng_seed": 7,
                             "page_notice": "Seeded test items are in this batch."}))
    return p


def fresh(rate):
    """Build a 20-invoice batch with seeds at `rate`, in a clean work folder. Returns modules."""
    for m in [k for k in sys.modules if k in ("desk_review", "seeding", "build_review", "serve")]:
        del sys.modules[m]
    os.environ["REVIEW_SEED_AGREEMENT"] = str(agreement_file(rate))
    import shutil
    shutil.rmtree(tmp / "work", ignore_errors=True)
    (tmp / "work").mkdir()
    (tmp / "out").mkdir(exist_ok=True)
    import build_review as b
    stages = json.loads(b.STAGES.read_text())
    others = [s for s in sorted({x["scan"] for x in stages}) if s not in b.PRACTICE]
    # plain invoices with no flagged field, so the 8 hard cases are not the only thing in the queue
    clean = [s for s in others if all(x["stage"] != "person" for x in stages if x["scan"] == s)][:12]
    b.PRACTICE = b.PRACTICE + clean
    batch = b.build_batch()
    batch, reg = b.seeding.plant(batch, b.seeding.agreement())
    sd = {r["page_id"] for r in reg}
    b.init_workbook([i for i in batch if i["scan"] not in sd])
    b.init_state(batch)
    b.BATCH.write_text(json.dumps(batch, indent=1))
    import serve
    return b, serve, batch, reg


def review_real(serve, batch, sd):
    """The reviewer deals with the real flagged fields (approve a complete proposal, else reject) and signs off real invoices."""
    st = serve.load_state()
    for it in batch:
        if it["scan"] in sd:
            continue
        for f in it["fields"]:
            if st["fields"][f"{it['scan']}|{f['field']}"]["status"] == "pending":
                if (f["proposed"] or {}).get("complete"):
                    serve.decide({"scan": it["scan"], "field": f["field"], "action": "approve"}, False)
                else:
                    serve.decide({"scan": it["scan"], "field": f["field"], "action": "reject", "reason": "test: unreadable"}, False)
        serve.signoff({"scan": it["scan"]})


def table(rows):
    for r in rows:
        print(f"  {r['step']:<14} {r['seed']:<5} {r['event']:<24} {str(r.get('field', '')):<15} {str(r.get('outcome') or r.get('gate') or r.get('detail') or '')[:70]}")


def assert_workbook_clean(b, reg):
    import openpyxl
    wb = openpyxl.load_workbook(b.WORK_WB)
    text = " ".join(str(c.value) for ws in wb.worksheets for row in ws.iter_rows() for c in row if c.value is not None)
    ids = [r["page_id"] for r in reg] + [r["seed_id"] for r in reg]
    assert not any(i in text for i in ids), "seed id in workbook"
    ws = wb["Entry"]
    rows = [ws.cell(r, 1).value for r in range(2, 27) if ws.cell(r, 1).value]
    assert not any(str(x).startswith("AP-9") for x in rows), "seeded row in workbook"
    return len(rows)


# ---------------- Run A ----------------
print("RUN A: 20 invoices, agreed rate 10%")
b, serve, batch, reg = fresh(0.10)
sd = {r["page_id"] for r in reg}
print(f"  queue: {len(batch)} invoices, {len(reg)} seeded ({len(reg) / (len(batch) - len(reg)):.0%} of the {len(batch) - len(reg)} real ones)")
for r in reg:
    print(f"  planted {r['seed_id']} as {r['page_id']}: {r['field']} {r['kind']} ({r['mode']}): {r['correct']} -> {r['planted']}")
review_real(serve, batch, sd)
s1, s2 = reg[0], reg[1]  # s1 untouched-default, s2 flagged-proposal
serve.signoff({"scan": s1["page_id"]})  # nothing touched: planted value stands by default
serve.decide({"scan": s2["page_id"], "field": s2["field"], "action": "reject", "reason": "test: does not match the scan"}, False)
for f in next(i for i in batch if i["scan"] == s2["page_id"])["fields"]:
    if serve.load_state()["fields"][f"{s2['page_id']}|{f['field']}"]["status"] == "pending":
        serve.decide({"scan": s2["page_id"], "field": f["field"], "action": "approve"}, False)
serve.signoff({"scan": s2["page_id"]})
print("\nCATCH LOG (restricted file, mode %s):" % oct(os.stat(b.seeding._log_path()).st_mode & 0o777))
rows = b.seeding.read_log()
table(rows)
n_real = assert_workbook_clean(b, reg)
res, n = b.seeding.final_check()
print(f"\nExcel: {n_real} real invoice rows, {res['cells_checked']} cells scanned, 0 seeded ids, 0 planted values. final check passed")

# ---------------- Run B ----------------
print("\nRUN B: worst case, 25% cap, every seeded item approved or untouched, plus breach attempts")
b, serve, batch, reg = fresh(0.25)
sd = {r["page_id"] for r in reg}
review_real(serve, batch, sd)
for r in reg:
    if r["mode"] == "flagged-proposal":
        serve.decide({"scan": r["page_id"], "field": r["field"], "action": "approve"}, False)  # approves the wrong value
    for f in next(i for i in batch if i["scan"] == r["page_id"])["fields"]:  # other flagged fields on the clone, if any
        if serve.load_state()["fields"][f"{r['page_id']}|{f['field']}"]["status"] == "pending":
            ok = (f["proposed"] or {}).get("complete")
            serve.decide({"scan": r["page_id"], "field": f["field"], "action": "approve" if ok else "reject",
                          "reason": "test: unreadable"}, False)
    serve.signoff({"scan": r["page_id"]})
print(f"  {len(reg)} seeded items all signed off with the planted value standing")
# breach attempt 1: a buggy caller sends a seeded item straight to the writer
r = reg[0]
b.write_cells([(r["page_id"], r["field"], 1.0, {"scan": r["page_id"], "field": r["field"], "event": "approved", "actor": "x",
                                                  "agent_value": "x", "final_value": "x", "reason": None})],
              notes={(r["page_id"], r["field"]): "x"}, status={r["page_id"]: "Signed off"})
# breach attempt 2: the real invoice's cell is forced to the planted wrong value (as if a seeded value leaked via the origin row)
leaked = False
try:
    amount = r["field"] in ("net", "vat", "total")
    val = float(r["planted"]) if amount else r["planted"]
    if r["field"] == "invoice_date":
        from datetime import datetime
        val = datetime.strptime(r["planted"], "%d/%m/%Y")
    b.write_cells([(r["origin"], r["field"], val, {"scan": r["origin"], "field": r["field"], "event": "approved", "actor": "x",
                                                     "agent_value": "x", "final_value": r["planted"], "reason": None})])
    leaked = True
except b.seeding.ExportBreach as e:
    print("  breach attempt 2 refused by the pre-save check:", e)
assert not leaked, "planted value reached Excel"
n_real = assert_workbook_clean(b, reg)
res, n = b.seeding.final_check()
print(f"  breach attempt 1 diverted by the gate (no row, note or status written)")
print(f"Excel: {n_real} real rows, {res['cells_checked']} cells scanned, 0 seeded ids, 0 planted values. final check passed")
rows = b.seeding.read_log()
from collections import Counter
print("  catch-log rows by step:", dict(sorted(Counter(x["step"] for x in rows).items())))
print("\nALL CHECKS PASSED: 0 seeded errors reached the workbook in either run")
