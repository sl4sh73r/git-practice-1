"""Minute buckets in UTC. One sample per service and time."""
import csv
import json
import sqlite3
from datetime import datetime
from pathlib import Path


def targets():
    return json.loads(Path("targets.json").read_text(encoding="utf-8"))


def connect(path):
    db = sqlite3.connect(path)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS checks(
        name TEXT, ts INTEGER, state TEXT, ms INTEGER, code INTEGER,
        PRIMARY KEY(name,ts));
    CREATE TABLE IF NOT EXISTS notes(
        name TEXT, ts INTEGER, note TEXT, PRIMARY KEY(name,ts));
    CREATE TABLE IF NOT EXISTS events(
        name TEXT, ts INTEGER, kind TEXT, channel TEXT,
        PRIMARY KEY(name,ts,kind,channel));
    """)
    return db


def minute(value):
    return int(datetime.fromisoformat(value + "+00:00").timestamp() // 60)


def migrate(db):
    with open("checks.csv", encoding="utf-8") as file, db:
        records = [(r["service"], minute(r["timestamp"]), r["status"][0].upper(),
                    int(r["response_ms"]), None) for r in csv.DictReader(file)]
        db.executemany("INSERT OR IGNORE INTO checks VALUES(?,?,?,?,?)", records)


def seed(db, config, now):
    """Two weeks of reproducible local examples, independent of production."""
    with db:
        for i, name in enumerate(config):
            def rows():
                for age in range(20159, -1, -1):
                    down = (age in range(11000, 11004 + i * 7)
                            or (i == 1 and 700 <= age < 770)
                            or (i == 2 and (age < 12 or 3020 <= age < 3033)))
                    yield name, now-age, "D" if down else "U", 0 if down else 62+i*71+age%67, 503 if down else 200
            db.executemany("INSERT OR IGNORE INTO checks VALUES(?,?,?,?,?)", rows())
