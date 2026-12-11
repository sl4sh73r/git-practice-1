"""Local PulseWatch console and dashboard. Python 3.10+."""
import argparse
import csv
import json
import io
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

from analytics import Period, summarize, weekly, stamp
from storage import connect, seed, migrate, targets
from probes import tick


def export(rows):
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";")
    fields = "name status uptime target minutes budget remaining cost count mttr samples coverage missing planned decision".split()
    writer.writerow(fields)
    for row in rows:
        writer.writerow([row[k] for k in fields])
    return out.getvalue().encode("utf-8-sig")


def report(db, cfg, end, days):
    period = Period(end-days*1440, end)
    items = [summarize(db, name, spec, period) for name, spec in cfg.items()]
    for item in items:
        notes = dict(db.execute("SELECT ts,note FROM notes WHERE name=?", (item["name"],)))
        for event in item["incidents"]:
            event["note"] = notes.get(event["start"], "")
            event["date"] = stamp(event["start"])
    return items


def server(port, path, demo_end=None):
    class Handler(BaseHTTPRequestHandler):
        def send(self, data, mime="application/json"):
            self.send_response(200)
            self.send_header("Content-Type", mime+"; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            url = urlsplit(self.path)
            if url.path == "/health":
                return self.send(b"OK", "text/plain")
            if url.path == "/":
                return self.send(Path("dashboard.htm").read_bytes(), "text/html")
            if url.path not in ("/data", "/report.csv"):
                return self.send_error(404)
            days = parse_qs(url.query).get("days", ["7"])[0]
            if days not in ("1","7","30","90"):
                return self.send_error(400)
            end = demo_end or int(time.time()/60)+1
            db = connect(path)
            try:
                rows = report(db, targets(), end, int(days))
            finally:
                db.close()
            if url.path.endswith("csv"):
                return self.send(export(rows), "text/csv")
            self.send(json.dumps(dict(demo=bool(demo_end), asof=stamp(end-1), rows=rows)).encode())

        def do_POST(self):
            if (self.path != "/note" or self.headers.get("X-Pulse") != "1"
                    or self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}"):
                return self.send_error(403)
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= 4096:
                    return self.send_error(400)
                item = json.loads(self.rfile.read(size))
                name, ts, note = item["name"], int(item["start"]), str(item["note"]).strip()
                if name not in targets() or not 0 < len(note) <= 500:
                    return self.send_error(400)
            except (ValueError, KeyError, TypeError, OverflowError):
                return self.send_error(400)
            db = connect(path)
            with db:
                db.execute("INSERT OR REPLACE INTO notes VALUES(?,?,?)", (name, ts, note))
            db.close()
            self.send(b"{}")
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def collect(path):
    db = connect(path)
    while True:
        tick(db, targets(), int(time.time()/60))
        time.sleep(60-time.time()%60)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--weekly", action="store_true")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    path = "live.sqlite" if args.live else "demo.sqlite"
    now = int(time.time()/60)
    cfg = targets()
    if not all(re.fullmatch(r"[a-zA-Z0-9_]+", n) for n in cfg):
        parser.error("Use letters, digits and underscore in keys")
    db = connect(path)
    if args.live:
        migrate(db)
    else:
        now = db.execute("SELECT max(ts) FROM checks").fetchone()[0] or now
        seed(db, cfg, now)
    if args.weekly:
        print(*weekly(db, cfg, now+1), sep="\n")
        db.close()
        return
    db.close()
    httpd = server(args.port, path, None if args.live else now+1)
    if args.live:
        threading.Thread(target=collect, args=(path,), daemon=True).start()
    print(f"http://127.0.0.1:{args.port}", flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
