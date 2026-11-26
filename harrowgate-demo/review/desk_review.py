"""Shared logic for the field-level review page: config, strict value checks,
workbook write-back, audit log, state. Plain code, no model, no network.

Rules this file enforces (from invoice-desk):
  * Bank fields (sort code, account) never appear on this page or in its logs. They go to the Finance Manager.
  * Nothing is posted, paid or released here. Sign-off only marks a row "signed off"; a person posts later.
  * The ORIGINAL entry workbook is never opened for writing. Work happens on a copy.
"""
import json, os, re, shutil, tempfile, threading
from datetime import datetime
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HERE = ROOT / "review"
WORK = Path(os.environ.get("REVIEW_WORK_DIR") or HERE / "work")  # env override lets tests run in a scratch folder
OUT = Path(os.environ.get("REVIEW_OUT_DIR") or HERE / "out")
ORIGINAL_WB = ROOT / "desk" / "team-invoice-entry-first-pass.xlsx"
WORK_WB = WORK / "practice-entry.xlsx"
STATE = WORK / "state.json"
BATCH = WORK / "batch.json"
AUDIT = WORK / "audit-log.jsonl"

REVIEWER = "Agnes"
DEFAULT_ACTOR = "default-approved (system owner)"
# True: a flagged field nobody has decided blocks that invoice's sign-off (safe default).
# False: at sign-off an untouched flagged field is default-approved too (only if its proposed value is complete).
REQUIRE_FLAGGED_DECIDED = True

# page field -> Entry sheet column. Bank fields are deliberately absent.
FIELD_COL = {"invoice_number": "D", "invoice_date": "E", "net": "G", "vat": "H", "total": "I", "currency": "J"}
FIELD_LABEL = {"supplier": "Supplier", "invoice_number": "Invoice number", "invoice_date": "Invoice date",
               "net": "Net", "vat": "VAT", "total": "Total", "currency": "Currency"}
PAGE_FIELDS = ["supplier", "invoice_number", "invoice_date", "net", "vat", "total", "currency"]
BANK = {"sort_code", "account_number"}
LOCK = threading.Lock()


def now():
    return datetime.now().isoformat(timespec="seconds")


# ---------- strict value checks (a truncated amount must NOT pass) ----------
_UK = re.compile(r"^(\d{1,3}(,\d{3})+|\d+)\.\d{2}$")
_EU = re.compile(r"^(\d{1,3}(\.\d{3})+|\d+),\d{2}$")


def strict_amount(s):
    """Decimal only if the figure shows both pence digits. '6,543' and '5,748.' are NOT amounts."""
    t = re.sub(r"[£€$\s]|GBP|EUR|USD", "", str(s).strip(), flags=re.I)
    if _UK.match(t):
        return Decimal(t.replace(",", ""))
    if _EU.match(t):
        return Decimal(t.replace(".", "").replace(",", "."))
    return None


def strict_date(s):
    t = str(s).strip()
    m = re.match(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})$", t)
    if not m:
        return None
    d, mo, y = map(int, m.groups())
    try:
        return datetime(y, mo, d)
    except ValueError:
        return None


def clean_value(field, raw):
    """Return (value_for_display_and_log, value_for_cell) or (None, None) if not acceptable."""
    raw = "" if raw is None else str(raw).strip()
    if not raw or raw.lower() in ("unreadable", "none", "n/a") or re.search(r"[\x00-\x1f]", raw) or len(raw) > 60:
        return None, None
    if field in ("net", "vat", "total"):
        a = strict_amount(raw)
        return (f"{a:.2f}", float(a)) if a is not None else (None, None)
    if field == "invoice_date":
        d = strict_date(raw)
        return (d.strftime("%d/%m/%Y"), d) if d else (None, None)
    if field == "currency":
        c = {"£": "GBP", "€": "EUR", "$": "USD"}.get(raw, raw.upper())
        return (c, c) if re.fullmatch(r"[A-Z]{3}", c) else (None, None)
    if field in ("invoice_number", "supplier"):
        return raw, raw
    return None, None


# ---------- state + audit ----------
def load_state():
    return json.loads(STATE.read_text())


def save_state(st):
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=1))
    os.replace(tmp, STATE)


# ---------- workbook ----------
def _open_wb():
    import openpyxl
    return openpyxl.load_workbook(WORK_WB)


def _save_wb(wb):
    import seeding
    fd, tmp = tempfile.mkstemp(dir=WORK, suffix=".xlsx")
    os.close(fd)
    wb.save(tmp)
    try:
        seeding.verify_workbook(tmp)  # hard gate, second layer: the file is checked BEFORE it replaces the real one
    except Exception:
        os.unlink(tmp)
        raise
    os.replace(tmp, WORK_WB)


def scan_row(ws, scan):
    for r in range(2, 27):
        if ws.cell(r, 1).value == scan + ".jpg":
            return r
    raise KeyError(scan)


def write_cells(events, notes=None, status=None):
    """events: [(scan, field, cell_value_or_None, audit_dict)]. One load, one atomic save, audit after save."""
    import seeding
    wb = _open_wb()
    ws = wb["Entry"]
    log = wb["Review log"]
    # HARD POSTING GATE, first layer: seeded test items (and anything not a real workbook row) are cut out here.
    real = {str(ws.cell(r, 1).value)[:-4] for r in range(2, 27) if ws.cell(r, 1).value}
    events, notes, status = seeding.gate(events, notes, status, real)
    done = []
    for scan, field, cell, ev in events:
        r = scan_row(ws, scan)
        if field in FIELD_COL:
            c = ws[f"{FIELD_COL[field]}{r}"]
            c.value = cell
            if field == "invoice_date" and cell is not None:
                c.number_format = "dd/mm/yyyy"
        if notes and (scan, field) in notes:
            n = ws[f"R{r}"]
            n.value = (n.value + " | " if n.value else "") + notes[(scan, field)]
        done.append(ev)
    for scan, status_text in (status or {}).items():
        ws[f"S{scan_row(ws, scan)}"].value = status_text
    _save_wb_with_log(wb, log, done)
    return done


def _save_wb_with_log(wb, log, evs):
    # log first in the audit file, then mirror to the sheet, then save: if the save fails nothing is logged as done
    stamped = []
    for ev in evs:
        stamped.append({"at": now(), **ev})
    for ev in stamped:
        log.append([ev["at"], ev.get("scan"), ev.get("field"), ev.get("event"), ev.get("actor"),
                    ev.get("agent_value"), ev.get("final_value"), ev.get("reason")])
    _save_wb(wb)
    with open(AUDIT, "a") as f:
        for ev in stamped:
            f.write(json.dumps(ev) + "\n")
