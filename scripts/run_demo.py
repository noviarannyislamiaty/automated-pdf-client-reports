"""End-to-end demo: regenerate data, build all reports, keep samples + metrics.

Usage: python3 scripts/run_demo.py
Writes:
  outputs/run_manifest.json        manifest of the full 24-client batch
  outputs/demo_metrics.json        timing and output summary used in the README
  outputs/sample_pdfs/*.pdf        three sample reports (default theme) + one alt theme
  outputs/previews/*.png           PNG renders of sample report pages
"""
from __future__ import annotations

import json
import shutil
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from client_reports.data_gen import write_dataset  # noqa: E402
from client_reports.loader import load  # noqa: E402
from client_reports.pipeline import render_previews, run_batch  # noqa: E402
from client_reports.theme import load_theme  # noqa: E402

SAMPLES = ["C001", "C005", "C014"]


def main() -> None:
    out = ROOT / "outputs"
    for sub in ["sample_pdfs", "previews"]:
        shutil.rmtree(out / sub, ignore_errors=True)
        (out / sub).mkdir(parents=True)

    paths = write_dataset(ROOT / "data", n_clients=24, n_months=12, end_month="2026-11", seed=42)
    t0 = time.perf_counter()
    clients, metrics = load(paths["xlsx"])
    load_s = time.perf_counter() - t0
    theme = load_theme(ROOT / "config" / "theme.yaml")

    with tempfile.TemporaryDirectory() as tmp:
        res = run_batch(clients, metrics, theme, tmp, use_env_llm=False)
        m = res.manifest
        for e in m["reports"]:
            if e["client_id"] in SAMPLES and e["status"] == "ok":
                shutil.copy(Path(tmp) / e["pdf"], out / "sample_pdfs")
        shutil.copy(res.manifest_path, out / "run_manifest.json")

        alt = run_batch(clients, metrics, load_theme(ROOT / "config" / "theme_alt.json"),
                        Path(tmp) / "alt", client_ids=["C008"], use_env_llm=False)
        alt_pdf = alt.pdfs[0]
        alt_target = out / "sample_pdfs" / f"alt-theme_{alt_pdf.name}"
        shutil.copy(alt_pdf, alt_target)

    first = sorted((out / "sample_pdfs").glob("2026-11_C001_*.pdf"))[0]
    previews = render_previews(first, out / "previews", pages=[0, 1, 2, 3], scale=1.4)
    previews += render_previews(alt_target, out / "previews", pages=[0], scale=1.4)

    secs = [e["seconds"] for e in m["reports"] if e["status"] == "ok"]
    rule_counts: dict[str, int] = {}
    for e in m["reports"]:
        for r in e.get("insight_rules", []):
            rule_counts[r] = rule_counts.get(r, 0) + 1
    summary = {
        "clients": int(len(clients)),
        "metric_rows": int(len(metrics)),
        "months_of_history": int(metrics["month"].nunique()),
        "reporting_month": m["month"],
        "load_seconds": round(load_s, 3),
        "reports_ok": m["reports_ok"],
        "reports_failed": m["reports_failed"],
        "all_reports_4_pages": all(e.get("pages") == 4 for e in m["reports"]),
        "batch_total_seconds": m["total_seconds"],
        "mean_seconds_per_report": round(statistics.mean(secs), 3),
        "median_seconds_per_report": round(statistics.median(secs), 3),
        "max_seconds_per_report": round(max(secs), 3),
        "mean_pdf_kb": round(statistics.mean(e["bytes"] for e in m["reports"]) / 1024, 1),
        "insight_rule_counts": dict(sorted(rule_counts.items(), key=lambda kv: -kv[1])),
        "sample_pdfs": sorted(p.name for p in (out / "sample_pdfs").glob("*.pdf")),
        "previews": [p.name for p in previews],
    }
    (out / "demo_metrics.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
