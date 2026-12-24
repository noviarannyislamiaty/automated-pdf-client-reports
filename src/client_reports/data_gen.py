"""Seeded synthetic data generator for monthly per-client, per-channel metrics.

Everything produced here is synthetic. Client names are invented and every
client carries a "(fictional)" note in the clients table.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

CHANNELS = ["Organic Search", "Paid Search", "Paid Social", "Email"]

# Invented client names (fictional businesses).
CLIENT_NAMES = [
    ("Copperleaf Ceramics", "Retail"),
    ("Juniper Vale Outfitters", "Retail"),
    ("Saltmarsh Cycle Works", "Retail"),
    ("Quillbrook Dental Studio", "Healthcare"),
    ("Ember & Oat Bakehouse", "Food & Beverage"),
    ("Lanternfield Language School", "Education"),
    ("Mossgate Home Repair", "Home Services"),
    ("Briarwick Pet Supply", "Retail"),
    ("Tidewell Yoga Loft", "Fitness"),
    ("Orchardine Florists", "Retail"),
    ("Pebblecrest Accounting", "Professional Services"),
    ("Starling Row Bookshop", "Retail"),
    ("Ironfern Climbing Gym", "Fitness"),
    ("Hollowmere Coffee Roasters", "Food & Beverage"),
    ("Kestrel Lane Law Office", "Professional Services"),
    ("Windlow Solar Installers", "Home Services"),
    ("Ambergrove Skin Clinic", "Healthcare"),
    ("Thistledown Toy Co", "Retail"),
    ("Cobaltreef Dive Center", "Travel"),
    ("Rookwood Coding Bootcamp", "Education"),
    ("Fernhollow Guest House", "Travel"),
    ("Velvetpine Furniture", "Retail"),
    ("Brindlebay Vet Clinic", "Healthcare"),
    ("Silverbirch Tutoring", "Education"),
]

ACCOUNT_MANAGERS = ["A. Rivera", "J. Okafor", "M. Lindqvist", "S. Tanaka"]

# Per-channel base profile: (sessions share, CTR, conv rate, cost per click)
_CHANNEL_PROFILE = {
    "Organic Search": (0.42, 0.035, 0.020, 0.0),
    "Paid Search": (0.28, 0.055, 0.035, 1.35),
    "Paid Social": (0.20, 0.012, 0.015, 0.80),
    "Email": (0.10, 0.180, 0.045, 0.05),
}


def month_range(end_month: str, n_months: int) -> list[str]:
    end = pd.Period(end_month, freq="M")
    return [str(end - i) for i in range(n_months - 1, -1, -1)]


def generate(n_clients: int = 24, n_months: int = 12, end_month: str = "2026-11",
             seed: int = 42) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (clients, metrics) DataFrames. Fully deterministic for a seed."""
    if not 1 <= n_clients <= len(CLIENT_NAMES):
        raise ValueError(f"n_clients must be between 1 and {len(CLIENT_NAMES)}")
    if n_months < 2:
        raise ValueError("n_months must be >= 2 to compute month-over-month deltas")
    rng = np.random.default_rng(seed)
    months = month_range(end_month, n_months)

    clients = []
    rows = []
    for i in range(n_clients):
        name, industry = CLIENT_NAMES[i]
        cid = f"C{i + 1:03d}"
        clients.append({
            "client_id": cid,
            "client_name": name,
            "industry": industry,
            "account_manager": ACCOUNT_MANAGERS[i % len(ACCOUNT_MANAGERS)],
            "currency": "USD",
            "note": "fictional",
        })
        base_sessions = rng.uniform(4_000, 60_000)
        aov = rng.uniform(25, 260)
        growth = rng.normal(0.012, 0.02)          # monthly trend
        season_amp = rng.uniform(0.0, 0.15)
        phase = rng.uniform(0, 2 * np.pi)
        # A late "shock" for a few clients makes narratives more varied.
        shock = rng.choice([0.0, 0.0, 0.0, -0.22, 0.25])
        for m_idx, month in enumerate(months):
            trend = (1 + growth) ** m_idx
            season = 1 + season_amp * np.sin(2 * np.pi * m_idx / 12 + phase)
            month_factor = trend * season * (1 + (shock if m_idx == n_months - 1 else 0.0))
            for ch in CHANNELS:
                share, ctr, cr, cpc = _CHANNEL_PROFILE[ch]
                sessions = base_sessions * share * month_factor * rng.lognormal(0, 0.06)
                sessions = int(round(max(sessions, 50)))
                ctr_m = max(ctr * rng.lognormal(0, 0.08), 1e-4)
                clicks = sessions  # one session per click is a reasonable simplification
                impressions = int(round(clicks / ctr_m))
                cr_m = max(cr * rng.lognormal(0, 0.12), 1e-4)
                conversions = int(rng.binomial(sessions, min(cr_m, 0.5)))
                revenue = round(conversions * aov * rng.lognormal(0, 0.05), 2)
                ad_spend = round(clicks * cpc * rng.lognormal(0, 0.07), 2) if cpc > 0 else 0.0
                rows.append({
                    "client_id": cid,
                    "month": month,
                    "channel": ch,
                    "impressions": impressions,
                    "clicks": clicks,
                    "sessions": sessions,
                    "conversions": conversions,
                    "revenue": revenue,
                    "ad_spend": ad_spend,
                })
    return pd.DataFrame(clients), pd.DataFrame(rows)


def write_dataset(out_dir: str | Path, **kwargs) -> dict[str, Path]:
    """Write clients.csv, metrics.csv and a combined Excel workbook."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    clients, metrics = generate(**kwargs)
    paths = {
        "clients_csv": out / "clients.csv",
        "metrics_csv": out / "metrics.csv",
        "xlsx": out / "agency_metrics.xlsx",
    }
    clients.to_csv(paths["clients_csv"], index=False)
    metrics.to_csv(paths["metrics_csv"], index=False)
    with pd.ExcelWriter(paths["xlsx"], engine="openpyxl") as xw:
        clients.to_excel(xw, sheet_name="clients", index=False)
        metrics.to_excel(xw, sheet_name="metrics", index=False)
    return paths
