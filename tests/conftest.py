import pandas as pd
import pytest

from client_reports.data_gen import generate
from client_reports.kpis import build_client_report_data
from client_reports.theme import Theme


def make_client_data(months: dict[str, dict[str, dict]], client_id: str = "X001",
                     name: str = "Testwood Pottery (fictional)"):
    """Build (clients, metrics) from {month: {channel: {metric: value}}}."""
    clients = pd.DataFrame([{"client_id": client_id, "client_name": name, "industry": "Retail",
                             "account_manager": "T. Tester"}])
    rows = []
    for month, chans in months.items():
        for ch, vals in chans.items():
            base = {"impressions": 0, "clicks": 0, "sessions": 0, "conversions": 0,
                    "revenue": 0.0, "ad_spend": 0.0}
            base.update(vals)
            rows.append({"client_id": client_id, "month": month, "channel": ch, **base})
    return clients, pd.DataFrame(rows)


def report_data(months, **kw):
    clients, metrics = make_client_data(months, **kw)
    return build_client_report_data(clients, metrics, clients["client_id"].iloc[0])


def two_month(prev: dict, cur: dict, channel: str = "Paid Search"):
    return report_data({"2026-10": {channel: prev}, "2026-11": {channel: cur}})


@pytest.fixture(scope="session")
def small_dataset():
    return generate(n_clients=3, n_months=6, end_month="2026-11", seed=7)


@pytest.fixture(scope="session")
def theme():
    return Theme()
