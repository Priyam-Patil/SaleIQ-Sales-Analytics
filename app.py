"""SaleIQ's Streamlit entry point."""

import streamlit as st

from saleq.ui.business_page import PAGES, render_business
from saleq.ui.home import render_home
from saleq.ui.reports_page import PAGES as REPORT_PAGES, render_insights, render_reports
from saleq.config import APP_NAME, TAGLINE
from saleq.ui.dataset_page import render_dataset_workspace
from saleq.ui.eda_page import render_data_explorer, render_eda, render_overview
from saleq.data.session import session_dataset
from saleq.ui.styles import brand_html, footer, inject_styles

st.set_page_config(page_title=APP_NAME, page_icon="◈", layout="wide")
inject_styles()
with st.sidebar:
    st.markdown(brand_html(), unsafe_allow_html=True)
    page = st.radio(
        "Workspace",
        ("Overview", "Dataset & Preprocessing", "Exploratory Analysis", "Data Explorer", *PAGES, *REPORT_PAGES),
        index=1 if st.session_state.pop("saleq_workspace_page", "Overview") == "Dataset & Preprocessing" else 0,
        label_visibility="collapsed",
    )

if page == "Business Insights":
    render_insights()
elif page == "Report Center":
    render_reports()
elif page in PAGES:
    render_business(page)
elif page == "Dataset & Preprocessing":
    render_dataset_workspace()
elif page == "Exploratory Analysis":
    render_eda()
elif page == "Data Explorer":
    render_data_explorer()
else:
    render_home()
footer()
