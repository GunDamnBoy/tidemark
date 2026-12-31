"""Rule-based Traditional Chinese labels and one self-contained static page."""

from collections import defaultdict
from html import escape

from .calculate import ECON, GROWTH, MARKETS
from .ledger import VERSION
from .model import pct

LABELS = {"loans": "美國企業放款", "fed": "聯準會利率", "cpi": "美國 CPI 月增"}
RANGE = "約三分之二機率落在這個範圍"


def sign(v, cut, up, down, flat):
    return up if v >= cut else down if v <= -cut else flat


def funding(f):
    total = f["total"]
    state = sign(total, 0.25, "變鬆", "變緊", "持平")
    parts = sorted(
        ((abs(v), k) for k, v in f["parts"].items() if v * total > 0), reverse=True
    )
    causes = [name for size, name in parts[:2] if size >= 0.7 * parts[0][0]]
    return state, f"資金目前{state}，" + (
        "主因是" + "、".join(causes) if causes else "各項影響互相抵銷"
    ) + "。"


def growth(r):
    return (
        "衰退"
        if r["value"] < 0
        else sign(r["value"] - r["now"], 3, "加速", "放慢", "持平")
    )


def volatility(p):
    for threshold, label in [
        (0.9, "很高"),
        (0.75, "偏高"),
        (0.25, "正常"),
        (0.1, "偏低"),
    ]:
        if p >= threshold:
            return label
    return "異常低"


def summary(d, sources, now, trial):
    state, headline = funding(d["funding"])
    fed = d["fed"]
    return dict(
        updated=now.strftime("%Y-%m-%d %H:%M"),
        sources=sources,
        sources_ok=all(s["ok"] for s in sources.values()),
        funding_state=state,
        headline=headline,
        export_est=d["growth"]["台灣出口"]["pct"],
        fed_state=sign(fed["value"] - fed["now"], 0.125, "偏升息", "偏降息", "偏不動"),
        vol_state=volatility(d["volatility"]["台股"]["percentile"]),
        trial=trial,
    )


def table(headers, rows):
    def row(values, tag):
        return (
            "<tr>"
            + "".join(f"<{tag}>{escape(str(v))}</{tag}>" for v in values)
            + "</tr>"
        )

    return (
        '<div class="scroll"><table><thead>'
        + row(headers, "th")
        + "</thead><tbody>"
        + "".join(row(r, "td") for r in rows)
        + "</tbody></table></div>"
    )


def ledger_html(forecasts, scores, revisions):
    if not forecasts:
        return "<p>尚無正式預測。每日試算不列入對帳。</p>"
    results = {r["id"]: r for r in scores}
    edits = defaultdict(list)
    for r in revisions:
        edits[r["id"]].append(f"{r['recorded_at'][:10]}　{float(r['actual']):.3f}")
    by_item = defaultdict(list)
    rows = []
    for r in reversed(forecasts):
        name = r["item"]
        s = results.get(r["id"])
        actual = ["待公布", "—", "—", "—"]
        if s:
            by_item[name].append(str(s["in_range"]) == "True")
            actual = [
                f"{float(s['actual']):.3f}",
                f"{float(s['error']):+.3f}",
                *[
                    "是" if str(s[k]) == "True" else "否"
                    for k in ("in_range", "beats_control")
                ],
            ]
        rows.append(
            [
                LABELS.get(name, name),
                r["base"],
                r["target"],
                *[f"{float(r[k]):.3f}" for k in ("estimate", "low", "high", "control")],
                *actual,
                "、".join(edits[r["id"]]) or "—",
                r["saved_at"],
                r["model"],
            ]
        )
    hits = [
        f"{LABELS.get(k, k)} {sum(v) / len(v):.1%}（{len(v)} 次）"
        for k, v in by_item.items()
        if len(v) >= 6
    ]
    return (
        "<p>誤差為估計減實際。出口、許可、放款與 CPI 用對數點，利率用百分點，波動用年化百分比。修正另列。</p><p>"
        + RANGE
        + "。</p>"
        + ("<p>區間命中率　" + "、".join(hits) + "</p>" if hits else "")
        + table(
            "項目 基準 目標 估計 下限 上限 對照 首次實際 誤差 落在範圍 優於對照 修正 存檔時間 版本".split(),
            rows,
        )
    )


def methods(d):
    rows = []
    for name in [*ECON, *MARKETS]:
        if name in MARKETS:
            r = d["volatility"][name]
            a, b = r["r2_mean"], r["r2_persist"]
        else:
            r = d["growth"][name] if name in GROWTH else d[name]
            a, b = r["r2"], None
        rows.append(
            [
                LABELS.get(name, name),
                a,
                b if b is not None else "—",
                "未勝過對照" if (b if b is not None else a) <= 0 else "勝過對照",
            ]
        )
    return f"""<p>模型 {VERSION}。資金指標將美股、信用利差、美元及美債十年期殖利率的半年變化按歷史標準差換算後等權平均。正數代表較寬鬆。</p>
    <p>出口與建築許可用三個月平均對數年增率，顯示時轉回百分比。放款看一年後年增，CPI 看當月月增，利率看三個月後。台美經濟數據及放款調查落後一個月，南韓兩個月，中國三個月。</p>
    <p>波動取近 5、20、60 日年化波動的對數，估計四週後的 20 日年化波動。≤ 0.01% 當缺值。美債用殖利率日差，其餘用對數報酬。不預測價格方向。</p>
    <p>經濟模型從第 97 筆起回測，以自身走勢對照。波動自 2005 年逐年檢驗，分別對照歷史平均與上月波動。表內為樣本外 R²，判定採經濟自身走勢或波動延續為準，≤ 0 表示未勝過對照。</p>
    {table(["項目", "自身走勢或平均", "波動延續", "回測"], rows)}
    <p>估計上下各取一次回測均方根誤差，波動在對數尺度計算。{RANGE}。</p>"""


def render(d, idx, records):
    g = d["growth"]
    tw = g["台灣出口"]
    v = d["volatility"]
    tv = v["台股"]
    c = d["cpi"]
    f = d["fed"]
    other = [
        [k, r["target"], f"{r['pct']:+.2f}%", f"{r['low']:+.2f}% ～ {r['high']:+.2f}%"]
        for k, r in g.items()
        if k != "台灣出口"
    ]
    loan = d["loans"]
    other.append(
        [
            "美國企業放款",
            loan["target"],
            f"{pct(loan['value']):+.2f}%",
            f"{pct(loan['value'] - loan['err']):+.2f}% ～ {pct(loan['value'] + loan['err']):+.2f}%",
        ]
    )
    markets = [
        [k, f"{r['value']:.2f}%", f"{r['percentile']:.1%}", volatility(r["percentile"])]
        for k, r in v.items()
        if k != "台股"
    ]
    dates = [
        [k, s["date"] or "—", "正常" if s["ok"] else "失敗，沿用"]
        for k, s in idx["sources"].items()
    ]
    stale = "、".join(
        f"{LABELS.get(k, k)}（{day}）" for k, day in d.get("stale", {}).items()
    )
    warning = (
        "<p role='alert'>來源未齊，沿用舊試算　"
        + escape(stale)
        + "。詳見資料日期。</p>"
        if stale
        else ""
    )
    if idx.get("pending"):
        missing = "、".join(LABELS.get(k, k) for k in idx["pending"])
        warning += (
            "<p role='alert'>基準期資料尚未公布，暫緩存檔並於下次重試　"
            + escape(missing)
            + "。</p>"
        )
    return f"""<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>潮信 Tidemark｜全球資金與半年後的景氣</title>
<style>
body{{font:16px/1.65 system-ui,sans-serif;color:#222;max-width:48rem;margin:2rem auto;padding:0 1.1rem;font-variant-numeric:tabular-nums}}
h1,h2,p{{margin:.35rem 0}}h1{{font-size:1.65rem}}h2{{font-size:1.15rem}}
header p,small,footer{{color:#555;font-size:.9rem}}section,footer{{border-top:1px solid #ccc;margin-top:1.1rem;padding-top:1rem}}
details{{margin:.4rem 0}}summary{{color:#145380;cursor:pointer}}.scroll{{overflow:auto}}table{{border-collapse:collapse;width:100%;font-size:.9rem}}
th,td{{padding:.35rem;text-align:right;white-space:nowrap;border-bottom:1px solid #ddd}}th:first-child,td:first-child{{text-align:left}}
[role=alert]{{color:#8b3400}}
@media(max-width:38rem){{.divider{{display:none}} .unit,main>section>p>small,.note{{display:block}}}}
</style></head><body>
<header><h1>潮信 Tidemark</h1><p>全球資金與半年後的景氣<span class="divider">　｜　</span><span class="unit">試算　{idx["updated"]} 台北時間</span></p></header>
<p><strong>{idx["headline"]}</strong> <span class="unit">指標 {d["funding"]["total"]:+.2f}</span></p>{warning}
<main><section><h2>半年後出口多強？</h2>
<p>{tw["target"]} 台灣出口年增估計 <strong>{tw["pct"]:+.2f}%</strong>，{growth(tw)}。</p>
<p>範圍 {tw["low"]:+.2f}% ～ {tw["high"]:+.2f}% <small>（{RANGE}）</small></p>
<details><summary>分項出口、美國建築許可與企業放款</summary>{table(["項目", "目標月", "年增估計", "範圍"], other)}<small>{RANGE}。</small></details></section>
<section><h2>通膨和利率往哪走？</h2>
<p>{c["base"]} 美國 CPI 月增估計 <strong>{c["value"]:+.2f}%</strong></p>
<p>{f["target"]} 聯準會利率估計 <strong>{f["value"]:.2f}%</strong>，{idx["fed_state"]}。</p>
<details><summary>汽油價格與利差</summary><p>美國汽油月均價變動 {c["gas"]:+.2f} 對數點。兩年期美債殖利率減政策利率 {d["spread"]:+.2f} 個百分點。</p></details></section>
<section><h2>接下來會不會大震盪？</h2>
<p>台股未來四週年化波動估計 <strong>{tv["value"]:.2f}%</strong>，{idx["vol_state"]}<span class="unit">（歷史百分位 {tv["percentile"]:.1%}）。</span></p>
<details><summary>其他九個市場</summary>{table(["市場", "年化波動", "歷史百分位", "判定"], markets)}</details></section>
<section><details><summary>對帳</summary>{ledger_html(*records)}</details>
<details><summary>方法與回測結果</summary>{methods(d)}</details>
<details><summary>資料日期與來源（{sum(s["ok"] for s in idx["sources"].values())} / {len(dates)}）</summary>
<p>FRED、Yahoo Finance、台灣景氣儀表出口資料。DTWEXM 與 DTWEXB 僅用於歷史銜接。</p>{table(["序列", "最新資料", "狀態"], dates)}</details></section></main>
<footer>僅供內部參考，非商業用途，非投資建議。{'<span class="note">本次試跑未寫入正式預測。</span>' if idx["trial"] else ""}</footer></body></html>
"""
