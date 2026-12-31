"""Compute each answer from its own dependencies, with independent fallbacks."""

from functools import cached_property

import numpy as np
import pandas as pd

from . import model as m
from .sources import TECH, TW

GROWTH = {
    "台灣出口": (TW, 1),
    "台灣科技出口": (TW, 1),
    "台灣非科技出口": (TW, 1),
    "南韓出口": ("XTEXVA01KRM667S", 2),
    "中國出口": ("XTEXVA01CNM667S", 3),
    "美國建築許可": ("PERMIT", 1),
}
MARKETS = {
    "台股": "TWII",
    "費半": "SOX",
    "標普500": "GSPC",
    "韓股": "KS11",
    "美元指數": "DXY",
    "日圓": "DEXJPUS",
    "台幣": "DEXTAUS",
    "黃金": "GOLD",
    "布蘭特油": "DCOILBRENTEU",
    "美債10年殖利率": "DGS10",
}
ECON = [*GROWTH, "fed", "loans", "cpi"]


class Missing(Exception):
    pass


class Model:
    def __init__(self, series, day):
        self.data = series
        self.day = pd.Timestamp(day)
        self.month = self.day.to_period("M")

    def series(self, key):
        if key not in self.data:
            raise Missing(key)
        s = self.data[key]
        return s.loc[: self.month if key == TW else self.day]

    @cached_property
    def factors(self):
        return m.funding(self.series, self.series)

    def funding(self):
        f = self.factors.dropna().iloc[-1]
        return dict(month=str(f.name), total=float(f.mean()), parts=f.to_dict())

    def observed(self, name):
        if name in GROWTH:
            key, lag = GROWTH[name]
            s = self.series(key)
            if key == TW:
                total, tech = s["總計"], s[TECH].sum(axis=1)
                level = {
                    "台灣出口": total,
                    "台灣科技出口": tech,
                    "台灣非科技出口": total - tech,
                }[name]
            else:
                level = m.last(s)
            return m.yoy(level).loc[: self.month - lag]
        if name == "fed":
            return m.last(self.series("DFF"))
        if name == "loans":
            return (np.log(m.last(self.series("BUSLOANS"))).diff(12) * 100).loc[
                : self.month - 1
            ]
        if name == "cpi":
            return (np.log(m.last(self.series("CPIAUCSL"))).diff() * 100).loc[
                : self.month - 1
            ]
        raise KeyError(name)

    def economy(self, name):
        if name == "cpi":

            def inputs(key):
                s = self.series(key)
                return s.loc[: (self.month - 1).end_time] if key == "CPIAUCSL" else s

            return m.cpi_nowcast(inputs, self.month)
        s = self.observed(name)
        if name == "fed":
            return m.monthly(s, 3, m.last(self.series("DGS2")) - s, 0, self.month)
        if name == "loans":
            sloos = (
                m.extend(
                    m.last(self.series("DRTSCILM")).resample("M").ffill(), self.month
                )
                .ffill()
                .shift(1)
            )
            return m.monthly(s, 12, -sloos, 1, self.month)
        x = (
            -m.last(self.series("MORTGAGE30US")).diff(6)
            if name == "美國建築許可"
            else self.factors.mean(axis=1, skipna=False)
        )
        r = m.monthly(s, 6, x, GROWTH[name][1], self.month)
        return dict(
            r,
            now_pct=m.pct(r["now"]),
            pct=m.pct(r["value"]),
            control_pct=m.pct(r["control"]),
            low=m.pct(r["value"] - r["err"]),
            high=m.pct(r["value"] + r["err"]),
        )

    def market(self, name):
        key = MARKETS[name]
        s = self.series(key)
        return (
            s.loc["1990":]
            if key in ("GSPC", "DXY", "DEXJPUS", "DEXTAUS", "DCOILBRENTEU", "DGS10")
            else s
        )

    def volatility(self, name):
        s = self.market(name)
        return (
            m.volatility(self.day, level=s)
            if MARKETS[name] == "DGS10"
            else m.volatility(self.day, price=s)
        )

    def daily(self, previous=None):
        previous = previous or {}
        result = {"today": str(self.day.date()), "growth": {}, "volatility": {}}
        stale = {}
        for name in ["funding", *ECON, *MARKETS]:
            group = (
                "growth"
                if name in GROWTH
                else "volatility"
                if name in MARKETS
                else None
            )
            dest = result[group] if group else result
            try:
                if name == "funding":
                    dest[name] = self.funding()
                elif name in MARKETS:
                    dest[name] = self.volatility(name)
                else:
                    dest[name] = self.economy(name)
            except Missing:
                dest[name] = (previous.get(group, {}) if group else previous).get(name)
                if not dest[name]:
                    raise ValueError(f"{name} 缺少可沿用的前次試算")
                stale[name] = previous.get("stale", {}).get(name, previous["today"])
        if stale:
            result["stale"] = stale
        return result
