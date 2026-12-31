"""Immutable forecast vintages and first scores. Restatements have their own journal."""

import csv
import math
from datetime import timedelta
from functools import lru_cache

import numpy as np
import pandas as pd

from .calculate import ECON, MARKETS, Missing, Model
from .model import realized

VERSION = "v1.20261231"
HEADERS = {
    "forecasts": "id,saved_at,base,target,item,estimate,low,high,control,model",
    "scores": "id,scored_at,actual,error,in_range,beats_control",
    "revisions": "id,recorded_at,actual",
}


def read(root, kind):
    path = root / (kind + ".csv")
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != HEADERS[kind].split(","):
            raise ValueError("unexpected ledger schema")
        rows = list(reader)
    if any(None in r or not all(r.values()) for r in rows):
        raise ValueError("empty field")
    return rows


def append(root, kind, rows):
    with (root / (kind + ".csv")).open("a", encoding="utf-8", newline="") as f:
        csv.DictWriter(f, HEADERS[kind].split(","), lineterminator="\n").writerows(rows)


def bases(day):
    return day.replace(day=1) - timedelta(days=1), day - timedelta(
        days=day.weekday() + 3
    )


def forecast(name, r, base, stamp):
    v = r["value"]
    if name in MARKETS:
        low, high = v * math.exp(-r["err_log"]), v * math.exp(r["err_log"])
        control = r["now"]
        target = str(base + timedelta(weeks=4))
    else:
        base = base.strftime("%Y-%m")
        if base != r["base"]:
            raise ValueError(f"{name} missing base {base}")
        target = r.get("target", base)
        control = r["control"]
        low, high = v - r["err"], v + r["err"]

    return dict(
        id=f"{name}@{base}",
        saved_at=stamp,
        base=str(base),
        target=target,
        item=name,
        estimate=v,
        low=low,
        high=high,
        control=control,
        model=VERSION,
    )


def published(data, month):
    s = data.get("CPIAUCSL")
    return s is not None and s.index[-1].to_period("M") >= pd.Period(month, freq="M")


def issue(data, day, stamp, prior, pending):
    month, friday = bases(day)
    existing = {r["id"] for r in prior}
    for names, base, period in [
        (ECON, month, month.strftime("%Y-%m")),
        (MARKETS, friday, str(friday)),
    ]:
        model = Model(data, base)
        for name in names:
            if f"{name}@{period}" in existing:
                continue
            if name == "cpi" and published(data, period):
                continue  # 實際值已公布，錯過就不補，避免事後預測。
            try:
                if name in MARKETS:
                    if model.market(name).index[-1].to_period("W-FRI") != pd.Period(
                        friday, freq="W-FRI"
                    ):
                        pending.append(name)
                        continue
                    r = model.volatility(name)
                else:
                    r = model.economy(name)
                    if r["base"] != period:
                        pending.append(name)
                        continue
            except Missing:  # 只擋住用到這個來源的項目。
                pending.append(name)
                continue
            yield forecast(name, r, base, stamp)


def reconcile(model, forecasts, scores, revisions, stamp):
    first = {r["id"]: r for r in scores}
    last = {r["id"]: float(r["actual"]) for r in scores + revisions}
    new, changes = [], []

    @lru_cache(None)
    def observations(name):
        if name not in MARKETS:
            return model.observed(name)
        s = model.market(name)
        ch = s.diff() if MARKETS[name] == "DGS10" else np.log(s).diff()
        return realized(ch, 20).loc[: s.index[-1]]

    for row in forecasts:
        key, name = row["id"], row["item"]
        target = row["target"]
        if name in MARKETS:
            period = pd.Timestamp(target)
            if period >= model.day:
                continue
        else:
            period = pd.Period(target, freq="M")
            if period >= model.month:
                continue
        try:
            if (
                name == "fed"
                and model.series("DFF").index[-1] < period.end_time.normalize()
            ):
                continue
            value = observations(name).get(period)
        except Missing:
            continue
        if value is None or pd.isna(value):
            continue
        actual = float(value)
        if key in first:
            if not math.isclose(actual, last[key], rel_tol=1e-10, abs_tol=1e-10):
                changes.append(dict(id=key, recorded_at=stamp, actual=actual))
            continue
        error = float(row["estimate"]) - actual
        new.append(
            dict(
                id=key,
                scored_at=stamp,
                actual=actual,
                error=error,
                in_range=float(row["low"]) <= actual <= float(row["high"]),
                beats_control=abs(error) < abs(float(row["control"]) - actual),
            )
        )
    return new, changes


def validate(root, old):
    for kind in HEADERS:
        path = kind + ".csv"
        if not (root / path).read_bytes().startswith((old / path).read_bytes()):
            raise ValueError("immutable history changed")
        rows = read(root, kind)
        ids = [r["id"] for r in rows]
        if kind != "revisions" and len(ids) != len(set(ids)):
            raise ValueError("duplicate id")
        if kind == "forecasts":
            issued = set(ids)
            for r in rows:
                if r["id"] != r["item"] + "@" + r["base"] or r["item"] not in [
                    *ECON,
                    *MARKETS,
                ]:
                    raise ValueError("invalid id")
                vals = [float(r[k]) for k in ("low", "estimate", "high", "control")]
                if (
                    not all(map(math.isfinite, vals))
                    or not vals[0] <= vals[1] <= vals[2]
                ):
                    raise ValueError("bad estimate")
        else:
            if not set(ids) <= issued:
                raise ValueError("orphan score or revision")
            if not all(math.isfinite(float(r["actual"])) for r in rows):
                raise ValueError("invalid score")
            if kind == "scores":
                issued = set(ids)


def update(root, model, now, pending):
    stamp = now.isoformat(timespec="seconds")
    forecasts, scores, revisions = (read(root, k) for k in HEADERS)
    fresh = list(issue(model.data, now.date(), stamp, forecasts, pending))
    append(root, "forecasts", fresh)
    forecasts += fresh
    new, changes = reconcile(model, forecasts, scores, revisions, stamp)
    append(root, "scores", new)
    append(root, "revisions", changes)
    return forecasts, scores + new, revisions + changes
