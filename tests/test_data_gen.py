import pytest

from client_reports.data_gen import CHANNELS, generate, month_range, write_dataset
from client_reports.loader import METRIC_COLUMNS, load


def test_same_seed_is_deterministic():
    a = generate(n_clients=4, n_months=5, seed=1)
    b = generate(n_clients=4, n_months=5, seed=1)
    assert a[0].equals(b[0]) and a[1].equals(b[1])


def test_different_seed_changes_metrics():
    a = generate(n_clients=4, n_months=5, seed=1)[1]
    b = generate(n_clients=4, n_months=5, seed=2)[1]
    assert not a["revenue"].equals(b["revenue"])


def test_shape_and_keys():
    clients, metrics = generate(n_clients=5, n_months=7, end_month="2026-11")
    assert len(clients) == 5
    assert len(metrics) == 5 * 7 * len(CHANNELS)
    assert not metrics.duplicated(["client_id", "month", "channel"]).any()
    assert sorted(metrics["month"].unique())[-1] == "2026-11"


def test_metrics_are_plausible():
    _, m = generate(n_clients=6, n_months=6)
    assert (m[METRIC_COLUMNS] >= 0).all().all()
    assert (m["conversions"] <= m["sessions"]).all()
    assert (m["clicks"] <= m["impressions"]).all()
    assert (m.loc[m["channel"] == "Organic Search", "ad_spend"] == 0).all()


def test_all_clients_marked_fictional():
    clients, _ = generate(n_clients=24)
    assert (clients["note"] == "fictional").all()
    assert clients["client_name"].is_unique


def test_month_range():
    assert month_range("2026-02", 3) == ["2025-12", "2026-01", "2026-02"]


@pytest.mark.parametrize("kw", [{"n_clients": 0}, {"n_clients": 99}, {"n_months": 1}])
def test_invalid_arguments(kw):
    with pytest.raises(ValueError):
        generate(**kw)


def test_write_dataset_roundtrip(tmp_path):
    paths = write_dataset(tmp_path, n_clients=2, n_months=3, seed=3)
    c1, m1 = load(paths["xlsx"])
    c2, m2 = load(paths["clients_csv"], paths["metrics_csv"])
    assert len(m1) == len(m2) == 2 * 3 * 4
    assert m1["revenue"].sum() == pytest.approx(m2["revenue"].sum())
    assert list(c1["client_id"]) == list(c2["client_id"])
