"""Trusted local configuration only. No targets accepted over HTTP."""
import json
import os
import smtplib
import socket
import ssl
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from email.message import EmailMessage
from urllib import request, error

from storage import minute


def http(cfg):
    req = request.Request(cfg["url"], method=cfg.get("method", "GET"))
    with request.urlopen(req, timeout=4) as response:
        ok = response.status == cfg.get("expected", 200)
        return ok and cfg.get("contains", "").encode() in response.read(262144), response.status


def tcp(cfg):
    with socket.create_connection(tuple(cfg["tcp"]), timeout=4):
        return True, None


def ping(cfg):
    result = subprocess.run(["ping", "-c", "1", "--", cfg["ping"]],
                            capture_output=True, timeout=4)
    return result.returncode == 0, None


class Handler:
    """Resolve one kind of target or delegate to the next handler."""
    def __init__(self, key, strategy, successor=None):
        self.key = key
        self.strategy = strategy
        self.successor = successor

    def resolve(self, cfg):
        if self.key in cfg:
            return self.strategy
        if self.successor:
            return self.successor.resolve(cfg)
        raise ValueError("Configure tcp, ping or url")


CHAIN = Handler("tcp", tcp, Handler("ping", ping, Handler("url", http)))


def factory(cfg):
    """Return a callable probe for one service."""
    return CHAIN.resolve(cfg)


def probe(cfg):
    start = time.monotonic()
    try:
        ok, code = factory(cfg)(cfg)
    except error.HTTPError as exc:
        ok, code = False, exc.code
        exc.close()
    except (OSError, subprocess.TimeoutExpired):
        ok, code = False, None
    return "U" if ok else "D", round((time.monotonic()-start)*1000), code


def deliver(team, text):
    token = os.getenv("PW_TOKEN")
    chat = os.getenv("PW_CHAT_" + team)
    address = os.getenv("PW_EMAIL_" + team)
    if chat and token:
        payload = json.dumps(dict(chat_id=chat, text=text)).encode()
        req = request.Request(f"https://api.telegram.org/bot{token}/sendMessage",
                              payload, {"Content-Type": "application/json"})
        with request.urlopen(req, timeout=5) as response:
            if not json.load(response)["ok"]:
                raise OSError("Telegram")
    if address:
        message = EmailMessage()
        message["Subject"] = "PulseWatch"
        message["From"] = os.environ["PW_USER"]
        message["To"] = address
        message.set_content(text)
        with smtplib.SMTP_SSL(os.environ["PW_SMTP"], 465, timeout=5,
                              context=ssl.create_default_context()) as server:
            server.login(os.environ["PW_USER"], os.environ["PW_PASSWORD"])
            server.send_message(message)
    if not address and not (chat and token):
        print(team, text)


def transition(db, name, cfg, ts, notify):
    series = db.execute("SELECT ts,state FROM checks WHERE name=? AND ts<=? ORDER BY ts DESC",
                        (name, ts))
    _, state = next(series)
    if state == "M":
        return
    count = int(state == "D")
    for when, value in series:
        if when != ts-count-int(state == "U") or value != "D":
            break
        count += 1
    if count < 2:
        return
    start = ts-count+int(state == "D")
    team = cfg["team"]
    if cfg.get("severity", "critical") == "critical":
        team += "_ONCALL"
    if state == "U":
        kind = "восстановление"
    elif count == 2:
        kind = cfg.get("severity", "critical")
    elif count >= cfg.get("escalate", 15):
        team, kind = "LEAD", "эскалация"
    else:
        return
    key = (name, start, kind, team)
    if db.execute("SELECT 1 FROM events WHERE name=? AND ts=? AND kind=? AND channel=?", key).fetchone():
        return
    notify(team, f"{name} · {kind} · {count} мин")
    db.execute("INSERT INTO events VALUES(?,?,?,?)", key)


def tick(db, config, ts, notify=deliver):
    active = {n:c for n,c in config.items() if not c.get("paused")}
    def check(cfg):
        if any(minute(a) <= ts < minute(b) for a,b in cfg.get("maintenance", [])):
            return "M", 0, None
        return probe(cfg)
    with ThreadPoolExecutor(max_workers=20) as pool:
        for name, result in zip(active, pool.map(check, active.values())):
            with db:
                db.execute("INSERT OR IGNORE INTO checks VALUES(?,?,?,?,?)", (name, ts, *result))
            try:
                with db:
                    transition(db, name, active[name], ts, notify)
            except (OSError, KeyError, ValueError, smtplib.SMTPException):
                print("Ошибка доставки", name)
