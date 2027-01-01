"""Rule-based Traditional Chinese labels and the static site."""

import json
from collections import defaultdict
from datetime import date, timedelta
from html import escape
from math import sin, tanh

from .calculate import ECON, GROWTH, MARKETS
from .ledger import VERSION
from .model import pct

LABELS = {"loans": "美國企業放款", "fed": "聯準會利率", "cpi": "美國 CPI 月增"}
SERIES = {
    "BAA10Y": "美國公司債利差",
    "DGS10": "美債 10 年殖利率",
    "DGS2": "美債 2 年殖利率",
    "DFF": "聯準會政策利率",
    "DTWEXB": "美元指數，舊版",
    "DTWEXM": "美元指數，舊版主要貨幣",
    "DTWEXBGS": "美元指數，廣義",
    "MORTGAGE30US": "美國 30 年房貸利率",
    "GASREGW": "美國汽油價格",
    "CPIAUCSL": "美國 CPI",
    "BUSLOANS": "美國企業放款",
    "PERMIT": "美國建築許可",
    "DRTSCILM": "美國放款標準",
    "XTEXVA01KRM667S": "南韓出口",
    "XTEXVA01CNM667S": "中國出口",
    "DEXJPUS": "日圓",
    "DEXTAUS": "台幣",
    "DCOILBRENTEU": "布蘭特原油",
    "tw_exports": "台灣出口分項",
    "TWII": "台股",
    "GSPC": "標普500",
    "SOX": "費半",
    "KS11": "韓股",
    "DXY": "美元指數",
    "GOLD": "黃金",
}
RANGE = "約三分之二機率落在這個範圍"


def sign(v, cut, up, down, flat):
    return up if v >= cut else down if v <= -cut else flat


def funding_state(total):
    return sign(total, 0.25, "變鬆", "變緊", "持平")


def causes(f):
    total = f["total"]

    parts = sorted(
        ((abs(v), k) for k, v in f["parts"].items() if v * total > 0), reverse=True
    )
    return [name for size, name in parts[:2] if size >= 0.7 * parts[0][0]]


def funding(f):
    state = funding_state(f["total"])
    causes_list = causes(f)
    return state, f"資金目前{state}，" + (
        "主因是" + "、".join(causes_list) if causes_list else "各項影響互相抵銷"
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
    return {
        "updated": now.strftime("%Y-%m-%d %H:%M"),
        "sources": sources,
        "sources_ok": all(s["ok"] for s in sources.values()),
        "funding_state": state,
        "headline": headline,
        "export_est": d["growth"]["台灣出口"]["pct"],
        "fed_state": sign(
            fed["value"] - fed["now"], 0.125, "偏升息", "偏降息", "偏不動"
        ),
        "vol_state": volatility(d["volatility"]["台股"]["percentile"]),
        "trial": trial,
    }


class Raw(str):
    """已經是 HTML 的儲存格，不再跳脫。"""


def table(headers, rows):
    def row(values, tag):
        return (
            "<tr>"
            + "".join(f"<{tag}>{v if isinstance(v, Raw) else escape(str(v))}</{tag}>" for v in values)
            + "</tr>"
        )

    return (
        '<div class="scroll" tabindex="0"><table><thead>'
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
    # 最新一批在前。同一批維持原順序，出口排在最前面。
    for r in sorted(forecasts, key=lambda r: r["saved_at"], reverse=True):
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
                r["saved_at"][:16].replace("T", " "),
                r["model"],
            ]
        )
    hits = [
        f'{LABELS.get(k, k)} <span title="{sum(v) / len(v):.1%}">{sum(v) / len(v):.0%}</span>（{len(v)} 次）'
        for k, v in by_item.items()
        if len(v) >= 6
    ]
    return (
        "<p>誤差為估計減實際。出口、許可、放款與 CPI 用對數點，利率用百分點，波動用年化百分比。修正另列。</p>"
        "<p>上方的年增率是換算後的百分比，這張表是對數點，所以同一筆估計的數字不同。震盪估計每週存一次，基準日是上週最後一個交易日，也會和上方每天更新的數字不同。</p><p>"
        + RANGE
        + "。</p><p class=\"swipe\">表格可以左右移動。</p>"
        + ("<p>區間命中率　" + "、".join(hits) + "</p>" if hits else "")
        + table(
            [
                "項目",
                "基準",
                "目標",
                "估計",
                "下限",
                "上限",
                "對照",
                "首次實際",
                "誤差",
                "落在範圍",
                "優於對照",
                "修正",
                "存檔時間",
                "版本",
            ],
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
                f"{a:.3f}",
                f"{b:.3f}" if b is not None else "—",
                "未勝過對照" if (b if b is not None else a) <= 0 else "勝過對照",
            ]
        )
    return f"""<p>模型 {VERSION}。資金指標將美股、信用利差、美元及美債十年期殖利率的半年變化按歷史標準差換算後等權平均。正數代表較寬鬆。</p>
    <p>出口與建築許可用三個月平均對數年增率，顯示時轉回百分比。放款看一年後年增，CPI 看當月月增，利率看三個月後。台美經濟數據及放款調查落後一個月，南韓兩個月，中國三個月。</p>
    <p>波動取近 5、20、60 日年化波動的對數，估計四週後的 20 日年化波動。≤ 0.01% 當缺值。美債用殖利率日差，其餘用對數報酬。不預測價格方向。</p>
    <p>經濟模型從第 97 筆起回測，以自身走勢對照。波動自 2005 年逐年檢驗，分別對照歷史平均與上月波動。表內為樣本外 R²，判定採經濟自身走勢或波動延續為準，≤ 0 表示未勝過對照。</p>
    {table(["項目", "自身走勢或平均", "波動延續", "回測"], rows)}
    <p>估計上下各取一次回測均方根誤差，波動在對數尺度計算。{RANGE}。</p>"""


# 首屏句型由原判定函式組成。門檻和 data/index.json 完全共用。
EXPORT_LINES = {
    "加速": "出口會加速。",
    "放慢": "出口會放慢。",
    "持平": "出口增速持平。",
    "衰退": "出口將衰退。",
}
FACTOR_WORDS = {
    "美股": ("走高", "走低"),
    "信用利差": ("縮小", "擴大"),
    "美元": ("走弱", "走強"),
    "十年期殖利率": ("下降", "上升"),
}


def percent(value, digits=0):
    rounded = round(float(value), digits)
    return f"{rounded or 0:.{digits}f}%".replace("-", "−")


def month(period):
    return f"{period[:4]} 年 {int(period[5:7])} 月"


def signed(value, digits=2):
    return f"{value:+.{digits}f}".replace("-", "−")


def headline(d):
    state = funding_state(d["funding"]["total"])
    return "資金" + state + "，", EXPORT_LINES[growth(d["growth"]["台灣出口"])]


def gateway(d):
    tw, fed, cpi = d["growth"]["台灣出口"], d["fed"], d["cpi"]
    return {
        "title": "".join(headline(d)),
        "copy": explanation(d),
        "export": {k: tw[s] for k, s in [("now", "now_pct"), ("est", "pct"), ("low", "low"), ("high", "high"), ("target", "target")]},
        "fed": {"now": fed["now"], "est": fed["value"], "target": fed["target"]},
        "cpi": {"est": cpi["value"], "target": cpi["base"]},
    }


def reason(f):
    state = funding_state(f["total"])
    names = causes(f)
    if state == "持平":
        return "四項指標合計接近平均水位，全球資金大致持平。"
    if not names:
        return f"全球資金{state}。"
    words = [n + FACTOR_WORDS[n][f["parts"][n] < 0] for n in names]
    if set(names) == {"美元", "十年期殖利率"}:
        desc = "美元和十年期殖利率" + ("上升" if state == "變緊" else "下降")
    else:
        desc = "、".join(words)
    return f"{desc}，讓全球資金{state}。"


def explanation(d):
    r = d["growth"]["台灣出口"]
    a, b = percent(r["now_pct"]), percent(r["pct"])
    verb = "升到" if r["pct"] > r["now_pct"] else "降到"
    change = f"從現在的 {a} {verb} {b}" if a != b else f"維持在 {b}"
    return f"{reason(d['funding'])}台灣出口年增率估計{change}，約三分之二機率落在 {percent(r['low'])} 到 {percent(r['high'])}。"


def sea_description(d):
    f = d["funding"]
    v = d["volatility"]["台股"]
    r = d["growth"]["台灣出口"]
    direction = "高於" if f["total"] > 0 else "低於" if f["total"] < 0 else "等於"
    return (
        f"資金{funding_state(f['total'])}，海水{direction}平均水位。"
        f"台股波動位於歷史第 {round(v['percentile'] * 100)} 百分位，浪幅{volatility(v['percentile'])}。"
        f"沙灘上的潮痕記錄最近 {len(d['funding_history'])} 個月的資金狀態。"
        f"虛線從現在出口年增 {percent(r['now_pct'])} 通往 {month(r['target'])} 估計 {percent(r['pct'])}，橫向刻度固定為負百分之二十到百分之六十。"
    )


def level(value):
    return 0.104 * tanh(value * 1.28)


def export_position(value):
    return max(0, min(1, (value + 20) / 80))


def shoreline(x, mobile):
    v = max(0, min(1, (x - 0.03) / 0.87))
    if mobile:
        return 0.505 + 0.077 * sin(x * 4.2 - 2.23) + 0.084 * x - 0.019 * sin(x * 10)
    return (
        0.344
        + 0.306 * v * v * (3 - 2 * v)
        + 0.051 * sin(x * 10.8 + 1)
        + 0.024 * sin(x * 16.4 - 0.8)
    )


def track_svg(d, mobile):
    r = d["growth"]["台灣出口"]
    tag = "phone" if mobile else "wide"
    amt = level(d["funding"]["total"])

    def route(fn, last=1):
        return "M" + " ".join(
            f"{x * 1000:.1f},{fn(x) * 600:.1f}"
            for x in (last * i / 114 for i in range(115))
        )

    contour = route(
        lambda x: shoreline(x, mobile) + 0.005 * sin(35 * x) + 0.003 * sin(64 * x + 0.8)
    )
    marks = []
    for n, row in enumerate(d["funding_history"]):
        y = level(row["total"])
        kind = "under" if y < amt else "dry"
        if n == len(d["funding_history"]) - 1:
            kind += " picked"
        marks.append(
            f'<use href="#{tag}line" class="trace {kind}" data-month="{n}" y="{600 * y:.2f}"/>'
        )
    left, width = (0.1, 0.8) if mobile else (0.535, 0.395)
    start = left + width * export_position(r["now_pct"])
    end = left + width * export_position(r["pct"])
    startY, endY = (0.825, 0.942) if mobile else (0.837, 0.966)
    # 六道虛線的末端依序連接兩個位置，不產生中間月份預測。
    dash = []
    for i in range(1, 7):
        t = i / 6
        at = start * (1 - t) + end * t
        height = startY * (1 - t) + endY * t

        def dune(x, height=height, at=at, t=t):
            offset = 0.021 * sin(13 * x) + 0.008 * sin(34 * x)
            if mobile:
                return height + offset * (at - x)
            arc = max(0, min(1, (x - 0.235) / 0.3))
            return (
                (0.51 + t * 0.054) * (1 - arc * arc * (3 - 2 * arc))
                + height * arc * arc * (3 - 2 * arc)
                + offset * (at - x)
            )

        dash.append(f'<path class="dash d{i}" d="{route(dune, at)}"/>')

    def pin(x, y, label, kind):
        align = "right" if x > 0.755 else "left" if x < 0.245 else "center"
        return f'<span class="pin {kind} {align}" style="left:{x * 100:.4f}%;top:{y * 100:.2f}%"><b>{label}</b></span>'

    return f"""<div class="map {tag}" aria-hidden="true">
    <svg viewBox="0 0 1000 600" preserveAspectRatio="none">
    <defs><path id="{tag}line" d="{contour}" vector-effect="non-scaling-stroke"/></defs>
    <g class="old">{"".join(marks)}</g>
    <use class="mean" href="#{tag}line"/>
    {"".join(dash)}
    </svg>
    <span class="average" style="top:{shoreline(0.08, mobile) * 100:.2f}%">平均水位</span>
    {pin(start, startY, "現在 " + percent(r["now_pct"]), "now")}
    {pin(end, endY, month(r["target"]) + " " + percent(r["pct"]), "then")}
    </div>"""


def hero(d, idx):
    tw = d["growth"]["台灣出口"]
    f = d["funding"]
    hist = d["funding_history"]
    monthdata = [(r["month"], r["total"], funding_state(r["total"])) for r in hist]
    line1, line2 = headline(d)
    nav = "".join(
        f'<a href="#{k}">{s}</a>'
        for k, s in [
            ("exports", "出口"),
            ("prices", "通膨利率"),
            ("vol", "震盪"),
            ("funds", "資金"),
            ("results", "對帳"),
            ("method", "方法"),
        ]
    )
    stale = d.get("stale", {})
    warning = ""
    if stale:
        item, day = next(iter(stale.items()))
        name = {"funding": "資金", **LABELS}.get(item, item)
        warning = f'<a class="warn" href="#sources">{name}{"等" if len(stale) > 1 else ""}沿用 {day} 試算</a>'
    elif not idx["sources_ok"] or idx.get("pending"):
        warning = '<a class="warn" href="#sources">資料未齊，查看來源</a>'
    return f"""<section class="hero" id="top" aria-label="潮信試算">
    <div id="tide" style="--shift:{level(f["total"]) * 100:.4f}%" data-funding="{f["total"]}" data-vol="{d["volatility"]["台股"]["percentile"]}">
    <div class="water" role="img" aria-label="{sea_description(d)}">
    <picture><source media="(max-width:760px)" srcset="web/mobile.jpg"><img fetchpriority="high" src="web/fallback.jpg" alt=""></picture>
    <canvas aria-hidden="true"></canvas></div>
    {track_svg(d, False)}{track_svg(d, True)}
    </div>
    <header><a class="mark" href="#top">潮信 <i>Tidemark</i><small>資金景氣預測</small></a><nav aria-label="段落">{nav}</nav></header>
    <div class="scrub" hidden><label for="months">潮痕</label>
    <input id="months" aria-label="選取資金月份" type="range" min="0" max="{max(0, len(hist) - 1)}" value="{max(0, len(hist) - 1)}" step="1">
    <output for="months" id="chosen"></output><button hidden id="pause" type="button">暫停</button></div>
    <script id="history" type="application/json">{json.dumps(monthdata, ensure_ascii=False)}</script>
    <div class="words"><h1 class="{"long" if len(line2) > 6 else "normal"}"><span>{line1}</span><span>{line2}</span></h1>
    <div class="lead"><div><p class="copy">{explanation(d)}</p>
    <p class="update">更新 {d["today"]}，每天早上 8 點 {warning}</p></div>
    <div class="reading"><div class="num">{percent(tw["pct"])}</div><p>{month(tw["target"])}台灣出口年增估計</p></div></div></div></section>"""


def band(id_, name, title, body):
    return f'<section class="band" id="{id_}"><div class="page"><div class="kicker">{name}<a href="#top">回頁首</a></div><h2>{title}</h2>{body}</div></section>'


def series_chart(series, projection=None):
    """One time axis, including publication lag. Labels stay at CSS text size."""
    if not series:
        return "<p>歷史資料尚未到齊。</p>"
    from math import ceil, floor

    keys = list(series)
    values = list(series.values())

    def offset(s):
        return 12 * int(s[:4]) + int(s[5:]) - 12 * int(keys[0][:4]) - int(keys[0][5:])

    horizon = offset(projection["target"] if projection else keys[-1])

    def x(k):
        return 1000 * offset(k) / max(horizon, 1)

    if projection:
        extra = [projection[k] for k in ("low", "high", "pct", "control_pct")]
        lo = 10 * floor(min(0, *values, *extra) / 10)
        hi = max(10, 10 * ceil(max(0, *values, *extra) / 10))
        ticks = [lo, (hi + lo) / 2, hi]
        fmt = percent
    else:
        hi = max(1, ceil(max(abs(v) for v in values) * 2) / 2)
        lo = -hi
        ticks = [lo, 0, hi]

        def fmt(v):
            return f"{v:g}".replace("-", "−")

    def y(v):
        return 300 * (hi - v) / (hi - lo)

    curve = " ".join(f"{x(k):.2f},{y(v):.2f}" for k, v in series.items())
    grid = "".join(
        f'<span class="gridline" style="top:{y(v) / 3}%"><i>{fmt(v)}</i></span>'
        for v in ticks
    )
    last = f"{x(keys[-1]):.2f},{y(values[-1]):.2f}"
    art = f'<polygon fill="currentColor" opacity=".07" points="0,{y(0)} {curve} {x(keys[-1])},{y(0)}"/><polyline points="{curve}" class="actual"/>'
    pins = [(keys[-1], values[-1])]
    if projection:
        r = projection
        art += f"""<polygon class="interval" points="{last} 1000,{y(r["high"])} 1000,{y(r["low"])}"/>
        <path class="project" d="M{last} L1000 {y(r["pct"])}"/>
        <path class="control" d="M{last} L1000 {y(r["control_pct"])}"/>
        <path class="bound" d="M1000 {y(r["high"])}V{y(r["low"])}"/>"""
        pins.append((r["target"], r["pct"]))
    dots = "".join(
        f'<i class="point" style="top:{y(v) / 3}%;left:{x(k) / 10}%"></i>'
        for k, v in pins
    )
    dates = (
        [keys[0], keys[-1], projection["target"]]
        if projection
        else [keys[0], keys[len(keys) // 2], keys[-1]]
    )
    xticks = "".join(f'<span style="left:{x(k) / 10}%">{k}</span>' for k in dates)
    readings = "、".join(f"{k} {fmt(v)}" for k, v in series.items())
    return f"""<figure class="timeline"><div class="plot" role="img" aria-label="{readings}">
      {grid}<svg preserveAspectRatio="none" viewBox="0 0 1000 300">{art}</svg>{dots}
      <div class="xticks">{xticks}</div></div></figure>"""


def exports_band(d):
    r = d["growth"]["台灣出口"]
    rows = [
        [
            name,
            month(row["target"]),
            percent(row["now_pct"]),
            percent(row["pct"]),
            percent(row["low"]) + " ～ " + percent(row["high"]),
        ]
        for name, row in d["growth"].items()
        if name != "台灣出口"
    ]
    loan = d["loans"]
    rows.append(
        [
            "美國企業放款",
            month(loan["target"]),
            percent(pct(loan["now"])),
            percent(pct(loan["value"])),
            percent(pct(loan["value"] - loan["err"]))
            + " ～ "
            + percent(pct(loan["value"] + loan["err"])),
        ]
    )
    title = {
        "衰退": "半年後，出口可能衰退。",
        "持平": "出口增速大致持平。",
        "加速": "半年後，出口成長加快。",
        "放慢": "半年後，出口成長放慢。",
    }[growth(r)]
    return band(
        "exports",
        "出口與放款",
        title,
        f"""
    <p class="intro">台灣出口目前年增 {percent(r["now_pct"])}。{month(r["target"])}估計為 {percent(r["pct"])}，範圍 {percent(r["low"])} 到 {percent(r["high"])}。{RANGE}。</p>
    <div class="legend"><span>過去兩年實際年增率</span><span>估計 {percent(r["pct"])}</span><span>只看自己走勢 {percent(r["control_pct"])}</span></div>
    {series_chart(d["export_history"], r)}
    <p class="foot">色帶是估計範圍。虛線只連接最新實際值與目標月，沒有逐月預測。</p>
    <h3>各項年增率</h3><div class="related">{table(["項目", "目標月", "現在", "估計", "範圍"], rows)}</div>
    <p class="foot">出口與建築許可看半年後，企業放款看一年後。{RANGE}。</p>""",
    )


def prices_band(d, idx):
    c, f = d["cpi"], d["fed"]
    direction = "下降" if c["value"] < 0 else "上升" if c["value"] > 0 else "持平"
    return band(
        "prices",
        "通膨與利率",
        f"美國物價{direction}，<wbr>聯準會{idx['fed_state']}。",
        f"""
    <div class="pair">
    <div><p>{month(c["base"])}美國 CPI 月增估計</p><div class="num">{percent(c["value"], 1)}</div>
    <p>美國汽油月均價{"下降" if c["gas"] < 0 else "上升"} {percent(abs(pct(c["gas"])))}。只看 CPI 自己的走勢，估計月增 {percent(c["control"], 1)}。</p></div>
    <div><p>{month(f["target"])}聯準會利率估計</p><div class="num">{percent(f["value"], 2)}</div>
    <p>目前利率為 {percent(f["now"], 2)}。兩年期美債殖利率與政策利率相差 {signed(d["spread"])} 個百分點。</p></div></div>
    <div class="rate"><span>現在　{percent(f["now"], 2)}</span>
    <svg viewBox="0 0 600 84" aria-hidden="true" preserveAspectRatio="none"><path d="M0 42H600" stroke="currentColor" opacity=".45" stroke-dasharray="4 6"/>
    <path d="M0 42L600 {42 - 37 * tanh((f["value"] - f["now"]) * 3):.2f}" stroke="currentColor" stroke-width="3" vector-effect="non-scaling-stroke"/></svg>
    <span>三個月後　{percent(f["value"], 2)}</span></div>""",
    )


def volatility_band(d, idx):
    v = d["volatility"]
    rows = []
    for name, r in sorted(v.items(), key=lambda entry: -entry[1]["percentile"]):
        rank = r["percentile"] * 100
        rows.append(f"""<li><strong>{name}</strong><span class="meter"><i style="left:{rank}%"></i></span>
        <span>{round(rank)} · {volatility(r["percentile"])}</span><span>{percent(r["value"])}</span></li>""")
    return band(
        "vol",
        "震盪",
        f"台股未來四週的波動<wbr>{idx['vol_state']}。",
        f"""
    <p class="intro">估計年化波動為 {percent(v["台股"]["value"])}，歷史中位數為 {percent(v["台股"]["median"])}。百分位愈高，代表震盪幅度愈大。模型不判斷價格方向。</p>
    <ul class="markets"><li><span>市場</span><span class="ruler"><i>0</i><i>25</i><i>50</i><i>75</i><i>100</i></span><span>歷史百分位</span><span>年化波動</span></li>{"".join(rows)}</ul>
    <p class="foot">各市場與自身歷史比較。美債採十年期殖利率變動，其餘市場採對數報酬。</p>""",
    )


def funds_band(d, idx):
    f = d["funding"]
    extent = max([abs(v) for v in f["parts"].values()] + [0.01])
    rows = []
    for name, value in f["parts"].items():
        w = 50 * abs(value) / extent
        rows.append(
            f'<li><span>{name}</span><span class="balance"><i style="width:{w:.4f}%;left:{50 - w if value < 0 else 50:.4f}%"></i></span><b>{signed(value)}</b></li>'
        )
    history = {v["month"]: v["total"] for v in d["funding_history"]}
    return band(
        "funds",
        "資金",
        f"全球資金{idx['funding_state']}。",
        f"""
    <p class="intro">{idx["headline"]}四項等權平均為 {signed(f["total"])}。向左的長條代表資金收緊，向右代表放鬆。</p>
    <ul class="forces"><li><span>因子</span><span class="ruler"><i>變緊</i><i>0</i><i>變鬆</i></span><span>力道</span></li>{"".join(rows)}</ul>
    <h3>過去三年的資金水位</h3>{series_chart(history)}
    <p class="foot">零是平均水位。指標達 +0.25 時判為變鬆，降至 −0.25 時判為變緊，其餘為持平。</p>""",
    )


def result_band(d, records):
    forecasts, scores, _revisions = records
    if scores:
        title = f"已有 {len(scores)} 筆預測揭曉。"
        note = "每個項目分開核對。下表列出首次公布的實際值與後續修正。"
    elif any(r["item"] == "cpi" for r in forecasts):
        row = min(
            (r for r in forecasts if r["item"] == "cpi"), key=lambda r: r["target"]
        )
        following = (
            date.fromisoformat(row["target"] + "-01") + timedelta(days=32)
        ).replace(day=1)
        title = f"預計&nbsp;{following.month}&nbsp;月揭曉<wbr>第一筆結果。"
        note = f"{month(row['target'])}美國 CPI 公布後，下一次取得資料就會對帳。"
    elif forecasts:
        title = "等待第一批結果。"
        row = min(
            forecasts,
            key=lambda r: r["target"] + "-31" if len(r["target"]) == 7 else r["target"],
        )
        note = f"最早的目標期是 {row['target']}（{LABELS.get(row['item'], row['item'])}）。實際值公布後，下一次取得資料就會對帳。"
    else:
        title = "第一批結果<wbr>何時揭曉？"
        base = date.fromisoformat(d["today"]).replace(day=1)
        following = (base + timedelta(days=32)).replace(day=1)
        note = f"預計 {following.year} 年 {following.month} 月公布 {base.month} 月美國 CPI 後，最先核對這筆月增估計。若未及存檔，公布後不補做預測。"
    return band(
        "results", "對帳", title, f'<p class="intro">{note}</p>' + ledger_html(*records)
    )


def method_band(d, idx):
    dates = [
        [Raw(f"{SERIES[k]}<small>{k}</small>") if k in SERIES else k, s["date"] or "尚無資料", "正常" if s["ok"] else "失敗，沿用前值"]
        for k, s in idx["sources"].items()
    ]
    stale = "、".join(
        f"{LABELS.get(k, k)}（{v}）" for k, v in d.get("stale", {}).items()
    )
    pending = "、".join(LABELS.get(k, k) for k in idx.get("pending", []))
    notice = (f"<p>沿用舊試算　{escape(stale)}</p>" if stale else "") + (
        f"<p>資料未齊，待補存檔　{escape(pending)}</p>" if pending else ""
    )
    return band(
        "method",
        "方法與資料日期",
        "每筆估計都和<wbr>對照組比較。",
        f"""
    <div class="prose">{methods(d)}</div>
    <div id="sources"><h3>資料來源與最新日期</h3><p>台北時間 {idx["updated"]} 更新。{sum(s["ok"] for s in idx["sources"].values())} / {len(dates)} 個來源正常。</p>{notice}
    <p>經濟、匯率與利率來自 FRED。台股、費半、標普、韓股、美元指數與黃金來自 Yahoo Finance。台灣出口分項來自台灣景氣監測。DTWEXM 和 DTWEXB 僅用於銜接美元指數歷史。</p>
    {table(["序列", "最新資料", "狀態"], dates)}</div>
    <footer>潮信 Tidemark　僅供內部參考，非商業用途，非投資建議。</footer>""",
    )


def render(d, idx, records):
    return f"""<!doctype html>
<html lang="zh-Hant-TW"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow,noarchive">
<title>潮信 Tidemark｜資金景氣預測</title>
<link rel="icon" type="image/svg+xml" href="web/icon.svg"><link rel="apple-touch-icon" href="web/icon-180.png">
<link rel="stylesheet" href="web/site.css">
<link rel="preload" as="font" href="web/serif.woff2" type="font/woff2" crossorigin>
<link rel="preload" as="font" href="web/sans.woff2" type="font/woff2" crossorigin>
<script defer src="web/tide.js"></script>
</head><body><main>{hero(d, idx)}
{exports_band(d)}{prices_band(d, idx)}{volatility_band(d, idx)}{funds_band(d, idx)}{result_band(d, records)}{method_band(d, idx)}
</main></body></html>"""
