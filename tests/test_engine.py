import json
import os
import shutil
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

import build
from engine import ledger as L
from engine import page
from engine import sources as S
from engine.calculate import ECON, MARKETS, Model
from engine.model import realized

DAY = date(2026, 12, 31)
NOW = datetime(2026, 12, 31, 8, tzinfo=build.TAIPEI)
FIX = os.getenv("TIDEMARK_SPEC")


class Temp(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.data = self.root / "data"
        self.data.mkdir()
        for k, h in L.HEADERS.items():
            (self.data / f"{k}.csv").write_text(h + "\n")


class Rules(unittest.TestCase):
    def test_original_boundaries(self):
        for x, state in [(0.25, "變鬆"), (-0.25, "變緊"), (0.24, "持平")]:
            a, b = page.funding(
                dict(total=x, parts={"甲": x, "乙": x * 0.7, "丙": -2 * x})
            )
            self.assertEqual(a, state)
            self.assertIn("甲、乙", b)
        self.assertEqual(
            [page.volatility(x) for x in [0.9, 0.75, 0.25, 0.1, 0.099]],
            ["很高", "偏高", "正常", "偏低", "異常低"],
        )
        self.assertEqual(
            [page.growth(dict(value=x, now=5)) for x in [-1, 2, 5, 8]],
            ["衰退", "放慢", "持平", "加速"],
        )
        for val, state in [(0.125, "偏升息"), (-0.125, "偏降息"), (0.12, "偏不動")]:
            self.assertEqual(page.sign(val, 0.125, "偏升息", "偏降息", "偏不動"), state)

    def test_low_volatility_missing(self):
        s = pd.Series(
            [0.000001, 0.0] * 25, index=pd.date_range("2000-01-01", periods=50)
        )
        self.assertTrue(realized(s, 5).isna().all())
        self.assertTrue(realized(s * 100, 5).notna().any())

    def test_rollover(self):
        for day, bases in [
            ("2027-01-01", ("2026-12-31", "2026-12-25")),
            ("2027-01-04", ("2026-12-31", "2027-01-01")),
            ("2028-03-01", ("2028-02-29", "2028-02-25")),
        ]:
            self.assertEqual(tuple(map(str, L.bases(date.fromisoformat(day)))), bases)

    def test_dollar_start(self):
        self.assertIn("period1=631152000", S.url("DXY", DAY))


class Sources(Temp):
    def test_invalid_sources(self):
        p = self.root / "source"
        base = "observation_date,DGS10\n" + "".join(
            f"{d.date()},4.32\n" for d in pd.date_range("2025-01-01", periods=200)
        )
        for bad in [
            "",
            "<HTML>oops</HTML>",
            base.replace("DGS10", "DGS2"),
            base + "2027-01-01,4\n",
            base.replace("4.32", "432"),
            base.replace("4.32", "0.0432"),
            base + "2026-12-31,inf\n",
        ]:
            with self.subTest(bad=bad[:25]):
                p.write_text(bad)
                with self.assertRaises(ValueError):
                    S.validate("DGS10", p, DAY)

    def test_yahoo_units_and_missing_close(self):
        p = self.root / "y"
        for meta, quote in [("USD", {"close": [1] * 150}), ("TWD", {})]:
            r = dict(
                meta=dict(symbol="^TWII", currency=meta, dataGranularity="1d"),
                timestamp=list(range(150)),
                indicators={"quote": [quote]},
            )
            p.write_text(json.dumps({"chart": {"result": [r]}}))
            with self.assertRaises((ValueError, KeyError)):
                S.validate("TWII", p, DAY)

    def test_network_failure(self):
        def down(*args):
            raise OSError("offline")

        with patch("engine.sources.time.sleep"):
            got, meta = S.collect(
                self.root, DAY, {"TWII": {"date": "2026-12-30"}}, down
            )
        self.assertFalse(got)
        self.assertFalse(meta["TWII"]["ok"])
        self.assertEqual(meta["TWII"]["date"], "2026-12-30")


class Workflow(unittest.TestCase):
    def test_pages_rebuild_is_requested(self):
        text = (build.ROOT / ".github/workflows/update.yml").read_text(encoding="utf8")
        self.assertIn("pages: write", text)
        self.assertGreater(text.index("/pages/builds"), text.index("git push"))


class Ledger(Temp):
    def test_late_actual_and_revision(self):
        row = L.forecast(
            "fed",
            dict(value=4.0, control=3.0, base="2026-08", target="2026-11", err=0.5),
            date(2026, 8, 31),
            "issued",
        )

        def calc(end, value, old=None, revs=None):
            s = pd.Series(value, index=pd.date_range("2026-11-01", end))
            return L.reconcile(
                Model({"DFF": s}, DAY), [row], old or [], revs or [], "time"
            )

        self.assertEqual(calc("2026-11-29", 4.25), ([], []))
        first, _ = calc("2026-11-30", 4.25)
        self.assertEqual(first[0]["error"], -0.25)
        self.assertTrue(first[0]["in_range"] and first[0]["beats_control"])
        again, revs = calc("2026-11-30", 4.4, first)
        self.assertFalse(again)
        self.assertEqual(first[0]["actual"], 4.25)
        self.assertEqual(revs[0]["actual"], 4.4)
        self.assertEqual(calc("2026-11-30", 4.4, first, revs), ([], []))

    def test_week_control_and_maturity(self):
        row = L.forecast(
            "台股", dict(value=20, now=18, err_log=0.2), date(2026, 11, 27), "time"
        )
        self.assertEqual((row["target"], row["control"]), ("2026-12-25", 18))
        s = pd.Series(
            100 + np.sin(np.arange(100)),
            index=pd.date_range(end="2026-12-25", periods=100),
        )

        def scores(prices):
            return L.reconcile(Model({"TWII": prices}, DAY), [row], [], [], "time")[0]

        self.assertFalse(scores(s.iloc[:-1]))
        self.assertAlmostEqual(
            scores(s)[0]["actual"], np.log(s).diff().tail(20).std() * np.sqrt(252) * 100
        )

    def test_hide_short_track_record(self):
        forecasts = [
            L.forecast(
                "fed",
                dict(value=4, control=3, base="2026-08", target="2026-11", err=0.5),
                date(2026, 8, 31),
                "time",
            )
            | {"id": str(i)}
            for i in range(6)
        ]
        scores = [
            dict(id=str(i), actual=4, error=0, in_range=True, beats_control=True)
            for i in range(6)
        ]
        self.assertNotIn("命中率", page.ledger_html(forecasts, scores[:5], []))
        self.assertIn("100.0%", page.ledger_html(forecasts, scores, []))

    def test_immutable(self):
        old = self.root / "old"
        shutil.copytree(self.data, old)
        for change in [b"", b"changed\n"]:
            (self.data / "forecasts.csv").write_bytes(change)
            with self.assertRaisesRegex(ValueError, "immutable"):
                L.validate(self.data, old)

    def test_rollback_during_install(self):
        stage = self.root / "stage"
        stage.mkdir()
        (stage / "data").mkdir()
        for k in build.FILES:
            (stage / k).write_text("new")
        (self.root / "index.html").write_text("old")
        replace = os.replace

        def fail(src, dst):
            if str(dst).endswith("daily.json"):
                raise OSError("disk full")
            replace(src, dst)

        with patch("build.os.replace", fail), self.assertRaises(OSError):
            build.install(stage, self.root, self.root / "backup")
        self.assertEqual((self.root / "index.html").read_text(), "old")
        self.assertFalse((self.data / "index.json").exists())


@unittest.skipUnless(FIX, "set TIDEMARK_SPEC to external spec directory")
class Reference(Temp):
    @classmethod
    def setUpClass(cls):
        cls.path = Path(FIX) / "fixture"
        cls.series, cls.meta = S.collect(cls.path, DAY, fetch=None)
        cls.model = Model(cls.series, DAY)

    def test_all_reference_fields(self):
        errors = []

        def walk(expected, actual, path=""):
            if isinstance(expected, dict):
                self.assertEqual(expected.keys(), actual.keys())
                for k in expected:
                    walk(expected[k], actual[k], path + "." + k)
            elif isinstance(expected, (int, float)):
                ratio = (
                    abs((actual - expected) / expected)
                    if expected
                    else float(actual != 0)
                )
                self.assertLess(ratio, 0.001, path)
                errors.append((ratio, path))
            else:
                self.assertEqual(expected, actual)

        walk(json.loads((Path(FIX) / "expected.json").read_text()), self.model.daily())
        self.assertEqual(len(errors), 190)
        print(f"fixture: {len(errors)} numbers, max relative error {max(errors)}")

    def test_two_runs_and_period_lock(self):
        def snapshot():
            return [
                (p, (self.root / p).stat().st_mtime_ns, (self.root / p).read_bytes())
                for p in build.FILES
            ]

        with patch(
            "build.sources.collect", return_value=(self.series, self.meta)
        ) as collect:
            self.assertEqual(build.build(self.root, NOW), "ok")
            before = snapshot()
            self.assertEqual(build.build(self.root, NOW), "skip")
            self.assertEqual(collect.call_count, 1)
            self.assertEqual(snapshot(), before)
        rows = L.read(self.data, "forecasts")
        self.assertEqual(len(rows), 18)
        self.assertEqual({r["base"] for r in rows}, {"2026-11", "2026-12-25"})
        self.assertEqual(list(L.issue({}, DAY, "again", rows, [])), [])
        # 12/31 時 11 月 CPI 已公布，不可補存。
        self.assertEqual({r["item"] for r in rows}, {*ECON, *MARKETS} - {"cpi"})
        self.assertAlmostEqual(
            float(rows[0]["estimate"]),
            Model(self.series, date(2026, 11, 30)).economy("台灣出口")["value"],
        )
        print(
            "sandbox: 8 monthly + 10 weekly, repeat skipped, identical bytes and mtimes"
        )

    def test_trial_never_writes(self):
        with patch("engine.ledger.issue", side_effect=AssertionError):
            build.build(self.root, NOW, self.root / "preview", self.path)
        for k in L.HEADERS:
            self.assertFalse(L.read(self.data, k))
        self.assertFalse((self.root / "index.html").exists())

    def test_partial_then_retry(self):
        prev = self.model.daily()
        prev["today"] = "2026-12-30"
        prev["cpi"]["value"] = 99
        build.dump(self.data / "daily.json", prev)
        series = self.series.copy()
        del series["TWII"]
        meta = self.meta | {"TWII": dict(date="2026-12-30", ok=False)}
        with patch(
            "build.sources.collect",
            side_effect=[(series, meta), (self.series, self.meta)],
        ):
            self.assertEqual(build.build(self.root, NOW), "partial")
            d = build.load_json(self.data / "daily.json")
            self.assertEqual(d["volatility"]["台股"], prev["volatility"]["台股"])
            self.assertNotEqual(d["cpi"]["value"], 99)
            first = L.read(self.data, "forecasts")
            self.assertEqual(len(first), 17)
            self.assertNotIn("台股", {r["item"] for r in first})
            self.assertEqual(build.load_json(self.data / "index.json")["pending"], ["台股"])
            self.assertEqual(build.build(self.root, NOW), "ok")
            rows = L.read(self.data, "forecasts")
            self.assertEqual((rows[:17], rows[17]["item"]), (first, "台股"))
            idx = build.load_json(self.data / "index.json")
            self.assertEqual(idx["days"], [{"date": str(NOW.date())}])  # 同一天重跑不重複記。
            self.assertTrue(idx["hero"]["title"].startswith("資金"))

    def test_shared_source_failure_blocks_only_dependents(self):
        series = {k: v for k, v in self.series.items() if k != "GSPC"}
        pending = []
        items = {r["item"] for r in L.issue(series, DAY, "time", [], pending)}
        self.assertEqual(
            set(pending),
            {"台灣出口", "台灣科技出口", "台灣非科技出口", "南韓出口", "中國出口", "標普500"},
        )
        self.assertEqual(len(items), 12)

    def test_cpi_is_never_issued_after_release(self):
        day, late = date(2027, 1, 20), dict(self.series)
        early = {r["item"] for r in L.issue(late, day, "time", [], [])}
        self.assertIn("cpi", early)
        late["CPIAUCSL"] = pd.concat(
            [late["CPIAUCSL"], pd.Series([337.0], index=[pd.Timestamp("2026-12-01")])]
        )
        pending = []
        items = {r["item"] for r in L.issue(late, day, "time", [], pending)}
        self.assertNotIn("cpi", items | set(pending))
        self.assertIn("台灣出口", items)

    def test_abort_before_publication(self):
        with (
            patch("build.sources.collect", return_value=(self.series, self.meta)),
            patch("build.verify", side_effect=RuntimeError),
            self.assertRaises(RuntimeError),
        ):
            build.build(self.root, NOW)
        self.assertFalse(L.read(self.data, "forecasts"))
        self.assertFalse((self.root / "index.html").exists())

    def test_delayed_currency_week_retries_only_missing(self):
        series = self.series.copy()
        series["DEXTAUS"] = series["DEXTAUS"].loc[:"2026-12-18"]
        delayed = self.meta | {"DEXTAUS": dict(date="2026-12-18", ok=True)}
        with patch(
            "build.sources.collect",
            side_effect=[(series, delayed), (self.series, self.meta)],
        ):
            self.assertEqual(build.build(self.root, NOW), "partial")
            rows = L.read(self.data, "forecasts")
            self.assertEqual(len(rows), 17)
            self.assertNotIn("台幣", {r["item"] for r in rows})
            self.assertEqual(
                build.load_json(self.data / "index.json")["pending"], ["台幣"]
            )
            self.assertEqual(build.build(self.root, NOW), "ok")
            updated = L.read(self.data, "forecasts")
            self.assertEqual(updated[:-1], rows)
            self.assertEqual(updated[-1]["id"], "台幣@2026-12-25")

    def test_release_lags_and_controls(self):
        model = Model(self.series, date(2026, 11, 30))
        for item, month in [
            ("台灣出口", "2026-10"),
            ("南韓出口", "2026-09"),
            ("中國出口", "2026-08"),
            ("loans", "2026-10"),
            ("cpi", "2026-10"),
        ]:
            self.assertEqual(str(model.observed(item).index[-1]), month)
        r = model.economy("台灣出口")
        self.assertEqual(
            L.forecast("台灣出口", r, date(2026, 11, 30), "time")["control"],
            r["control"],
        )
