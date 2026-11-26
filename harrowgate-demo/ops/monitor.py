#!/usr/bin/env python3
"""Silent-failure monitor for the invoice chain. Local, read-only, no model calls, no spend.

It reads what the chain already writes and raises an alert for the failures that make no noise:

  (a) heartbeat stale   no run recorded inside the expected window (a watcher that went quietly inactive)
  (b) flag spike        the share of fields sent to a person jumps well above the saved practice baseline
  (c) zero output       a batch with scans in but no labels out, or scans that went in and vanished
                        without a logged failure (an unlogged drop)

  python3 ops/monitor.py                                   # defaults: drafts/ logs, review audit log, scans/
  python3 ops/monitor.py --labels runs/X/status-labels.json --expected-dir scans --window-hours 26

Exit 0 = quiet, 1 = at least one alert. It never changes a status, a log, a hold or the supplier master,
and it prints scan ids, counts and labels only: no field values and no bank digits."""
import argparse, json, sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIELDS_PER_SCAN = 9          # chain/normalize.FIELDS: supplier .. account_number
BASELINE_LABELS = ROOT / "runs" / "wide-check-fixed-system" / "full150" / "status-labels.json"   # 150 practice scans, 184 of 1350 fields to a person (13.6%)

# Thresholds, set from first principles (not fitted to any result):
WINDOW_HOURS = 26            # a daily run plus two hours of slack
SPIKE_FACTOR = 2.0           # alert at twice the practice baseline rate...
SPIKE_MIN_RATE = 0.15        # ...and never below 15% of fields (so a tiny baseline cannot make noise)
SPIKE_MIN_SCANS = 5          # a batch smaller than this is too small to call a rate spike


def parse_ts(s):
    """'2026-11-25T04:50:07' or '2026-11-25 04:50:07' (seconds optional) -> datetime, else None."""
    if not s:
        return None
    s = str(s).strip().replace("T", " ").rstrip("Z")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(s[:19] if fmt.endswith("%S") else s[:16], fmt)
        except ValueError:
            continue
    return None


def read_jsonl(path):
    """Rows of a JSONL file. A missing file is no rows; a broken line is counted, not fatal."""
    p = Path(path) if path else None
    if not p or not p.exists():
        return [], 0
    rows, bad = [], 0
    for line in p.read_text().splitlines():
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            bad += 1
    return rows, bad


def load_labels(path):
    """Per-scan labels: status-labels.json / invoice-status.json (a list of {scan, status, fields_to_person, ...})."""
    p = Path(path) if path else None
    if not p or not p.exists():
        return None
    d = json.loads(p.read_text())
    return d if isinstance(d, list) else d.get("invoices", [])


def flagged_rate(labels, fields_per_scan=FIELDS_PER_SCAN):
    if not labels:
        return 0.0
    return sum(int(r.get("fields_to_person") or 0) for r in labels) / (len(labels) * fields_per_scan)


def alert(kind, message, **detail):
    return {"alert": kind, "message": message, **detail}


# ---- (a) heartbeat -------------------------------------------------------------------------------
def check_heartbeat(timestamps, now, window_hours=WINDOW_HOURS):
    """timestamps: every 'at' seen in the run and audit logs (and a heartbeat file, if any).
    Alert when there is none at all, or the latest is older than the window."""
    seen = [t for t in (parse_ts(x) if not isinstance(x, datetime) else x for x in timestamps) if t]
    if not seen:
        return alert("heartbeat-stale", "No run has ever been recorded in the logs: the watcher may never have started.",
                     last_run=None, window_hours=window_hours)
    last = max(seen)
    age = now - last
    if age > timedelta(hours=window_hours):
        return alert("heartbeat-stale",
                     f"No run recorded for {age.total_seconds() / 3600:.1f} h (window {window_hours} h): "
                     "the watcher may have gone quietly inactive.",
                     last_run=last.isoformat(sep=" "), age_hours=round(age.total_seconds() / 3600, 1), window_hours=window_hours)
    return None


# ---- (b) flagged-field spike ---------------------------------------------------------------------
def check_flag_spike(labels, baseline_rate, factor=SPIKE_FACTOR, min_rate=SPIKE_MIN_RATE, min_scans=SPIKE_MIN_SCANS):
    if not labels or len(labels) < min_scans:
        return None
    rate = flagged_rate(labels)
    threshold = max(baseline_rate * factor, min_rate)
    if rate > threshold:
        worst = sorted(labels, key=lambda r: -int(r.get("fields_to_person") or 0))[:5]
        return alert("flag-spike",
                     f"{rate:.1%} of fields went to a person, above the {threshold:.1%} threshold "
                     f"(practice baseline {baseline_rate:.1%} x {factor}). Something upstream may have changed "
                     "(scanner, reader, a model, a rule).",
                     rate=round(rate, 4), threshold=round(threshold, 4), baseline=round(baseline_rate, 4),
                     scans=len(labels), most_flagged=[r.get("scan") for r in worst])
    return None


# ---- (c) zero output / unlogged drop -------------------------------------------------------------
def check_output(expected, labels, failure_log=()):
    """expected: scan ids that went in. labels: per-scan labels that came out (None = no labels file).
    failure_log: call-log rows; a scan with a row whose ok is false counts as a logged failure.
    Alerts: zero-output batch, or scans missing from the output with no logged failure."""
    expected = sorted(set(expected or ()))
    out = [] if labels is None else labels
    alerts = []
    if expected and not out:
        alerts.append(alert("zero-output", f"{len(expected)} scan(s) went in and the batch produced no labels at all.",
                            expected=len(expected), produced=0))
        return alerts
    produced = {r.get("scan") for r in out}
    logged = {r.get("scan") for r in failure_log if r.get("ok") is False}
    missing = [s for s in expected if s not in produced]
    unlogged = [s for s in missing if s not in logged]
    if unlogged:
        alerts.append(alert("unlogged-drop",
                            f"{len(unlogged)} scan(s) went in, came out with no label, and no failure was logged for them.",
                            scans=unlogged, expected=len(expected), produced=len(produced)))
    no_status = [r.get("scan") for r in out if not r.get("status")]
    if no_status:
        alerts.append(alert("unlogged-drop", f"{len(no_status)} label(s) have no status: an invoice with no status is never paid but may never be seen.",
                            scans=no_status))
    return alerts


# ---- everything together -------------------------------------------------------------------------
def run_monitor(labels, expected, call_rows=(), audit_rows=(), heartbeat_ts=(), baseline_rate=None,
                now=None, window_hours=WINDOW_HOURS):
    now = now or datetime.now()
    if baseline_rate is None:
        baseline_rate = flagged_rate(load_labels(BASELINE_LABELS) or [])
    stamps = [r.get("at") for r in list(call_rows) + list(audit_rows)] + list(heartbeat_ts)
    alerts = []
    hb = check_heartbeat(stamps, now, window_hours)
    if hb:
        alerts.append(hb)
    sp = check_flag_spike(labels, baseline_rate)
    if sp:
        alerts.append(sp)
    alerts += check_output(expected, labels, call_rows)
    return alerts


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--labels", default=str(ROOT / "drafts" / "chain" / "invoice-status.json"), help="per-scan labels of the batch")
    ap.add_argument("--calls", default=str(ROOT / "drafts" / "chain" / "calls.jsonl"), help="chain call log (no answers in it)")
    ap.add_argument("--audit", default=str(ROOT / "review" / "work" / "audit-log.jsonl"), help="review audit log")
    ap.add_argument("--heartbeat", help="optional JSON file {\"at\": ...} a watcher touches each cycle")
    ap.add_argument("--expected-dir", default=str(ROOT / "drafts" / "raw"), help="folder whose file stems are the scans that went in")
    ap.add_argument("--baseline", default=str(BASELINE_LABELS))
    ap.add_argument("--window-hours", type=float, default=WINDOW_HOURS)
    ap.add_argument("--now", help="pretend 'now' (YYYY-MM-DD HH:MM:SS), for replaying a past day")
    a = ap.parse_args(argv)

    labels = load_labels(a.labels)
    calls, bad_calls = read_jsonl(a.calls)
    audit, bad_audit = read_jsonl(a.audit)
    hb = []
    if a.heartbeat and Path(a.heartbeat).exists():
        hb = [json.loads(Path(a.heartbeat).read_text()).get("at")]
    ed = Path(a.expected_dir)
    expected = sorted({p.stem for p in ed.iterdir() if p.is_file() and not p.name.startswith(".")}) if ed.is_dir() else []
    base = flagged_rate(load_labels(a.baseline) or [])
    now = parse_ts(a.now) if a.now else datetime.now()

    alerts = run_monitor(labels, expected, calls, audit, hb, base, now, a.window_hours)
    if bad_calls or bad_audit:
        alerts.append(alert("broken-log", f"{bad_calls} unreadable line(s) in the call log, {bad_audit} in the audit log."))

    print(f"Monitor at {now:%Y-%m-%d %H:%M:%S}")
    print(f"  labels: {a.labels} ({'missing' if labels is None else len(labels)} scan(s)); expected in: {len(expected)}")
    print(f"  call log rows: {len(calls)}; audit rows: {len(audit)}; baseline flagged-field rate: {base:.1%}")
    if not alerts:
        print("QUIET: no silent failure found.")
        return 0
    for x in alerts:
        print(f"ALERT [{x['alert']}] {x['message']}")
        extra = {k: v for k, v in x.items() if k not in ("alert", "message")}
        if extra:
            print("    " + json.dumps(extra))
    return 1


if __name__ == "__main__":
    sys.exit(main())
