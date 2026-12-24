"""A placeholder agency logo drawn with reportlab vector shapes (no real logo)."""
from __future__ import annotations

from reportlab.graphics.shapes import Circle, Drawing, Polygon, String
from reportlab.lib.colors import HexColor, white

from .theme import Theme


def draw_logo(theme: Theme, size: float = 48) -> Drawing:
    """Circle badge with the theme's initials and a small quill-like accent."""
    d = Drawing(size, size)
    r = size / 2
    d.add(Circle(r, r, r, fillColor=HexColor(theme.primary), strokeColor=None))
    d.add(Circle(r, r, r * 0.86, fillColor=None, strokeColor=HexColor(theme.accent),
                 strokeWidth=max(size * 0.04, 1)))
    # Quill: a thin slanted triangle in the accent color.
    d.add(Polygon([r * 1.25, r * 1.55, r * 1.55, r * 1.70, r * 1.05, r * 1.05],
                  fillColor=HexColor(theme.accent), strokeColor=None))
    d.add(String(r, r * 0.72, theme.logo_initials, fontName=theme.font_bold,
                 fontSize=size * 0.34, fillColor=white, textAnchor="middle"))
    return d
