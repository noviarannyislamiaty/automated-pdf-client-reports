"""Command-line interface.

Examples
  python3 -m client_reports batch --xlsx data/agency_metrics.xlsx --out outputs/run
  python3 -m client_reports batch --clients data/clients.csv --metrics data/metrics.csv \
      --theme config/theme_alt.json --client C001 --client C002 --out outputs/alt
"""
from __future__ import annotations

import argparse
import json
import sys

from .loader import load
from .pipeline import render_previews, run_batch
from .theme import load_theme


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="client_reports",
                                 description="Generate branded PDF client reports.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("batch", help="generate reports for all (or selected) clients")
    src = b.add_mutually_exclusive_group(required=True)
    src.add_argument("--xlsx", help="Excel workbook with 'clients' and 'metrics' sheets")
    src.add_argument("--clients", help="clients CSV (use with --metrics)")
    b.add_argument("--metrics", help="metrics CSV")
    b.add_argument("--theme", help="theme YAML/JSON file")
    b.add_argument("--month", help="reporting month YYYY-MM (default: latest)")
    b.add_argument("--client", action="append", dest="client_ids", help="client_id (repeatable)")
    b.add_argument("--out", default="outputs/run", help="output directory")
    b.add_argument("--no-llm", action="store_true", help="never use the LLM adapter")
    b.add_argument("--preview", type=int, default=0,
                   help="render PNG previews of the first N PDFs (needs pypdfium2)")
    a = ap.parse_args(argv)

    if a.clients and not a.metrics:
        ap.error("--clients requires --metrics")
    clients, metrics = load(a.xlsx) if a.xlsx else load(a.clients, a.metrics)
    theme = load_theme(a.theme)
    res = run_batch(clients, metrics, theme, a.out, month=a.month, client_ids=a.client_ids,
                    use_env_llm=not a.no_llm)
    m = res.manifest
    print(json.dumps({k: m[k] for k in ["month", "clients_requested", "reports_ok",
                                         "reports_failed", "total_seconds",
                                         "mean_seconds_per_report", "llm_enabled"]}, indent=2))
    print(f"manifest: {res.manifest_path}")
    for pdf in res.pdfs[: a.preview]:
        for p in render_previews(pdf, res.manifest_path.parent / "previews", pages=[0, 1, 2]):
            print(f"preview: {p}")
    return 0 if m["reports_failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
