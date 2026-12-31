"""Fetch raw data into a private temporary directory. Only metadata leaves this module."""

import json
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import numpy as np
import pandas as pd

YAHOO = {
    "TWII": ("^TWII", "TWD"),
    "GSPC": ("^GSPC", "USD"),
    "SOX": ("^SOX", "USD"),
    "KS11": ("^KS11", "KRW"),
    "DXY": ("DX-Y.NYB", "USD"),
    "GOLD": ("GC=F", "USD"),
}
# Latest-observation scale guards in each series' native units. FRED CSV has no units field.
BOUNDS = {
    "BAA10Y": (0.1, 30),
    "DGS10": (-5, 40),
    "DGS2": (-5, 40),
    "DFF": (-5, 40),
    "DTWEXB": (30, 300),
    "DTWEXM": (30, 300),
    "DTWEXBGS": (30, 300),
    "MORTGAGE30US": (0.3, 40),
    "GASREGW": (0.25, 30),
    "CPIAUCSL": (100, 1000),
    "BUSLOANS": (300, 30000),
    "PERMIT": (100, 10000),
    "DRTSCILM": (-100, 100),
    "XTEXVA01KRM667S": (1e9, 1e12),
    "XTEXVA01CNM667S": (1e10, 5e12),
    "DEXJPUS": (20, 600),
    "DEXTAUS": (5, 150),
    "DCOILBRENTEU": (1, 600),
}
TW = "tw_exports"
TECH = ["電子零組件", "資通與視聽產品"]
NAMES = [*BOUNDS, TW, *YAHOO]


def filename(key):
    return key + (".json" if key in YAHOO else ".csv")


def url(key, day):
    if key == TW:
        return "https://raw.githubusercontent.com/GunDamnBoy/taiwan-gauge/main/db/exports.csv"
    if key in BOUNDS:
        return "https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + key
    # Same available history as the reference, including DXY from 1990.
    start = "1997-07-02" if key in ("GSPC", "TWII") else "1990-01-01"
    begin = datetime.fromisoformat(start).replace(tzinfo=timezone.utc)
    end = datetime.combine(day + timedelta(days=1), datetime.min.time(), timezone.utc)
    symbol = quote(YAHOO[key][0], safe="")
    return f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?period1={int(begin.timestamp())}&period2={int(end.timestamp())}&interval=1d"


def download(key, day, path):
    for delay in (0, 3, 12):
        if delay:
            time.sleep(delay)
        proc = subprocess.run(
            [
                "curl",
                "--fail",
                "--silent",
                "--show-error",
                "--location",
                "--proto",
                "=https",
                "--max-time",
                "35",
                "--connect-timeout",
                "12",
                *(["-A", "Mozilla/5.0"] if key in YAHOO else []),
                url(key, day),
            ],
            capture_output=True,
        )
        if not proc.returncode and proc.stdout:
            path.write_bytes(proc.stdout)
            return
    raise OSError(f"curl {proc.returncode}")


def check(ok):
    if not ok:
        raise ValueError("invalid source")


def validate(key, path, day):
    limit = pd.Timestamp(day)
    with path.open("rb") as f:
        head = f.read(512).strip().lower()
    check(head and b"<html" not in head and not head.startswith(b"<"))
    if key in YAHOO:
        chart = json.loads(path.read_bytes())["chart"]
        check(not chart.get("error"))
        result = chart["result"][0]
        m = result["meta"]
        check(
            (m["symbol"], m["currency"]) == YAHOO[key] and m["dataGranularity"] == "1d"
        )
        dates = pd.to_datetime(result["timestamp"], unit="s").normalize()
        s = pd.Series(
            result["indicators"]["quote"][0]["close"], index=dates, dtype=float
        )
        check(s.dropna().gt(0).all() and dates.is_monotonic_increasing)
        s = s.dropna()
        s = s[~s.index.duplicated(keep="last")]
        if key == "DXY":
            check(dates.min() <= pd.Timestamp("1990-01-05"))
    elif key == TW:
        df = pd.read_csv(path)
        check(list(df) == ["series", "period", "value", "seen"])
        check((pd.to_datetime(df.seen, format="%Y-%m-%d") <= limit).all())
        check((pd.to_datetime(df.period, format="%Y-%m") <= limit).all())
        table = df.pivot(index="period", columns="series", values="value")[
            ["總計", *TECH]
        ]
        table.index = pd.PeriodIndex(table.index, freq="M")
        check(
            len(table) >= 180
            and table.index.equals(
                pd.period_range(table.index[0], table.index[-1], freq="M")
            )
        )
        check(np.isfinite(table).all().all() and (table > 0).all().all())
        check(
            (table["總計"] > table[TECH].sum(axis=1)).all()
            and 1000 < table["總計"].iloc[-1] < 1e6
        )
        check(table.pct_change().abs().max().max() < 5)
        return table, str(table.index[-1])
    else:
        df = pd.read_csv(path, na_values=".")
        check(list(df) == ["observation_date", key])
        dates = pd.DatetimeIndex(pd.to_datetime(df.observation_date, format="%Y-%m-%d"))
        check(dates.is_monotonic_increasing and dates.is_unique)
        s = pd.Series(df[key].to_numpy(dtype=float), index=dates)
        lo, hi = BOUNDS[key]
        check(lo <= s.dropna().iloc[-1] <= hi)
        if lo > 0:
            check((s.dropna() > 0).all())
    check(not dates.hasnans and dates.max() <= limit)
    s = s.dropna()
    check(len(s) >= 120 and np.isfinite(s).all())
    # Rate series can cross zero. Use the historical scale and absolute
    # discontinuities instead of ratios near zero.
    if key in {"DGS10", "DGS2", "DFF"}:
        check(0.5 < s.abs().median() < 20)
        check(s.diff().abs().tail(100).max() < 4)
    if key == "DRTSCILM":
        check(5 < s.abs().max() <= 100)
    if key == "DTWEXB":
        check("2006-01-03" in s.index)
    if key == "DTWEXM":
        check("1995-01-04" in s.index)
    if key == "DTWEXBGS":
        check(s.index[0] == pd.Timestamp("2006-01-02"))
    if key in {"CPIAUCSL", "BUSLOANS", "PERMIT", "XTEXVA01KRM667S", "XTEXVA01CNM667S"}:
        months = dates.to_period("M")
        check(months.equals(pd.period_range(months[0], months[-1], freq="M")))
    if key in YAHOO or (key in BOUNDS and BOUNDS[key][0] > 0):
        ratios = s.iloc[-100:].pct_change().dropna() + 1
        check(ratios.between(0.1, 10, inclusive="neither").all())
    return s, str(s.index[-1].date())


def collect(directory, day, previous=None, fetch=download):
    previous = previous or {}

    def load(key):
        path = directory / filename(key)
        old = previous.get(key, {}).get("date")
        try:
            if fetch:
                fetch(key, day, path)
            data, date = validate(key, path, day)
            check(not old or date >= old)
            return key, data, dict(ok=True, date=date)
        except (
            AttributeError,
            ValueError,
            KeyError,
            TypeError,
            IndexError,
            OSError,
            OverflowError,
            pd.errors.ParserError,
        ) as exc:
            return key, None, dict(ok=False, date=old, error=type(exc).__name__)

    with ThreadPoolExecutor(max_workers=3) as pool:
        rows = list(pool.map(load, [*BOUNDS, TW]))
    for key in YAHOO:
        if fetch:
            time.sleep(1)
        rows.append(load(key))
    return {k: s for k, s, _ in rows if s is not None}, {k: m for k, _, m in rows}
