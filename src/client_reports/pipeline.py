"""Batch pipeline: data -> KPIs -> narrative -> charts -> PDF, plus a run manifest."""
from __future__ import annotations

import hashlib
import json
import platform
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .formatting import month_label
from .kpis import build_client_report_data
from .llm import ClaudeSummaryWriter
from .narrative import build_narrative
from .pdf_report import EXPECTED_PAGES, render_pdf
from .theme import Theme


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def count_pages(path: Path) -> int | None:
    try:
        from pypdf import PdfReader
    except ImportError:
        return None
    return len(PdfReader(str(path)).pages)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@dataclass
class RunResult:
    manifest_path: Path
    manifest: dict
    pdfs: list[Path] = field(default_factory=list)


def run_batch(clients: pd.DataFrame, metrics: pd.DataFrame, theme: Theme, out_dir: str | Path,
              month: str | None = None, client_ids: list[str] | None = None,
              llm_writer: ClaudeSummaryWriter | None = None, use_env_llm: bool = True) -> RunResult:
    out_dir = Path(out_dir)
    pdf_dir = out_dir / "pdfs"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    if llm_writer is None and use_env_llm:
        llm_writer = ClaudeSummaryWriter.from_env()

    ids = client_ids or list(clients["client_id"])
    entries, pdfs = [], []
    t_start = time.perf_counter()
    for cid in ids:
        t0 = time.perf_counter()
        entry: dict = {"client_id": cid}
        try:
            data = build_client_report_data(clients, metrics, cid, month)
            narrative = build_narrative(data)
            if llm_writer is not None:
                narrative = llm_writer.rewrite(narrative, data.client_name, month_label(data.month))
            fname = f"{data.month}_{cid}_{slugify(data.client_name)}.pdf"
            path = render_pdf(data, narrative, theme, pdf_dir / fname)
            pages = count_pages(path)
            entry.update({
                "client_name": data.client_name,
                "month": data.month,
                "status": "ok" if pages in (None, EXPECTED_PAGES) else "unexpected_page_count",
                "pdf": str(path.relative_to(out_dir)),
                "pages": pages,
                "bytes": path.stat().st_size,
                "sha256": sha256(path),
                "narrative_source": narrative.source,
                "llm_status": narrative.meta.get("llm_status"),
                "headline": narrative.headline,
                "insight_rules": [i.rule_id for i in narrative.insights],
                "revenue": data.current["revenue"],
                "revenue_mom_pct": data.deltas["revenue"].pct,
            })
            pdfs.append(path)
        except Exception as exc:  # one bad client must not stop the batch
            entry.update({"status": "failed", "error": f"{type(exc).__name__}: {exc}"})
        entry["seconds"] = round(time.perf_counter() - t0, 4)
        entries.append(entry)
    total = time.perf_counter() - t_start

    ok = [e for e in entries if e["status"] == "ok"]
    manifest = {
        "run_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "python": platform.python_version(),
        "agency": theme.agency_name,
        "month": month or (ok[0]["month"] if ok else None),
        "clients_requested": len(ids),
        "reports_ok": len(ok),
        "reports_failed": sum(e["status"] == "failed" for e in entries),
        "total_seconds": round(total, 3),
        "mean_seconds_per_report": round(total / len(ids), 4) if ids else None,
        "total_pdf_bytes": sum(e.get("bytes", 0) for e in entries),
        "llm_enabled": llm_writer is not None,
        "reports": entries,
    }
    manifest_path = out_dir / "run_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, default=float), encoding="utf-8")
    return RunResult(manifest_path, manifest, pdfs)


def render_previews(pdf_path: str | Path, out_dir: str | Path, pages: list[int] | None = None,
                    scale: float = 1.4) -> list[Path]:
    """Rasterise selected PDF pages to PNG with pypdfium2 (if installed)."""
    import pypdfium2 as pdfium

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf = pdfium.PdfDocument(str(pdf_path))
    paths = []
    try:
        for idx in pages or range(len(pdf)):
            img = pdf[idx].render(scale=scale).to_pil()
            p = out_dir / f"{Path(pdf_path).stem}_page{idx + 1}.png"
            img.save(p)
            paths.append(p)
    finally:
        pdf.close()
    return paths
