import pytest
from pypdf import PdfReader

from client_reports.charts import all_charts
from client_reports.kpis import build_client_report_data
from client_reports.narrative import build_narrative
from client_reports.pdf_report import EXPECTED_PAGES, render_pdf
from client_reports.theme import Theme


@pytest.fixture(scope="module")
def rendered(tmp_path_factory, small_dataset):
    clients, metrics = small_dataset
    d = build_client_report_data(clients, metrics, "C001")
    n = build_narrative(d)
    path = render_pdf(d, n, Theme(), tmp_path_factory.mktemp("pdf") / "r.pdf")
    reader = PdfReader(str(path))
    return d, n, path, reader


def _norm(s):
    return " ".join(s.split())


def test_pdf_exists_and_has_expected_pages(rendered):
    _, _, path, reader = rendered
    assert path.stat().st_size > 20_000
    assert path.read_bytes()[:5] == b"%PDF-"
    assert len(reader.pages) == EXPECTED_PAGES == 4


def test_cover_text(rendered):
    d, _, _, reader = rendered
    text = _norm(reader.pages[0].extract_text())
    assert d.client_name in text
    assert "Brightquill Agency (fictional)" in text
    assert "November 2026" in text and "Page 1 of 4" in text


def test_summary_page_contains_kpis_and_insights(rendered):
    _, n, _, reader = rendered
    text = _norm(reader.pages[1].extract_text())
    assert "Executive summary" in text and "Key metrics" in text
    for label in ["Revenue", "Conversion rate", "Cost per acquisition", "Return on ad spend"]:
        assert label in text
    assert _norm(n.headline) in text
    for rec in n.recommendations:
        assert _norm(rec) in text


def test_charts_and_appendix_pages(rendered):
    d, _, _, reader = rendered
    assert "Performance charts" in reader.pages[2].extract_text()
    assert len(reader.pages[2].images) == 3
    appendix = _norm(reader.pages[3].extract_text())
    assert "Appendix" in appendix and "KPI definitions" in appendix
    for m in d.monthly["month"]:
        assert m in appendix


def test_metadata(rendered):
    d, _, _, reader = rendered
    assert reader.metadata.title.startswith(d.client_name)
    assert reader.metadata.author == "Brightquill Agency (fictional)"


def test_letter_theme_changes_page_size_and_branding(tmp_path, small_dataset):
    clients, metrics = small_dataset
    d = build_client_report_data(clients, metrics, "C002")
    t = Theme(agency_name="Northpeak Studio (fictional)", page_size="LETTER", logo_initials="NS")
    path = render_pdf(d, build_narrative(d), t, tmp_path / "l.pdf")
    reader = PdfReader(str(path))
    box = reader.pages[0].mediabox
    assert (round(float(box.width)), round(float(box.height))) == (612, 792)
    assert len(reader.pages) == 4
    assert "Northpeak Studio (fictional)" in reader.pages[1].extract_text()


def test_charts_are_png(small_dataset, theme):
    clients, metrics = small_dataset
    d = build_client_report_data(clients, metrics, "C003")
    charts = all_charts(d, theme)
    assert set(charts) == {"trend", "channels", "channel_mix"}
    assert all(b[:8] == b"\x89PNG\r\n\x1a\n" for b in charts.values())
