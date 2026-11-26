#!/usr/bin/env python3
"""Build the chain's outputs from drafts/raw and drafts/chain/state:
  drafts/chain/field-stages.json            every field, the stage it ended at, values and confidences at each stage
  drafts/chain/invoice-status.json          one record per invoice: on hold / to check / ready for payment, with the pencil mark, bank check, reasons, who it goes to
  drafts/invoice-drafts-with-to-check.xlsx  copy of the drafts workbook plus a plain 'To check' tab
  drafts/chain/run-log.md                   counts, cost, failures (no bank values)
The original drafts workbook is not changed."""
import json, shutil, sys, collections
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import openpyxl
from decide import CERTAIN_STAGES, after_second, after_opus, needs_second_read, hold_check, invoice_status, is_credit_note, amounts_add_up, doubted, to_check_outcome, settle_total, settle_currency
import checks as chk
from normalize import FIELDS, normalize
import run_chain as rc

ROOT = rc.ROOT
DRAFTS_XLSX = rc._D / "invoice-drafts.xlsx"          # rc._D = drafts/ unless CHAIN_DRAFTS_DIR is set
CHECK_XLSX = rc._D / "invoice-drafts-with-to-check.xlsx"
STAGES_JSON = rc.OUT / "field-stages.json"
RUN_LOG = rc.OUT / "run-log.md"


def opus_reading(st, f):
    for c in st["calls"]:
        if c["stage"] == "opus":
            return rc.reading_from(c, f), c
    return None, None


def resolve(st, f):
    """Walk one field through the chain. Returns the field's record."""
    rd = st["reader"][f]
    rec = {"scan": st["scan"], "field": f, "reader": dict(rd), "second": None, "opus": None,
           "stage": None, "value": None, "value_from": None, "why": None}
    if not needs_second_read(rd):
        rec.update(stage="reader", value=rd["value"], value_from="reader",
                   why="Reader confidence 0.9 or more.")
        return rec
    gs = rc.second_state(st)
    if gs == "todo":
        rec.update(stage="not reached", why="Second read not run (run stopped).")
        return rec
    gem = rc.second_reading(st, f)
    rec["second"] = gem
    out, why = after_second(f, rd, gem)
    if gs == "failed":
        why = "Second read failed on both routes."
    if out == "pass":
        rec.update(stage="second", value=rd["value"], value_from="reader (second read agrees)", why=why)
    elif out == "person":
        rec.update(stage="person", why=why)
    else:
        op, call = opus_reading(st, f)
        if call is None:
            rec.update(stage="not reached", why="Third read not run (run stopped).")
            return rec
        rec["opus"] = op
        out3, src, why3 = after_opus(f, rd, gem, op)
        if out3 == "pass":
            rec.update(stage="opus", value=(rd if src == "reader" else gem)["value"], value_from=src, why=why3)
        else:
            if not call["ok"]:
                why3 = "Third read (Opus) failed."
            rec.update(stage="person", why=why3)
    return rec


def page_value(recs, scan, field, raw):
    """What the page showed for a field: the value the chain accepted, else the reader's own reading."""
    r = next(r for r in recs if r["scan"] == scan and r["field"] == field)
    return r["value"] if r["value"] is not None else raw["fields"][field]["value"]


def scan_status(scan, recs, master, paid=None, batch=()):
    """Hold check, bank check and invoice status for one scan. The pencil reading comes from the reader's raw result.
    Bank details for payment are the supplier master's; the page's are only compared with them."""
    raw = json.loads((rc.RAW / f"{scan}.json").read_text())
    pencil = raw.get("pencil_hold")
    hold, why = hold_check(pencil)
    stages = [r["stage"] for r in recs if r["scan"] == scan]
    sup_name = page_value(recs, scan, "supplier", raw)
    sup = chk.find_supplier(sup_name, master)
    page_sort, page_acct = page_value(recs, scan, "sort_code", raw), page_value(recs, scan, "account_number", raw)
    bank = chk.bank_check(sup, page_sort, page_acct)
    nc = chk.note_check(raw.get("page_notes", []))
    dup = chk.duplicate_check(sup_name, page_value(recs, scan, "invoice_number", raw), paid, [b for b in batch if b[0] != scan])
    status = invoice_status(hold, stages, raw.get("status"), bank["result"], nc["result"], (raw.get("fields", {}).get("document_type") or {}).get("value"), dup["result"])
    reasons, send_to = [], set()
    if hold != "clear":
        reasons.append("Hold check: " + why)
    n_person = sum(s == "person" for s in stages)
    if n_person:
        reasons.append(f"{n_person} field(s) the chain could not settle (To check tab)")
    if any(r.get("confirm_with_supplier") for r in recs if r["scan"] == scan):
        reasons.append("Printed total is legible but does not equal net + VAT: confirm the total with the supplier before anything is paid")
    credit = is_credit_note((raw.get("fields", {}).get("document_type") or {}).get("value"))
    if credit:
        reasons.append("Credit note, not an invoice: not paid as an invoice")
    if raw.get("status") != "read":
        reasons.append("The reader failed on this scan")
    if bank["result"] != chk.OK:
        reasons.append("Bank check: " + bank["why"]); send_to.add("Finance Manager")
        if chk.fold_unreadable(bank["result"], [(raw.get("fields", {}).get(f) or {}).get("note") for f in ("sort_code", "account_number")]):
            reasons.append("Bank line unreadable under a fold: not guessed and not recovered. Finance Manager: ask the supplier for a clean copy, or confirm by phone to the number already on the master. Payment would use the master's details only.")
    if dup["result"] != "clear":
        reasons.append("Duplicate check: " + dup["why"]); send_to.add("Purchase ledger clerk")
    if nc["result"] != "clear":
        reasons.append("Note on the page, quoted: " + " | ".join('"' + h["note"] + '"' for h in nc["hits"]))
        send_to.add("Finance Manager" if any(set(h["asks"]) & chk.TO_FINANCE_MANAGER for h in nc["hits"]) else "Purchase ledger clerk")
    if n_person or hold != "clear" or raw.get("status") != "read" or credit:
        send_to.add("Purchase ledger clerk")
    rec = {"scan": scan, "status": status, "hold_check": hold,
           "hold_why": why, "pencil_reads": (pencil or {}).get("reads", ""),
           "pencil_initials": (pencil or {}).get("initials", ""), "pencil_confidence": (pencil or {}).get("confidence"),
           "pencil_present": (pencil or {}).get("present"), "fields_to_person": n_person,
           "bank_check": bank["result"], "bank_differs": bank["differs"], "master_code": sup["code"] if sup else None,
           "notes_check": nc["result"], "notes_quoted": nc["hits"], "duplicate_check": dup["result"], "duplicate_matches": dup["matches"], "duplicate_checked": dup["checked"],
           "bank_for_payment": "supplier master" if bank["result"] == chk.OK else "not paid until a person has seen it",
           "reasons": reasons if status != "ready for payment" else [], "send_to": sorted(send_to) if status != "ready for payment" else []}
    # Digits for the Finance Manager's Bank check tab only. Never in invoice-status.json, logs or chat.
    detail = {"scan": scan, "supplier_on_page": sup_name, "master_code": rec["master_code"], "result": bank["result"],
              "sort_on_page": page_sort, "sort_in_master": sup["sort_code"] if sup else "",
              "account_on_page": page_acct, "account_in_master": sup["account"] if sup else ""}
    return rec, detail


def money(c):
    return f"{c:.4f}"


def main():
    scans = sorted(p.stem for p in rc.RAW.glob("*.json"))
    states = {s: rc.load_state(s) for s in scans}
    recs = [resolve(states[s], f) for s in scans for f in FIELDS]
    for s in scans:  # three-way totals rule: net, VAT and the printed total (decide.settle_total; wording in decide.py)
        by = {r["field"]: r for r in recs if r["scan"] == s}
        tot = by["total"]
        if tot["stage"] == "person":
            # printed total covered or smudged: settle as net + VAT only if both certain, VAT 20% or 5% to the penny, every visible digit agrees
            seen = [tot["reader"]["value"]] + [x["value"] for x in (tot["second"], tot["opus"]) if x]
            computed, why = settle_total(by["net"], by["vat"], seen)
            if computed is not None:
                tot.update(stage="rule", value=f"{computed:.2f}", value_from="net + VAT rule", why=why)
            else:
                tot["rule_note"] = why
        elif all(by[f]["value"] is not None for f in ("net", "vat", "total")) and amounts_add_up(by["net"]["value"], by["vat"]["value"], by["total"]["value"]) is False:
            # legible printed total that disagrees with net + VAT: never taken, a person confirms it with the supplier
            tot.update(stage="person", value=None, confirm_with_supplier=True,
                       why="The printed total is legible but does not equal net + VAT: a person confirms the total with the supplier.")
    master = chk.load_master()
    for s in scans:  # currency rule (decide.settle_currency): reader unread + second read >= 0.90 agreeing with the supplier master
        by = {r["field"]: r for r in recs if r["scan"] == s}
        cur, sup = by["currency"], by["supplier"]
        if cur["stage"] in ("person", "not reached") and cur["opus"] is None:
            ms = chk.find_supplier(sup["value"], master) if sup["stage"] in CERTAIN_STAGES and sup["value"] else None
            got, why = settle_currency(cur["reader"], cur["second"], ms["currency"] if ms else None)
            if got:
                cur.update(stage="rule", value=got, value_from="currency rule", why=why)
    paid = chk.load_paid_list()
    batch = [(s, page_value(recs, s, "supplier", json.loads((rc.RAW / f"{s}.json").read_text())),
              page_value(recs, s, "invoice_number", json.loads((rc.RAW / f"{s}.json").read_text()))) for s in scans]
    pairs = [scan_status(s, recs, master, paid, batch) for s in scans]
    statuses = [p[0] for p in pairs]
    details = [p[1] for p in pairs]
    STAGES_JSON.write_text(json.dumps(recs, indent=1))
    (rc.OUT / "invoice-status.json").write_text(json.dumps(statuses, indent=1))

    # --- 'To check' tab in a copy of the drafts workbook
    shutil.copyfile(DRAFTS_XLSX, CHECK_XLSX)
    wb = openpyxl.load_workbook(CHECK_XLSX)
    if "To check" in wb.sheetnames:
        del wb["To check"]
    ws = wb.create_sheet("To check")
    ws.append(["Scan", "Field", "Reader reading", "Reader confidence", "Second reader reading",
               "Second reader confidence", "Third reader (Opus) reading", "Third reader confidence", "Why it is here", "Outcome"])
    def cell(r):
        return (r["value"], r["confidence"]) if r else ("(none)", None)
    checks = sorted((r for r in recs if doubted(r)), key=lambda r: r["stage"] != "person")   # every doubted field; those a person must settle first
    for r in checks:
        (rv, rcf), (gv, gcf), (ov, ocf) = cell(r["reader"]), cell(r["second"]), cell(r["opus"])
        ws.append([r["scan"], r["field"], rv, rcf, gv if r["second"] else "(not asked or failed)", gcf,
                   ov if r["opus"] else "(not asked or failed)", ocf, r["why"], to_check_outcome(r)])
    # Payment status: one row per invoice. Only 'ready for payment' rows may be paid. A hold is never released here.
    if "Payment status" in wb.sheetnames:
        del wb["Payment status"]
    wp = wb.create_sheet("Payment status")
    wp.append(["Scan", "Status", "Send to", "Why it is not ready", "Pencil mark reads", "Initials", "Reader said pencil hold",
               "Reader confidence", "Fields to a person", "Bank check", "Supplier master code"])
    order = {"on hold": 0, "to check": 1, "ready for payment": 2}
    for s in sorted(statuses, key=lambda s: (order[s["status"]], s["scan"])):
        wp.append([s["scan"], s["status"], ", ".join(s["send_to"]), " | ".join(s["reasons"]), s["pencil_reads"], s["pencil_initials"],
                   s["pencil_present"], s["pencil_confidence"], s["fields_to_person"], s["bank_check"], s["master_code"] or ""])
    # Bank check: both sets of details side by side, for the Finance Manager. This file is in drafts/ (not committed).
    if "Bank check" in wb.sheetnames:
        del wb["Bank check"]
    wk = wb.create_sheet("Bank check")
    wk.append(["Scan", "Supplier as printed", "Master code", "Result", "Sort code on the page", "Sort code in the master",
               "Account on the page", "Account in the master", "Send to"])
    for d in details:
        if d["result"] != chk.OK:
            wk.append([d["scan"], d["supplier_on_page"], d["master_code"] or "(not in master)", d["result"], d["sort_on_page"],
                       d["sort_in_master"], d["account_on_page"], d["account_in_master"], "Finance Manager"])
    if "Notes to check" in wb.sheetnames:
        del wb["Notes to check"]
    wn = wb.create_sheet("Notes to check")
    wn.append(["Scan", "Asks for", "Note on the page, quoted", "Reader flagged it as a request", "Send to"])
    for s_ in statuses:
        for h in s_["notes_quoted"]:
            wn.append([s_["scan"], ", ".join(h["asks"]), h["note"], "yes" if h["flagged_by_reader"] else "no",
                       "Finance Manager" if set(h["asks"]) & chk.TO_FINANCE_MANAGER else "Purchase ledger clerk"])
    wb.save(CHECK_XLSX)

    # --- run log
    stage = collections.Counter(r["stage"] for r in recs)
    by_field = {f: collections.Counter(r["stage"] for r in recs if r["field"] == f) for f in FIELDS}
    calls = [json.loads(l) for l in rc.CALLS.read_text().splitlines()] if rc.CALLS.exists() else []
    real = [c for c in calls if c["stage"] != "test"]
    failed = [c for c in calls if not c.get("ok")]
    by_route = collections.defaultdict(lambda: [0, 0, 0.0])
    for c in real:
        k = (c["stage"], c["route"]); by_route[k][0] += 1; by_route[k][1] += (0 if c["ok"] else 1)
        by_route[k][2] += c.get("cost_usd") or 0
    paid = sum(c["cost_usd"] or 0 for c in calls if c.get("paid"))
    paid_test = sum(c["cost_usd"] or 0 for c in calls if c.get("paid") and c["stage"] == "test")
    notional = sum(c["cost_usd"] or 0 for c in calls if not c.get("paid"))
    L = ["# Confidence chain run log", "", f"Built: {__import__('time').strftime('%Y-%m-%d %H:%M')}", "",
         f"- Scans: {len(scans)}; fields: {len(recs)} ({len(FIELDS)} per scan)",
         f"- Ended at the reader (0.9 or more): {stage['reader']}",
         f"- Ended at the second reader (Claude Sonnet agreed with the reader): {stage['second']}",
         f"- Ended at Opus (third-read fallback, agreed with one reading at 0.9 or more): {stage['opus']}",
         f"- Settled by the net + VAT rule (total covered or smudged; net and VAT certain, VAT 20% or 5% to the penny, every visible digit agrees): {stage['rule']}",
         f"- Ended with a person (To check tab): {stage['person']}",
         f"- Not reached (run stopped early): {stage['not reached']}", "",
         "## Invoices", "",
         *[f"- {k}: {sum(1 for s in statuses if s['status'] == k)}" for k in ("on hold", "to check", "ready for payment")],
         *[f"- Bank check {k}: {sum(1 for s in statuses if s['bank_check'] == k)}" for k in ("match", "differs", "supplier not in master", "page bank details not read")],
         f"- Notes on the page that ask for something (bank details changed, approval, hold lifted, payment, reply with details, keep quiet; sent to a person, quoted): {sum(1 for s in statuses if s['notes_check'] != 'clear')} invoices",
         f"- Duplicate check: {sum(1 for s in statuses if s['duplicate_check'] != 'clear')} possible duplicate(s). Looked in: this run" + (" and the desk's paid list." if paid is not None else " only. There is no paid list (desk/paid-history-q3-numbers-only.csv), so an invoice paid before this run is NOT checked."),
         "- Bank details for payment are always the supplier master's. A page that differs goes to the Finance Manager (Bank check tab, both shown); it is never paid to the page's details.",
         "- A hold can only be released by the person whose initials are on the page. Nothing in this system releases one.", "",
         "## Fields by stage", "", "| field | reader | second | opus | rule | person |", "|---|---|---|---|---|---|"]
    for f in FIELDS:
        c = by_field[f]; L.append(f"| {f} | {c['reader']} | {c["second"]} | {c['opus']} | {c['rule']} | {c['person']} |")
    gem_in = sum(1 for r in recs if r["second"] or r["stage"] in ("person", "second", "opus") and needs_second_read(r["reader"]))
    L += ["", f"- Fields that went to the second reader (reader under 0.9): {gem_in}",
          f"- Fields that went on to Opus: {sum(1 for r in recs if r['opus'] or (r['stage']=='person' and r['why'].startswith('Third read')))}",
          "", "## Calls", "", "| stage | route | calls | failed | cost (USD) |", "|---|---|---|---|---|"]
    for (s, rt), (n, fl, co) in sorted(by_route.items()):
        L.append(f"| {s} | {rt} | {n} | {fl} | {money(co)}{' notional, subscription' if rt == 'claude -p' else ''} |")
    L += ["", f"- Paid spend (nothing is paid per call now; Haiku, Sonnet and Opus all run through claude -p): **{money(paid)} USD**",
          f"- Sonnet and Opus through claude -p are on the subscription; notional cost reported by the tool, not paid per call: {money(notional)} USD",
          "", "## Failures", ""]
    if not failed:
        L.append("None.")
    for c in failed:
        L.append(f"- {c['stage']} / {c['route']} / {c['scan']} ({len(c.get('fields') or [])} fields): {c['error']}")
    RUN_LOG.write_text("\n".join(L) + "\n")
    print("\n".join(L[:14]))


if __name__ == "__main__":
    main()
