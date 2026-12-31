"""Tidemark v1. Regression equations and backtests from the revised 2026-12-31 model."""

import math

import numpy as np
import pandas as pd


def last(s):
    return s.groupby(s.index.to_period("M")).last()


def mean(s):
    return s.groupby(s.index.to_period("M")).mean()


def yoy(s):
    return (np.log(s).diff(12) * 100).rolling(3).mean()  # 對數年增、三個月平均


def pct(x):
    return (math.exp(x / 100) - 1) * 100  # 對數點 → 百分比


def extend(s, MONTH):
    return s.reindex(pd.period_range(s.index[0], MONTH, freq="M"))


def dollar(fred):
    """1995 前用主要貨幣、1995–2005 用舊廣義、2006 起用新廣義，在交接日接起來。"""
    new, old, major = fred("DTWEXBGS"), fred("DTWEXB"), fred("DTWEXM")
    s = pd.concat([old[:"2005-12-31"], new * old["2006-01-03"] / new.iloc[0]])
    return pd.concat([major[:"1994-12-31"] / major["1995-01-04"] * s.iloc[0], s])


def funding(fred, yahoo):
    """資金鬆緊：四項半年變動各除以擴張標準差再平均。正＝變鬆，負＝變緊。"""
    x = pd.DataFrame(
        {
            "美股": np.log(last(yahoo("GSPC"))).diff(6),
            "信用利差": -last(fred("BAA10Y")).diff(6),
            "美元": -np.log(last(dollar(fred))).diff(6),
            "十年期殖利率": -last(fred("DGS10")).diff(6),
        }
    )
    return x / x.expanding(60).std()


def ols(a, y):
    return np.linalg.lstsq(a, y, rcond=None)[0]


def crisis(k):
    return "2008-01" <= str(k) <= "2010-06" or "2019-10" <= str(k) <= "2021-12"


def monthly(series, horizon, x, own_lag, MONTH, first=96):
    """預測 horizon 個月後的水準。對照組只看自己的水準與近三個月變化。"""
    s = extend(series, MONTH)
    own = s.shift(own_lag)
    x = extend(x, MONTH)
    d = pd.DataFrame(
        {"y": s.shift(-horizon) - own, "own": own, "mom": own.diff(3), "x": x}
    )
    live = d[["own", "mom", "x"]].dropna().iloc[-1]
    d = d.dropna()
    X = np.c_[np.ones(len(d)), d[["own", "mom", "x"]].values]
    y = d.y.values
    e1, e0, h1, h0 = [], [], [], []
    for i in range(first, len(d)):
        t = max(i - horizon, 30)
        p1 = X[i] @ ols(X[:t], y[:t])
        p0 = X[i, :3] @ ols(X[:t, :3], y[:t])
        e1.append((y[i] - p1) ** 2)
        e0.append((y[i] - p0) ** 2)
        h1.append((p1 > 0) == (y[i] > 0))
        h0.append((p0 > 0) == (y[i] > 0))
    e1, e0 = np.array(e1), np.array(e0)
    c = len(e1) // 2
    calm = np.array([not crisis(k) for k in d.index[first:]])

    def r2(m):
        return round(float(1 - e1[m].sum() / e0[m].sum()), 3)

    v = float(live.own + ols(X, y) @ np.r_[1, live.values])
    q = float(np.sqrt(e1[-120:].mean()))
    control = float(live.own + ols(X[:, :3], y) @ np.r_[1, live.values[:2]])
    return dict(
        base=str(live.name),
        target=str(live.name + horizon),
        now=float(live.own),
        value=v,
        control=control,
        err=q,
        r2=r2(slice(None)),
        r2_first=r2(slice(0, c)),
        r2_second=r2(slice(c, None)),
        r2_calm=r2(calm),
        hit=round(float(np.mean(h1)), 3),
        hit_control=round(float(np.mean(h0)), 3),
    )


def cpi_nowcast(fred, MONTH):
    c = extend(np.log(last(fred("CPIAUCSL"))).diff() * 100, MONTH)
    g = np.log(mean(fred("GASREGW"))).diff() * 100
    d = pd.DataFrame(
        {"y": c, "own": c.shift(1), "avg": c.shift(1).rolling(12).mean(), "gas": g}
    )
    live = d[["own", "avg", "gas"]].dropna().iloc[-1]
    d = d.dropna()
    X = np.c_[np.ones(len(d)), d[["own", "avg", "gas"]].values]
    y = d.y.values
    e1, e0 = [], []
    for i in range(96, len(d)):
        e1.append((y[i] - X[i] @ ols(X[:i], y[:i])) ** 2)
        e0.append((y[i] - X[i, :3] @ ols(X[:i, :3], y[:i])) ** 2)
    e1, e0 = np.array(e1), np.array(e0)
    return dict(
        base=str(live.name),
        value=float(ols(X, y) @ np.r_[1, live.values]),
        control=float(ols(X[:, :3], y) @ np.r_[1, live.values[:2]]),
        err=float(np.sqrt(e1[-120:].mean())),
        r2=round(float(1 - e1.sum() / e0.sum()), 3),
        gas=float(live.gas),
    )


def realized(ch, n):
    # Keep exactly the same missing-value boundary before applying log.
    v = ch.rolling(n).std() * math.sqrt(252) * 100
    return v.where(v > 0.01).resample("W-FRI").last().ffill(limit=6)


def volatility(TODAY, price=None, level=None):
    ch = np.log(price).diff() if price is not None else level.diff()

    def w(n):
        return np.log(realized(ch, n))

    now = w(20)
    d = pd.DataFrame({"y": now.shift(-4), "a": w(5), "b": now, "c": w(60)})
    live = d[["a", "b", "c"]].dropna().iloc[-1]
    d = d.dropna()
    e1, e0, en = [], [], []
    for yr in range(2005, TODAY.year + 1):
        t, e = (
            d[d.index < pd.Timestamp(yr, 1, 1) - pd.Timedelta(weeks=5)],
            d[d.index.year == yr],
        )
        if len(t) < 150 or e.empty:
            continue
        p = np.c_[np.ones(len(e)), e[["a", "b", "c"]]] @ ols(
            np.c_[np.ones(len(t)), t[["a", "b", "c"]]], t.y.values
        )
        e1 += list((e.y - p) ** 2)
        e0 += list((e.y - t.y.mean()) ** 2)
        en += list((e.y - e.b) ** 2)
    v = float(
        np.exp(
            ols(np.c_[np.ones(len(d)), d[["a", "b", "c"]]], d.y.values)
            @ np.r_[1, live.values]
        )
    )
    h = np.exp(d.y["2005":])
    return dict(
        now=float(np.exp(live.b)),
        value=v,
        median=float(h.median()),
        percentile=round(float((h < v).mean()), 3),
        err_log=float(np.sqrt(np.mean(e1[-520:]))),
        r2_mean=round(1 - sum(e1) / sum(e0), 3),
        r2_persist=round(1 - sum(e1) / sum(en), 3),
    )
