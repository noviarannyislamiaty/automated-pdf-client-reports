"""KPI computation and month-over-month (MoM) deltas.

Definitions (all ratios return None when the denominator is zero):
  CTR             = clicks / impressions
  conversion_rate = conversions / sessions
  CPA             = ad_spend / conversions          (cost per acquisition)
  ROAS            = revenue / ad_spend              (return on ad spend)
  AOV             = revenue / conversions           (average order value)
Deltas:
  pct_change      = (current - previous) / previous (None if previous == 0)
  pp_change       = (current - previous) * 100      (percentage points, rates only)
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from .loader import METRIC_COLUMNS

RATE_KPIS = {"ctr", "conversion_rate"}
# For these KPIs a decrease is good news.
LOWER_IS_BETTER = {"cpa"}
# Spend going up or down is neither good nor bad by itself: shown without color.
NEUTRAL_KPIS = {"ad_spend", "impressions"}

KPI_LABELS = {
    "sessions": "Sessions",
    "conversions": "Conversions",
    "revenue": "Revenue",
    "ad_spend": "Ad spend",
    "impressions": "Impressions",
    "clicks": "Clicks",
    "ctr": "Click-through rate",
    "conversion_rate": "Conversion rate",
    "cpa": "Cost per acquisition",
    "roas": "Return on ad spend",
    "aov": "Average order value",
}

KPI_ORDER = ["revenue", "conversions", "sessions", "conversion_rate", "ad_spend",
             "roas", "cpa", "aov", "ctr"]


def safe_div(num: float, den: float) -> float | None:
    return None if den == 0 else num / den


def pct_change(cur: float | None, prev: float | None) -> float | None:
    if cur is None or prev is None or prev == 0:
        return None
    return (cur - prev) / prev


def derive(totals: dict[str, float]) -> dict[str, float | None]:
    """Add derived KPIs to a dict of summed base metrics."""
    out: dict[str, float | None] = {k: float(totals[k]) for k in METRIC_COLUMNS}
    out["ctr"] = safe_div(totals["clicks"], totals["impressions"])
    out["conversion_rate"] = safe_div(totals["conversions"], totals["sessions"])
    out["cpa"] = safe_div(totals["ad_spend"], totals["conversions"])
    out["roas"] = safe_div(totals["revenue"], totals["ad_spend"])
    out["aov"] = safe_div(totals["revenue"], totals["conversions"])
    return out


@dataclass
class KpiDelta:
    key: str
    current: float | None
    previous: float | None
    pct: float | None
    pp: float | None = None

    @property
    def label(self) -> str:
        return KPI_LABELS[self.key]

    @property
    def is_improvement(self) -> bool | None:
        if self.key in NEUTRAL_KPIS:
            return None
        change = self.pp if self.key in RATE_KPIS else self.pct
        if change is None or change == 0:
            return None
        return (change < 0) if self.key in LOWER_IS_BETTER else (change > 0)


@dataclass
class ClientReportData:
    client_id: str
    client_name: str
    industry: str
    account_manager: str
    month: str
    previous_month: str
    current: dict[str, float | None]
    previous: dict[str, float | None]
    deltas: dict[str, KpiDelta]
    monthly: pd.DataFrame                    # one row per month with derived KPIs
    channels: pd.DataFrame                   # current vs previous by channel
    extras: dict = field(default_factory=dict)


def monthly_totals(client_metrics: pd.DataFrame) -> pd.DataFrame:
    grouped = client_metrics.groupby("month", sort=True)[METRIC_COLUMNS].sum()
    records = []
    for month, row in grouped.iterrows():
        rec = {"month": month, **derive(row.to_dict())}
        records.append(rec)
    return pd.DataFrame(records)


def compute_deltas(cur: dict, prev: dict) -> dict[str, KpiDelta]:
    deltas = {}
    for key in KPI_ORDER:
        c, p = cur.get(key), prev.get(key)
        pp = None
        if key in RATE_KPIS and c is not None and p is not None:
            pp = (c - p) * 100
        deltas[key] = KpiDelta(key, c, p, pct_change(c, p), pp)
    return deltas


def channel_breakdown(client_metrics: pd.DataFrame, month: str, previous: str) -> pd.DataFrame:
    sub = client_metrics[client_metrics["month"].isin([month, previous])]
    piv = sub.pivot_table(index="channel", columns="month",
                          values=["revenue", "conversions", "sessions", "ad_spend"],
                          aggfunc="sum", fill_value=0)
    out = pd.DataFrame(index=piv.index)
    for metric in ["sessions", "conversions", "revenue", "ad_spend"]:
        out[f"{metric}_cur"] = piv[(metric, month)] if (metric, month) in piv else 0
        out[f"{metric}_prev"] = piv[(metric, previous)] if (metric, previous) in piv else 0
    out["revenue_pct"] = [pct_change(c, p) for c, p in zip(out["revenue_cur"], out["revenue_prev"])]
    total = out["revenue_cur"].sum()
    out["revenue_share"] = out["revenue_cur"] / total if total else 0.0
    return out.reset_index().sort_values("revenue_cur", ascending=False).reset_index(drop=True)


def build_client_report_data(clients: pd.DataFrame, metrics: pd.DataFrame, client_id: str,
                             month: str | None = None) -> ClientReportData:
    info = clients.loc[clients["client_id"] == client_id]
    if info.empty:
        raise KeyError(f"unknown client_id {client_id}")
    info = info.iloc[0]
    cm = metrics[metrics["client_id"] == client_id]
    if cm.empty:
        raise ValueError(f"no metrics rows for {client_id}")
    months = sorted(cm["month"].unique())
    month = month or months[-1]
    if month not in months:
        raise ValueError(f"month {month} not present for {client_id}")
    previous = str(pd.Period(month, freq="M") - 1)
    if previous not in months:
        raise ValueError(f"previous month {previous} missing for {client_id}; cannot compute MoM")
    monthly = monthly_totals(cm[cm["month"] <= month])
    cur = monthly.set_index("month").loc[month].to_dict()
    prev = monthly.set_index("month").loc[previous].to_dict()
    cur = {k: (None if pd.isna(v) else v) for k, v in cur.items()}
    prev = {k: (None if pd.isna(v) else v) for k, v in prev.items()}
    return ClientReportData(
        client_id=client_id,
        client_name=str(info["client_name"]),
        industry=str(info.get("industry", "")),
        account_manager=str(info.get("account_manager", "")),
        month=month,
        previous_month=previous,
        current=cur,
        previous=prev,
        deltas=compute_deltas(cur, prev),
        monthly=monthly,
        channels=channel_breakdown(cm, month, previous),
    )
