import pandas as pd
import pytest

from client_reports.loader import DataValidationError, load, load_csv


def _write(tmp_path, clients, metrics):
    cp, mp = tmp_path / "c.csv", tmp_path / "m.csv"
    clients.to_csv(cp, index=False)
    metrics.to_csv(mp, index=False)
    return cp, mp


def test_valid_csv_loads(tmp_path, small_dataset):
    cp, mp = _write(tmp_path, *small_dataset)
    clients, metrics = load_csv(cp, mp)
    assert len(metrics) == len(small_dataset[1])
    assert metrics["month"].str.match(r"^\d{4}-\d{2}$").all()


def test_missing_metric_column(tmp_path, small_dataset):
    c, m = small_dataset
    cp, mp = _write(tmp_path, c, m.drop(columns=["revenue"]))
    with pytest.raises(DataValidationError, match="missing columns"):
        load_csv(cp, mp)


def test_negative_values_rejected(tmp_path, small_dataset):
    c, m = small_dataset
    m = m.copy()
    m.loc[0, "ad_spend"] = -5
    cp, mp = _write(tmp_path, c, m)
    with pytest.raises(DataValidationError, match="negative"):
        load_csv(cp, mp)


def test_non_numeric_rejected(tmp_path, small_dataset):
    c, m = small_dataset
    m = m.copy().astype({"sessions": object})
    m.loc[0, "sessions"] = "lots"
    cp, mp = _write(tmp_path, c, m)
    with pytest.raises(DataValidationError, match="non-numeric"):
        load_csv(cp, mp)


def test_unknown_client_rejected(tmp_path, small_dataset):
    c, m = small_dataset
    cp, mp = _write(tmp_path, c.iloc[1:], m)
    with pytest.raises(DataValidationError, match="unknown client_id"):
        load_csv(cp, mp)


def test_duplicate_rows_rejected(tmp_path, small_dataset):
    c, m = small_dataset
    cp, mp = _write(tmp_path, c, pd.concat([m, m.iloc[:1]]))
    with pytest.raises(DataValidationError, match="duplicate"):
        load_csv(cp, mp)


def test_csv_requires_metrics_path(tmp_path, small_dataset):
    cp, _ = _write(tmp_path, *small_dataset)
    with pytest.raises(DataValidationError):
        load(cp)
