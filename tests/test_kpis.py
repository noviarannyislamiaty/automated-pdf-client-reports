import pytest

from client_reports.kpis import (KpiDelta, build_client_report_data, derive, pct_change,
                                 safe_div)

from conftest import make_client_data, report_data

PREV = {"Paid Search": {"impressions": 10_000, "clicks": 500, "sessions": 500,
                        "conversions": 25, "revenue": 2_500.0, "ad_spend": 1_000.0},
        "Organic Search": {"impressions": 20_000, "clicks": 500, "sessions": 500,
                           "conversions": 25, "revenue": 2_500.0, "ad_spend": 0.0}}
CUR = {"Paid Search": {"impressions": 12_000, "clicks": 600, "sessions": 600,
                       "conversions": 36, "revenue": 4_000.0, "ad_spend": 1_200.0},
       "Organic Search": {"impressions": 18_000, "clicks": 400, "sessions": 400,
                          "conversions": 24, "revenue": 2_000.0, "ad_spend": 0.0}}


@pytest.fixture
def data():
    return report_data({"2026-10": PREV, "2026-11": CUR})


def test_safe_div_and_pct_change():
    assert safe_div(1, 0) is None
    assert safe_div(3, 4) == 0.75
    assert pct_change(110, 100) == pytest.approx(0.10)
    assert pct_change(5, 0) is None
    assert pct_change(None, 3) is None


def test_derive_formulas():
    k = derive({"impressions": 1000, "clicks": 50, "sessions": 40, "conversions": 4,
                "revenue": 400.0, "ad_spend": 100.0})
    assert k["ctr"] == pytest.approx(0.05)
    assert k["conversion_rate"] == pytest.approx(0.10)
    assert k["cpa"] == pytest.approx(25.0)
    assert k["roas"] == pytest.approx(4.0)
    assert k["aov"] == pytest.approx(100.0)


def test_derive_zero_denominators_are_none():
    k = derive({"impressions": 0, "clicks": 0, "sessions": 0, "conversions": 0,
                "revenue": 0.0, "ad_spend": 0.0})
    assert all(k[x] is None for x in ["ctr", "conversion_rate", "cpa", "roas", "aov"])


def test_monthly_aggregation_sums_channels(data):
    assert data.current["sessions"] == 1000
    assert data.current["revenue"] == 6000
    assert data.previous["conversions"] == 50


def test_mom_deltas_hand_computed(data):
    d = data.deltas
    assert d["revenue"].pct == pytest.approx(6000 / 5000 - 1)          # +20%
    assert d["conversions"].pct == pytest.approx(60 / 50 - 1)          # +20%
    assert d["conversion_rate"].current == pytest.approx(0.06)
    assert d["conversion_rate"].pp == pytest.approx((0.06 - 0.05) * 100)
    assert d["cpa"].current == pytest.approx(1200 / 60)
    assert d["cpa"].pct == pytest.approx((1200 / 60) / (1000 / 50) - 1)
    assert d["roas"].current == pytest.approx(5.0)
    assert d["ctr"].current == pytest.approx(1000 / 30000)


def test_improvement_direction_respects_lower_is_better():
    assert KpiDelta("cpa", 10, 12, pct_change(10, 12)).is_improvement is True
    assert KpiDelta("revenue", 10, 12, pct_change(10, 12)).is_improvement is False
    assert KpiDelta("conversion_rate", 0.02, 0.03, None, -1.0).is_improvement is False
    assert KpiDelta("revenue", 10, 10, 0.0).is_improvement is None
    assert KpiDelta("ad_spend", 8, 10, pct_change(8, 10)).is_improvement is None


def test_channel_breakdown(data):
    ch = data.channels
    assert list(ch["channel"]) == ["Paid Search", "Organic Search"]   # sorted by revenue
    assert ch["revenue_share"].sum() == pytest.approx(1.0)
    ps = ch[ch["channel"] == "Paid Search"].iloc[0]
    assert ps["revenue_pct"] == pytest.approx(0.6)


def test_explicit_month_selection():
    months = {"2026-09": PREV, "2026-10": PREV, "2026-11": CUR}
    clients, metrics = make_client_data(months)
    d = build_client_report_data(clients, metrics, "X001", month="2026-10")
    assert d.month == "2026-10" and d.previous_month == "2026-09"
    assert d.deltas["revenue"].pct == pytest.approx(0.0)
    assert list(d.monthly["month"]) == ["2026-09", "2026-10"]   # no future months leak in


def test_missing_previous_month_raises():
    clients, metrics = make_client_data({"2026-08": PREV, "2026-11": CUR})
    with pytest.raises(ValueError, match="previous month"):
        build_client_report_data(clients, metrics, "X001")


def test_unknown_client_raises():
    clients, metrics = make_client_data({"2026-10": PREV, "2026-11": CUR})
    with pytest.raises(KeyError):
        build_client_report_data(clients, metrics, "NOPE")
