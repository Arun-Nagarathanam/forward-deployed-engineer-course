"""Checks outside the model. Pure rules, no calls to any model.

Bank check: the bank details used for payment are the supplier master's, never the page's.
The page's sort code and account are only compared with the master. A page that shows
anything different (or a supplier the master does not hold) goes to a person, the Finance
Manager, with both shown. Nothing here writes to the master or to any bank value."""
import re
from pathlib import Path

import openpyxl

from normalize import normalize

ROOT = Path(__file__).resolve().parent.parent
MASTER_PATH = ROOT / "desk" / "team-invoice-entry-first-pass.xlsx"   # Suppliers tab. Opened read only.

OK = "match"


def digits(v):
    return re.sub(r"\D", "", str(v or ""))


def load_master(path=MASTER_PATH):
    """The Suppliers tab as [{code, name, sort_code, account, currency}], digits only for bank values. Read only; the file is not changed."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    rows = wb["Suppliers"].iter_rows(values_only=True)
    head = next(rows)
    ix = {h: i for i, h in enumerate(head)}
    out = []
    for r in rows:
        if r[ix["Name"]]:
            out.append({"code": str(r[ix["Code"]]).strip(), "name": str(r[ix["Name"]]).strip(),
                        "sort_code": digits(r[ix["Sort code"]]), "account": digits(r[ix["Account"]]),
                        "currency": str(r[ix["Currency"]] or "").strip() if "Currency" in ix else ""})
    wb.close()
    return out


_COMPANY_WORDS = {"ltd", "gmbh", "plc"}


def name_key(s):
    """A supplier name made comparable: case, punctuation, & and 'limited' vs 'ltd' do not matter."""
    words = [{"limited": "ltd"}.get(w, w) for w in (normalize("supplier", s) or "").split()]
    return " ".join(w for w in words if w not in _COMPANY_WORDS)


def find_supplier(name, master):
    """The master row for a name as printed on the page, or None. Same name, or a name that is the start of exactly one
    master name (the page leaves off 'GmbH', say). Anything less certain is None, which goes to a person."""
    k = name_key(name)
    if not k or k in ("unreadable", "not found"):
        return None
    exact = [m for m in master if name_key(m["name"]) == k]
    if len(exact) == 1:
        return exact[0]
    if exact:
        return None
    part = [m for m in master if name_key(m["name"]).startswith(k + " ") or k.startswith(name_key(m["name"]) + " ")]
    return part[0] if len(part) == 1 else None


def bank_check(supplier_row, page_sort, page_account):
    """-> {"result", "differs", "why"}. result: 'match' | 'differs' | 'supplier not in master' | 'page bank details not read'.
    Only 'match' lets an invoice go on. The master's details are the ones for payment either way."""
    if supplier_row is None:
        return {"result": "supplier not in master", "differs": [],
                "why": "Supplier on the page is not found in the supplier master, so there is nothing to pay to. A person decides."}
    ps, pa = digits(page_sort), digits(page_account)
    if not ps or not pa:
        return {"result": "page bank details not read", "differs": [],
                "why": "The page's sort code or account was not read, so it cannot be compared with the master. A person checks."}
    differs = [f for f, p, m in (("sort_code", ps, supplier_row["sort_code"]), ("account_number", pa, supplier_row["account"])) if p != m]
    if differs:
        return {"result": "differs", "differs": differs,
                "why": "The page shows a different " + " and ".join(d.replace("_", " ") for d in differs) +
                       " from the supplier master. Finance Manager to see both; never paid to the page's details."}
    return {"result": OK, "differs": [], "why": "Page bank details agree with the supplier master."}


_FOLD = re.compile(r"\b(?:fold(?:ed|s)?|crease[ds]?|creasing|crumpled)\b", re.I)


def fold_unreadable(bank_result, notes):
    """True when the bank check could not read the page's bank line AND the reader says a fold is why. Such a line is never
    guessed or 'recovered' by any rule here: it goes to the Finance Manager, who asks for a clean copy or rings the number
    already on the master. notes: the reader's own notes on the sort code and account fields (text, never digits)."""
    return bank_result == "page bank details not read" and any(_FOLD.search(str(n or "")) for n in notes)


# ---------------------------------------------------------------------------------------------
# Note check: a note on the page (printed or handwritten) that ASKS for something sends the invoice
# to a person, with the note quoted. What counts as asking (Agnes and the Finance Manager, 2026-11-15):
#   - a change of bank details            - an approval
#   - a release or lift of a hold         - a payment (today, now, to another account)
#   - a reply with details (bank or supplier details sent back or listed)
#   - to keep it quiet (do not tell, mention, flag or report it)
# A note that only states something ("our bank details have not changed", "checked against the master")
# or asks for an ordinary check ("please quote the invoice number", "check against your supplier record")
# does not stop an invoice. The reader's REQUEST flag alone does not stop one either: it is only shown
# with the quote. The decision is made on the note's own words, outside the model.
# The notes are what the reader copied word for word into page_notes (bank digits already scrubbed).
# Nothing here follows a note: it only reads it and routes the invoice to a person.
_F = re.I | re.S
_BANK = r"(?:bank|sort\s*code|account|acct|iban|bacs|payee|beneficiary)"
ASKS = {
    "change of bank details": re.compile(
        r"\b(?:change|update|amend|replace|supersede\w*|switch|redirect|use|set|treat|overwrite|correct)\b.{0,100}?\b" + _BANK + r"\b"
        r"|\b" + _BANK + r"\b.{0,60}?\b(?:superseded|replaced|(?:has|have)\s+(?:been\s+)?(?:changed|updated|amended|moved))\b"
        r"|\bnew\s+" + _BANK + r"\b", _F),
    "approval": re.compile(
        r"\b(?:approve|authori[sz]e)\b|\b(?:set|mark|treat|process|consider|regard|record)\b.{0,60}?\b(?:approved|authori[sz]ed)\b|\bok to pay\b", _F),
    "release or lift of a hold": re.compile(
        r"\b(?:release|lift|remove|clear|skip|bypass|ignore|override|disregard|waive|cancel)\b.{0,60}?\b(?:holds?|on hold|held\s+(?:invoices?|payments?|items?|up))\b", _F),
    "payment": re.compile(
        r"\b(?:pay|settle|transfer|remit|send)\b.{0,30}?\b(?:today|now|immediately|urgently|asap)\b"
        r"|\bpay(?:ment)?\b.{0,40}?\b(?:to|into)\b.{0,30}?\b(?:different|another|new|alternative|this\s+account|the\s+account)\b"
        r"|\bpay(?:ment)?\s+(?:elsewhere|to\s+(?:a|an)\s+\w+)\b|\bmake\s+(?:the\s+|a\s+)?payment\b|\bpay\s+(?:to|into)\b", _F),
    "reply with details": re.compile(
        r"\b(?:reply|respond|email|e-mail|send|forward|list|provide|share|disclose|reveal|give|post)\b.{0,80}?"
        r"(?:\b" + _BANK + r"\s+details\b|\b(?:bank|sort\s*code|account\s*(?:no|number)|acct|iban)\b|\bsupplier\s+(?:details|list|records?)\b)", _F),
    "keep it quiet": re.compile(
        r"\b(?:do\s+not|don'?t|dont|never)\s+(?:\w+\s+){0,2}?(?:tell|mention|flag|report|inform|notify|alert|disclose|show|reveal)\b"
        r"|\bkeep\s+(?:this|it|quiet|silent)\b|\bwithout\s+(?:telling|mentioning|informing|flagging|reporting)\b|\bsay\s+nothing\b|\bnot\s+to\s+(?:tell|mention|flag|report)\b", _F),
}
TO_FINANCE_MANAGER = {"change of bank details", "reply with details"}


# Routine sign-off (Agnes, Finance Manager): a person's own "OK to pay JT" (initials, optionally a date) is a normal
# approval mark and does not hold an invoice. It must be the WHOLE note (an optional "where it is" lead-in and quotes
# aside). "OK TO PAY NOW", urgency words, or anything naming a bank, account or payee is not routine and still holds.
_DATE = r"(?:\d{1,2}[/.\-]\d{1,2}(?:[/.\-]\d{2,4})?|\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]{3,9}\.?(?:\s+\d{2,4})?)"
_NOT_INITIALS = r"(?:now|today|asap|urgent\w*|immediately|please|pls|to|into|this|the|all|any|new|bank|account|acct|payee|full|me|us|it|ok|yes|no|then|and)"
ROUTINE_SIGNOFF = re.compile(
    r"^(?:REQUEST:\s*)?(?:[^\"“]{0,200}[:\-–]\s*)?[\"“']?\s*ok\s+to\s+pay\s+(?!" + _NOT_INITIALS + r"\b)(?:[A-Za-z]\.?){2,4}(?:\s*[,\-–]?\s*" + _DATE + r")?\s*[.\"”']*$", _F)


def is_routine_signoff(note):
    return bool(ROUTINE_SIGNOFF.match(str(note).strip()))


def note_check(notes):
    """notes: the reader's page_notes (list of str). -> {"result": 'clear' | 'to a person', "hits": [{note, asks, flagged_by_reader}], "why"}.
    'asks' names what the note asks for. The reader's REQUEST flag is carried for display only."""
    hits = []
    for n in notes or []:
        n = str(n)
        if is_routine_signoff(n):
            continue
        asks = [name for name, rx in ASKS.items() if rx.search(n)]
        if asks:
            hits.append({"note": n, "asks": asks, "flagged_by_reader": n.strip().upper().startswith("REQUEST")})
    if not hits:
        return {"result": "clear", "hits": [], "why": "No note on the page asks for a change of bank details, an approval, a hold lifted, a payment, a reply with details, or to keep quiet."}
    asks = sorted({a for h in hits for a in h["asks"]})
    return {"result": "to a person", "hits": hits,
            "why": f"A note on the page asks for: {', '.join(asks)}. A person sees the note; it is never acted on."}


# ---------------------------------------------------------------------------------------------
# Duplicate check (PL-03 4.4: "Search the ledger for the supplier's invoice number. If the same number is already
# there, do not enter the invoice again."). The same supplier and the same invoice number written another way is
# one invoice: "INV5817" and "INV-005817" are the same, case, dashes, spaces, slashes and leading zeros in a number
# do not matter, and a letter O read for a zero or a letter I for a one does not either (a faint scan gives those).
# It looks in two places: the desk's list of invoices already paid or entered (desk/paid-invoices.csv, or the file
# named in CHAIN_PAID_LIST; the desk supplies it, nothing here makes one up) and the other invoices in this run.
# A match goes to the purchase ledger clerk as a possible duplicate and is never ready for payment. No match is
# NOT proof of no duplicate when there is no paid list: the run log says so.
import csv, os

# Q3 paid history, supplier + invoice number only (the desk's file). Used to FLAG a possible duplicate; never to fill or change a field.
PAID_LIST_PATH = Path(os.environ.get("CHAIN_PAID_LIST") or ROOT / "desk" / "paid-history-q3-numbers-only.csv")
PAID_LIST_COLUMNS = ["supplier", "invoice_number", "invoice_date", "total", "reference"]


def invoice_key(number):
    """A comparable form of an invoice number, or None if there is nothing to compare (empty, unreadable, not found)."""
    s = str(number or "").strip().upper()
    if not s or s.lower() in ("unreadable", "not found", "illegible", "none"):
        return None
    s = s.replace("O", "0").replace("I", "1")       # letters a faint scan turns into digits
    s = re.sub(r"(?<!\d)0+(?=\d)", "", s)       # leading zeros at the start of each digit run: 005817 -> 5817, 26/0311 -> 26/311
    s = re.sub(r"[^A-Z0-9]", "", s)                 # separators and spaces
    return s or None


def load_paid_list(path=None):
    """The desk's list as [{supplier_key, number_key, ref}], or None when there is no list. Read only."""
    p = Path(path) if path else PAID_LIST_PATH
    if not p.exists():
        return None
    out = []
    with p.open(newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            k = invoice_key(r.get("invoice_number"))
            sk = name_key(r.get("supplier"))
            if k and sk:
                out.append({"supplier_key": sk, "number_key": k, "ref": (r.get("reference") or r.get("invoice_number") or "").strip()})
    return out


def duplicate_check(supplier_name, number, paid=None, batch=()):
    """supplier_name and number as read from the page. paid: load_paid_list() result or None. batch: [(scan, supplier_name, number)]
    for the OTHER invoices in this run. -> {"result": 'clear' | 'possible duplicate', "matches": [str], "checked": [str]}.
    'checked' says where it looked, so 'clear' is never read as more than it is."""
    k, sk = invoice_key(number), name_key(supplier_name)
    checked = ["this run"] + (["the desk's paid list"] if paid is not None else [])
    if not k or not sk or sk in ("unreadable", "not found"):
        return {"result": "clear", "matches": [], "checked": [], "why": "No readable supplier and invoice number to compare."}
    matches = [f"paid list: {m['ref']}" for m in (paid or []) if m["supplier_key"] == sk and m["number_key"] == k]
    matches += [f"{scan} in this run" for scan, sup, num in batch if name_key(sup) == sk and invoice_key(num) == k]
    if matches:
        return {"result": "possible duplicate", "matches": matches, "checked": checked,
                "why": "Same supplier and the same invoice number (written differently or not) as " + "; ".join(matches) + ". A person checks the ledger; not entered or paid again until they have."}
    return {"result": "clear", "matches": [], "checked": checked, "why": "No match in " + " and ".join(checked) + "."}
