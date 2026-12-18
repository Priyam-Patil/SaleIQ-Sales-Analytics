"""Prepared dataset overview, EDA and interactive data explorer."""
from datetime import timedelta

import pandas as pd
import streamlit as st

from saleq.analytics.eda import (correlations, discoveries, explorer_schema, filter_records,
                                 profile_eda, recommend_charts, safe_csv)
from saleq.data.session import (MAPPING_KEY, PREPROCESSING_KEY, PREPARED_CAPABILITIES_KEY,
                                DERIVED_KEY, session_dataset)
from saleq.ui.eda_charts import chart, correlation_chart, missing_chart


def prepared_context():
    result = st.session_state.get(PREPROCESSING_KEY)
    mapping = st.session_state.get(MAPPING_KEY)
    if result is None or mapping is None or session_dataset(st.session_state) is None:
        return None
    cache = st.session_state.setdefault(DERIVED_KEY, {})
    if "schema" not in cache:
        cache["schema"] = explorer_schema(result.frame, mapping, result.settings.confirm_financial_semantics)
    return result, cache


def plot(fig, key):
    st.plotly_chart(fig, width="stretch", theme="streamlit", key=key,
                    config={"displaylogo":False, "toImageButtonOptions":{"format":"png","filename":"saleiq-exploration"}})


def guidance():
    st.info("Confirm mappings and run preprocessing in Dataset & Preprocessing to unlock this workspace.")


def render_overview():
    context = prepared_context()
    if context is None:
        guidance()
        return
    result, cache = context
    frame, schema = result.frame, cache["schema"]
    st.title("Dataset overview")
    st.success("Prepared dataset ready for exploration")
    a,b,c,d = st.columns(4)
    a.metric("Prepared records", f"{len(frame):,}")
    b.metric("Dimensions", len(schema.categorical))
    c.metric("Numeric fields", len(schema.numeric))
    d.metric("Data quality", f"{result.comparison.quality_after:.1f}/100")
    st.caption("Quality score uses source columns. Record counts describe rows at their original grain.")
    st.write(f"**Quality review:** {result.comparison.missing_after:,} missing source cells · {result.comparison.duplicates_after:,} exact duplicate rows · {result.comparison.invalid_after:,} invalid mapped values")
    if schema.categorical:
        with st.expander("Available analytical dimensions"):
            st.write(", ".join(schema.categorical))
    has_date_chart = False
    for name in schema.dates:
        dates = frame[name].dropna()
        if len(dates):
            st.write(f"{name} coverage: {dates.min():%Y-%m-%d} to {dates.max():%Y-%m-%d}")
            fig, note = chart(frame, "Time series", name)
            plot(fig, "overview_date")
            st.caption(note)
            has_date_chart = True
            break
    if not has_date_chart and schema.numeric:
        fig, note = chart(frame, "Histogram", schema.numeric[0])
        plot(fig, "overview_numeric")
        st.caption(note)
    elif not has_date_chart and schema.categorical:
        fig, note = chart(frame, "Horizontal bar", schema.categorical[0])
        plot(fig, "overview_category")
        st.caption(note)
    st.subheader("Analytical capabilities")
    for capability in st.session_state.get(PREPARED_CAPABILITIES_KEY, []):
        st.write(f"**{capability.label}** · {capability.status.value} — {capability.explanation}")
    st.info("Open Exploratory Analysis for distributions, correlations and observations, or Data Explorer to inspect and export records.")


def render_eda():
    st.title("Exploratory Analysis")
    context = prepared_context()
    if context is None:
        guidance()
        return
    result, cache = context
    frame, schema = result.frame, cache["schema"]
    if frame.empty:
        st.warning("No prepared records to explore.")
        return
    if schema.withheld:
        st.caption("Withheld from statistics due to ambiguous semantics or currency coverage: " + ", ".join(schema.withheld))
    section = st.radio("Explore", ["Statistical profile", "Chart Explorer", "Data Discovery"], horizontal=True)
    if section in {"Statistical profile", "Data Discovery"}:
        if "profile" not in cache:
            cache["profile"] = profile_eda(frame, schema)
        profile = cache["profile"]
    if section == "Statistical profile":
        st.subheader("Descriptive statistics")
        st.caption("Finite values only. Sample standard deviation and skewness; linear percentiles; outliers outside Q1 − 1.5×IQR / Q3 + 1.5×IQR.")
        st.dataframe(profile["statistics"], hide_index=True, width="stretch")
        st.subheader("Missingness and cardinality")
        st.dataframe(profile["coverage"], hide_index=True, width="stretch")
        if not profile["coverage"].empty and profile["coverage"]["missing"].any():
            plot(missing_chart(profile["coverage"]), "missing")
        st.subheader("Correlation")
        options = [c for c in schema.numeric if frame[c].nunique() > 1]
        selected = st.multiselect("Numeric variables (maximum 20)", options, default=options[:8], max_selections=20)
        if len(selected) > 1:
            key = tuple(selected)
            if cache.get("corr_key") != key:
                cache["corr"] = correlations(frame, key)
                cache["corr_key"] = key
            plot(correlation_chart(cache["corr"]), "heatmap")
            st.caption("Pearson pairwise correlation, at least three paired finite records. Correlation does not establish causation.")
    elif section == "Chart Explorer":
        dimensions = schema.numeric + schema.categorical + schema.dates
        if not dimensions:
            st.info("No compatible fields.")
            return
        dimension = st.selectbox("Choose a dimension", dimensions)
        measures = [None] + [c for c in schema.numeric if c != dimension]
        measure = st.selectbox("Optional measure", measures, format_func=lambda x: x or "Record count / single-variable distribution")
        choices = recommend_charts(schema, dimension, measure, cardinality=frame[dimension].nunique() if dimension in schema.categorical else None)
        if not choices:
            st.info("Choose a compatible numeric measure or record counts.")
            return
        kind = st.selectbox("Suggested chart", choices)
        agg = st.selectbox("Aggregation", ["mean","median","min","max"] + (["sum"] if measure in {"sq_quantity","sq_units_sold","sq_units_returned","sq_gross_sales","sq_net_sales","sq_return_value","sq_cancelled_value","sq_profit","sq_cost","sq_discount_amount"} else [])) if measure and kind != "Scatter" else "mean"
        top = st.slider("Top categories", 3, 30, 12) if dimension in schema.categorical else 15
        ascending = st.checkbox("Show smallest first") if dimension in schema.categorical else False
        freq = st.selectbox("Date interval", ["MS","D","YS"], format_func=lambda x: {"MS":"Month","D":"Day","YS":"Year"}[x]) if dimension in schema.dates else "MS"
        fig, note = chart(frame, kind, dimension, measure, agg, top, ascending, freq)
        plot(fig, "chart_explorer")
        st.caption(note + " Use the camera icon to download a PNG. Monetary units follow the prepared source currency; unknown currency is unspecified.")
    else:
        st.subheader("Evidence from the prepared dataset")
        st.caption("Rule-based observations, not business conclusions. Thresholds: ≥50% category concentration, ≥20% missingness, |skew| ≥1, |r| ≥0.8; correlation uses up to 20 eligible variables.")
        if "discoveries" not in cache:
            cache["discoveries"] = discoveries(frame, schema, profile, correlations(frame, schema.numeric))
        if not cache["discoveries"]:
            st.info("No observations met the documented thresholds.")
        for item in cache["discoveries"]:
            with st.container(border=True):
                st.markdown(f"**{item['Type']} · {item['Field']}**")
                st.write(item["Evidence"])


def render_data_explorer():
    st.title("Interactive Data Explorer")
    context = prepared_context()
    if context is None:
        guidance()
        return
    result, cache = context
    frame, schema = result.frame, cache["schema"]
    version = st.session_state.get("saleq_eda_epoch", 0)
    prefix = f"eda_filters_{version}_"
    if st.button("Reset filters"):
        for key in list(st.session_state):
            if key.startswith(prefix):
                del st.session_state[key]
        st.rerun()
    columns = st.multiselect("Preview and export columns", list(frame), default=list(frame.columns[:8]), key=prefix+"cols")
    search = st.text_input("Search literal text", key=prefix+"search")
    search_columns = st.multiselect("Search columns", list(frame), default=columns[:3], key=prefix+"search_cols") if search else []
    ranges, categories = {}, {}
    with st.expander("Range and category filters"):
        n = st.multiselect("Numeric filter fields", schema.numeric, max_selections=5, key=prefix+"numeric")
        for c in n:
            values = frame[c].replace([float("inf"),float("-inf")], pd.NA).dropna()
            if len(values):
                low,high = float(values.min()),float(values.max())
                if low < high:
                    ranges[c] = st.slider(c, low, high, (low,high), key=prefix+"range_"+c)
        cats = st.multiselect("Categorical filter fields", schema.categorical, max_selections=5, key=prefix+"cat")
        for c in cats:
            options = frame[c].value_counts().head(200).index.tolist()
            categories[c] = st.multiselect(c, options, key=prefix+"values_"+c)
            if frame[c].nunique() > 200:
                st.caption("Top 200 categories offered; use text search for other values.")
        dates = st.multiselect("Date filter fields", schema.dates, max_selections=3, key=prefix+"dates")
        for c in dates:
            values = frame[c].dropna()
            if len(values):
                bounds = st.date_input(c, (values.min().date(), values.max().date()), key=prefix+"date_"+c)
                if len(bounds) == 2:
                    ranges[c] = (pd.Timestamp(bounds[0]), pd.Timestamp(bounds[1])+timedelta(days=1)-pd.Timedelta(nanoseconds=1))
    sort = st.selectbox("Sort by", [None]+list(frame), key=prefix+"sort")
    ascending = st.checkbox("Ascending", True, key=prefix+"asc")
    if sort and frame[sort].dtype == object:
        st.caption("Mixed-type sort falls back to text order when native values cannot be compared.")
    filtered = filter_records(frame, search=search, search_columns=tuple(search_columns), ranges=ranges,
                              categories=categories, sort=sort, ascending=ascending)
    st.write(f"**{len(filtered):,} of {len(frame):,} prepared records**")
    if not columns:
        st.info("Choose columns to preview and export.")
        return
    page = st.number_input("Page (100 records per page)", min_value=1, max_value=max(1,(len(filtered)+99)//100), step=1, key=prefix+"page")
    st.dataframe(filtered.iloc[(page-1)*100:page*100][columns], width="stretch", hide_index=True)
    st.caption("Only the selected page is sent to the preview. CSV export is generated on request, with spreadsheet formula escaping.")
    if st.button("Prepare filtered CSV"):
        st.download_button("Download filtered CSV", safe_csv(filtered[columns]), "saleiq_filtered.csv", "text/csv")
