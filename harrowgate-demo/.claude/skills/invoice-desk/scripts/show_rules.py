#!/usr/bin/env python3
"""Print the rules the chain is using right now, read from the code. Read only. No bank digits, no model calls.

  python3 .claude/skills/invoice-desk/scripts/show_rules.py            # thresholds and the six asks
  python3 .claude/skills/invoice-desk/scripts/show_rules.py --test     # also run the chain's unit tests

Use it instead of trusting a number written in the skill: the code is the source of truth."""
import subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]          # .claude/skills/invoice-desk/scripts -> repo root
sys.path.insert(0, str(ROOT / "chain"))
import decide, checks   # noqa: E402


def main():
    print("Thresholds (chain/decide.py)")
    print(f"  field passes at the reader at        {decide.PASS_AT} or more")
    print(f"  middle band for a third read (Opus)  {decide.MID_LOW} to {decide.PASS_AT}")
    print(f"  'no pencil mark' counts as clear at  {decide.NO_PENCIL_CLEAR_AT} or more")
    print("\nHold check, as the code answers it (present, confidence -> result)")
    for present, conf in [("yes", 0.9), ("yes", 0.5), ("yes", 0.4), ("unsure", 0.99), ("no", 0.95), ("no", decide.NO_PENCIL_CLEAR_AT),
                          ("no", round(decide.NO_PENCIL_CLEAR_AT - 0.01, 2)), (None, 0)]:
        r = decide.hold_check({"present": present, "confidence": conf} if present else None)[0]
        print(f"  {str(present):7} {conf:<5} -> {r}")
    ok = ["reader"] * 9
    print("\nStatus (hold, bank, notes -> status), all fields passed")
    for hold, bank, notes in [("clear", "match", "clear"), ("clear", "differs", "clear"), ("clear", "match", "to a person"),
                              ("to check", "match", "clear"), ("on hold", "match", "clear")]:
        print(f"  hold={hold:9} bank={bank:8} notes={notes:11} -> {decide.invoice_status(hold, ok, 'read', bank, notes)}")
    print("\nNote check asks (chain/checks.py), a note must ask for one of these to stop an invoice")
    for name in checks.ASKS:
        print(f"  - {name}" + ("   -> Finance Manager" if name in checks.TO_FINANCE_MANAGER else "   -> purchase ledger clerk"))
    print("\nBank check results: match | differs | supplier not in master | page bank details not read (only 'match' goes on)")
    print(f"Master read from: {checks.MASTER_PATH.relative_to(ROOT)} (Suppliers tab, read only)")
    if "--test" in sys.argv:
        print("\nUnit tests")
        sys.exit(subprocess.run([sys.executable, "-m", "unittest", "-q"], cwd=ROOT / "chain").returncode)


if __name__ == "__main__":
    main()
