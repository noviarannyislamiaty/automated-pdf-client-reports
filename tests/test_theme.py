import json
from pathlib import Path

import pytest

from client_reports.theme import Theme, load_theme


def test_defaults_are_fictional_branding():
    t = Theme()
    assert "(fictional)" in t.agency_name
    assert t.page_size == "A4"


def test_load_yaml(tmp_path):
    p = tmp_path / "t.yaml"
    p.write_text('agency_name: "Testline Media (fictional)"\nprimary: "#112233"\n')
    t = load_theme(p)
    assert t.agency_name == "Testline Media (fictional)" and t.primary == "#112233"
    assert t.accent == Theme().accent


def test_load_json_with_overrides(tmp_path):
    p = tmp_path / "t.json"
    p.write_text(json.dumps({"page_size": "LETTER", "logo_initials": "TM"}))
    t = load_theme(p, overrides={"accent": "#00ff00"})
    assert t.page_size == "LETTER" and t.logo_initials == "TM" and t.accent == "#00ff00"


def test_repo_theme_files_load():
    cfg = Path(__file__).resolve().parents[1] / "config"
    assert load_theme(cfg / "theme.yaml").logo_initials == "BQ"
    assert load_theme(cfg / "theme_alt.json").page_size == "LETTER"


@pytest.mark.parametrize("bad", [{"primary": "blue"}, {"series": []}, {"series": ["#12"]},
                                 {"page_size": "A3"}, {"logo_initials": "ABCD"}])
def test_invalid_values(bad):
    with pytest.raises(ValueError):
        Theme(**bad)


def test_unknown_key_rejected(tmp_path):
    p = tmp_path / "t.json"
    p.write_text(json.dumps({"colour": "#000000"}))
    with pytest.raises(ValueError, match="unknown theme keys"):
        load_theme(p)


def test_unsupported_extension(tmp_path):
    p = tmp_path / "t.toml"
    p.write_text("x=1")
    with pytest.raises(ValueError):
        load_theme(p)
