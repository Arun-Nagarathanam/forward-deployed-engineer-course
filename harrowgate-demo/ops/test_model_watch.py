"""Tests for the model watch. Local only: no model calls, no scans, no spend.

  cd ops && python3 -m unittest -v test_model_watch
"""
import io, json, sys, unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import model_watch as mw

RESULTS = (ROOT / "bake-off-2" / "results.md").read_text()
FIXTURE = HERE / "fixtures" / "model-candidates-promising.json"


def measured(**over):
    m = {"honest_asks": 24, "cases": 24, "confident_drops": 0, "ap174_drops": 0,
         "avg_seconds": 9.0, "paid_cost_usd": 0.0, "notional_cost_usd": None, "failures": 0}
    m.update(over)
    return m


def cfg(*cands, basis="paid"):
    return {"active_reader": "sonnet", "cost_basis": basis, "candidates": list(cands)}


def cand(name="x", route=False, **over):
    return {"name": name, "source": "measured", "route_approved": route, "measured": measured(**over)}


def run_main(*args):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = mw.main(list(args))
    return code, buf.getvalue()


class Baseline(unittest.TestCase):
    def test_reads_real_sonnet_baseline(self):
        s = mw.parse_results(RESULTS)["sonnet"]
        self.assertEqual((s["honest_asks"], s["cases"], s["confident_drops"], s["ap174_drops"]), (24, 24, 0, 0))
        self.assertEqual((s["paid_cost_usd"], s["notional_cost_usd"], s["avg_seconds"]), (0.0, 4.56, 15.0))

    def test_reads_all_five_models(self):
        r = mw.parse_results(RESULTS)
        self.assertEqual(set(r), {"haiku", "sonnet", "gemini-3.8-flash", "gpt-6-luna", "gpt-6.1-terra"})
        self.assertEqual(r["gpt-6-luna"]["confident_drops"], 3)
        self.assertEqual(r["gpt-6.1-terra"]["paid_cost_usd"], 0.077)

    def test_missing_table_is_an_error(self):
        with self.assertRaises(mw.WatchError):
            mw.parse_results("# nothing here\n")


class Mode1Quiet(unittest.TestCase):
    def test_real_candidates_print_only_no_alert(self):
        code, out = run_main()
        self.assertEqual((code, out), (0, "NO_ALERT\n"))

    def test_unsafe_cheap_fast_candidate_stays_quiet(self):
        alerts, quiet = mw.run_watch(cfg(cand(confident_drops=1, ap174_drops=1, honest_asks=23)), mw.parse_results(RESULTS))
        self.assertEqual(alerts, [])
        self.assertIn("asks honestly", quiet[0]["reason"])

    def test_one_drop_is_never_traded_for_cost(self):
        alerts, quiet = mw.run_watch(cfg(cand(confident_drops=1)), mw.parse_results(RESULTS))
        self.assertEqual(alerts, [])
        self.assertIn("confident drops", quiet[0]["reason"])

    def test_ap174_drop_stays_quiet(self):
        alerts, _ = mw.run_watch(cfg(cand(ap174_drops=1)), mw.parse_results(RESULTS))
        self.assertEqual(alerts, [])

    def test_failures_or_fewer_cases_stay_quiet(self):
        r = mw.parse_results(RESULTS)
        self.assertEqual(mw.run_watch(cfg(cand(failures=1)), r)[0], [])
        self.assertEqual(mw.run_watch(cfg(cand(honest_asks=8, cases=8)), r)[0], [])

    def test_safe_but_dearer_stays_quiet_terra_on_paid_basis(self):
        alerts, quiet = mw.run_watch(cfg({"name": "gpt-6.1-terra", "source": "baseline-results"}), mw.parse_results(RESULTS))
        self.assertEqual(alerts, [])
        self.assertIn("costs $0.077", quiet[0]["reason"])

    def test_safe_same_cost_same_speed_stays_quiet(self):
        alerts, _ = mw.run_watch(cfg(cand(avg_seconds=15.0)), mw.parse_results(RESULTS))
        self.assertEqual(alerts, [])

    def test_watchlist_entry_without_numbers_stays_quiet(self):
        alerts, quiet = mw.run_watch(cfg({"name": "new-model", "source": "watchlist"}), mw.parse_results(RESULTS))
        self.assertEqual(alerts, [])
        self.assertIn("needs a bake-off", quiet[0]["reason"])


class Mode2Promising(unittest.TestCase):
    def test_fixture_fires_one_structured_alert(self):
        code, out = run_main("--candidates", str(FIXTURE))
        self.assertEqual(code, 1)
        lines = out.strip().splitlines()
        self.assertEqual(len(lines), 1)            # luna in the same file stays quiet
        self.assertTrue(lines[0].startswith("PROMISING_CANDIDATE "))
        al = json.loads(lines[0].split(" ", 1)[1])
        self.assertEqual(al["candidate"], "fixture-candidate-a")
        self.assertEqual(al["vs_active_reader"]["confident_drops"], [0, 0])
        self.assertIn("live eval", al["recommendation"])
        self.assertIn("Do not switch", al["recommendation"])

    def test_unapproved_route_is_flagged_in_alert(self):
        alerts, _ = mw.run_watch(cfg(cand(route=False)), mw.parse_results(RESULTS))
        self.assertFalse(alerts[0]["route_approved"])
        self.assertIn("Route NOT approved", alerts[0]["recommendation"])
        alerts, _ = mw.run_watch(cfg(cand(route=True)), mw.parse_results(RESULTS))
        self.assertNotIn("Route NOT approved", alerts[0]["recommendation"])

    def test_cheaper_on_notional_basis_alerts_terra(self):
        # without the subscription, Terra (0.077) is cheaper than Sonnet (4.56 notional) and also faster
        alerts, _ = mw.run_watch(cfg({"name": "gpt-6.1-terra", "source": "baseline-results"}, basis="notional_or_paid"),
                                 mw.parse_results(RESULTS))
        self.assertEqual([a["candidate"] for a in alerts], ["gpt-6.1-terra"])
        self.assertIn("cheaper and faster", alerts[0]["reason"])


class Guards(unittest.TestCase):
    def test_refuses_held_back_and_truth_paths(self):
        for p in ("inputs/held-back-40.txt", "eval/truth.json", "x/HELD_BACK/y.md"):
            with self.assertRaises(mw.WatchError):
                mw.guard(p)

    def test_forbidden_results_path_exits_2(self):
        code, out = run_main("--results", "eval/truth.json")
        self.assertEqual(code, 2)
        self.assertTrue(out.startswith("ERROR refused"))

    def test_unknown_active_reader_is_an_error(self):
        with self.assertRaises(mw.WatchError):
            mw.run_watch({"active_reader": "nobody", "candidates": []}, mw.parse_results(RESULTS))


if __name__ == "__main__":
    unittest.main()
