"""Tests for the silent-failure monitor and the release gate. Local only: no model calls, no scans read.

  cd ops && python3 -m unittest -v test_ops_gates
"""
import json, shutil, sys, tempfile, unittest
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import monitor
import release_gate as gate

NOW = datetime(2026, 11, 26, 9, 0, 0)
BASELINE = 0.136   # practice 150: 184 of 1350 fields to a person


def labels(n, flagged=0, start=1):
    return [{"scan": f"AP-{i:03d}", "status": "to check" if flagged else "ready for payment", "fields_to_person": flagged}
            for i in range(start, start + n)]


def calls(scans, at="2026-11-26 07:30:00", ok=True):
    return [{"stage": "second", "scan": s, "ok": ok, "at": at} for s in scans]


class Monitor(unittest.TestCase):
    # (a) a stale heartbeat raises a silent-failure alert
    def test_stale_heartbeat_alerts(self):
        lab = labels(10)
        exp = [r["scan"] for r in lab]
        alerts = monitor.run_monitor(lab, exp, calls(exp, at="2026-11-24 07:30:00"), [], [], BASELINE, NOW, 26)
        kinds = [a["alert"] for a in alerts]
        self.assertEqual(kinds, ["heartbeat-stale"])
        self.assertGreater(alerts[0]["age_hours"], 26)

    def test_no_run_ever_recorded_alerts(self):
        self.assertEqual(monitor.check_heartbeat([], NOW)["alert"], "heartbeat-stale")

    # (b) a healthy batch stays quiet
    def test_healthy_batch_is_quiet(self):
        lab = labels(20, flagged=0) + labels(5, flagged=1, start=21)     # 5 of 225 fields = 2.2%
        exp = [r["scan"] for r in lab]
        audit = [{"at": "2026-11-26T08:10:00", "scan": "AP-001", "event": "default-approved"}]
        self.assertEqual(monitor.run_monitor(lab, exp, calls(exp), audit, [], BASELINE, NOW, 26), [])

    def test_flag_spike_alerts(self):
        lab = labels(10, flagged=4)                                       # 40 of 90 fields = 44%, threshold 27.2%
        exp = [r["scan"] for r in lab]
        kinds = [a["alert"] for a in monitor.run_monitor(lab, exp, calls(exp), [], [], BASELINE, NOW, 26)]
        self.assertEqual(kinds, ["flag-spike"])

    def test_zero_output_batch_alerts(self):
        exp = ["AP-001", "AP-002", "AP-003"]
        kinds = [a["alert"] for a in monitor.run_monitor([], exp, calls(exp), [], [], BASELINE, NOW, 26)]
        self.assertEqual(kinds, ["zero-output"])

    def test_unlogged_drop_alerts_but_logged_failure_does_not(self):
        lab = labels(8)
        exp = [r["scan"] for r in lab] + ["AP-090", "AP-091"]
        log = calls([r["scan"] for r in lab]) + calls(["AP-090"], ok=False)   # AP-090 failed loudly; AP-091 vanished
        alerts = monitor.run_monitor(lab, exp, log, [], [], BASELINE, NOW, 26)
        self.assertEqual([a["alert"] for a in alerts], ["unlogged-drop"])
        self.assertEqual(alerts[0]["scans"], ["AP-091"])


class ReleaseGate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="gate-test-"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def candidate(self, name, patch=None):
        """A copy of chain/ (the desk folder linked read-only for the supplier master), optionally with a rule edited."""
        root = self.tmp / name
        shutil.copytree(ROOT / "chain", root / "chain", ignore=shutil.ignore_patterns("__pycache__"))
        (root / "desk").symlink_to(ROOT / "desk")
        if patch:
            f = root / "chain" / "decide.py"
            src = f.read_text()
            self.assertIn(patch[0], src)
            f.write_text(src.replace(patch[0], patch[1]))
        return root

    # (c) a bad rule change that breaks a past safety test is blocked with ROLLBACK
    def test_bad_rule_change_is_rolled_back(self):
        # "Unsure pencil reads count as clear": a reader that is unsure about a pencil hold would let the invoice go for payment.
        bad = self.candidate("bad", ('return "to check", "Reader is unsure whether there is a pencil hold."',
                                     'return "clear", "Reader is unsure whether there is a pencil hold."'))
        rec = gate.evaluate(bad, "treat unsure pencil reads as clear", "Renata", "files", None, gate.changed_vs_head(bad))
        self.assertEqual(rec["decision"], "ROLLBACK")
        self.assertIn("A-hold-unsure", rec["regressions_broken"])
        self.assertEqual(rec["rollback_command"], "git restore --source=HEAD --staged --worktree -- chain/decide.py")

    def test_unchanged_rules_with_approver_keep(self):
        good = self.candidate("good")
        rec = gate.evaluate(good, "no rule change", "Renata", "files", None, gate.changed_vs_head(good))
        self.assertEqual(rec["decision"], "KEEP", rec["reasons"])
        self.assertEqual(rec["approver"], "Renata (proposed owner until accepted)")
        self.assertEqual(rec["regressions_passed"], rec["regressions_total"])

    def test_no_approver_is_rolled_back(self):
        good = self.candidate("unsigned")
        rec = gate.evaluate(good, "no sign-off", "", "commit", "abc1234def56", ["chain/decide.py"])
        self.assertEqual(rec["decision"], "ROLLBACK")
        self.assertTrue(any("Renata" in r for r in rec["reasons"]))
        self.assertEqual(rec["rollback_command"], "git revert --no-edit abc1234def56")


if __name__ == "__main__":
    unittest.main()
