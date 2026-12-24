"""Deterministic, rule-based narrative ("insight") generation.

Every sentence is produced by an explicit rule with fixed thresholds, so the
same input always gives the same text and every claim can be traced back to
a number in the KPI table.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .formatting import kpi_value, money, month_label, pct
from .kpis import ClientReportData

# Thresholds (documented in README).
FLAT_BAND = 0.01             # |change| below 1% is "steady"
CONV_RATE_DROP_PP = 0.20     # conversion-rate drop that is worth flagging
CPA_RISE_FLAG = 0.15         # CPA up more than 15% is flagged
CPA_FALL_PRAISE = 0.10       # CPA down more than 10% is praised
ROAS_BREAK_EVEN = 1.0
ROAS_STRONG = 4.0
AOV_MOVE = 0.10
CHANNEL_MOVE = 0.30          # channel revenue swing worth calling out


@dataclass(frozen=True)
class Insight:
    rule_id: str
    tone: str          # "positive" | "negative" | "warning" | "neutral"
    priority: int      # lower = more important
    text: str


@dataclass
class Narrative:
    headline: str
    summary: str
    insights: list[Insight]
    recommendations: list[str]
    source: str = "rules"            # "rules" or "llm"
    meta: dict = field(default_factory=dict)


def _direction(change: float | None) -> str:
    if change is None:
        return "n/a"
    if abs(change) < FLAT_BAND:
        return "flat"
    return "up" if change > 0 else "down"


def rule_revenue_headline(d: ClientReportData) -> Insight:
    delta = d.deltas["revenue"]
    cur = money(delta.current)
    dirn = _direction(delta.pct)
    if dirn == "up":
        return Insight("revenue_up", "positive", 0,
                       f"Revenue grew {pct(delta.pct)} month over month to {cur}.")
    if dirn == "down":
        return Insight("revenue_down", "negative", 0,
                       f"Revenue fell {pct(abs(delta.pct))} month over month to {cur}.")
    if dirn == "flat":
        return Insight("revenue_flat", "neutral", 0,
                       f"Revenue held steady at {cur} (change {pct(delta.pct, signed=True)}).")
    return Insight("revenue_new", "neutral", 0,
                   f"Revenue was {cur}; there is no prior-month revenue to compare against.")


def rule_traffic_vs_conversion(d: ClientReportData) -> Insight | None:
    s = d.deltas["sessions"]
    cr = d.deltas["conversion_rate"]
    if s.pct is None or cr.pp is None:
        return None
    if s.pct > FLAT_BAND and cr.pp <= -CONV_RATE_DROP_PP:
        return Insight("traffic_up_conv_down", "warning", 1,
                       f"Traffic rose {pct(s.pct)} but conversion rate slipped "
                       f"{abs(cr.pp):.2f} pp to {pct(cr.current, 2)}, so the extra visits "
                       f"converted less efficiently.")
    if s.pct < -FLAT_BAND and cr.pp >= CONV_RATE_DROP_PP:
        return Insight("traffic_down_conv_up", "neutral", 2,
                       f"Sessions dipped {pct(abs(s.pct))}, yet conversion rate improved "
                       f"{cr.pp:.2f} pp to {pct(cr.current, 2)}: fewer but better-qualified visits.")
    if cr.pp >= CONV_RATE_DROP_PP:
        return Insight("conv_up", "positive", 2,
                       f"Conversion rate improved {cr.pp:.2f} pp to {pct(cr.current, 2)}.")
    if cr.pp <= -CONV_RATE_DROP_PP:
        return Insight("conv_down", "negative", 2,
                       f"Conversion rate declined {abs(cr.pp):.2f} pp to {pct(cr.current, 2)}.")
    return None


def rule_roas(d: ClientReportData) -> Insight | None:
    r = d.deltas["roas"].current
    if r is None:
        return None
    if r < ROAS_BREAK_EVEN:
        return Insight("roas_below_break_even", "warning", 1,
                       f"Paid media returned {money(r, 2)} in revenue per $1 of ad spend, "
                       f"which is below break-even.")
    if r >= ROAS_STRONG:
        return Insight("roas_strong", "positive", 3,
                       f"Return on ad spend was strong at {r:.2f}x "
                       f"({money(r, 2)} of revenue per $1 spent).")
    return None


def rule_cpa(d: ClientReportData) -> Insight | None:
    c = d.deltas["cpa"]
    if c.pct is None:
        return None
    if c.pct > CPA_RISE_FLAG:
        return Insight("cpa_up", "negative", 2,
                       f"Cost per acquisition rose {pct(c.pct)} to {money(c.current, 2)}.")
    if c.pct < -CPA_FALL_PRAISE:
        return Insight("cpa_down", "positive", 3,
                       f"Cost per acquisition improved {pct(abs(c.pct))} to {money(c.current, 2)}.")
    return None


def rule_aov(d: ClientReportData) -> Insight | None:
    a = d.deltas["aov"]
    if a.pct is None or abs(a.pct) < AOV_MOVE:
        return None
    verb = "increased" if a.pct > 0 else "decreased"
    return Insight("aov_move", "positive" if a.pct > 0 else "negative", 4,
                   f"Average order value {verb} {pct(abs(a.pct))} to {money(a.current, 2)}.")


def rule_top_channel(d: ClientReportData) -> Insight | None:
    ch = d.channels
    if ch.empty or ch["revenue_cur"].sum() == 0:
        return None
    top = ch.iloc[0]
    return Insight("top_channel", "neutral", 5,
                   f"{top['channel']} was the largest revenue channel, contributing "
                   f"{pct(top['revenue_share'])} of the month's revenue.")


def rule_channel_swing(d: ClientReportData) -> Insight | None:
    ch = d.channels.dropna(subset=["revenue_pct"])
    ch = ch[ch["revenue_prev"] > 0]
    if ch.empty:
        return None
    idx = ch["revenue_pct"].abs().idxmax()
    row = ch.loc[idx]
    if abs(row["revenue_pct"]) < CHANNEL_MOVE:
        return None
    verb = "jumped" if row["revenue_pct"] > 0 else "dropped"
    return Insight("channel_swing", "positive" if row["revenue_pct"] > 0 else "negative", 3,
                   f"{row['channel']} revenue {verb} {pct(abs(row['revenue_pct']))} versus "
                   f"{month_label(d.previous_month)}.")


def rule_period_extreme(d: ClientReportData) -> Insight | None:
    rev = d.monthly["revenue"]
    n = len(rev)
    if n < 3:
        return None
    cur = rev.iloc[-1]
    if cur >= rev.max():
        return Insight("period_high", "positive", 1,
                       f"This was the highest-revenue month in the last {n} months.")
    if cur <= rev.min():
        return Insight("period_low", "negative", 1,
                       f"This was the lowest-revenue month in the last {n} months.")
    return None


RULES = [rule_traffic_vs_conversion, rule_roas, rule_cpa, rule_aov,
         rule_top_channel, rule_channel_swing, rule_period_extreme]

RECOMMENDATIONS = {
    "traffic_up_conv_down": "Review landing pages and checkout steps that received the new traffic.",
    "conv_down": "Audit the conversion funnel for friction (forms, page speed, checkout).",
    "roas_below_break_even": "Pause or restructure the lowest-returning paid campaigns before next month.",
    "cpa_up": "Tighten paid targeting and negative keywords to bring acquisition cost back down.",
    "revenue_down": "Schedule a strategy call to agree on recovery actions for next month.",
    "period_low": "Compare this month against last year's seasonality before changing budgets.",
    "aov_move": "Test bundles or free-shipping thresholds to protect average order value.",
    "channel_swing": "Investigate what changed in the channel with the largest revenue swing.",
}


def build_narrative(d: ClientReportData, max_insights: int = 6) -> Narrative:
    headline_insight = rule_revenue_headline(d)
    insights = [headline_insight]
    for rule in RULES:
        res = rule(d)
        if res is not None:
            insights.append(res)
    insights.sort(key=lambda i: (i.priority, i.rule_id))
    insights = insights[:max_insights]

    recs: list[str] = []
    for ins in insights:
        rec = RECOMMENDATIONS.get(ins.rule_id)
        if rec and ins.tone in {"negative", "warning"} and rec not in recs:
            recs.append(rec)
    if not recs:
        recs.append("Keep the current plan and reinvest in the best-performing channel.")

    conv = d.deltas["conversions"]
    summary = (
        f"In {month_label(d.month)}, {d.client_name} recorded "
        f"{kpi_value('revenue', d.current['revenue'])} in revenue from "
        f"{kpi_value('conversions', conv.current)} conversions across "
        f"{kpi_value('sessions', d.current['sessions'])} sessions. "
        + " ".join(i.text for i in insights[1:3])
    ).strip()
    return Narrative(headline=headline_insight.text, summary=summary,
                     insights=insights, recommendations=recs)
