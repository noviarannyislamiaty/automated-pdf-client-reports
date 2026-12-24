"""Report theme: agency branding, colors and fonts, loaded from YAML or JSON."""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

import yaml

HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


@dataclass
class Theme:
    agency_name: str = "Brightquill Agency (fictional)"
    tagline: str = "Monthly Performance Report"
    logo_initials: str = "BQ"
    primary: str = "#1f3a5f"        # headers, cover band
    accent: str = "#f47230"         # highlights, logo mark
    text: str = "#191919"
    muted: str = "#666666"
    positive: str = "#008a17"
    negative: str = "#c62828"
    surface: str = "#ffffff"
    table_stripe: str = "#f3f5f8"
    # Categorical slots for charts (validated default palette order).
    series: list[str] = field(default_factory=lambda: ["#257de0", "#f47230", "#00b894", "#f2a600"])
    comparison: str = "#b8bec6"     # neutral for "previous month" bars
    font: str = "Helvetica"
    font_bold: str = "Helvetica-Bold"
    page_size: str = "A4"           # "A4" or "LETTER"
    footer_note: str = "Prepared with synthetic demo data. All names are fictional."

    def __post_init__(self) -> None:
        for f in fields(self):
            val = getattr(self, f.name)
            if f.name == "series":
                if not val or not all(isinstance(c, str) and HEX_RE.match(c) for c in val):
                    raise ValueError("theme.series must be a non-empty list of #RRGGBB colors")
            elif f.name in {"primary", "accent", "text", "muted", "positive", "negative",
                            "surface", "table_stripe", "comparison"}:
                if not isinstance(val, str) or not HEX_RE.match(val):
                    raise ValueError(f"theme.{f.name} must be a #RRGGBB color, got {val!r}")
        if self.page_size.upper() not in {"A4", "LETTER"}:
            raise ValueError("theme.page_size must be 'A4' or 'LETTER'")
        if not 1 <= len(self.logo_initials) <= 3:
            raise ValueError("theme.logo_initials must be 1-3 characters")

    def to_dict(self) -> dict:
        return asdict(self)


def load_theme(path: str | Path | None = None, overrides: dict | None = None) -> Theme:
    data: dict = {}
    if path is not None:
        p = Path(path)
        text = p.read_text(encoding="utf-8")
        if p.suffix.lower() == ".json":
            data = json.loads(text)
        elif p.suffix.lower() in {".yaml", ".yml"}:
            data = yaml.safe_load(text) or {}
        else:
            raise ValueError(f"unsupported theme file type: {p.suffix}")
        if not isinstance(data, dict):
            raise ValueError("theme file must contain a mapping")
    data.update(overrides or {})
    known = {f.name for f in fields(Theme)}
    unknown = set(data) - known
    if unknown:
        raise ValueError(f"unknown theme keys: {sorted(unknown)}")
    return Theme(**data)
