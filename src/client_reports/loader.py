"""Load and validate client metrics from CSV or Excel."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

METRIC_COLUMNS = ["impressions", "clicks", "sessions", "conversions", "revenue", "ad_spend"]
REQUIRED_METRICS = ["client_id", "month", "channel", *METRIC_COLUMNS]
REQUIRED_CLIENTS = ["client_id", "client_name"]


class DataValidationError(ValueError):
    pass


def _validate(clients: pd.DataFrame, metrics: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    missing = [c for c in REQUIRED_CLIENTS if c not in clients.columns]
    if missing:
        raise DataValidationError(f"clients table missing columns: {missing}")
    missing = [c for c in REQUIRED_METRICS if c not in metrics.columns]
    if missing:
        raise DataValidationError(f"metrics table missing columns: {missing}")
    if clients["client_id"].duplicated().any():
        raise DataValidationError("duplicate client_id in clients table")
    metrics = metrics.copy()
    metrics["month"] = metrics["month"].astype(str).str.slice(0, 7)
    try:
        pd.PeriodIndex(metrics["month"], freq="M")
    except Exception as exc:  # pragma: no cover - message path
        raise DataValidationError(f"invalid month value: {exc}") from exc
    for col in METRIC_COLUMNS:
        metrics[col] = pd.to_numeric(metrics[col], errors="coerce")
        if metrics[col].isna().any():
            raise DataValidationError(f"non-numeric or empty values in column '{col}'")
        if (metrics[col] < 0).any():
            raise DataValidationError(f"negative values in column '{col}'")
    unknown = set(metrics["client_id"]) - set(clients["client_id"])
    if unknown:
        raise DataValidationError(f"metrics reference unknown client_id(s): {sorted(unknown)}")
    dup = metrics.duplicated(["client_id", "month", "channel"])
    if dup.any():
        raise DataValidationError("duplicate (client_id, month, channel) rows in metrics")
    return clients.reset_index(drop=True), metrics.reset_index(drop=True)


def load_csv(clients_path: str | Path, metrics_path: str | Path):
    return _validate(pd.read_csv(clients_path, dtype={"client_id": str}),
                     pd.read_csv(metrics_path, dtype={"client_id": str, "month": str}))


def load_excel(path: str | Path):
    clients = pd.read_excel(path, sheet_name="clients", dtype={"client_id": str})
    metrics = pd.read_excel(path, sheet_name="metrics", dtype={"client_id": str, "month": str})
    return _validate(clients, metrics)


def load(source: str | Path, metrics_path: str | Path | None = None):
    """Load from an .xlsx workbook, or from a clients CSV + metrics CSV pair."""
    source = Path(source)
    if source.suffix.lower() in {".xlsx", ".xlsm"}:
        return load_excel(source)
    if metrics_path is None:
        raise DataValidationError("CSV input needs both clients and metrics files")
    return load_csv(source, metrics_path)
