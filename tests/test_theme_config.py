"""Regression coverage for SaleIQ's viewer-selectable theme system."""

import tomllib
from pathlib import Path

from saleq.ui.styles import _active_dark_theme_css, theme_token_css


def test_light_and_dark_custom_themes_remain_switchable():
    project = Path(__file__).resolve().parents[1]
    config = tomllib.loads((project / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    themes = config["theme"]

    assert themes["base"] == "light"
    assert themes["light"]["primaryColor"] == "#4f46e5"
    assert themes["dark"]["primaryColor"] == "#9b91ff"
    assert themes["light"]["chartCategoricalColors"]
    assert themes["dark"]["chartCategoricalColors"]

    css = (project / "assets" / "css" / "saleq.css").read_text(encoding="utf-8")
    assert "prefers-color-scheme" not in css
    assert "html[data-theme=\"dark\"]" not in css


def test_custom_design_tokens_follow_active_theme():
    light = theme_token_css("light")
    dark = theme_token_css("dark")

    assert "--sq-canvas: #f5f7fc" in light
    assert "--sq-ink: #172033" in light
    assert "--sq-canvas: #0b1220" in dark
    assert "--sq-ink: #e6ebf5" in dark
    assert "--sq-emerald: #69d5a8" in dark
    assert theme_token_css(None) == light


def test_native_dark_switch_updates_custom_tokens_without_rerun():
    css = _active_dark_theme_css()

    assert ':root:has([data-testid="stApp"].st-emotion-cache-mpl889)' in css
    assert "--sq-canvas: #0b1220" in css
    assert "--sq-ink: #e6ebf5" in css
