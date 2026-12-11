"""Availability and incident accounting over a half-open time window."""
from dataclasses import dataclass
from datetime import datetime, timezone
from itertools import groupby

from incidents import windows, loss


@dataclass(frozen=True)
class Period:
    start: int
    stop: int
    step: int = 1

    def __post_init__(self):
        if self.stop <= self.start or self.step <= 0:
            raise ValueError("Invalid period")


def stamp(ts):
    return datetime.fromtimestamp(ts*60, timezone.utc).strftime("%Y-%m-%d %H:%M")


def batches(rows, step):
    batch = []
    for row in rows:
        if batch and row[0] != batch[-1][0] + step:
            yield batch
            batch = []
        batch.append(row)
    if batch:
        yield batch


def summarize(db, name, cfg, period):
    data = db.execute("SELECT ts,state,ms,code FROM checks WHERE name=? "
                      "AND ts>=? AND ts<? ORDER BY ts", (name, period.start, period.stop))
    rows = [r for r in data if r[1] != "M"]
    incidents = []
    for batch in batches(rows, period.step):
        for a, b in windows("".join(r[1] for r in batch)):
            incidents.append(dict(start=batch[a][0], code=batch[a][3],
                                  minutes=(b-a)*period.step, closed=b < len(batch)))
    closed = [x["minutes"] for x in incidents if x["closed"]]
    downtime = sum(x["minutes"] for x in incidents)
    total = len(rows)*period.step
    limit = total*(100-cfg["target"])/100
    daily = daily_rates(rows)
    active = bool(incidents and not incidents[-1]["closed"]
                  and incidents[-1]["start"] + incidents[-1]["minutes"] == period.stop)
    current = "нет данных"
    if rows and rows[-1][0] + period.step == period.stop:
        current = "сбой" if active else ("доступен" if rows[-1][1]=="U" else "проверка")
    return dict(name=name, title=cfg["title"], status=current, target=cfg["target"],
                uptime=round(100*(1-downtime/total), 4) if total else None,
                budget=round(limit-downtime, 3),
                remaining=round(100*(limit-downtime)/limit, 1) if limit else None,
                minutes=downtime, count=len(incidents), cost=loss(downtime, cfg["rate"]),
                mttr=round(sum(closed)/len(closed), 1) if closed else None,
                samples=len(rows), daily=daily, incidents=incidents,
                decision=("недостаточно данных" if not total or current in ("нет данных","проверка")
                          else "пауза" if active or downtime > limit else "можно выпускать"))


def weekly(db, config, stop):
    for name, cfg in config.items():
        now, prev = [summarize(db, name, cfg, Period(end-10080, end))
                     for end in (stop, stop-10080)]
        yield (f"{name}: {now['uptime']}% (прошлая неделя {prev['uptime']}%), "
               f"простой {now['minutes']} мин, {now['cost']} руб., {now['decision']}")


def daily_rates(rows):
    daily = []
    for day, samples in groupby(rows, key=lambda r: r[0]//1440):
        values = list(samples)
        daily.append((stamp(day*1440)[:10], sum(r[1]=="U" for r in values)/len(values)*100))
    return daily
