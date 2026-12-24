"""Render a four-page branded PDF report for one client with reportlab.

Page 1  Cover (agency branding, client, reporting month)
Page 2  Executive summary: KPI table, insights, recommendations
Page 3  Charts
Page 4  Appendix: monthly data, channel table, KPI definitions
"""
from __future__ import annotations

import io
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4, LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer,
                                Table, TableStyle)

from .charts import all_charts
from .formatting import kpi_value, money, month_label, number, pct, pp, ratio
from .kpis import KPI_ORDER, ClientReportData, KpiDelta, RATE_KPIS
from .logo import draw_logo
from .narrative import Narrative
from .theme import Theme

EXPECTED_PAGES = 4
MARGIN = 0.7 * inch


def _styles(theme: Theme) -> dict[str, ParagraphStyle]:
    base = dict(fontName=theme.font, textColor=HexColor(theme.text))
    return {
        "h1": ParagraphStyle("h1", fontName=theme.font_bold, fontSize=18, leading=22,
                             textColor=HexColor(theme.primary), spaceAfter=8),
        "h2": ParagraphStyle("h2", fontName=theme.font_bold, fontSize=12.5, leading=16,
                             textColor=HexColor(theme.primary), spaceBefore=10, spaceAfter=5),
        "body": ParagraphStyle("body", fontSize=9.5, leading=13.5, **base),
        "lead": ParagraphStyle("lead", fontSize=11, leading=15, **base),
        "small": ParagraphStyle("small", fontSize=7.8, leading=10.5, fontName=theme.font,
                                textColor=HexColor(theme.muted)),
        "bullet": ParagraphStyle("bullet", fontSize=9.5, leading=13, leftIndent=12,
                                 bulletIndent=0, spaceAfter=3, **base),
        "cell": ParagraphStyle("cell", fontSize=8.5, leading=10.5, **base),
    }


def _change_text(delta: KpiDelta) -> str:
    if delta.key in RATE_KPIS:
        return pp(delta.pp)
    return pct(delta.pct, signed=True)


def _kpi_table(d: ClientReportData, theme: Theme, width: float) -> Table:
    rows = [["KPI", month_label(d.month), month_label(d.previous_month), "Change"]]
    styles = []
    for i, key in enumerate(KPI_ORDER, start=1):
        delta = d.deltas[key]
        rows.append([delta.label, kpi_value(key, delta.current),
                     kpi_value(key, delta.previous), _change_text(delta)])
        good = delta.is_improvement
        if good is not None:
            styles.append(("TEXTCOLOR", (3, i), (3, i),
                           HexColor(theme.positive if good else theme.negative)))
    t = Table(rows, colWidths=[width * 0.34, width * 0.24, width * 0.24, width * 0.18])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), HexColor(theme.primary)),
        ("TEXTCOLOR", (0, 0), (-1, 0), white),
        ("FONTNAME", (0, 0), (-1, 0), theme.font_bold),
        ("FONTNAME", (0, 1), (-1, -1), theme.font),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [white, HexColor(theme.table_stripe)]),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LINEBELOW", (0, -1), (-1, -1), 0.5, HexColor("#c9c9c9")),
        *styles,
    ]))
    return t


def _data_table(rows: list[list[str]], theme: Theme, col_widths: list[float]) -> Table:
    t = Table(rows, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), HexColor(theme.primary)),
        ("TEXTCOLOR", (0, 0), (-1, 0), white),
        ("FONTNAME", (0, 0), (-1, 0), theme.font_bold),
        ("FONTNAME", (0, 1), (-1, -1), theme.font),
        ("FONTSIZE", (0, 0), (-1, -1), 7.8),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [white, HexColor(theme.table_stripe)]),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
    ]))
    return t


TONE_LABEL = {"positive": "Win", "negative": "Watch", "warning": "Action", "neutral": "Note"}


def _tone_color(theme: Theme, tone: str) -> str:
    return {"positive": theme.positive, "negative": theme.negative,
            "warning": theme.accent}.get(tone, theme.muted)


class _PageDecorator:
    def __init__(self, d: ClientReportData, theme: Theme, page_size):
        self.d, self.theme, self.size = d, theme, page_size

    def cover(self, canv, doc):
        w, h = self.size
        t = self.theme
        canv.saveState()
        canv.setFillColor(HexColor(t.primary))
        canv.rect(0, h * 0.55, w, h * 0.45, stroke=0, fill=1)
        canv.setFillColor(HexColor(t.accent))
        canv.rect(0, h * 0.55 - 6, w, 6, stroke=0, fill=1)
        logo = draw_logo(t, size=64)
        logo.drawOn(canv, MARGIN, h - MARGIN - 64)
        canv.setFillColor(white)
        canv.setFont(t.font_bold, 13)
        canv.drawString(MARGIN + 78, h - MARGIN - 28, t.agency_name)
        canv.setFont(t.font, 10)
        canv.drawString(MARGIN + 78, h - MARGIN - 44, t.tagline)
        canv.setFont(t.font_bold, 30)
        canv.drawString(MARGIN, h * 0.55 + 95, self.d.client_name)
        canv.setFont(t.font, 16)
        canv.drawString(MARGIN, h * 0.55 + 65, f"{t.tagline} - {month_label(self.d.month)}")
        canv.setFillColor(HexColor(t.text))
        canv.setFont(t.font, 10.5)
        y = h * 0.55 - 60
        for label, value in [("Client ID", self.d.client_id),
                             ("Industry", self.d.industry or "-"),
                             ("Account manager", self.d.account_manager or "-"),
                             ("Reporting period", month_label(self.d.month)),
                             ("Compared with", month_label(self.d.previous_month)),
                             ("Generated on", date.today().isoformat())]:
            canv.setFillColor(HexColor(t.muted))
            canv.drawString(MARGIN, y, label)
            canv.setFillColor(HexColor(t.text))
            canv.drawString(MARGIN + 140, y, value)
            y -= 20
        self._footer(canv, doc)
        canv.restoreState()

    def later(self, canv, doc):
        w, h = self.size
        t = self.theme
        canv.saveState()
        canv.setFillColor(HexColor(t.primary))
        canv.rect(0, h - 0.42 * inch, w, 0.42 * inch, stroke=0, fill=1)
        canv.setFillColor(white)
        canv.setFont(t.font_bold, 9)
        canv.drawString(MARGIN, h - 0.27 * inch, t.agency_name)
        canv.setFont(t.font, 9)
        canv.drawRightString(w - MARGIN, h - 0.27 * inch,
                             f"{self.d.client_name} | {month_label(self.d.month)}")
        self._footer(canv, doc)
        canv.restoreState()

    def _footer(self, canv, doc):
        w, _ = self.size
        t = self.theme
        canv.setFont(t.font, 7.5)
        canv.setFillColor(HexColor(t.muted))
        canv.drawString(MARGIN, 0.4 * inch, t.footer_note)
        canv.drawRightString(w - MARGIN, 0.4 * inch, f"Page {doc.page} of {EXPECTED_PAGES}")


def build_story(d: ClientReportData, narrative: Narrative, theme: Theme,
                charts: dict[str, bytes], frame_width: float) -> list:
    s = _styles(theme)
    story: list = [Spacer(1, 1), PageBreak()]  # page 1 is drawn on the canvas

    # Page 2: executive summary
    story.append(Paragraph("Executive summary", s["h1"]))
    story.append(Paragraph(escape(narrative.summary), s["lead"]))
    src = "rule-based engine" if narrative.source == "rules" else "Claude (facts from the rule engine)"
    story.append(Paragraph(f"Summary written by: {src}", s["small"]))
    story.append(Paragraph("Key metrics", s["h2"]))
    story.append(_kpi_table(d, theme, frame_width))
    story.append(Paragraph("Insights", s["h2"]))
    for ins in narrative.insights:
        color = _tone_color(theme, ins.tone)
        story.append(Paragraph(
            f'<font color="{color}"><b>{TONE_LABEL[ins.tone]}:</b></font> {escape(ins.text)}',
            s["bullet"], bulletText="-"))
    story.append(Paragraph("Recommended next steps", s["h2"]))
    for rec in narrative.recommendations:
        story.append(Paragraph(escape(rec), s["bullet"], bulletText="-"))
    story.append(PageBreak())

    # Page 3: charts
    story.append(Paragraph("Performance charts", s["h1"]))
    for key, ratio_hw in [("trend", 3.6 / 7.0), ("channels", 2.7 / 7.0), ("channel_mix", 1.6 / 7.0)]:
        story.append(Image(io.BytesIO(charts[key]), width=frame_width,
                           height=frame_width * ratio_hw))
        story.append(Spacer(1, 6))
    story.append(Paragraph("Grey marks show earlier months or the previous month; the "
                           "highlighted color shows the reporting month.", s["small"]))
    story.append(PageBreak())

    # Page 4: appendix
    story.append(Paragraph("Appendix", s["h1"]))
    story.append(Paragraph("Monthly totals", s["h2"]))
    rows = [["Month", "Sessions", "Conversions", "Conv. rate", "Revenue", "Ad spend", "ROAS"]]
    for _, r in d.monthly.iterrows():
        rows.append([r["month"], number(r["sessions"]), number(r["conversions"]),
                     pct(r["conversion_rate"], 2), money(r["revenue"]), money(r["ad_spend"]),
                     ratio(r["roas"])])
    fw = frame_width
    story.append(_data_table(rows, theme, [fw * 0.12] + [fw * 0.1466] * 6))
    story.append(Paragraph(f"Channel breakdown ({month_label(d.month)})", s["h2"]))
    rows = [["Channel", "Sessions", "Conversions", "Revenue", "Revenue MoM", "Share"]]
    for _, r in d.channels.iterrows():
        rows.append([r["channel"], number(r["sessions_cur"]), number(r["conversions_cur"]),
                     money(r["revenue_cur"]), pct(r["revenue_pct"], signed=True),
                     pct(r["revenue_share"])])
    story.append(_data_table(rows, theme, [fw * 0.25] + [fw * 0.15] * 5))
    story.append(Paragraph("KPI definitions", s["h2"]))
    for text in [
        "Click-through rate = clicks / impressions. Conversion rate = conversions / sessions.",
        "Cost per acquisition = ad spend / conversions. Return on ad spend = revenue / ad spend.",
        "Average order value = revenue / conversions. Rate changes are shown in percentage "
        "points (pp); other changes are relative month-over-month percentages.",
        "Insights come from fixed, documented rules (for example, cost per acquisition "
        "rising more than 15% is flagged), so every sentence traces back to the tables above.",
    ]:
        story.append(Paragraph(escape(text), s["bullet"], bulletText="-"))
    return story


def render_pdf(d: ClientReportData, narrative: Narrative, theme: Theme,
               out_path: str | Path, charts: dict[str, bytes] | None = None) -> Path:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    page_size = A4 if theme.page_size.upper() == "A4" else LETTER
    doc = SimpleDocTemplate(str(out_path), pagesize=page_size, leftMargin=MARGIN,
                            rightMargin=MARGIN, topMargin=MARGIN, bottomMargin=MARGIN,
                            title=f"{d.client_name} - {theme.tagline} - {month_label(d.month)}",
                            author=theme.agency_name, subject="Monthly client performance report")
    charts = charts or all_charts(d, theme)
    deco = _PageDecorator(d, theme, page_size)
    story = build_story(d, narrative, theme, charts, doc.width)
    doc.build(story, onFirstPage=deco.cover, onLaterPages=deco.later)
    return out_path
