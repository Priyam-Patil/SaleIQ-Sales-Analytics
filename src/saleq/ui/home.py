"""Landing page, feature directory, and dataset-adaptive dashboard."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from saleq.analytics.business import aggregate
from saleq.analytics.temporal import trend
from saleq.data.session import PREPARED_CAPABILITIES_KEY, session_dataset
from saleq.ui.business_page import context
from saleq.ui.dataset_page import _load_sample
from saleq.ui.eda_page import plot, prepared_context


FEATURES = (
    ("Dataset & Preprocessing", "Validate a CSV or workbook, review column suggestions, and choose transparent cleaning actions."),
    ("Exploratory Analysis", "Inspect distributions, missingness, statistical summaries, and evidence-based discoveries."),
    ("Data Explorer", "Search, filter, sort, and safely export records from the prepared dataset."),
    ("Sales and Revenue", "Review eligible sales, order, and period metrics with explicit coverage rules."),
    ("Products and Categories", "Compare product and category contributions using available fields."),
    ("Customers and Retention", "Explore privacy-masked customer contribution, RFM groups, and retention where supported."),
    ("Regional and Channel Performance", "Compare mapped regions and channels at the granularity in your data."),
    ("Trends and Profitability", "Inspect temporal trends, anomaly rules, forecast validation, and supported profit measures."),
    ("Business Insights", "Read traceable observations and practical review suggestions based on active records."),
    ("Report Center", "Prepare filtered aggregate reports in CSV, Excel, and PDF formats."),
)


def open_workspace() -> None:
    st.session_state["saleq_nav"] = "Dataset & Preprocessing"


def explore_sample() -> None:
    _load_sample()
    open_workspace()


def open_feature(page: str) -> None:
    if page not in ("Dataset & Preprocessing", "Overview", "Feature Guide"):
        if session_dataset(st.session_state) is None:
            st.session_state["saleq_navigation_notice"] = (
                "This workspace needs a dataset. Upload a file or explicitly choose the optional sample to continue."
            )
            page = "Dataset & Preprocessing"
    st.session_state["saleq_nav"] = page


def _feature_cards(*, linked: bool) -> None:
    for start in range(0, len(FEATURES), 2):
        columns = st.columns(2, gap="medium")
        for column, (page, description) in zip(columns, FEATURES[start : start + 2]):
            with column:
                workspace_label = '<span class="sq-feature-label">WORKSPACE</span>' if linked else ""
                st.markdown(
                    f'<div class="sq-feature">'
                    f"{workspace_label}"
                    f'<h3>{page}</h3><p>{description}</p></div>',
                    unsafe_allow_html=True,
                )
                if linked:
                    st.button(
                        f"Open {page}",
                        key=f"saleiq_feature_{start}_{page}",
                        on_click=open_feature,
                        args=(page,),
                        width="stretch",
                    )


def landing() -> None:
    with st.container(key="saleiq_landing_page"):
        st.markdown(
            """
            <section class="sq-landing" aria-labelledby="saleiq-hero-title">
              <div class="sq-kicker">SALEIQ · SALES ANALYTICS</div>
              <h1 id="saleiq-hero-title">Understand sales.<br><span>Drive growth.</span></h1>
              <p>Bring your sales data into a clear, flexible workspace. Prepare it transparently, explore what it supports, and share evidence-based findings.</p>
            </section>
            """,
            unsafe_allow_html=True,
        )
        with st.container(key="saleiq_landing_actions"):
            primary, secondary = st.columns([1, 1], gap="small")
            with primary:
                st.button("Upload Dataset", type="primary", on_click=open_workspace, width="stretch")
            with secondary:
                st.button("Explore Sample Dataset", on_click=explore_sample, width="stretch")
        st.markdown(
            '<p class="sq-landing-formats">CSV · XLSX · XLS · up to 20 MB</p>'
            '<p class="sq-landing-privacy">Uploads stay in your current session and are not saved to project storage.</p>',
            unsafe_allow_html=True,
        )

        st.markdown('<div class="sq-section-title">From raw file to useful decisions</div>', unsafe_allow_html=True)
        steps = (("01", "Upload"), ("02", "Prepare"), ("03", "Analyze"), ("04", "Discover"), ("05", "Export"))
        for column, (number, label) in zip(st.columns(5, gap="small"), steps):
            with column:
                st.markdown(f'<div class="sq-workflow-step"><span>{number}</span><strong>{label}</strong></div>', unsafe_allow_html=True)

        st.markdown('<div class="sq-section-title">A complete sales analytics toolkit</div>', unsafe_allow_html=True)
        st.markdown(
            '<p class="sq-landing-intro">Analysis is enabled when the active prepared dataset contains the fields and business meaning it needs.</p>',
            unsafe_allow_html=True,
        )
        _feature_cards(linked=False)
        st.markdown(
            '<div class="sq-privacy-note"><strong>Your data stays session-scoped.</strong>'
            '<p>Confirmed mappings and explicit preprocessing choices control the analysis; unsupported facts are never filled in.</p></div>',
            unsafe_allow_html=True,
        )
        with st.container(key="saleiq_landing_guide_action"):
            st.button("Explore All Features", on_click=open_feature, args=("Feature Guide",), width="content")


def render_feature_guide() -> None:
    with st.container(key="saleiq_feature_guide"):
        st.markdown('<div class="sq-kicker">WORKSPACE DIRECTORY</div>', unsafe_allow_html=True)
        st.title("Explore all features")
        st.caption("Choose a workspace. Analytical pages use the active prepared dataset and explain when required fields are unavailable.")
        if session_dataset(st.session_state) is None:
            st.info("Start by uploading a dataset. The optional UCI sample loads only when you choose Explore Sample Dataset.")
            st.button("Upload Dataset", type="primary", on_click=open_workspace, width="stretch")
            st.button("Explore Sample Dataset", on_click=explore_sample, width="stretch")
        _feature_cards(linked=True)


def dashboard() -> None:
    prepared = prepared_context()
    if prepared is None:
        st.markdown('<div class="sq-kicker">DATASET OVERVIEW</div>', unsafe_allow_html=True)
        st.title("Your sales workspace")
        st.info("Your dataset is loaded. Confirm its columns and run preprocessing to open dataset-backed analysis.")
        st.button("Continue to Dataset & Preprocessing", on_click=open_workspace, type="primary")
        return
    result, cache = prepared
    st.markdown('<div class="sq-kicker">YOUR PERFORMANCE OVERVIEW</div>', unsafe_allow_html=True)
    st.title("Sales dashboard")
    st.caption("Explore the current prepared dataset. Filters apply to the dashboard and business pages.")
    try:
        history, data, bounds, tables = context(result, cache)
    except ValueError as exc:
        st.warning(str(exc))
        return
    if data.empty:
        st.info("No prepared records match these filters. Adjust the global business filters to continue.")
        return
    summary = aggregate(data)
    if summary.empty:
        st.info("No metrics are available for this selection.")
        return
    totals = summary.iloc[0]
    metrics = [("Net sales", "net_sales"), ("Purchasing orders", "purchasing_orders"),
               ("Units sold", "units_sold"), ("Customers", "customers")]
    available = [(name, key) for name, key in metrics if key in totals and pd.notna(totals[key])]
    if not available:
        available = [("Prepared records", "records")]
    for col, (name, key) in zip(st.columns(len(available)), available):
        with col:
            st.metric(name, f"{totals[key]:,.2f}" if key == "net_sales" else f"{int(totals[key]):,}")
    if "net_sales" in data and data.net_sales.isna().any():
        st.warning(f"Net sales are unavailable for {data.net_sales.isna().sum():,} records. Financial totals require complete coverage.")
    st.caption("Purchasing orders count distinct completed order IDs. Customer counts exclude missing IDs; other metrics retain those records.")
    left, right = st.columns(2)
    with left:
        st.subheader("Sales over time")
        if "order_date" in data and data.order_date.notna().any():
            periods = trend(data, "Monthly")
            metric = "net_sales" if "net_sales" in periods and periods.net_sales.notna().any() else "records"
            shown = periods[metric].iloc[-240:]
            fig = go.Figure(go.Scatter(x=shown.index.to_timestamp(), y=shown, mode="lines+markers", connectgaps=False, line={"color": "#6366f1", "width": 3}, fill="tozeroy"))
            fig.update_layout(yaxis_title="Net sales" if metric == "net_sales" else "Records", xaxis_title="Month", height=310, margin={"l": 20, "r": 20, "t": 20, "b": 20})
            plot(fig, "dashboard_trend")
            st.caption("Monthly totals use all selected records. Missing months remain gaps.")
        else:
            st.info("Confirm a transaction date to see a monthly trend.")
    with right:
        st.subheader("Product performance")
        dimension = next((c for c in ("product_name", "product_id", "category") if c in data), None)
        if dimension:
            grouped = aggregate(data, dimension)
            metric = "net_sales" if "net_sales" in grouped and grouped.net_sales.notna().any() else "records"
            if metric in grouped:
                ranked = grouped[metric].dropna().sort_values(ascending=False).head(8)
                fig = go.Figure(go.Bar(x=ranked.values, y=ranked.index.astype(str), orientation="h", marker_color="#0d9c78"))
                fig.update_layout(xaxis_title="Net sales" if metric == "net_sales" else "Records", yaxis={"autorange": "reversed"}, height=310, margin={"l": 20, "r": 20, "t": 20, "b": 20})
                plot(fig, "dashboard_products")
        else:
            st.info("Map a product or category to compare performance.")
    st.subheader("Customer insights")
    if "customer_id" in data:
        known = int(data.customer_id.notna().sum())
        st.write(f"{data.customer_id.nunique():,} identified customers across {known:,} of {len(data):,} records.")
        st.caption("Customer history and repeat purchase analysis are available in Customers and Retention.")
    else:
        st.info("Map a customer identifier to unlock customer insights.")
    with st.expander("Dataset capabilities"):
        for item in st.session_state.get(PREPARED_CAPABILITIES_KEY, []):
            st.write(f"**{item.label}** · {item.status.value} — {item.explanation}")
    st.info("Use the sidebar or Feature Guide to open a supported analysis workspace.")


def render_home() -> None:
    if session_dataset(st.session_state) is None:
        landing()
    else:
        dashboard()
