"""Make two readings of the same field comparable. Comparison only: nothing here
changes what is shown to the clerk. Returns a canonical string, or one of the
markers UNREADABLE / NOT_FOUND / None (None = could not make sense of it)."""
import re
from decimal import Decimal, InvalidOperation

UNREADABLE = "<unreadable>"
NOT_FOUND = "<not found>"

FIELDS = ["supplier", "invoice_number", "invoice_date", "net", "vat", "total",
          "currency", "sort_code", "account_number"]
# the reader's name for each field (it calls total "gross")
READER_KEY = {f: f for f in FIELDS}
READER_KEY["total"] = "gross"
BANK = {"sort_code", "account_number"}

MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}


def _marker(v):
    s = str(v).strip().lower()
    if s in ("unreadable", "illegible", "cannot read", "n/a unreadable"):
        return UNREADABLE
    if s in ("not found", "none", "not on page", "not present"):
        return NOT_FOUND
    return None


def _date(s):
    s = s.strip().lower()
    m = re.fullmatch(r"(\d{2})(\d{2})(\d{2}|\d{4})", s)
    if m:
        d, mo, y = m.groups()
    else:
        m = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)?[\s/.\-,]+([a-z]{3,9}|\d{1,2})[\s/.\-,]+(\d{2}|\d{4})", s)
        if not m:
            return None
        d, mo, y = m.groups()
        if mo.isalpha():
            mo = MONTHS.get(mo[:3])
            if not mo:
                return None
    d, mo, y = int(d), int(mo), int(y)
    if y < 100:
        y += 2000
    if not (1 <= d <= 31 and 1 <= mo <= 12):
        return None
    return f"{d:02d}/{mo:02d}/{y:04d}"


def _amount(s):
    neg = bool(re.search(r"^\s*\(.*\)\s*$|^\s*-|-\s*$|\bCR\b", s, re.I))
    t = re.sub(r"[^\d.,]", "", s)
    t = t.strip(".,")
    if not t:
        return None
    if "," in t and "." in t:
        dec = "," if t.rfind(",") > t.rfind(".") else "."
    elif "," in t:
        dec = "," if re.search(r",\d{1,2}$", t) else None
    elif "." in t:
        dec = "." if re.search(r"\.\d{1,2}$", t) or t.count(".") == 1 and not re.search(r"\.\d{3}$", t) else None
    else:
        dec = None
    if dec:
        ip, fp = t.rsplit(dec, 1)
    else:
        ip, fp = t, ""
    ip = re.sub(r"[.,]", "", ip)
    try:
        v = Decimal(f"{ip or '0'}.{fp or '0'}")
    except InvalidOperation:
        return None
    return f"{-v if neg else v:.2f}"


def _currency(s):
    t = s.strip().upper().replace(" ", "")
    if t in ("£", "GBP", "UK£", "STG", "POUNDS", "POUND"):
        return "GBP"
    if t in ("€", "EUR", "EURO", "EUROS"):
        return "EUR"
    if t in ("$", "USD", "US$", "US"):
        return "USD"
    return t if re.fullmatch(r"[A-Z]{3}", t) else None


def normalize(field, value):
    if value is None:
        return None
    m = _marker(value)
    if m:
        return m
    s = str(value).strip()
    if not s:
        return None
    if field == "supplier":
        t = s.casefold().replace("&", " and ")
        t = re.sub(r"[^\w\s]", " ", t)
        return re.sub(r"\s+", " ", t).strip()
    if field == "invoice_number":
        return re.sub(r"\s+", "", s).upper()
    if field == "invoice_date":
        return _date(s)
    if field in ("net", "vat", "total"):
        return _amount(s)
    if field == "currency":
        return _currency(s)
    if field in BANK:
        d = re.sub(r"\D", "", s)
        return d or None
    return s


def same(field, a, b):
    """True when two readings are the same value. A reading that could not be
    made sense of (None) never matches anything."""
    na, nb = normalize(field, a), normalize(field, b)
    return na is not None and na == nb
