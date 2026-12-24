import json

import pandas as pd
from pypdf import PdfReader

from client_reports.cli import main
from client_reports.data_gen import write_dataset
from client_reports.pipeline import render_previews, run_batch, slugify


def test_batch_generates_all_reports(tmp_path, small_dataset, theme):
    clients, metrics = small_dataset
    res = run_batch(clients, metrics, theme, tmp_path, use_env_llm=False)
    m = res.manifest
    assert m["clients_requested"] == 3 and m["reports_ok"] == 3 and m["reports_failed"] == 0
    assert len(res.pdfs) == 3
    for e in m["reports"]:
        assert e["pages"] == 4 and e["status"] == "ok"
        assert (tmp_path / e["pdf"]).exists()
        assert len(e["sha256"]) == 64
        assert e["insight_rules"][0].startswith("revenue_")
    on_disk = json.loads(res.manifest_path.read_text())
    assert on_disk["reports_ok"] == 3 and on_disk["llm_enabled"] is False


def test_batch_isolates_failures(tmp_path, small_dataset, theme):
    clients, metrics = small_dataset
    extra = pd.DataFrame([{"client_id": "C999", "client_name": "Lonely Month Co (fictional)",
                           "industry": "Retail", "account_manager": "x"}])
    clients2 = pd.concat([clients, extra], ignore_index=True)
    one_row = metrics.iloc[:1].copy()
    one_row["client_id"] = "C999"
    metrics2 = pd.concat([metrics, one_row], ignore_index=True)
    res = run_batch(clients2, metrics2, theme, tmp_path, use_env_llm=False)
    failed = [e for e in res.manifest["reports"] if e["status"] == "failed"]
    assert len(failed) == 1 and failed[0]["client_id"] == "C999"
    assert res.manifest["reports_ok"] == 3


def test_selected_clients_only(tmp_path, small_dataset, theme):
    clients, metrics = small_dataset
    res = run_batch(clients, metrics, theme, tmp_path, client_ids=["C002"], use_env_llm=False)
    assert [e["client_id"] for e in res.manifest["reports"]] == ["C002"]
    assert "C002" in res.pdfs[0].name


def test_previews_render_png(tmp_path, small_dataset, theme):
    clients, metrics = small_dataset
    res = run_batch(clients, metrics, theme, tmp_path, client_ids=["C001"], use_env_llm=False)
    pngs = render_previews(res.pdfs[0], tmp_path / "prev", pages=[0, 2])
    assert len(pngs) == 2
    assert all(p.read_bytes()[:4] == b"\x89PNG" for p in pngs)


def test_slugify():
    assert slugify("Ember & Oat Bakehouse") == "ember-oat-bakehouse"


def test_cli_end_to_end(tmp_path, capsys):
    paths = write_dataset(tmp_path / "data", n_clients=2, n_months=4, seed=5)
    code = main(["batch", "--clients", str(paths["clients_csv"]), "--metrics",
                 str(paths["metrics_csv"]), "--out", str(tmp_path / "out"), "--no-llm",
                 "--month", "2026-10"])
    assert code == 0
    manifest = json.loads((tmp_path / "out" / "run_manifest.json").read_text())
    assert manifest["reports_ok"] == 2 and manifest["month"] == "2026-10"
    pdfs = sorted((tmp_path / "out" / "pdfs").glob("*.pdf"))
    assert len(pdfs) == 2 and all(p.name.startswith("2026-10_") for p in pdfs)
    assert "October 2026" in PdfReader(str(pdfs[0])).pages[0].extract_text()
    assert '"reports_ok": 2' in capsys.readouterr().out


def test_cli_xlsx_with_alt_theme(tmp_path):
    from pathlib import Path
    paths = write_dataset(tmp_path / "data", n_clients=1, n_months=3, seed=9)
    theme = Path(__file__).resolve().parents[1] / "config" / "theme_alt.json"
    code = main(["batch", "--xlsx", str(paths["xlsx"]), "--theme", str(theme),
                 "--out", str(tmp_path / "out"), "--no-llm"])
    assert code == 0
    pdf = next((tmp_path / "out" / "pdfs").glob("*.pdf"))
    assert "Northpeak Studio (fictional)" in PdfReader(str(pdf)).pages[1].extract_text()
