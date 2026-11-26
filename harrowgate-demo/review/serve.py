"""Local server for the review page. 127.0.0.1 only. Run: python3 review/serve.py  then open http://127.0.0.1:8765/

POST /api/decision  {scan, field, action: approve|reject|refine, value?, reason?}
POST /api/change    {scan, field, action: reject|refine, value?, reason}   (override a default-approved field)
POST /api/signoff   {scan}
Everything is validated here; the page's checks are only for convenience.
"""
import json, re, sys
import seeding
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from desk_review import *  # noqa

PORT = 8765
MAX_BODY = 4096


def _batch():
    return {it["scan"]: it for it in json.loads(BATCH.read_text())}


def field_of(batch, scan, field):
    it = batch.get(scan)
    f = next((x for x in it["fields"] if x["field"] == field), None) if it else None
    if f is None:
        raise ValueError("unknown scan or field")
    return it, f


def decide(body, override):
    scan, field, action = body.get("scan"), body.get("field"), body.get("action")
    reason = str(body.get("reason") or "").strip()[:300]
    batch = _batch()
    it, f = field_of(batch, scan, field)
    key = f"{scan}|{field}"
    with LOCK:
        st = load_state()
        cur = st["fields"][key]
        if st["signoff"].get(scan):
            raise ValueError("this invoice is already signed off")
        if override and cur["status"] != "default":
            raise ValueError("only default-approved fields use /api/change")
        if not override and cur["status"] != "pending" and cur["status"] not in ("approved", "refined", "rejected"):
            raise ValueError("field not open for a decision")
        agent = (f["proposed"] or {}).get("value") if f["flagged"] else f["settled"]
        if action == "approve":
            if override:
                raise ValueError("approve a default field by leaving it alone")
            disp, cell = clean_value(field, agent)
            if disp is None:
                raise ValueError("nothing complete to approve: use Refine or Reject")
            note = None
        elif action == "refine":
            disp, cell = clean_value(field, body.get("value"))
            if disp is None:
                raise ValueError("that value is not valid for this field (amounts need both pence digits, dates dd/mm/yyyy)")
            if not reason:
                raise ValueError("say briefly why you changed it")
            note = f"{FIELD_LABEL[field]} refined by {REVIEWER}"
        elif action == "reject":
            disp, cell = None, None
            if not reason:
                raise ValueError("say briefly why you rejected it")
            note = f"{FIELD_LABEL[field]} REJECTED by {REVIEWER}: {reason}"
        else:
            raise ValueError("unknown action")
        ev = {"scan": scan, "field": field, "event": {"approve": "approved", "refine": "refined", "reject": "rejected"}[action],
              "actor": REVIEWER, "agent_value": agent, "final_value": disp if disp is not None else "(blank)", "reason": reason or None}
        write_cells([(scan, field, cell, ev)], notes={(scan, field): note} if note else None)
        st["fields"][key] = {"status": ev["event"], "value": disp, "actor": REVIEWER, "reason": reason or None, "at": now()}
        save_state(st)
        return st


def signoff(body):
    scan = body.get("scan")
    batch = _batch()
    if scan not in batch:
        raise ValueError("unknown scan")
    with LOCK:
        st = load_state()
        if st["signoff"].get(scan):
            raise ValueError("already signed off")
        events, status = [], {}
        for f in batch[scan]["fields"]:
            key = f"{scan}|{f['field']}"
            cur = st["fields"][key]
            if cur["status"] != "pending":
                continue
            if REQUIRE_FLAGGED_DECIDED:
                raise ValueError(f"{f['label']} is flagged and nobody has decided it yet")
            disp, cell = clean_value(f["field"], (f["proposed"] or {}).get("value"))
            events.append((scan, f["field"], cell, {
                "scan": scan, "field": f["field"], "event": "default-approved", "actor": DEFAULT_ACTOR,
                "agent_value": (f["proposed"] or {}).get("value"), "final_value": disp or "(blank)",
                "reason": "untouched flagged field approved at sign-off"}))
            st["fields"][key] = {"status": "default", "value": disp, "actor": DEFAULT_ACTOR}
        t = now()
        counts = {}
        for f in batch[scan]["fields"]:
            s = st["fields"][f"{scan}|{f['field']}"]
            k = "default-approved" if s["status"] == "default" else s["status"]
            counts[k] = counts.get(k, 0) + 1
        events.append((scan, "(invoice)", None, {"scan": scan, "field": None, "event": "signed-off", "actor": REVIEWER,
                       "agent_value": None, "final_value": None,
                       "reason": "sign-off only; not posted. " + ", ".join(f"{v} {k}" for k, v in sorted(counts.items()))}))
        write_cells(events, status={scan: f"Signed off by {REVIEWER} {t} (not posted)"})  # gate drops seeded items
        st["signoff"][scan] = {"by": REVIEWER, "at": t}
        save_state(st)
        seeding.record_signoff(scan, st["fields"])
        return st


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        p = self.path.split("?")[0]
        if p in ("/", "/review.html"):
            return self.send(200, (OUT / "review.html").read_bytes(), "text/html; charset=utf-8")
        if p == "/api/state":
            return self.send(200, json.dumps(load_state()))
        m = re.fullmatch(r"/img/(AP-\d{3}(-crop)?\.(jpg|png))", p)
        if m and (OUT / "img" / m.group(1)).exists():
            return self.send(200, (OUT / "img" / m.group(1)).read_bytes(), "image/jpeg" if m.group(3) == "jpg" else "image/png")
        self.send(404, "not found", "text/plain")

    def do_POST(self):
        host_ok = self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost")
        origin = self.headers.get("Origin")
        origin_ok = origin is None or re.fullmatch(r"http://(127\.0\.0\.1|localhost):%d" % PORT, origin)
        if not (host_ok and origin_ok and self.headers.get("Content-Type", "").startswith("application/json")):
            return self.send(403, json.dumps({"error": "refused"}))
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            return self.send(413, json.dumps({"error": "too large"}))
        try:
            body = json.loads(self.rfile.read(n))
            route = self.path.split("?")[0]
            if route == "/api/decision":
                st = decide(body, override=False)
            elif route == "/api/change":
                st = decide(body, override=True)
            elif route == "/api/signoff":
                st = signoff(body)
            else:
                return self.send(404, json.dumps({"error": "not found"}))
            self.send(200, json.dumps(st))
        except (ValueError, KeyError, seeding.ExportBreach) as e:
            self.send(400, json.dumps({"error": str(e)}))
        except PermissionError:
            self.send(409, json.dumps({"error": "The workbook is locked. Close it in Excel and try again."}))


if __name__ == "__main__":
    if not BATCH.exists():
        sys.exit("Build first: python3 review/build_review.py")
    print(f"Review page: http://127.0.0.1:{PORT}/   (Ctrl+C to stop)")
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
