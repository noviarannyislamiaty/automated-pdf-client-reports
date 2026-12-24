"""Matplotlib charts rendered to PNG bytes for embedding in the PDF.

Chart choices follow two rules: one y-axis per panel (revenue and conversions
are separate panels, never a dual axis) and colors from the theme's fixed
categorical order, with text in neutral inks.
"""
from __future__ import annotations

import io

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

from .formatting import month_label  # noqa: E402
from .kpis import ClientReportData  # noqa: E402
from .theme import Theme  # noqa: E402

DPI = 150


def _style(ax, theme: Theme) -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#c9c9c9")
    ax.tick_params(colors=theme.muted, labelsize=8, length=0)
    ax.yaxis.grid(True, color="#e6e6e6", linewidth=0.8)
    ax.set_axisbelow(True)


def _short_month(m: str) -> str:
    label = month_label(m)
    return f"{label[:3]} {label[-2:]}"


def _compact_money(x, _pos=None) -> str:
    if abs(x) >= 1_000_000:
        return f"${x / 1_000_000:.1f}M"
    if abs(x) >= 1_000:
        return f"${x / 1_000:.0f}k"
    return f"${x:.0f}"


def _compact_num(x, _pos=None) -> str:
    return f"{x / 1_000:.1f}k" if abs(x) >= 1_000 else f"{x:.0f}"


def _to_png(fig) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=DPI, facecolor="white")
    plt.close(fig)
    return buf.getvalue()


def trend_chart(d: ClientReportData, theme: Theme) -> bytes:
    """Two stacked panels sharing the month axis: revenue (line) and conversions (bars)."""
    m = d.monthly
    x = list(range(len(m)))
    labels = [_short_month(v) for v in m["month"]]
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(7.0, 3.6), sharex=True,
                                   gridspec_kw={"height_ratios": [1.3, 1]})
    color = theme.series[0]
    ax1.plot(x, m["revenue"], color=color, linewidth=2)
    ax1.scatter([x[-1]], [m["revenue"].iloc[-1]], s=40, color=color, zorder=3,
                edgecolor="white", linewidth=1.5)
    ax1.annotate(_compact_money(m["revenue"].iloc[-1]), (x[-1], m["revenue"].iloc[-1]),
                 textcoords="offset points", xytext=(-6, 8), ha="right", fontsize=8,
                 color=theme.text)
    ax1.yaxis.set_major_formatter(FuncFormatter(_compact_money))
    ax1.set_title("Revenue", loc="left", fontsize=9, color=theme.text, fontweight="bold")
    _style(ax1, theme)

    bar_colors = [theme.comparison] * (len(x) - 1) + [color]
    ax2.bar(x, m["conversions"], color=bar_colors, width=0.6)
    ax2.yaxis.set_major_formatter(FuncFormatter(_compact_num))
    ax2.set_title("Conversions", loc="left", fontsize=9, color=theme.text, fontweight="bold")
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, fontsize=7)
    _style(ax2, theme)
    fig.tight_layout(h_pad=0.8)
    return _to_png(fig)


def channel_chart(d: ClientReportData, theme: Theme) -> bytes:
    """Horizontal grouped bars: revenue by channel, current vs previous month."""
    ch = d.channels.iloc[::-1].reset_index(drop=True)   # largest at top
    y = list(range(len(ch)))
    h = 0.36
    fig, ax = plt.subplots(figsize=(7.0, 2.7))
    ax.barh([v + h / 2 + 0.02 for v in y], ch["revenue_cur"], height=h,
            color=theme.series[0], label=month_label(d.month))
    ax.barh([v - h / 2 - 0.02 for v in y], ch["revenue_prev"], height=h,
            color=theme.comparison, label=month_label(d.previous_month))
    for v, val in zip(y, ch["revenue_cur"]):
        ax.text(val, v + h / 2 + 0.02, "  " + _compact_money(val), va="center",
                fontsize=7.5, color=theme.text)
    ax.set_yticks(y)
    ax.set_yticklabels(ch["channel"], fontsize=8, color=theme.text)
    ax.xaxis.set_major_formatter(FuncFormatter(_compact_money))
    ax.set_title("Revenue by channel", loc="left", fontsize=9, color=theme.text,
                 fontweight="bold")
    _style(ax, theme)
    ax.yaxis.grid(False)
    ax.xaxis.grid(True, color="#e6e6e6", linewidth=0.8)
    ax.set_xlim(0, max(ch["revenue_cur"].max(), ch["revenue_prev"].max()) * 1.18 or 1)
    ax.legend(frameon=False, fontsize=7.5, loc="lower right")
    fig.tight_layout()
    return _to_png(fig)


def channel_mix_chart(d: ClientReportData, theme: Theme) -> bytes:
    """Sessions by channel per month as small multiples (one panel per channel)."""
    channels = list(d.channels["channel"])
    fig, axes = plt.subplots(1, len(channels), figsize=(7.0, 1.6), sharey=False)
    if len(channels) == 1:
        axes = [axes]
    for ax, ch in zip(axes, channels):
        row = d.channels[d.channels["channel"] == ch].iloc[0]
        vals = [row["sessions_prev"], row["sessions_cur"]]
        ax.bar([0, 1], vals, color=[theme.comparison, channel_color(ch, theme)],
               width=0.6)
        ax.set_xticks([0, 1])
        ax.set_xticklabels(["Prev", "Now"], fontsize=7)
        ax.set_title(ch, fontsize=8, color=theme.text)
        ax.yaxis.set_major_formatter(FuncFormatter(_compact_num))
        _style(ax, theme)
    fig.suptitle("Sessions by channel", x=0.01, ha="left", fontsize=9, color=theme.text,
                 fontweight="bold")
    fig.tight_layout()
    return _to_png(fig)


def channel_color(channel: str, theme: Theme) -> str:
    """Color follows the channel (fixed order), never its revenue rank."""
    from .data_gen import CHANNELS
    order = CHANNELS + sorted(c for c in [channel] if c not in CHANNELS)
    return theme.series[order.index(channel) % len(theme.series)]


def all_charts(d: ClientReportData, theme: Theme) -> dict[str, bytes]:
    return {
        "trend": trend_chart(d, theme),
        "channels": channel_chart(d, theme),
        "channel_mix": channel_mix_chart(d, theme),
    }
