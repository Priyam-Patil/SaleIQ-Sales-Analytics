"""Load SaleIQ's local, reusable design system."""

from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components


_CSS_PATH = Path(__file__).resolve().parents[3] / "assets" / "css" / "saleq.css"

_THEME_TOKENS = {
    "light": """
        --sq-ink: #172033;
        --sq-canvas: #f5f7fc;
        --sq-surface: #ffffff;
        --sq-line: rgba(23, 32, 51, .14);
        --sq-muted: rgba(23, 32, 51, .68);
        --sq-indigo: #4f46e5;
        --sq-indigo-soft: #eeedfd;
        --sq-teal: #087f86;
        --sq-emerald: #087f5b;
        --sq-emerald-soft: #e8f6ef;
        --sq-amber: #875000;
        --sq-amber-soft: #fff3d7;
        --sq-red: #aa2637;
        --sq-red-soft: #fdecef;
    """,
    "dark": """
        --sq-ink: #e6ebf5;
        --sq-canvas: #0b1220;
        --sq-surface: #131e30;
        --sq-line: rgba(230, 235, 245, .16);
        --sq-muted: rgba(230, 235, 245, .72);
        --sq-indigo: #b4abff;
        --sq-indigo-soft: #25244b;
        --sq-teal: #5eead4;
        --sq-emerald: #69d5a8;
        --sq-emerald-soft: #14392e;
        --sq-amber: #ffd073;
        --sq-amber-soft: #453414;
        --sq-red: #ff9ca8;
        --sq-red-soft: #49222a;
    """,
}


def theme_token_css(theme: str | None) -> str:
    """Return SaleIQ design tokens for the active Streamlit theme."""
    mode = "dark" if theme == "dark" else "light"
    return f":root {{\n{_THEME_TOKENS[mode]}\n}}"


def _active_dark_theme_css() -> str:
    """Follow Streamlit's active dark class without forcing an app rerun.

    Streamlit 1.68.0 swaps the generated stApp Emotion class when its native
    theme menu changes. The app pins that version; CSS :has() lets the custom
    palette follow the change immediately and leaves session state untouched.
    """
    return (
        ':root:has([data-testid="stApp"].st-emotion-cache-mpl889) {'
        f"{_THEME_TOKENS['dark']}"
        "}"
    )


def inject_styles() -> None:
    css = _CSS_PATH.read_text(encoding="utf-8")
    components.html((_CSS_PATH.parent.parent / "theme-switch.html").read_text(encoding="utf-8"), height=0)
    # The server's theme snapshot can lag a browser toggle until the next rerun.
    # Always supply a light baseline and let the live dark selector override it.
    st.markdown(
        f"<style>{css}\n{theme_token_css('light')}\n{_active_dark_theme_css()}</style>",
        unsafe_allow_html=True,
    )


def brand_html(*, compact: bool = False) -> str:
    subtitle = "" if compact else '<div class="sq-brand-sub">Sales Analytics</div>'
    return (
        '<div class="sq-brand-row"><span class="sq-mark" aria-label="SaleIQ monogram">SIQ</span>'
        f'<div><div class="sq-brand-name">SaleIQ</div>{subtitle}</div></div>'
    )


def status_html(status: str) -> str:
    css_class = {
        "Available": "available",
        "Partially Available": "partial",
        "Unavailable": "unavailable",
    }.get(status, "unavailable")
    return f'<span class="sq-status sq-status--{css_class}">{status}</span>'


def footer() -> None:
    st.markdown('<div class="sq-footer">SaleIQ — Sales Analytics</div>', unsafe_allow_html=True)
