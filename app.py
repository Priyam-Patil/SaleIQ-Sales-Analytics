"""SaleIQ's Streamlit entry point."""

import streamlit as st

from saleq.ui.business_page import PAGES, render_business
from saleq.ui.home import render_home
from saleq.ui.reports_page import PAGES as REPORT_PAGES, render_insights, render_reports
from saleq.config import APP_NAME, TAGLINE
from saleq.ui.dataset_page import render_dataset_workspace
from saleq.ui.eda_page import render_data_explorer, render_eda, render_overview
from saleq.data.session import PREPROCESSING_KEY, session_dataset
from saleq.ui.styles import brand_html, footer, inject_styles

st.set_page_config(page_title=APP_NAME, page_icon="assets/images/saleiq-mark.png", layout="wide")
inject_styles()
pages = ("Overview", "Feature Guide", "Dataset & Preprocessing", "Exploratory Analysis", "Data Explorer", *PAGES, *REPORT_PAGES)
if "saleq_nav" not in st.session_state:
    st.session_state["saleq_nav"] = st.session_state.pop("saleq_workspace_page", "Overview")
elif "saleq_workspace_page" in st.session_state:
    st.session_state["saleq_nav"] = st.session_state.pop("saleq_workspace_page")
if st.session_state["saleq_nav"] not in pages:
    st.session_state["saleq_nav"] = "Overview"
with st.sidebar:
    st.markdown(brand_html(), unsafe_allow_html=True)
    page = st.radio(
        "Workspace",
        pages,
        key="saleq_nav",
        label_visibility="collapsed",
    )
    dataset = session_dataset(st.session_state)
    st.markdown('<div class="sq-sidebar-divider"></div>', unsafe_allow_html=True)
    st.caption("ACTIVE DATASET")
    if dataset is None:
        st.markdown('<span class="sq-status sq-status--unavailable">No dataset loaded</span>', unsafe_allow_html=True)
        st.caption("Upload your own file or choose the optional sample to begin.")
    else:
        prepared = st.session_state.get(PREPROCESSING_KEY)
        status = "Prepared" if prepared is not None else "Setup required"
        css_status = "available" if prepared is not None else "partial"
        st.markdown(f'<span class="sq-status sq-status--{css_status}">{status}</span>', unsafe_allow_html=True)
        st.caption(f"{dataset.filename} · {len(dataset.frame):,} source records")

notice = st.session_state.pop("saleq_navigation_notice", None)
if notice:
    st.info(notice)

if page == "Business Insights":
    render_insights()
elif page == "Report Center":
    render_reports()
elif page in PAGES:
    render_business(page)
elif page == "Dataset & Preprocessing":
    render_dataset_workspace()
elif page == "Feature Guide":
    from saleq.ui.home import render_feature_guide
    render_feature_guide()
elif page == "Exploratory Analysis":
    render_eda()
elif page == "Data Explorer":
    render_data_explorer()
else:
    render_home()
footer()
