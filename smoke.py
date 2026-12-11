"""Start the actual HTTP service on a free loopback port and exercise it."""
import json
import tempfile
import threading
from urllib.request import urlopen, Request

from app import server
from probes import probe
from storage import connect, seed, targets


def smoke():
    with tempfile.TemporaryDirectory() as folder:
        path = folder+"/demo.sqlite"
        db = connect(path)
        seed(db, targets(), 29000000)
        db.close()
        with server(0, path, 29000001) as service:
            worker = threading.Thread(target=service.serve_forever, daemon=True)
            worker.start()
            base = f"http://127.0.0.1:{service.server_port}"
            try:
                assert probe({"url":base+"/health","contains":"OK"})[0] == "U"
                assert probe({"tcp":["127.0.0.1",service.server_port]})[0] == "U"
                assert b"PulseWatch" in urlopen(base).read()
                data = json.load(urlopen(base+"/data"))
                assert [r["minutes"] for r in data["rows"]] == [0,70,25]
                event = data["rows"][2]["incidents"][-1]
                note = dict(name="payments", start=event["start"], note="test")
                req = Request(base+"/note", json.dumps(note).encode(), {"X-Pulse":"1"})
                assert urlopen(req).status == 200
                assert b'"note": "test"' in urlopen(base+"/data").read()
                assert b"17500" in urlopen(base+"/report.csv").read()
                print("PASS HTTP TCP HTML JSON POST SQLite CSV")
            finally:
                service.shutdown()
                worker.join()


if __name__ == "__main__":
    smoke()
