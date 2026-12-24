import pytest

from client_reports.formatting import kpi_value, money, month_label, number, pct, pp, ratio


@pytest.mark.parametrize("fn,arg,expected", [
    (money, 1234.5, "$1,234"),
    (money, -50, "-$50"),
    (money, None, "n/a"),
    (number, 1234567, "1,234,567"),
    (pct, 0.1234, "12.3%"),
    (ratio, 3.456, "3.46x"),
    (pp, 0.5, "+0.50 pp"),
    (month_label, "2026-11", "November 2026"),
])
def test_formatters(fn, arg, expected):
    assert fn(arg) == expected


def test_signed_pct():
    assert pct(0.05, signed=True) == "+5.0%"
    assert pct(-0.05, signed=True) == "-5.0%"


def test_kpi_value_dispatch():
    assert kpi_value("revenue", 1000) == "$1,000"
    assert kpi_value("cpa", 12.345) == "$12.35"
    assert kpi_value("conversion_rate", 0.0262) == "2.62%"
    assert kpi_value("roas", 4) == "4.00x"
    assert kpi_value("sessions", 999.6) == "1,000"
