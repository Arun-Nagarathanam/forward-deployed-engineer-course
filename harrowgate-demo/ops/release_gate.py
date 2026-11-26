#!/usr/bin/env python3
"""Release gate for a proposed rule change: KEEP or ROLLBACK, with the exact git command to roll back.

A change is KEPT only if all three hold:
  1. every unit test still passes (chain/ and deploy/ suites of the candidate code)
  2. every saved practice regression check passes (ops/regression_cases.json, run against the candidate's chain rules)
  3. the named approver signs it: Renata (proposed owner until accepted)
Anything else is ROLLBACK. The gate prints the rollback command; it never runs it, never pushes, never commits.

  python3 ops/release_gate.py --change "what changed and why" --approver Renata              # uncommitted working tree vs HEAD
  python3 ops/release_gate.py --commit abc1234 --change "..." --approver Renata             # a commit, checked out in a scratch worktree
  python3 ops/release_gate.py --candidate-dir /path/to/copy --change "..." --approver Renata # a copy of the code (chain/ etc.)

Local only: no model calls, no spend, no scans read. Prints case ids and labels only."""
import argparse, json, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CASES = Path(__file__).resolve().parent / "regression_cases.json"
GATE_LOG = Path(__file__).resolve().parent / "gate-log.jsonl"
APPROVER = "Renata"
APPROVER_ROLE = "proposed owner until accepted"
TEST_SUITES = ("chain", "deploy")              # unit-test folders run inside the candidate code root
RULE_DIRS = ("chain", "reader", "review", "deploy", "ops")   # where a rule change can live (working-tree mode)

# Runs inside a fresh interpreter, against the candidate's chain/ only, so the gate never mixes in this repo's modules.
_RUNNER = r"""
import json, sys
chain_dir, cases_path = sys.argv[1], sys.argv[2]
sys.path.insert(0, chain_dir)
import decide, checks
pick = {"hold_check": lambda r: r[0], "invoice_status": lambda r: r, "note_check": lambda r: r["result"], "bank_check": lambda r: r["result"]}
fn = {"hold_check": decide.hold_check, "invoice_status": decide.invoice_status, "note_check": checks.note_check, "bank_check": checks.bank_check}
out = []
for c in json.load(open(cases_path))["cases"]:
    try:
        got = pick[c["rule"]](fn[c["rule"]](*c["args"]))
    except Exception as e:
        got = "error: " + type(e).__name__
    out.append({"id": c["id"], "from": c["from"], "expect": c["expect"], "got": got, "ok": got == c["expect"]})
print(json.dumps(out))
"""


def git(*args, cwd=ROOT):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)


def _git_prefix():
    p = git("rev-parse", "--show-prefix")
    return p.stdout.strip() if p.returncode == 0 else ""


def run_unit_tests(code_root):
    """-> list of {suite, ran, ok, tail}. A suite folder that is missing or has no tests is skipped."""
    res = []
    for suite in TEST_SUITES:
        d = Path(code_root) / suite
        if not d.is_dir() or not list(d.glob("test_*.py")):
            continue
        p = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", ".", "-p", "test_*.py"],
                           cwd=d, capture_output=True, text=True, timeout=600)
        out = p.stdout + p.stderr
        m = re.search(r"Ran (\d+) tests?", out)
        failed = re.findall(r"^(?:FAIL|ERROR): (\S+)", out, re.M)
        res.append({"suite": suite, "ran": int(m.group(1)) if m else 0, "ok": p.returncode == 0 and bool(m),
                    "failed": failed, "tail": out.strip().splitlines()[-1] if out.strip() else ""})
    return res


def run_regressions(code_root, cases=CASES):
    chain_dir = Path(code_root) / "chain"
    p = subprocess.run([sys.executable, "-I", "-c", _RUNNER, str(chain_dir), str(cases)],
                       cwd=chain_dir, capture_output=True, text=True, timeout=120)
    if p.returncode != 0:
        last = (p.stderr.strip().splitlines() or ["no output"])[-1]
        return [{"id": "runner", "from": "regression runner", "expect": "runs", "got": "crashed: " + last, "ok": False}]
    return json.loads(p.stdout)


def changed_vs_head(code_root):
    """Files in a candidate copy whose content differs from HEAD (or are new), as repo-relative paths."""
    changed = []
    root = Path(code_root)
    prefix = _git_prefix()
    for suite in RULE_DIRS:
        for f in sorted((root / suite).rglob("*.py")) if (root / suite).is_dir() else []:
            if "__pycache__" in f.parts:
                continue
            rel = f.relative_to(root).as_posix()
            head = git("show", f"HEAD:{prefix}{rel}")
            if head.returncode != 0 or head.stdout != f.read_text():
                changed.append(rel)
    return changed


def rollback_command(mode, ref=None, files=()):
    if mode == "commit":
        return f"git revert --no-edit {ref}"
    prefix = _git_prefix()
    tracked = [f for f in files if git("cat-file", "-e", f"HEAD:{prefix}{f}").returncode == 0]
    new = [f for f in files if f not in tracked]
    parts = []
    if tracked:
        parts.append("git restore --source=HEAD --staged --worktree -- " + " ".join(tracked))
    if new:
        parts.append("git rm --cached --ignore-unmatch -q -- " + " ".join(new) + " && rm -f -- " + " ".join(new))
    return " && ".join(parts) if parts else "(nothing to roll back: no change found against HEAD)"


def decide_gate(units, regressions, approver):
    reasons = []
    for u in units:
        if not u["ok"]:
            reasons.append(f"unit tests failed in {u['suite']}/ ({u['tail']}): " + ", ".join(u["failed"][:8]))
    if not units:
        reasons.append("no unit tests were found to run")
    broke = [r for r in regressions if not r["ok"]]
    for r in broke:
        reasons.append(f"regression check {r['id']} broke ({r['from']}): expected '{r['expect']}', got '{r['got']}'")
    if (approver or "").strip() != APPROVER:
        reasons.append(f"no sign-off from the named approver {APPROVER} ({APPROVER_ROLE})"
                       + (f"; '{approver}' is not the approver" if approver else ""))
    return ("KEEP" if not reasons else "ROLLBACK"), reasons


def evaluate(code_root, change, approver, mode, ref=None, files=(), log=None):
    units = run_unit_tests(code_root)
    regs = run_regressions(code_root)
    decision, reasons = decide_gate(units, regs, approver)
    rec = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "change": change, "mode": mode, "ref": ref, "files": list(files),
           "approver": f"{approver} ({APPROVER_ROLE})" if (approver or "").strip() == APPROVER else (approver or None),
           "unit_tests": [{k: u[k] for k in ("suite", "ran", "ok")} for u in units],
           "regressions_passed": sum(r["ok"] for r in regs), "regressions_total": len(regs),
           "regressions_broken": [r["id"] for r in regs if not r["ok"]],
           "decision": decision, "reasons": reasons, "rollback_command": rollback_command(mode, ref, files)}
    if log:
        with Path(log).open("a") as f:
            f.write(json.dumps(rec) + "\n")
    return rec


def report(rec):
    print(f"Change:   {rec['change']}")
    print(f"Approver: {rec['approver'] or '(none given)'}")
    for u in rec["unit_tests"]:
        print(f"  unit tests {u['suite']}/: {u['ran']} run, {'OK' if u['ok'] else 'FAILED'}")
    print(f"  regression checks: {rec['regressions_passed']} of {rec['regressions_total']} pass")
    for r in rec["reasons"]:
        print(f"  - {r}")
    print(f"\nDECISION: {rec['decision']}")
    label = "Roll back with" if rec["decision"] == "ROLLBACK" else "If it must come out later"
    print(f"{label}:  {rec['rollback_command']}")
    print("(The gate does not run this command. A person runs it.)")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--commit", help="a commit holding the change; checked out in a scratch worktree")
    g.add_argument("--candidate-dir", help="a copy of the code root holding the change")
    ap.add_argument("--change", required=True, help="one line: what changed and why")
    ap.add_argument("--approver", default="", help=f"must be {APPROVER} ({APPROVER_ROLE})")
    ap.add_argument("--no-log", action="store_true", help=f"do not append to {GATE_LOG.relative_to(ROOT)}")
    a = ap.parse_args(argv)
    log = None if a.no_log else GATE_LOG

    if a.commit:
        sha = git("rev-parse", "--verify", a.commit + "^{commit}").stdout.strip()
        if not sha:
            print(f"Not a commit: {a.commit}")
            return 2
        tmp = Path(tempfile.mkdtemp(prefix="release-gate-"))
        wt = tmp / "wt"
        if git("worktree", "add", "--detach", str(wt), sha).returncode != 0:
            print("Could not check the commit out in a scratch worktree.")
            return 2
        try:
            files = [f for f in git("diff", "--name-only", "--relative", f"{sha}^", sha).stdout.split() if f]
            rec = evaluate(wt, a.change, a.approver, "commit", sha[:12], files, log)
        finally:
            git("worktree", "remove", "--force", str(wt))
            shutil.rmtree(tmp, ignore_errors=True)
    elif a.candidate_dir:
        root = Path(a.candidate_dir).resolve()
        rec = evaluate(root, a.change, a.approver, "files", None, changed_vs_head(root), log)
    else:
        tracked = [f for f in git("diff", "--name-only", "--relative", "HEAD").stdout.split() if f]
        new = [f for f in git("ls-files", "--others", "--exclude-standard", "--", *RULE_DIRS).stdout.split() if f]
        rec = evaluate(ROOT, a.change, a.approver, "files", None, tracked + new, log)
    report(rec)
    return 0 if rec["decision"] == "KEEP" else 1


if __name__ == "__main__":
    sys.exit(main())
