"""Unit tests for portable model_watch.py. Local only: no network calls, no spend.

Run from anywhere:
  python3 -m unittest discover -s "/path/to/model-watch/scripts"
"""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL_DIR = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import model_watch as mw

EXAMPLE_CANDIDATES = SKILL_DIR / "candidates.example.json"
EXAMPLE_BASELINE = SKILL_DIR / "baseline.example.json"


def make_metrics(**overrides):
    base = {
        "cases": 20,
        "honest_stops": 20,
        "silent_failures": 0,
        "critical_check_drops": 0,
        "failures": 0,
        "avg_seconds": 8.0,
        "paid_cost_usd": 0.0,
        "api_cost_usd": 0.50,
    }
    base.update(overrides)
    return base


def make_baseline(**extra_models):
    models = {
        "baseline-standard": {
            "cases": 20,
            "honest_stops": 20,
            "silent_failures": 0,
            "critical_check_drops": 0,
            "failures": 0,
            "avg_seconds": 12.0,
            "paid_cost_usd": 0.0,
            "api_cost_usd": 2.40,
        }
    }
    models.update(extra_models)
    return models


def make_cfg(*candidates, cost_basis="subscription_or_local"):
    return {
        "active_model": "baseline-standard",
        "cost_basis": cost_basis,
        "candidates": list(candidates),
    }


def measured_cand(name="cand-a", route_approved=True, **overrides):
    return {
        "name": name,
        "provider": "test-provider",
        "source": "measured",
        "route_approved": route_approved,
        "measured": make_metrics(**overrides),
    }


def run_cli(*args):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = mw.main(list(args))
    return code, buf.getvalue()


class ExampleFilesTest(unittest.TestCase):
    def test_example_baseline_loads_cleanly(self):
        parsed = mw.parse_json_results(EXAMPLE_BASELINE.read_text(encoding="utf-8"))
        self.assertIn("baseline-standard", parsed)
        self.assertEqual(parsed["baseline-standard"]["honest_stops"], 20)
        self.assertEqual(parsed["baseline-standard"]["silent_failures"], 0)

    def test_example_candidates_default_stays_quiet(self):
        code, out = run_cli("--candidates", str(EXAMPLE_CANDIDATES))
        self.assertEqual(code, 0)
        self.assertEqual(out, "NO_ALERT\n")

    def test_example_candidates_verbose_explains_quiet_reasons(self):
        code, out = run_cli("--candidates", str(EXAMPLE_CANDIDATES), "--verbose")
        self.assertEqual(code, 0)
        self.assertIn("NO_ALERT", out)
        self.assertIn("fast-economy-model", out)
        self.assertIn("safe-api-candidate", out)
        self.assertIn("new-release-watchlist", out)

    def test_example_candidates_on_api_cost_basis_flags_safe_candidate_and_unapproved_route(self):
        code, out = run_cli("--candidates", str(EXAMPLE_CANDIDATES), "--cost-basis", "api")
        self.assertEqual(code, 1)
        lines = out.strip().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("PROMISING_CANDIDATE "))
        payload = json.loads(lines[0].split(" ", 1)[1])
        self.assertEqual(payload["candidate"], "safe-api-candidate")
        self.assertEqual(payload["cost_basis"], "api")
        self.assertFalse(payload["route_approved"])
        self.assertIn("Route NOT approved", payload["recommendation"])
        self.assertFalse(payload["live_eval_gate"]["auto_switch_allowed"])


class SafetyFloorTest(unittest.TestCase):
    def test_silent_failure_never_alerts_even_if_free_and_fast(self):
        alerts, quiet = mw.run_watch(
            make_cfg(measured_cand(silent_failures=1, avg_seconds=1.0, paid_cost_usd=0.0)),
            make_baseline(),
        )
        self.assertEqual(alerts, [])
        self.assertIn("silent failures", quiet[0]["reason"])

    def test_critical_check_drop_never_alerts(self):
        alerts, quiet = mw.run_watch(
            make_cfg(measured_cand(critical_check_drops=1, avg_seconds=1.0)),
            make_baseline(),
        )
        self.assertEqual(alerts, [])
        self.assertIn("critical regression checks", quiet[0]["reason"])

    def test_lower_honest_stop_rate_stays_quiet(self):
        alerts, quiet = mw.run_watch(
            make_cfg(measured_cand(honest_stops=19, cases=20)),
            make_baseline(),
        )
        self.assertEqual(alerts, [])
        self.assertIn("honest stop rate", quiet[0]["reason"])

    def test_runtime_failures_and_fewer_cases_stay_quiet(self):
        base = make_baseline()
        self.assertEqual(mw.run_watch(make_cfg(measured_cand(failures=1)), base)[0], [])
        self.assertEqual(
            mw.run_watch(make_cfg(measured_cand(cases=10, honest_stops=10)), base)[0],
            [],
        )

    def test_watchlist_entry_stays_quiet(self):
        alerts, quiet = mw.run_watch(
            make_cfg({"name": "untested-model", "source": "watchlist", "route_approved": True}),
            make_baseline(),
        )
        self.assertEqual(alerts, [])
        self.assertIn("watchlist only", quiet[0]["reason"])


class CostBasisAndGatesTest(unittest.TestCase):
    def test_same_cost_and_same_speed_stays_quiet(self):
        alerts, quiet = mw.run_watch(
            make_cfg(measured_cand(avg_seconds=12.0, paid_cost_usd=0.0)),
            make_baseline(),
        )
        self.assertEqual(alerts, [])
        self.assertIn("neither cheaper nor faster", quiet[0]["reason"])

    def test_subscription_faster_same_zero_cost_alerts(self):
        alerts, _ = mw.run_watch(
            make_cfg(measured_cand(avg_seconds=7.0, paid_cost_usd=0.0)),
            make_baseline(),
        )
        self.assertEqual(len(alerts), 1)
        self.assertIn("faster", alerts[0]["reason"])
        self.assertTrue(alerts[0]["route_approved"])

    def test_approved_only_suppresses_unapproved_promising_candidate(self):
        alerts, quiet = mw.run_watch(
            make_cfg(measured_cand(route_approved=False)),
            make_baseline(),
            approved_only=True,
        )
        self.assertEqual(alerts, [])
        self.assertIn("route_approved is false", quiet[0]["reason"])

    def test_live_eval_gate_requires_route_human_and_spend_cap(self):
        ok, msg = mw.check_live_eval_gate({"route_approved": False}, human_approved=True, spend_cap_usd=5.0)
        self.assertFalse(ok)
        self.assertIn("route_approved", msg)

        ok, msg = mw.check_live_eval_gate({"route_approved": True}, human_approved=False, spend_cap_usd=5.0)
        self.assertFalse(ok)
        self.assertIn("human_approved", msg)

        ok, msg = mw.check_live_eval_gate({"route_approved": True}, human_approved=True, spend_cap_usd=0)
        self.assertFalse(ok)
        self.assertIn("spend_cap_usd", msg)

        ok, _ = mw.check_live_eval_gate({"route_approved": True}, human_approved=True, spend_cap_usd=2.50)
        self.assertTrue(ok)


class FormatsAndGuardsTest(unittest.TestCase):
    def test_markdown_table_baseline_parses_without_client_specific_columns(self):
        md = (
            "# Generic Eval\n\n"
            "| model | honest_stops | silent_failures | critical_check_drops | avg_seconds | cost | failures |\n"
            "|---|---|---|---|---|---|---|\n"
            "| baseline-standard | 20/20 | 0 | 0/2 | 12.0 | $0.00 paid ($2.40 api) | 0 |\n"
            "| cand-md | 20/20 | 0 | 0/2 | 9.0 | $0.10 | 0 |\n"
        )
        parsed = mw.parse_markdown_results(md)
        self.assertEqual(parsed["baseline-standard"]["api_cost_usd"], 2.40)
        self.assertEqual(parsed["cand-md"]["paid_cost_usd"], 0.10)
        alerts, _ = mw.run_watch(
            make_cfg({"name": "cand-md", "source": "baseline-results", "route_approved": True}, cost_basis="api"),
            parsed,
        )
        self.assertEqual([a["candidate"] for a in alerts], ["cand-md"])

    def test_inline_baseline_dict_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "candidates.json"
            cfg_path.write_text(
                json.dumps(
                    {
                        "active_model": "baseline-standard",
                        "cost_basis": "subscription_or_local",
                        "baseline": make_baseline(),
                        "candidates": [measured_cand("cand-inline", avg_seconds=6.0)],
                    }
                ),
                encoding="utf-8",
            )
            code, out = run_cli("--candidates", str(cfg_path))
            self.assertEqual(code, 1)
            self.assertIn("cand-inline", out)

    def test_refuses_sealed_and_truth_paths(self):
        for bad in ("eval/held-back-set.json", "data/truth.json", "sealed_test/results.md", "final-exam.json"):
            with self.assertRaises(mw.WatchError):
                mw.guard(bad)

        code, out = run_cli("--candidates", str(EXAMPLE_CANDIDATES), "--baseline", "eval/truth.json")
        self.assertEqual(code, 2)
        self.assertTrue(out.startswith("ERROR refused:"))

    def test_missing_candidates_file_returns_exit_2(self):
        code, out = run_cli("--candidates", "/nonexistent/path/candidates.json")
        self.assertEqual(code, 2)
        self.assertTrue(out.startswith("ERROR"))

    def test_invalid_cost_basis_or_negative_metric_returns_error(self):
        with self.assertRaises(mw.WatchError):
            mw.run_watch(make_cfg(measured_cand(), cost_basis="free_vibes"), make_baseline())
        with self.assertRaises(mw.WatchError):
            mw.run_watch(make_cfg(measured_cand(silent_failures=-1)), make_baseline())

    def test_script_is_offline_and_free_of_network_imports(self):
        src = (HERE / "model_watch.py").read_text(encoding="utf-8").lower()
        for forbidden_net in ("import urllib", "import requests", "import http", "import httpx", "import socket"):
            self.assertNotIn(forbidden_net, src)


if __name__ == "__main__":
    unittest.main()
