"""Display-only stress tests. Never writes to data/ or runs publication."""

import json
import math
import unittest
from copy import deepcopy
from datetime import datetime
from pathlib import Path

from engine import page

# 固定樣本。測試在每天更新前執行，不可讀取會變動的 data/。
DATA = Path(__file__).resolve().parent / "sample"
CASES = {
    "today": (None, None, None),
    "loose": (0.85, 45, 12),
    "crisis": (-3.1, -16, 99),
    "high": (2, None, None),
    "flat": (0, "same", None),
    "stale": (None, None, None),
}


def scenario(name):
    d = json.loads((DATA / "daily.json").read_text())
    idx = json.loads((DATA / "index.json").read_text())
    if name == "today":
        return d, idx
    total, estimate, rank = CASES[name]
    f = d["funding"]
    if total is not None:
        # Preserve the spacing of the four factors in a synthetic stress case.
        change = total - f["total"]
        f["parts"] = {k: v + change for k, v in f["parts"].items()}
        f["total"] = total
        d["funding_history"][-1].update(total=total, **f["parts"])
    if estimate is not None:
        r = d["growth"]["台灣出口"]
        # Negative growth always means contraction in the existing rules.
        if estimate == "same" and r["now"] < 0:
            r.update(now=0, now_pct=0)
        r["pct"] = r["now_pct"] if estimate == "same" else estimate
        r["value"] = 100 * math.log1p(r["pct"] / 100)
        r["low"] = page.pct(r["value"] - r["err"])
        r["high"] = page.pct(r["value"] + r["err"])
    if rank is not None:
        d["volatility"]["台股"]["percentile"] = rank / 100
    if name == "stale":
        from datetime import date, timedelta

        yesterday = str(date.fromisoformat(d["today"]) - timedelta(days=1))
        d["stale"] = {"台股": yesterday}
        idx["sources"]["TWII"] = {"date": yesterday, "ok": False}
    return d, page.summary(
        d, idx["sources"], datetime.fromisoformat(idx["updated"]), idx["trial"]
    )


class Design(unittest.TestCase):
    def test_all_twelve_headlines(self):
        original, _ = scenario("today")
        for total, state in ((-0.25, "變緊"), (0, "持平"), (0.25, "變鬆")):
            for value, second in (
                (-1, "出口將衰退。"),
                (7, "出口會放慢。"),
                (10, "出口增速持平。"),
                (13, "出口會加速。"),
            ):
                d = deepcopy(original)
                d["funding"]["total"] = total
                d["growth"]["台灣出口"].update(now=10, value=value)
                self.assertEqual(page.headline(d), ("資金" + state + "，", second))

    def test_six_cases(self):
        for name, (_, estimate, rank) in CASES.items():
            with self.subTest(name=name):
                d, idx = scenario(name)
                html = page.render(d, idx, ([], [], []))
                line1, line2 = page.headline(d)
                self.assertIn(f"<span>{line1}</span><span>{line2}</span>", html)
                self.assertIn(page.explanation(d), html)
                self.assertIn(page.sea_description(d), html)
                self.assertIn(idx["headline"], html)
                self.assertLess(abs(page.level(d["funding"]["total"])), 0.105)
                self.assertIn("noindex", html)
                self.assertIn("web/fallback.jpg", html)
                self.assertNotIn("區間命中率", html)
                self.assertEqual(html.count('class="meter"'), 10)
                self.assertEqual(html.count('class="balance"'), 4)
                if name == "stale":
                    self.assertIn('class="warn"', html)
                    self.assertIn("台股沿用", html)
                    self.assertIn("失敗，沿用前值", html)
                if name == "flat":
                    self.assertEqual((line1, line2), ("資金持平，", "出口增速持平。"))
                if name == "crisis":
                    self.assertEqual((line1, line2), ("資金變緊，", "出口將衰退。"))
                if name in ("loose", "crisis"):
                    self.assertIn(page.percent(estimate), html)
                    self.assertIn(f'data-vol="{rank / 100}"', html)

    def test_endpoints(self):
        for value, x in [
            (-50, 0),
            (-20, 0),
            (-16, 0.05),
            (16, 0.45),
            (45, 0.8125),
            (55, 0.9375),
            (60, 1),
            (90, 1),
        ]:
            self.assertAlmostEqual(page.export_position(value), x)

    def test_water_and_volatility_labels(self):
        for name, water, rank in [
            ("loose", "高於", "偏低"),
            ("crisis", "低於", "很高"),
            ("flat", "等於", None),
            ("high", "高於", None),
        ]:
            d, _idx = scenario(name)
            self.assertIn(water + "平均水位", page.sea_description(d))
            if rank:
                self.assertIn(rank, page.sea_description(d))
            if name == "high":
                self.assertIn("trace under", page.track_svg(d, True))

    def test_history_and_series(self):
        d, _ = scenario("today")
        self.assertEqual(len(d["funding_history"]), 36)
        self.assertEqual(len(d["export_history"]), 24)
        self.assertAlmostEqual(d["funding_history"][-1]["total"], d["funding"]["total"])
        for mobile in (False, True):
            svg = page.track_svg(d, mobile)
            self.assertEqual(svg.count("data-month="), 36)
            self.assertEqual(svg.count('class="dash '), 6)

    def test_no_script_answers(self):
        import re

        d, idx = scenario("today")
        html = re.sub(
            r"<script.*?</script>",
            "",
            page.render(d, idx, ([], [], [])),
            flags=re.DOTALL,
        )
        for value in [
            page.percent(d["growth"]["台灣出口"]["pct"]),
            page.percent(d["cpi"]["value"], 1),
            page.percent(d["fed"]["value"], 2),
            page.percent(d["volatility"]["台股"]["value"]),
        ]:
            self.assertIn(value, html)
        sections = ["exports", "prices", "vol", "funds", "results", "method"]
        starts = [html.index(f'id="{v}"') for v in sections]
        self.assertEqual(starts, sorted(starts))

    def test_histories_survive_unavailable_inputs(self):
        from engine import history
        from engine.calculate import Model

        prev, _ = scenario("today")
        d = {}
        history.attach(Model({}, prev["today"]), d, prev)
        for key in ["funding_history", "export_history"]:
            self.assertEqual(prev[key], d[key])

    def test_date_rollover(self):
        d, idx = scenario("today")
        d["today"] = "2027-01-01"
        d["growth"]["台灣出口"]["target"] = "2027-07"
        self.assertIn("2027 年 7 月", page.hero(d, idx))
        self.assertIn("2027-01-01", page.hero(d, idx))

    def test_page_renders_before_any_history(self):
        d, idx = scenario("today")
        d["funding_history"], d["export_history"] = [], {}
        html = page.render(d, idx, ([], [], []))
        self.assertIn("歷史資料尚未到齊", html)
        self.assertIn("noindex", html)

    def test_ledger_shows_latest_batch_first_in_issue_order(self):
        def row(item, saved):
            return dict(
                id=item + saved, item=item, base="2026-12", target="2027-06",
                estimate="1", low="0", high="2", control="1",
                saved_at=saved + "T08:00:00+08:00", model="v",
            )

        rows = [
            row("台灣出口", "2027-01-01"),
            row("南韓出口", "2027-01-01"),
            row("台股", "2027-01-08"),
        ]
        html = page.ledger_html(rows, [], [])
        order = [html.index(k) for k in ("<td>台股", "<td>台灣出口", "<td>南韓出口")]
        self.assertEqual(order, sorted(order))
        self.assertIn("2027-01-01 08:00", html)
