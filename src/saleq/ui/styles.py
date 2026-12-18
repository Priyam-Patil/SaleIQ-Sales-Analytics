"""Load SaleIQ's local, reusable design system."""

from pathlib import Path

import streamlit as st


_CSS_PATH = Path(__file__).resolve().parents[3] / "assets" / "css" / "saleq.css"


def inject_styles() -> None:
    css = _CSS_PATH.read_text(encoding="utf-8")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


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
