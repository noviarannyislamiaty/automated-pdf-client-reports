import re

import pytest

from client_reports.narrative import build_narrative

from conftest import report_data, two_month


def base(**kw):
    v = {"impressions": 100_000, "clicks": 5_000, "sessions": 5_000, "conversions": 100,
         "revenue": 10_000.0, "ad_spend": 4_000.0}
    v.update(kw)
    return v


def rules(d):
    return [i.rule_id for i in build_narrative(d).insights]


def test_revenue_up_headline():
    n = build_narrative(two_month(base(), base(revenue=11_500.0)))
    assert n.headline == "Revenue grew 15.0% month over month to $11,500."
    assert n.insights[0].tone == "positive"


def test_revenue_down_headline():
    n = build_narrative(two_month(base(), base(revenue=8_000.0)))
    assert n.headline == "Revenue fell 20.0% month over month to $8,000."
    assert "Schedule a strategy call to agree on recovery actions for next month." in n.recommendations


def test_revenue_flat_band():
    n = build_narrative(two_month(base(), base(revenue=10_050.0)))
    assert n.insights[0].rule_id == "revenue_flat"
    assert "held steady" in n.headline


def test_traffic_up_conversion_down_warning():
    d = two_month(base(), base(sessions=6_000, clicks=6_000, conversions=100))
    # conv rate 2.00% -> 1.67% (-0.33 pp) while sessions +20%
    assert "traffic_up_conv_down" in rules(d)
    n = build_narrative(d)
    txt = next(i.text for i in n.insights if i.rule_id == "traffic_up_conv_down")
    assert "Traffic rose 20.0%" in txt and "0.33 pp" in txt and "1.67%" in txt


def test_small_conversion_change_not_flagged():
    d = two_month(base(), base(conversions=101))
    assert not any(r.startswith("conv") or r.startswith("traffic") for r in rules(d))


def test_roas_below_break_even():
    d = two_month(base(), base(ad_spend=12_000.0))
    assert "roas_below_break_even" in rules(d)


def test_roas_strong():
    d = two_month(base(), base(ad_spend=2_000.0))   # 5.0x
    assert "roas_strong" in rules(d)


def test_cpa_rise_flagged_and_recommendation():
    d = two_month(base(), base(ad_spend=4_800.0))   # CPA +20%
    n = build_narrative(d)
    assert "cpa_up" in [i.rule_id for i in n.insights]
    assert any("negative keywords" in r for r in n.recommendations)


def test_cpa_rise_below_threshold_not_flagged():
    d = two_month(base(), base(ad_spend=4_400.0))   # CPA +10%
    assert "cpa_up" not in rules(d)


def test_cpa_improvement_praised():
    d = two_month(base(), base(ad_spend=3_000.0))   # CPA -25%
    assert "cpa_down" in rules(d)


def test_period_high_and_low():
    months = {f"2026-{m:02d}": {"Paid Search": base(revenue=10_000.0 + m)} for m in range(6, 11)}
    months["2026-11"] = {"Paid Search": base(revenue=20_000.0)}
    assert "period_high" in rules(report_data(months))
    months["2026-11"] = {"Paid Search": base(revenue=1_000.0)}
    assert "period_low" in rules(report_data(months))


def test_channel_swing_and_top_channel():
    prev = {"Paid Search": base(), "Email": base(revenue=1_000.0, ad_spend=10.0)}
    cur = {"Paid Search": base(), "Email": base(revenue=2_000.0, ad_spend=10.0)}
    n = build_narrative(report_data({"2026-10": prev, "2026-11": cur}))
    texts = {i.rule_id: i.text for i in n.insights}
    assert texts["channel_swing"] == "Email revenue jumped 100.0% versus October 2026."
    assert texts["top_channel"].startswith("Paid Search was the largest revenue channel")


def test_insights_sorted_and_capped():
    d = two_month(base(), base(revenue=5_000.0, ad_spend=9_000.0, sessions=7_000, clicks=7_000))
    n = build_narrative(d, max_insights=3)
    assert len(n.insights) == 3
    assert [i.priority for i in n.insights] == sorted(i.priority for i in n.insights)
    assert n.insights[0].rule_id == "revenue_down"


def test_positive_month_gets_default_recommendation():
    n = build_narrative(two_month(base(), base(revenue=11_000.0)))
    assert n.recommendations == ["Keep the current plan and reinvest in the best-performing channel."]


def test_deterministic_output():
    d1 = two_month(base(), base(revenue=9_000.0, ad_spend=5_000.0))
    d2 = two_month(base(), base(revenue=9_000.0, ad_spend=5_000.0))
    assert build_narrative(d1) == build_narrative(d2)


def test_summary_numbers_match_kpis():
    d = two_month(base(), base(revenue=12_345.0, conversions=130))
    n = build_narrative(d)
    assert "$12,345 in revenue from 130 conversions across 5,000 sessions" in n.summary
    assert n.source == "rules"


@pytest.mark.parametrize("client_index", range(5))
def test_generated_clients_every_insight_is_a_sentence(small_dataset, client_index):
    from client_reports.data_gen import generate
    from client_reports.kpis import build_client_report_data
    clients, metrics = generate(n_clients=5, n_months=6, seed=11)
    d = build_client_report_data(clients, metrics, clients["client_id"].iloc[client_index])
    n = build_narrative(d)
    assert 1 <= len(n.insights) <= 6 and n.recommendations
    for ins in n.insights:
        assert re.match(r"^[A-Z].*\.$", ins.text), ins.text
        assert "None" not in ins.text and "n/a" not in ins.text
