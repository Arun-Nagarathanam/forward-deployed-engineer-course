"""Build the review batch for a few flagged practice invoices.

  python3 review/build_review.py            first run: makes the working copy of the entry workbook, writes the
                                             settled (not flagged) fields as default-approved, writes review/out/review.html
  python3 review/build_review.py --html      only rebuild the page (keeps every decision made so far)
  python3 review/build_review.py --reset     start the practice batch again (throws away practice decisions)

Reads drafts/chain/field-stages.json (the chain's recorded per-field result) for the 150 working scans only.
Never reads the held-back 40, truth.json or the clerk's ten. Never writes to desk/team-invoice-entry-first-pass.xlsx.
"""
import json, shutil, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from desk_review import *  # noqa
sys.path.insert(0, str(ROOT / "chain"))
import seeding
from normalize import normalize  # used only to turn an already-agreed date into dd/mm/yyyy

PRACTICE = ["AP-174", "AP-028", "AP-072", "AP-010", "AP-035", "AP-078", "AP-094", "AP-066"]  # the 8 hard-case scans
STAGES = ROOT / "drafts" / "chain" / "field-stages.json"
CROPS = ROOT / "bake-off-2" / "crops"
SCANS = ROOT / "scans"
TOTALS_FIELDS = {"net", "vat", "total", "currency"}  # the hand-picked crops cover the totals block only


def readable(r):
    return bool(r) and str(r.get("value", "")).strip().lower() not in ("", "unreadable")


def propose(rec, field):
    """Best candidate to put in front of Agnes: third read, else second, else first. Never auto-written."""
    for key, label in (("opus", "Third reader (Opus)"), ("gemini", "Second reader"), ("reader", "First reader")):
        r = rec.get(key)
        if readable(r):
            return {"value": str(r["value"]), "from": label, "confidence": r.get("confidence"),
                    "complete": clean_value(field, r["value"])[0] is not None}
    return None


def build_batch():
    stages = json.loads(STAGES.read_text())
    items = []
    for scan in PRACTICE:
        recs = {f["field"]: f for f in stages if f["scan"] == scan}
        fields, bank_routed = [], 0
        for name in PAGE_FIELDS:
            f = recs[name]
            flagged = f["stage"] == "person"
            reads = []
            for key, label in (("reader", "First reader"), ("gemini", "Second reader"), ("opus", "Third reader (Opus)")):
                r = f.get(key)
                if r:
                    reads.append({"who": label, "value": str(r.get("value")), "confidence": r.get("confidence"),
                                  "reason": r.get("reason", "")})
            fields.append({
                "field": name, "label": FIELD_LABEL[name], "flagged": flagged, "reads": reads,
                "why": f["why"], "settled": None if flagged else str(f["value"]),
                "settled_from": None if flagged else f["value_from"],
                "proposed": propose(f, name) if flagged else None,
                "crop": f"img/{scan}-crop.png" if (name in TOTALS_FIELDS and (CROPS / f"{scan}.png").exists()) else None,
            })
        bank_routed = sum(1 for b in BANK if recs[b]["stage"] == "person")
        items.append({"scan": scan, "full": f"img/{scan}.jpg", "fields": fields, "bank_routed": bank_routed})
    return items


def init_workbook(batch):
    import openpyxl
    shutil.copyfile(ORIGINAL_WB, WORK_WB)  # copy; the original is only ever read
    wb = openpyxl.load_workbook(WORK_WB)
    ws = wb["Entry"]
    for r in range(2, 22):
        ws.cell(r, 1).value = None  # clear the first-pass scan names; formulas stay
    for i, it in enumerate(batch):
        ws.cell(2 + i, 1).value = it["scan"] + ".jpg"
    ws["S1"].value = "Review status"
    ws["S1"]._style = ws["R1"]._style
    ws.column_dimensions["S"].width = 34
    for i in range(len(batch)):
        ws[f"S{2 + i}"].value = "Awaiting sign-off (not posted)"
    ws["A28"].value = ("PRACTICE COPY for the field review page. Green cells are typed, grey are formulas. "
                       "Sort code and account are NOT filled here: bank fields go to the Finance Manager.")
    lg = wb.create_sheet("Review log")
    lg.append(["When", "Scan", "Field", "Event", "Who", "Agent read (proposed)", "Final value", "Reason"])
    wb.save(WORK_WB)


def init_state(batch):
    st = {"fields": {}, "signoff": {}}
    events, cells = [], []
    for it in batch:
        for f in it["fields"]:
            key = f"{it['scan']}|{f['field']}"
            if f["flagged"]:
                st["fields"][key] = {"status": "pending"}
                continue
            settled = f["settled"]
            if f["field"] == "invoice_date":
                settled = normalize("invoice_date", settled) or settled  # two readers agreed; only the layout changes
            disp, cell = clean_value(f["field"], settled)
            if f["field"] == "supplier":
                st["fields"][key] = {"status": "default", "value": f["settled"], "actor": DEFAULT_ACTOR}
                events.append((it["scan"], "supplier", None, {
                    "scan": it["scan"], "field": "supplier", "event": "default-approved", "actor": DEFAULT_ACTOR,
                    "agent_value": f["settled"], "final_value": "(supplier code is looked up by the sheet; no exact master match is guessed)",
                    "reason": "settled without a person: " + f["settled_from"]}))
                continue
            if disp is None:  # settled value that fails the strict check: leave blank, make a person look
                f["flagged"] = True
                f["why"] = "Settled value failed the strict check (" + str(f["settled"]) + "); sent to a person."
                f["proposed"] = None
                st["fields"][key] = {"status": "pending"}
                continue
            st["fields"][key] = {"status": "default", "value": disp, "actor": DEFAULT_ACTOR}
            events.append((it["scan"], f["field"], cell, {
                "scan": it["scan"], "field": f["field"], "event": "default-approved", "actor": DEFAULT_ACTOR,
                "agent_value": f["settled"], "final_value": disp, "reason": "settled without a person: " + f["settled_from"]}))
    write_cells(events)
    save_state(st)


def copy_images(batch):
    (OUT / "img").mkdir(parents=True, exist_ok=True)
    origin = seeding.image_map()  # a seeded clone shows its origin scan's image under its own page id
    for it in batch:
        s = it["scan"]
        src = origin.get(s, s)
        shutil.copyfile(SCANS / f"{src}.jpg", OUT / "img" / f"{s}.jpg")
        if (CROPS / f"{src}.png").exists():
            shutil.copyfile(CROPS / f"{src}.png", OUT / "img" / f"{s}-crop.png")


def render(batch):
    tpl = (HERE / "template.html").read_text()
    data = json.dumps({"batch": batch, "reviewer": REVIEWER, "default_actor": DEFAULT_ACTOR,
                       "require_flagged_decided": REQUIRE_FLAGGED_DECIDED,
                       "seed_notice": (seeding.agreement() or {}).get("page_notice") if seeding.registry() else None}).replace("</", "<\\/")
    (OUT / "review.html").write_text(tpl.replace("/*__BATCH__*/null", data))


if __name__ == "__main__":
    WORK.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    if "--html" in sys.argv:
        batch = json.loads(BATCH.read_text())
    else:
        if WORK_WB.exists() and "--reset" not in sys.argv:
            sys.exit("A practice workbook with decisions already exists. Use --html to rebuild only the page, "
                     "or --reset to throw the practice decisions away.")
        for p in (WORK_WB, STATE, AUDIT, BATCH):
            p.unlink(missing_ok=True)
        old = WORK / "seeded"
        if (old / "catch-log.jsonl").exists():  # never delete a catch log: archive it
            (old / "catch-log.jsonl").rename(old / f"catch-log.{now().replace(':', '')}.jsonl")
        (old / "seeds.json").unlink(missing_ok=True)
        batch = build_batch()
        ag = seeding.agreement()
        if ag:
            batch, reg = seeding.plant(batch, ag)
            print(f"seeded checks ON under agreement {ag['agreement_id']}: {len(reg)} test items planted")
        else:
            print("seeded checks OFF (no signed agreement in review/seeded-agreement.json)")
        sd = {r["page_id"] for r in seeding.registry()}
        init_workbook([it for it in batch if it["scan"] not in sd])  # seeded items get no workbook row, ever
        init_state(batch)  # may mark a settled-but-malformed field as flagged
        BATCH.write_text(json.dumps(batch, indent=1))
    copy_images(batch)
    render(batch)
    nflag = sum(f["flagged"] for it in batch for f in it["fields"])
    print(f"batch: {len(batch)} invoices, {nflag} flagged fields -> {OUT / 'review.html'}")
