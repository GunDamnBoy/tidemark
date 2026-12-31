"""Read-only presentation series, kept outside Model.daily and the ledger."""

from .calculate import Missing
from .model import pct


def attach(model, daily, previous):
    try:
        factors = model.factors.dropna().tail(36)
        daily["funding_history"] = [
            {"month": str(month), "total": float(row.mean()), **row.to_dict()}
            for month, row in factors.iterrows()
        ]
    except Missing:
        daily["funding_history"] = previous.get("funding_history", [])
    try:
        series = model.observed("台灣出口").dropna().tail(24)
        daily["export_history"] = {str(k): pct(v) for k, v in series.items()}
    except Missing:
        daily["export_history"] = previous.get("export_history", {})
