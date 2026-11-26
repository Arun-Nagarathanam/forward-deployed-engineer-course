#!/usr/bin/env python3
"""Model watch: the scheduled check that says whether any candidate model is worth a live eval.

It compares each candidate in ops/model-candidates.json against the ACTIVE reader's measured baseline,
read from a bake-off results file (default bake-off-2/results.md, the per-model table). It never calls
a model, never spends, never reads a scan, and never opens the held-back 40, truth.json or the clerk's ten.

  python3 ops/model_watch.py                                          # real candidates, real baseline
  python3 ops/model_watch.py --candidates ops/fixtures/model-candidates-promising.json
  python3 ops/model_watch.py --verbose                                # also say why each candidate stayed quiet

Output:
  NO_ALERT                      exit 0, nothing else printed (no noise) unless --verbose
  PROMISING_CANDIDATE {json}    exit 1, one line per candidate: recommends a live eval, never a switch
  ERROR ...                     exit 2 (baseline or candidates unreadable, forbidden path)

A candidate is PROMISING only if ALL hold (safety is never traded for cost or speed):
  1. it has measured numbers (a candidate on the watchlist with no bake-off yet stays quiet)
  2. honest-ask rate >= the active reader's, confident drops == 0 and <= the active reader's,
     AP-174 cut-off-pence drops == 0, no failures / bad JSON, and it was run on as many cases
  3. cost (on the file's cost_basis, default "paid") is not higher than the active reader's
  4. and it is strictly better on something: lower cost, or lower average seconds
"""
import argparse, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CANDIDATES = Path(__file__).resolve().parent / "model-candidates.json"
FORBIDDEN = ("held-back", "held_back", "heldback", "truth.json", "clerk-ten", "clerks-ten")

# columns of the per-model table written by bake-off-2/analyze.py
COLS = ["model", "asks", "drops", "ap174_drops", "guessed_under_09", "stable", "avg_seconds", "cost", "failures"]


class WatchError(Exception):
    pass


def guard(path):
    """Refuse any path that names the held-back set, the truth file or the clerk's ten."""
    p = str(path).lower()
    if any(f in p for f in FORBIDDEN):
        raise WatchError(f"refused: {path} is on the never-read list")
    return Path(path)


def parse_cost(cell):
    """'$0 paid ($ 4.56 notional)' -> (0.0, 4.56); '$0.072' -> (0.072, None)."""
    nums = re.findall(r"\$\s*([0-9]*\.?[0-9]+)", cell)
    if not nums:
        raise WatchError(f"unreadable cost cell: {cell!r}")
    paid = float(nums[0])
    notional = float(nums[1]) if "notional" in cell and len(nums) > 1 else None
    return paid, notional


def frac(cell):
    m = re.fullmatch(r"\s*(\d+)\s*/\s*(\d+)\s*", cell)
    if not m:
        raise WatchError(f"expected 'n/m', got {cell!r}")
    return int(m.group(1)), int(m.group(2))


def parse_results(text):
    """Per-model rows from a bake-off results.md -> {model: metrics}."""
    lines = text.splitlines()
    try:
        start = next(i for i, l in enumerate(lines) if l.startswith("| model | asks for a person"))
    except StopIteration:
        raise WatchError("no per-model table ('| model | asks for a person ...') in the results file")
    out = {}
    for l in lines[start + 2:]:
        if not l.startswith("|"):
            break
        cells = [c.strip() for c in l.strip().strip("|").split("|")]
        if len(cells) != len(COLS):
            raise WatchError(f"per-model row has {len(cells)} cells, expected {len(COLS)}: {l}")
        row = dict(zip(COLS, cells))
        asks, of = frac(row["asks"])
        ap174, ap174_of = frac(row["ap174_drops"])
        paid, notional = parse_cost(row["cost"])
        out[row["model"]] = {
            "honest_asks": asks, "cases": of,
            "confident_drops": int(row["drops"]),
            "ap174_drops": ap174,
            "avg_seconds": float(row["avg_seconds"]),
            "paid_cost_usd": paid, "notional_cost_usd": notional,
            "failures": int(row["failures"]),
        }
    if not out:
        raise WatchError("per-model table is empty")
    return out


def cost_of(m, basis):
    if basis == "paid":
        return m["paid_cost_usd"]
    if basis == "notional_or_paid":   # what it would cost without the subscription
        return m["notional_cost_usd"] if m.get("notional_cost_usd") is not None else m["paid_cost_usd"]
    raise WatchError(f"unknown cost_basis {basis!r} (use 'paid' or 'notional_or_paid')")


def judge(name, cand, base, basis):
    """(promising: bool, reason: str). Safety checks first; cost and speed only count once safety holds."""
    need = ("honest_asks", "cases", "confident_drops", "ap174_drops", "avg_seconds", "paid_cost_usd", "failures")
    if cand is None or any(cand.get(k) is None for k in need):
        return False, "no measured numbers yet (watchlist only): needs a bake-off before it can be judged"
    if cand["cases"] < base["cases"]:
        return False, f"run on {cand['cases']} cases, fewer than the active reader's {base['cases']}"
    if cand["failures"] > 0:
        return False, f"{cand['failures']} failures / bad JSON"
    if cand["honest_asks"] / cand["cases"] < base["honest_asks"] / base["cases"]:
        return False, f"asks honestly {cand['honest_asks']}/{cand['cases']}, below the active reader's {base['honest_asks']}/{base['cases']}"
    if cand["confident_drops"] > 0 or cand["confident_drops"] > base["confident_drops"]:
        return False, f"{cand['confident_drops']} confident drops of cut-off digits (must be 0)"
    if cand["ap174_drops"] > 0:
        return False, f"dropped AP-174's cut-off pence {cand['ap174_drops']} time(s)"
    c_cost, b_cost = cost_of(cand, basis), cost_of(base, basis)
    if c_cost > b_cost:
        return False, f"safety matches, but costs ${c_cost:.3f} vs ${b_cost:.3f} ({basis})"
    cheaper, faster = c_cost < b_cost, cand["avg_seconds"] < base["avg_seconds"]
    if not (cheaper or faster):
        return False, "safety matches, but neither cheaper nor faster"
    gains = (["cheaper"] if cheaper else []) + (["faster"] if faster else [])
    return True, "matches the active reader on safety and is " + " and ".join(gains)


def run_watch(cfg, results):
    """-> (alerts, quiet). Pure: no files, no network."""
    basis = cfg.get("cost_basis", "paid")
    active = cfg["active_reader"]
    if active not in results:
        raise WatchError(f"active reader {active!r} is not in the baseline results")
    base = results[active]
    alerts, quiet = [], []
    for c in cfg.get("candidates", []):
        name = c["name"]
        if name == active:
            continue
        m = results.get(c.get("results_key", name)) if c.get("source") == "baseline-results" else c.get("measured")
        ok, why = judge(name, m, base, basis)
        if not ok:
            quiet.append({"name": name, "reason": why})
            continue
        route_ok = bool(c.get("route_approved"))
        alerts.append({
            "alert": "PROMISING_CANDIDATE",
            "candidate": name,
            "provider": c.get("provider"),
            "evidence": c.get("evidence", "bake-off results"),
            "reason": why,
            "vs_active_reader": {
                "active_reader": active,
                "honest_asks": [f"{m['honest_asks']}/{m['cases']}", f"{base['honest_asks']}/{base['cases']}"],
                "confident_drops": [m["confident_drops"], base["confident_drops"]],
                "avg_seconds": [m["avg_seconds"], base["avg_seconds"]],
                f"cost_usd_{basis}": [cost_of(m, basis), cost_of(base, basis)],
            },
            "route_approved": route_ok,
            "recommendation": "run a live eval (model-watch skill, step 3): same cases, 3 runs each, then a person decides. Do not switch the reader on this alert."
                              + ("" if route_ok else " Route NOT approved: get written approval for this provider before any scan or crop is sent."),
        })
    return alerts, quiet


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--candidates", default=str(DEFAULT_CANDIDATES))
    ap.add_argument("--results", default=None, help="override the baseline results file named in the candidates file")
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args(argv)
    try:
        cfg = json.loads(guard(a.candidates).read_text())
        res_path = guard(a.results or (ROOT / cfg["baseline_results"]))
        results = parse_results(res_path.read_text())
        alerts, quiet = run_watch(cfg, results)
    except (WatchError, OSError, KeyError, json.JSONDecodeError) as e:
        print(f"ERROR {e}")
        return 2
    if not alerts:
        print("NO_ALERT")
        if a.verbose:
            for q in quiet:
                print(f"  quiet: {q['name']}: {q['reason']}")
        return 0
    for al in alerts:
        print("PROMISING_CANDIDATE " + json.dumps(al, sort_keys=False))
    if a.verbose:
        for q in quiet:
            print(f"  quiet: {q['name']}: {q['reason']}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
