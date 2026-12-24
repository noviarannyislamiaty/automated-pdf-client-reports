"""Regenerate the synthetic sample dataset (seeded, deterministic).

Usage: python3 data/generate_data.py [--seed 42] [--clients 24] [--months 12]
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from client_reports.data_gen import write_dataset  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--clients", type=int, default=24)
    ap.add_argument("--months", type=int, default=12)
    ap.add_argument("--end-month", default="2026-11")
    a = ap.parse_args()
    paths = write_dataset(ROOT / "data", n_clients=a.clients, n_months=a.months,
                          end_month=a.end_month, seed=a.seed)
    for k, p in paths.items():
        print(f"{k}: {p.relative_to(ROOT)}")
