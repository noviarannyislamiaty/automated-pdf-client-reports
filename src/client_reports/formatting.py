"""Small, well-tested number formatting helpers."""
from __future__ import annotations

import calendar


def money(x: float | None, decimals: int = 0) -> str:
    if x is None:
        return "n/a"
    sign = "-" if x < 0 else ""
    return f"{sign}${abs(x):,.{decimals}f}"


def number(x: float | None) -> str:
    return "n/a" if x is None else f"{x:,.0f}"


def pct(x: float | None, decimals: int = 1, signed: bool = False) -> str:
    """Format a fraction (0.123) as a percentage string ('12.3%')."""
    if x is None:
        return "n/a"
    s = f"{x * 100:+.{decimals}f}%" if signed else f"{x * 100:.{decimals}f}%"
    return s


def pp(x: float | None, decimals: int = 2) -> str:
    return "n/a" if x is None else f"{x:+.{decimals}f} pp"


def ratio(x: float | None, decimals: int = 2) -> str:
    return "n/a" if x is None else f"{x:.{decimals}f}x"


def month_label(month: str) -> str:
    """'2026-11' -> 'November 2026'."""
    y, m = month.split("-")[:2]
    return f"{calendar.month_name[int(m)]} {y}"


def kpi_value(key: str, value: float | None) -> str:
    if key in {"revenue", "ad_spend"}:
        return money(value)
    if key in {"cpa", "aov"}:
        return money(value, 2)
    if key in {"ctr", "conversion_rate"}:
        return pct(value, 2)
    if key == "roas":
        return ratio(value)
    return number(value)
