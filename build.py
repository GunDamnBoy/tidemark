"""Build locally in isolation. The workflow publishes one validated Git commit."""

import argparse
import json
import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from engine import history, ledger, page, sources
from engine.calculate import ECON, GROWTH, MARKETS, Model
from engine.model import last

ROOT = Path(__file__).resolve().parent
TAIPEI = ZoneInfo("Asia/Taipei")
FILES = [
    "index.html",
    "data/index.json",
    "data/daily.json",
    *["data/" + k + ".csv" for k in ledger.HEADERS],
]


def load_json(path):
    return json.loads(path.read_text(encoding="utf8")) if path.exists() else {}


def dump(path, obj):
    path.write_text(
        json.dumps(obj, allow_nan=False, ensure_ascii=False, indent=2) + "\n",
        encoding="utf8",
    )


def done(index, day):
    return (
        index.get("updated", "")[:10] == str(day)
        and index.get("sources_ok")
        and not index.get("trial", True)
        and not index.get("pending")
    )


def verify(stage, root):
    ledger.validate(stage / "data", root / "data")
    daily = load_json(stage / "data/daily.json")
    idx = load_json(stage / "data/index.json")
    if (
        set(daily["volatility"]) != set(MARKETS)
        or set(daily["growth"]) != set(GROWTH)
        or set(idx["sources"]) != set(sources.NAMES)
        or idx["updated"][:10] != daily["today"]
    ):
        raise ValueError("incomplete output")
    for item in [*ECON, *MARKETS]:
        record = (
            daily["growth"].get(item)
            or daily["volatility"].get(item)
            or daily.get(item)
        )
        if not isinstance(record["value"], (int, float)):
            raise ValueError(item)
    html = (stage / "index.html").read_text()
    if (
        "noindex" not in html
        or idx["headline"] not in html
        or not html.strip().endswith("</html>")
    ):
        raise ValueError("invalid page")


def install(stage, root, backup):
    # Only the offline working tree changes here. Roll back even a partial file move.
    moved = []
    try:
        for name in FILES:
            dst = root / name
            if dst.exists():
                if dst.read_bytes() == (stage / name).read_bytes():
                    continue
                (backup / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(dst, backup / name)
            os.replace(stage / name, dst)
            moved.append(name)
    except BaseException:
        for name in reversed(moved):
            if (backup / name).exists():
                os.replace(backup / name, root / name)
            else:
                (root / name).unlink()
        raise


def build(root, now, trial=None, inputs=None, fetch=sources.download):
    day = now.date()
    old = load_json(root / "data/index.json")
    if trial is None and done(old, day):
        return "skip"
    if trial is not None and trial.exists():
        raise ValueError("試跑請指定新的目錄")
    if inputs and trial is None:
        raise ValueError("離線資料僅供試跑")
    parent = trial.parent if trial is not None else root
    with tempfile.TemporaryDirectory(prefix=".stage-", dir=parent) as tmp:
        tmp = Path(tmp)
        raw = tmp / "raw"
        raw.mkdir()
        stage = tmp / "site"
        data = stage / "data"
        data.mkdir(parents=True)
        for kind in ledger.HEADERS:
            shutil.copy2(root / f"data/{kind}.csv", data)
        series, meta = sources.collect(
            inputs or raw, day, old.get("sources"), None if inputs else fetch
        )
        model = Model(series, day)
        previous = load_json(root / "data/daily.json")
        daily = model.daily(previous)
        if "fed" in daily.get("stale", {}):
            daily["spread"] = previous["spread"]
        else:
            diff = last(model.series("DGS2")) - last(model.series("DFF"))
            daily["spread"] = float(diff.loc[daily["fed"]["base"]])
        history.attach(model, daily, previous)
        idx = page.summary(daily, meta, now, trial is not None)
        if trial is None:
            pending = []
            records = ledger.update(data, model, now, pending)
            if pending:
                idx["pending"] = pending
            # 日軌門面讀這兩段：近 30 次更新日，以及和首屏相同的句子與數字。
            seen = [r for r in old.get("days", []) if r["date"] != str(day)]
            idx["days"] = [{"date": str(day)}, *seen][:30]
            idx["hero"] = page.gateway(daily)
        else:
            records = tuple(ledger.read(data, k) for k in ledger.HEADERS)
        dump(data / "daily.json", daily)
        dump(data / "index.json", idx)
        (stage / "index.html").write_text(
            page.render(daily, idx, records), encoding="utf8"
        )
        verify(stage, root)
        if trial is None:
            install(stage, root, tmp / "old")
        else:
            shutil.copytree(ROOT / "web", stage / "web")
            os.rename(stage, trial)
    return "ok" if idx["sources_ok"] and not idx.get("pending") else "partial"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--trial", type=Path, metavar="NEW_DIRECTORY")
    mode.add_argument(
        "--publish", action="store_true", help="更新本機工作樹，由 Actions 一次推送"
    )
    parser.add_argument("--inputs", type=Path, help="試跑專用的本機資料目錄")
    args = parser.parse_args()
    state = build(ROOT, datetime.now(TAIPEI), args.trial, args.inputs)
    print(state)
