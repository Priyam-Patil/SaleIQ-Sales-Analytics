"""Landing page and filtered analytical dashboard."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from saleq.analytics.business import aggregate
from saleq.analytics.temporal import trend
from saleq.data.session import PREPARED_CAPABILITIES_KEY, session_dataset
from saleq.ui.business_page import context
from saleq.ui.dataset_page import _load_sample
from saleq.ui.eda_page import plot, prepared_context


def open_workspace():
    st.session_state["saleq_workspace_page"] = "Dataset & Preprocessing"


def explore_sample():
    _load_sample()
    open_workspace()


def landing():
    st.markdown("""
    <div class="sq-landing">
      <div class="sq-kicker">SALEIQ · SALES ANALYTICS</div>
      <h1>Understand sales.<br><span>Drive growth.</span></h1>
      <p>Turn your sales data into a clearer picture of performance, customers, and opportunities.</p>
    </div>
    """, unsafe_allow_html=True)
    primary, secondary, _ = st.columns([1, 1, 2])
    with primary:
        st.button("Upload Dataset", type="primary", on_click=open_workspace, width="stretch")
    with secondary:
        st.button("Explore Sample Dataset", on_click=explore_sample, width="stretch")
    st.caption("CSV, XLSX or XLS · Your upload stays in your current session")
    st.markdown('<div class="sq-section-title">A clearer view of your business</div>', unsafe_allow_html=True)
    columns = st.columns(3)
    cards = [
        ("01", "Know your sales", "Follow revenue, trends and returns with metrics built from your data."),
        ("02", "Understand customers", "Explore purchasing patterns and customer retention over time."),
        ("03", "Find opportunities", "Compare products and regions with clear, evidence-based insights."),
    ]
    for column, (number, title, description) in zip(columns, cards):
        with column:
            st.markdown(f'<div class="sq-feature"><span>{number}</span><h3>{title}</h3><p>{description}</p></div>', unsafe_allow_html=True)


def dashboard():
    prepared = prepared_context()
    if prepared is None:
        st.title("Your sales workspace")
        st.info("Your dataset is loaded. Confirm its columns and run preprocessing to open the dashboard.")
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
            fig = go.Figure(go.Scatter(x=shown.index.to_timestamp(), y=shown, mode="lines+markers", connectgaps=False, line={"color":"#6366f1", "width":3}, fill="tozeroy"))
            fig.update_layout(yaxis_title="Net sales" if metric == "net_sales" else "Records", xaxis_title="Month", height=310, margin={"l":20,"r":20,"t":20,"b":20})
            plot(fig, "dashboard_trend")
            st.caption("Monthly totals use all selected records. Missing months remain gaps.")
        else:
            st.info("Confirm a transaction date to see a monthly trend.")
    with right:
        st.subheader("Product performance")
        dimension = next((c for c in ("product_name","product_id","category") if c in data), None)
        if dimension:
            grouped = aggregate(data, dimension)
            metric = "net_sales" if "net_sales" in grouped and grouped.net_sales.notna().any() else "records"
            if metric in grouped:
                ranked = grouped[metric].dropna().sort_values(ascending=False).head(8)
                fig = go.Figure(go.Bar(x=ranked.values, y=ranked.index.astype(str), orientation="h", marker_color="#0d9c78"))
                fig.update_layout(xaxis_title="Net sales" if metric == "net_sales" else "Records", yaxis={"autorange":"reversed"}, height=310, margin={"l":20,"r":20,"t":20,"b":20})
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
    st.info("Use the sidebar to explore sales, products, customers, regions, and profitability in detail.")


def render_home():
    if session_dataset(st.session_state) is None:
        landing()
    else:
        dashboard()
