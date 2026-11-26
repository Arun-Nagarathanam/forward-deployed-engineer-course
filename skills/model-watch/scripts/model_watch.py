#!/usr/bin/env python3
"""Local, zero-spend model watch check (Part 1).

Reads a candidates JSON file and local baseline metrics, enforces a safety floor
before comparing cost or speed, checks route_approved before any external call,
and exits with:
  0  NO_ALERT             no candidate safely beats the active model
  1  PROMISING_CANDIDATE  one line of JSON per qualifying candidate (never auto-switches)
  2  ERROR                unreadable input, invalid config, or forbidden sealed-set path
"""
import argparse
import json
import re
import sys
from pathlib import Path

DEFAULT_CANDIDATES = Path("candidates.json")
VALID_COST_BASES = ("subscription_or_local", "api")
DEFAULT_FORBIDDEN = (
    "held-back",
    "held_back",
    "heldback",
    "sealed-test",
    "sealed_test",
    "sealed-eval",
    "sealed_eval",
    "truth.json",
    "final-exam",
    "final_exam",
)

# Normalized column lookup for optional Markdown baseline tables.
HEADER_ALIASES = {
    "model": "model",
    "honest_stops": "honest_stops",
    "honest_asks": "honest_stops",
    "stops": "honest_stops",
    "asks": "honest_stops",
    "silent_failures": "silent_failures",
    "confident_drops": "silent_failures",
    "drops": "silent_failures",
    "critical_check_drops": "critical_check_drops",
    "critical_drops": "critical_check_drops",
    "critical_failures": "critical_check_drops",
    "avg_seconds": "avg_seconds",
    "seconds": "avg_seconds",
    "latency_seconds": "avg_seconds",
    "cost": "cost",
    "failures": "failures",
}

REQUIRED_METRICS = (
    "cases",
    "honest_stops",
    "silent_failures",
    "critical_check_drops",
    "avg_seconds",
    "paid_cost_usd",
    "failures",
)


class WatchError(Exception):
    """Raised on invalid config, unreadable baseline, or forbidden path access."""


def guard(path, extra_forbidden=()):
    """Refuse paths matching sealed, held-back, or truth dataset patterns."""
    tokens = tuple(t.lower() for t in (*DEFAULT_FORBIDDEN, *extra_forbidden) if t)
    low = str(path).lower()
    if any(tok in low for tok in tokens):
        raise WatchError(f"refused: {path} matches a protected held-back or truth path")
    return Path(path)


def parse_count_or_fraction(cell):
    """Parse '20/20' -> (20, 20) or '0' -> (0, None)."""
    text = str(cell).strip()
    frac_match = re.fullmatch(r"(\d+)\s*/\s*(\d+)", text)
    if frac_match:
        return int(frac_match.group(1)), int(frac_match.group(2))
    int_match = re.fullmatch(r"\d+", text)
    if int_match:
        return int(text), None
    raise WatchError(f"expected integer or 'n/m', got {cell!r}")


def parse_cost_cell(cell):
    """Parse '$0 paid ($2.40 api)' -> (0.0, 2.40) or '$0.08' -> (0.08, None)."""
    nums = re.findall(r"\$\s*([0-9]*\.?[0-9]+)", str(cell))
    if not nums:
        raise WatchError(f"unreadable cost cell: {cell!r}")
    paid = float(nums[0])
    lowered = str(cell).lower()
    has_api = "api" in lowered or "notional" in lowered
    api_cost = float(nums[1]) if has_api and len(nums) > 1 else None
    return paid, api_cost


def _normalize_header(raw_header):
    key = re.sub(r"\([^)]*\)", "", raw_header).strip().lower()
    key = re.sub(r"[^a-z0-9]+", "_", key).strip("_")
    return HEADER_ALIASES.get(key, key)


def parse_markdown_results(text):
    """Parse a generic Markdown per-model results table into {model: metrics}."""
    lines = text.splitlines()
    header_idx = None
    headers = None
    for idx, line in enumerate(lines):
        if not line.strip().startswith("|"):
            continue
        cols = [_normalize_header(c) for c in line.strip().strip("|").split("|")]
        if "model" in cols and ("honest_stops" in cols or "silent_failures" in cols):
            header_idx = idx
            headers = cols
            break
    if header_idx is None or headers is None:
        raise WatchError("no per-model baseline table found in Markdown results file")

    out = {}
    for line in lines[header_idx + 2 :]:
        if not line.strip().startswith("|"):
            break
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != len(headers):
            raise WatchError(f"row has {len(cells)} cells, expected {len(headers)}: {line}")
        row = dict(zip(headers, cells))
        stops, total_cases = parse_count_or_fraction(row["honest_stops"])
        if total_cases is None:
            raise WatchError(f"honest_stops column must use 'n/m' format, got {row['honest_stops']!r}")
        crit_drops, _ = parse_count_or_fraction(row.get("critical_check_drops", "0"))
        silent, _ = parse_count_or_fraction(row["silent_failures"])
        paid, api_cost = parse_cost_cell(row["cost"])
        out[row["model"]] = {
            "cases": total_cases,
            "honest_stops": stops,
            "silent_failures": silent,
            "critical_check_drops": crit_drops,
            "avg_seconds": float(row["avg_seconds"]),
            "paid_cost_usd": paid,
            "api_cost_usd": api_cost,
            "failures": int(row["failures"]),
        }
    if not out:
        raise WatchError("per-model table in Markdown results file is empty")
    return out


def parse_json_results(text):
    """Parse baseline JSON ({models: {...}} or direct {name: metrics}) into {model: metrics}."""
    data = json.loads(text)
    if not isinstance(data, dict):
        raise WatchError("baseline JSON must be an object")
    models = data.get("models", data)
    if not isinstance(models, dict) or not models:
        raise WatchError("baseline JSON contains no model entries")
    return {k: v for k, v in models.items() if not k.startswith("_")}


def load_results(cfg, candidates_path, override_path=None):
    """Load baseline metrics from --results/--baseline override, baseline_results file, or inline baseline."""
    extra_forbidden = cfg.get("forbidden_paths", ())
    if override_path:
        path = guard(override_path, extra_forbidden)
        raw = path.read_text(encoding="utf-8")
        return parse_json_results(raw) if path.suffix.lower() == ".json" else parse_markdown_results(raw)

    if "baseline_results" in cfg and cfg["baseline_results"]:
        rel = Path(cfg["baseline_results"])
        if rel.is_absolute():
            path = rel
        else:
            candidate_rel = candidates_path.parent / rel
            path = candidate_rel if candidate_rel.exists() else rel
        guard(path, extra_forbidden)
        raw = path.read_text(encoding="utf-8")
        return parse_json_results(raw) if path.suffix.lower() == ".json" else parse_markdown_results(raw)

    if isinstance(cfg.get("baseline"), dict):
        return cfg["baseline"]

    raise WatchError("no baseline_results path, --baseline override, or inline baseline provided")


def cost_of(metrics, basis):
    """Return comparison cost for the chosen cost_basis."""
    if basis == "subscription_or_local":
        return float(metrics["paid_cost_usd"])
    if basis == "api":
        api_val = metrics.get("api_cost_usd")
        if api_val is None:
            api_val = metrics.get("notional_cost_usd")
        if api_val is None:
            api_val = metrics["paid_cost_usd"]
        return float(api_val)
    raise WatchError(f"unknown cost_basis {basis!r} (use 'subscription_or_local' or 'api')")


def _validate_metrics(name, metrics):
    """Ensure measured counts are non-negative and internally consistent."""
    if metrics["cases"] <= 0:
        raise WatchError(f"{name}: 'cases' must be positive, got {metrics['cases']!r}")
    for key in ("honest_stops", "silent_failures", "critical_check_drops", "failures"):
        if metrics[key] < 0:
            raise WatchError(f"{name}: {key!r} cannot be negative ({metrics[key]!r})")
    if metrics["honest_stops"] > metrics["cases"]:
        raise WatchError(
            f"{name}: 'honest_stops' ({metrics['honest_stops']}) cannot exceed 'cases' ({metrics['cases']})"
        )


def judge_candidate(cand, base, basis):
    """Evaluate safety floor first, then cost and speed. Returns (promising: bool, reason: str)."""
    if cand is None or any(cand.get(field) is None for field in REQUIRED_METRICS):
        return False, "no measured numbers yet (watchlist only): needs a human-approved eval before judging"
    _validate_metrics("candidate", cand)
    if cand["cases"] < base["cases"]:
        return False, f"tested on {cand['cases']} cases, fewer than active model's {base['cases']}"
    if cand["failures"] > 0:
        return False, f"{cand['failures']} runtime failures or invalid outputs (must be 0)"
    cand_stop_rate = cand["honest_stops"] / cand["cases"]
    base_stop_rate = base["honest_stops"] / base["cases"]
    if cand_stop_rate < base_stop_rate:
        return (
            False,
            f"honest stop rate {cand['honest_stops']}/{cand['cases']} is below active model's "
            f"{base['honest_stops']}/{base['cases']}",
        )
    if cand["silent_failures"] > 0 or cand["silent_failures"] > base["silent_failures"]:
        return False, f"{cand['silent_failures']} silent failures (confident wrong answers must be 0)"
    if cand["critical_check_drops"] > 0:
        return False, f"{cand['critical_check_drops']} drop(s) on critical regression checks (must be 0)"

    cand_cost = cost_of(cand, basis)
    base_cost = cost_of(base, basis)
    if cand_cost > base_cost:
        return False, f"safety matches, but costs ${cand_cost:.3f} vs ${base_cost:.3f} ({basis})"

    cheaper = cand_cost < base_cost
    faster = float(cand["avg_seconds"]) < float(base["avg_seconds"])
    if not (cheaper or faster):
        return False, "safety matches, but neither cheaper nor faster"

    gains = (["cheaper"] if cheaper else []) + (["faster"] if faster else [])
    return True, "matches active safety floor and is " + " and ".join(gains)


def check_live_eval_gate(candidate, human_approved=False, spend_cap_usd=None):
    """Gate for Part 2 live calls: requires approved route, explicit human approval, and positive spend cap."""
    if not bool(candidate.get("route_approved")):
        return False, "blocked: route_approved is false; get written data-owner approval before any API call"
    if not human_approved:
        return False, "blocked: human_approved is false; never auto-run paid evals without a person's approval"
    if spend_cap_usd is None or float(spend_cap_usd) <= 0:
        return False, "blocked: positive spend_cap_usd must be agreed before running a live eval"
    return True, "gate passed for human-approved live eval"


def _active_model_name(cfg):
    name = cfg.get("active_model") or cfg.get("active_reader")
    if not name:
        raise WatchError("config must set 'active_model'")
    return name


def run_watch(cfg, results, basis_override=None, approved_only=False):
    """Pure comparison across all candidates. Returns (alerts, quiet)."""
    basis = basis_override or cfg.get("cost_basis", "subscription_or_local")
    if basis not in VALID_COST_BASES:
        raise WatchError(f"unknown cost_basis {basis!r} (use 'subscription_or_local' or 'api')")

    active = _active_model_name(cfg)
    if active not in results:
        raise WatchError(f"active model {active!r} is missing from baseline results")
    base = results[active]
    for field in REQUIRED_METRICS:
        if base.get(field) is None:
            raise WatchError(f"active model {active!r} baseline is missing {field!r}")
    _validate_metrics(active, base)

    alerts, quiet = [], []
    for entry in cfg.get("candidates", []):
        name = entry["name"]
        if name == active:
            continue

        source = entry.get("source", "watchlist")
        if source == "baseline-results":
            metrics = results.get(entry.get("results_key", name))
        elif source == "measured":
            metrics = entry.get("measured")
        else:
            metrics = None

        ok, why = judge_candidate(metrics, base, basis)
        if not ok:
            quiet.append({"name": name, "reason": why})
            continue

        route_ok = bool(entry.get("route_approved"))
        if approved_only and not route_ok:
            quiet.append({"name": name, "reason": f"{why}; held back because route_approved is false"})
            continue

        recommendation = (
            "Ask a human to approve spend cap and run a Part 2 side-by-side live eval on the same "
            "non-sealed cases (3 repeats per case), then pass the release gate. Do not auto-switch."
        )
        if not route_ok:
            recommendation = (
                "Route NOT approved: get written data-owner approval for this provider before sending any "
                "data or running any external API call. " + recommendation
            )

        alerts.append(
            {
                "alert": "PROMISING_CANDIDATE",
                "candidate": name,
                "provider": entry.get("provider"),
                "evidence": entry.get("evidence", "local baseline / measured eval"),
                "reason": why,
                "cost_basis": basis,
                "route_approved": route_ok,
                "live_eval_gate": {
                    "route_approved": route_ok,
                    "requires_human_approval": True,
                    "auto_switch_allowed": False,
                },
                "vs_active_model": {
                    "active_model": active,
                    "honest_stops": [
                        f"{metrics['honest_stops']}/{metrics['cases']}",
                        f"{base['honest_stops']}/{base['cases']}",
                    ],
                    "silent_failures": [metrics["silent_failures"], base["silent_failures"]],
                    "critical_check_drops": [
                        metrics["critical_check_drops"],
                        base["critical_check_drops"],
                    ],
                    "avg_seconds": [metrics["avg_seconds"], base["avg_seconds"]],
                    "cost_usd": [cost_of(metrics, basis), cost_of(base, basis)],
                },
                "recommendation": recommendation,
            }
        )
    return alerts, quiet


def main(argv=None):
    """CLI entrypoint for local model watch check."""
    parser = argparse.ArgumentParser(description="Free local safety-first model watch check (Part 1).")
    parser.add_argument("--candidates", default=str(DEFAULT_CANDIDATES), help="path to candidates JSON file")
    parser.add_argument("--baseline", "--results", dest="baseline", default=None, help="override baseline JSON or Markdown path")
    parser.add_argument(
        "--cost-basis",
        choices=VALID_COST_BASES,
        default=None,
        help="override cost_basis from candidates JSON ('subscription_or_local' or 'api')",
    )
    parser.add_argument(
        "--approved-only",
        action="store_true",
        help="keep promising candidates quiet if route_approved is false",
    )
    parser.add_argument("--verbose", action="store_true", help="also print why quiet candidates stayed silent")
    args = parser.parse_args(argv)

    try:
        cand_path = guard(args.candidates)
        if not cand_path.exists():
            raise WatchError(f"candidates file not found: {cand_path}")
        cfg = json.loads(cand_path.read_text(encoding="utf-8"))
        guard(cand_path, cfg.get("forbidden_paths", ()))
        results = load_results(cfg, cand_path, override_path=args.baseline)
        alerts, quiet = run_watch(
            cfg,
            results,
            basis_override=args.cost_basis,
            approved_only=args.approved_only,
        )
    except (WatchError, OSError, KeyError, ValueError, json.JSONDecodeError) as exc:
        print(f"ERROR {exc}")
        return 2

    if not alerts:
        print("NO_ALERT")
        if args.verbose:
            for item in quiet:
                print(f"  quiet: {item['name']}: {item['reason']}")
        return 0

    for alert in alerts:
        print("PROMISING_CANDIDATE " + json.dumps(alert, sort_keys=False))
    if args.verbose:
        for item in quiet:
            print(f"  quiet: {item['name']}: {item['reason']}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
