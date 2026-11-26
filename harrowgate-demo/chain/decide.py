"""The rules of the chain, as pure functions. No calls here.

A 'reading' is {"value": str, "confidence": float}. Stages a field can end at:
reader | second | opus | rule | person."""
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from normalize import normalize, same, UNREADABLE, NOT_FOUND

PASS_AT = 0.9
MID_LOW = 0.5
NO_PENCIL_CLEAR_AT = 0.8   # a 'no pencil mark' read counts as clear at 0.8 or more (Agnes, 2026-11-15). Fields still pass at PASS_AT.


def hold_check(pencil):
    """The hold check. pencil is the reader's pencil_hold block, or None if the reader gave none.
    Returns (result, why): 'on hold' | 'to check' | 'clear'.
    Rule (desk-context.md, Holds): a pencil hold means on hold, nothing drafted for payment. If the
    reader is unsure whether a mark is a hold, a person decides, never payment.
    - present 'yes', confidence 0.5 or more -> on hold
    - present 'yes' below 0.5, or 'unsure' -> to check (a person)
    - present 'no' -> clear only at 0.8 or more; below that the reader may have missed a mark -> to check
    - no pencil reading at all -> to check
    There is no way back from 'on hold' here: nothing in this file releases a hold."""
    if not pencil:
        return "to check", "No pencil reading for this scan."
    present, conf = pencil.get("present"), pencil.get("confidence", 0)
    if present == "yes":
        if conf >= MID_LOW:
            return "on hold", "Pencil hold seen by the reader."
        return "to check", f"Reader saw a possible pencil hold but is under {MID_LOW} sure."
    if present == "no":
        if conf >= NO_PENCIL_CLEAR_AT:
            return "clear", "No pencil mark."
        return "to check", f"Reader saw no pencil hold but is under {NO_PENCIL_CLEAR_AT} sure of that."
    return "to check", "Reader is unsure whether there is a pencil hold."


def amounts_add_up(net, vat, total):
    """True/False, or None when one of the three is missing or unreadable. net + VAT must equal the total to the penny.
    A total that does not add up is never taken without a person, whoever agreed on it."""
    try:
        n, v, t = (Decimal(normalize(f, x)) for f, x in (("net", net), ("vat", vat), ("total", total)))
    except (TypeError, InvalidOperation):
        return None
    return abs(n + v - t) <= Decimal("0.01")


def is_credit_note(doc_type):
    """The reader's document_type says credit note (any wording with 'credit'). A credit note is never paid as an invoice."""
    return "credit" in str(doc_type or "").lower()


def invoice_status(hold, field_stages, reader_status="read", bank="not checked", notes="not checked", doc_type="invoice", duplicate="clear"):
    """'on hold' | 'to check' | 'ready for payment'. A hold always wins; ready needs the hold
    check clear, the reader to have read the scan, every field passed without a person, the
    bank check 'match' (the page agrees with the supplier master) and the note check 'clear' (no note on the
    page asks about bank details, approval, holds or payment) and the document not a credit note. Anything else,
    or no check, is a person."""
    if hold == "on hold":
        return "on hold"
    if (hold == "clear" and reader_status == "read" and bank == "match" and notes == "clear" and duplicate == "clear" and not is_credit_note(doc_type)
            and all(s in ("reader", "second", "opus", "rule") for s in field_stages)):
        return "ready for payment"
    return "to check"


def doubted(rec):
    """True when the reader doubted this field (confidence under 0.9) or the chain ended with a person or without a result.
    A doubt that passed because the second read agreed is still a doubt: it goes on the To check tab, marked settled,
    so a person can see every field the reader was unsure of. This never changes a status; status uses the stage only."""
    return needs_second_read(rec["reader"]) or rec["stage"] in ("person", "not reached")


def to_check_outcome(rec):
    """What happened to a doubted field, in plain words for the To check tab."""
    st = rec["stage"]
    if st == "person":
        return "A person must settle this"
    if st == "not reached":
        return "A person must settle this (run stopped before it was settled)"
    if st == "second":
        return "Settled: the second read agreed with the reader"
    if st == "opus":
        return "Settled: the third read (Opus) agreed with one reading at 0.9 or more"
    if st == "rule" and rec.get("field") == "currency":
        return "Settled by the currency rule: first reader unread, second read 0.90 or more and agreeing with the supplier master"
    if st == "rule":
        return "Settled by the net + VAT rule: net and VAT certain, VAT a known rate to the penny, every visible digit agrees"
    return "Settled"


def needs_second_read(reader):
    return reader["confidence"] < PASS_AT


def after_second(field, reader, gem):
    """gem is a reading, or None when the second read failed for this field.
    Returns (outcome, why). outcome: 'pass' | 'opus' | 'person'."""
    if gem is None:
        return "person", "Second read failed or gave no usable answer for this field."
    if same(field, reader["value"], gem["value"]):
        if normalize(field, gem["value"]) == UNREADABLE:
            return "person", "Neither read could read this field."
        return "pass", "Second read agrees with the reader."
    rc = reader["confidence"]
    if normalize(field, reader["value"]) == UNREADABLE and normalize(field, gem["value"]) not in (UNREADABLE, None):
        return "opus", "The reader gave no reading and the second read did; a third read decides (a reader with no reading is not a disagreement)."
    if MID_LOW <= rc < PASS_AT:
        return "opus", "Second read disagrees; reader confidence in the middle band."
    return "person", f"Second read disagrees and reader confidence is below {MID_LOW}."


def after_opus(field, reader, gem, opus):
    """Returns (outcome, value_taken_from, why). outcome 'pass' | 'person'."""
    if opus is None:
        return "person", None, "Third read (Opus) failed or gave no usable answer for this field."
    if opus["confidence"] >= PASS_AT:
        if normalize(field, opus["value"]) == UNREADABLE:
            return "person", None, "Opus could not read this field either."
        if same(field, opus["value"], reader["value"]):
            return "pass", "reader", "Opus agrees with the reader at 0.9 or more."
        if same(field, opus["value"], gem["value"]):
            return "pass", "second", "Opus agrees with the second read at 0.9 or more."
        return "person", None, "Opus (0.9 or more) agrees with neither the reader nor the second read."
    if same(field, opus["value"], reader["value"]) or same(field, opus["value"], gem["value"]):
        return "person", None, "Opus leans one way but its confidence is below 0.9."
    return "person", None, "Opus agrees with neither reading and its confidence is below 0.9."


# ---- Three-way totals rule (net + VAT + printed total), deterministic, no model ----------------------------------------
# Wording agreed with the desk (2026-11-25):
#  1. Printed total covered or smudged (the chain could not settle it): settle it as net + VAT only if
#     - net and VAT are both certain (each settled without a person, and each a complete figure with pence), and
#     - VAT equals a known rate (20% or 5%) of net, to the penny, and
#     - every digit anyone could see of the printed total agrees with net + VAT.
#  2. Printed total legible (settled) but not equal to net + VAT: a person confirms it with the supplier.
KNOWN_VAT_RATES = (Decimal("0.20"), Decimal("0.05"))
CERTAIN_STAGES = ("reader", "second", "opus")


def _complete_amount(raw):
    """Decimal when raw is one complete printed figure with pence and no missing-digit marks, else None."""
    s = str(raw).strip()
    if "?" in s or not re.search(r"[.,]\d{2}\s*$", s):
        return None
    n = normalize("net", s)
    try:
        return Decimal(n) if n not in (None, UNREADABLE, NOT_FOUND) else None
    except InvalidOperation:
        return None


def vat_is_known_rate(net, vat):
    """True when vat is exactly 20% or 5% of net to the penny (rounded half up)."""
    return any((net * r).quantize(Decimal("0.01"), ROUND_HALF_UP) == vat for r in KNOWN_VAT_RATES)


def digits_agree(shown, computed):
    """Do the digits visible in a reading of the total agree with the computed total (a Decimal)?
    A '?' stands for a digit the reader could not see. A figure with no pence (digits cut off) is compared on its whole
    pounds only. No digits at all (unreadable, not found) agrees by default: nothing was visible to disagree."""
    s = re.sub(r"[£€$\s]", "", str(shown))
    if not re.search(r"[\d?]", s) or normalize("total", shown) in (UNREADABLE, NOT_FOUND):
        return True
    comp = f"{computed:.2f}"
    m = re.fullmatch(r"(.*?)[.,]([\d?]{2})", s)
    if m:
        whole, pence = re.sub(r"[.,]", "", m.group(1)), m.group(2)
        pattern, target = whole + pence, comp.replace(".", "")
    else:
        pattern, target = re.sub(r"[.,]", "", s), comp.split(".")[0]
    return len(pattern) == len(target) and all(a in ("?", b) for a, b in zip(pattern, target))


def settle_total(net_rec, vat_rec, total_readings):
    """net_rec / vat_rec: {'stage', 'value'} as resolved by the chain. total_readings: every value anyone read for the total
    (reader, second, third). Returns (computed Decimal or None, why). Call only when the total itself is unsettled."""
    if net_rec["stage"] not in CERTAIN_STAGES or vat_rec["stage"] not in CERTAIN_STAGES:
        return None, "Net or VAT is not settled, so the total cannot be worked from them."
    net, vat = _complete_amount(net_rec["value"]), _complete_amount(vat_rec["value"])
    if net is None or vat is None:
        return None, "Net or VAT is not a complete figure with pence (digits may be cut off)."
    if not vat_is_known_rate(net, vat):
        return None, "VAT is not 20% or 5% of net to the penny."
    total = net + vat
    bad = [v for v in total_readings if v is not None and not digits_agree(v, total)]
    if bad:
        return None, "A digit someone could see of the printed total disagrees with net + VAT."
    return total, "Total worked from net + VAT: both certain, VAT a known rate to the penny, every visible digit agrees."


# ---- Currency-from-master rule, deterministic, no model ---------------------------------------------------------------
# Wording agreed with the desk (Round 1, 2026-11-25): when the first reader could not read the currency at all
# (unreadable / 0.0) and the second read gives a currency at 0.90 or more that is the same currency the supplier master
# holds for that supplier, the currency is settled. Anything else (a reader value that is not 'unreadable', a mismatch with
# the master, second confidence under 0.90, no master currency, supplier not settled) still goes to a person.
CURRENCY_RULE_AT = 0.90


def settle_currency(reader, second, master_currency):
    """reader / second: {'value','confidence'} or None. master_currency: the supplier master's currency for the supplier
    on the page, or None when the supplier is not settled or not on the master.
    Returns (currency or None, why). Never settles on the second read alone: the master must agree."""
    if not master_currency:
        return None, "Supplier not settled or not on the master, so there is no master currency to agree with."
    if second is None:
        return None, "No second read of the currency."
    if normalize("currency", reader["value"]) != UNREADABLE:
        return None, "The first reader gave a currency reading, so this rule does not apply."
    got = normalize("currency", second["value"])
    if got in (UNREADABLE, NOT_FOUND, None):
        return None, "The second read gave no currency."
    if second["confidence"] < CURRENCY_RULE_AT:
        return None, f"Second read confidence is under {CURRENCY_RULE_AT}."
    if got != normalize("currency", master_currency):
        return None, "The second read's currency differs from the supplier master's."
    return got, "Currency settled: first reader unread, second read at 0.90 or more, and it agrees with the supplier master."
