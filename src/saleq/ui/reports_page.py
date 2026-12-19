"""Insights and report center for the active, filtered business context."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from saleq.analytics.business import MONEY, STATUS
from saleq.analytics.insights import generate_insights, summary_tables
from saleq.data.session import FILTERS_KEY, session_dataset
from saleq.reports.generation import Report, to_csv, to_excel, to_pdf
from saleq.ui.business_page import context
from saleq.ui.eda_page import guidance, prepared_context

PAGES = ("Business Insights", "Report Center")


def _current_context():
    prepared = prepared_context()
    if prepared is None:
        guidance()
        return None
    result, cache = prepared
    try:
        _, data, bounds, tables = context(result, cache)
    except ValueError as exc:
        st.warning(str(exc))
        return None
    if data.empty:
        st.info("No prepared records match these filters. Adjust the global business filters to continue.")
        return None
    return result, data, bounds, tables


def _insights(data, tables):
    if "report_insights" not in tables:
        tables["report_insights"] = generate_insights(data)
    return tables["report_insights"]


def _limits(data, result):
    limits = [
        "Results describe selected prepared records. Counts are records unless an order or customer count is explicitly named.",
        "Period completeness is not inferred from transaction dates. Growth, causation and future outcomes are not guaranteed.",
        "Customer history begins with the first observed purchase in the uploaded dataset. Missing customer identifiers remain in non-customer analysis.",
        "Quality score describes the prepared source columns before analytical filters, not a score for the filtered subset.",
        "Product and region tables show at most 15 leading groups; the monthly table shows at most the latest 120 periods.",
        "Sample and uploaded data remain in the current session; customer-level identifiers are excluded from this report.",
        "Financial totals use confirmed completed and return classifications; unresolved adjustments are excluded. PDF text longer than 300 characters per cell is abbreviated; CSV and Excel preserve up to 2,000 characters per cell.",
    ]
    if "currency" not in data:
        limits.append("Currency is not mapped. Financial amounts, when available, are shown in confirmed source units.")
    elif "net_sales" not in data:
        limits.append("Monetary analysis may be unavailable because the active selection does not have one known compatible currency or financial semantics are unconfirmed.")
    for field in MONEY:
        if field in data and data[field].isna().any():
            limits.append(f"{field.replace('_', ' ').capitalize()} is missing for {int(data[field].isna().sum()):,} of {len(data):,} selected records; affected totals and report breakdowns are withheld.")
    if "order_date" in data and data.order_date.isna().any():
        limits.append(f"{int(data.order_date.isna().sum()):,} selected records have no valid date and are excluded from temporal tables.")
    if "customer_id" in data and data.customer_id.isna().any():
        limits.append(f"{int(data.customer_id.isna().sum()):,} selected records have no customer identifier and are excluded from customer-specific calculations.")
    if STATUS in data:
        review = int(data[STATUS].eq("Review negative/adjustment").sum())
        if review:
            limits.append(f"{review:,} records have unresolved negative transaction semantics and are excluded from completed and return amounts.")
    return limits


def _metadata(result, data, bounds):
    dataset = session_dataset(st.session_state)
    saved = st.session_state.get(FILTERS_KEY, {})
    filters = []
    for key, value in saved.items():
        if key in {"dates", "limit", "totals"} or not value:
            continue
        if isinstance(value, list):
            filters.append(f"{key.replace('_', ' ')}: {', '.join(map(str, value))}")
    if saved.get("limit") and saved.get("dates"):
        filters.append("Date: " + " to ".join(map(str, saved["dates"])))
    if saved.get("totals"):
        filters.append("Cost and profit confirmed as line totals")
    elif any(st.session_state.get("saleq_confirmed_mapping", {}).get(field) for field in ("cost", "profit", "gross_profit", "net_profit")):
        filters.append("Cost and profit line-total confirmation not enabled")
    currency = "Unspecified"
    if "currency" in data:
        labels = data["currency"].astype("string").str.strip()
        known = labels.dropna()
        if labels.notna().all() and known.ne("").all() and known.nunique() == 1:
            currency = str(known.iloc[0])
        else:
            currency = "Mixed or missing; combined financial totals withheld"
    return {
        "Dataset": dataset.filename,
        "Source": dataset.source,
        "Dataset SHA-256": dataset.sha256,
        "Source file bytes": str(dataset.size_bytes),
        "Original rows": f"{result.comparison.original_rows:,}",
        "Prepared rows": f"{result.comparison.processed_rows:,}",
        "Selected records": f"{len(data):,}",
        "Currency": currency,
        "Active filters": "; ".join(filters) if filters else "None",
        "Prepared source quality score": f"{result.comparison.quality_after:.1f}/100 (before analytical filters)",
        "Financial basis": result.settings.revenue_basis.replace("_", " "),
        "Discount interpretation": result.settings.discount_semantics.replace("_", " "),
        "Negative transaction interpretation": result.settings.negative_quantity_semantics,
        "C-prefix cancellations confirmed": str(getattr(result.settings, "cancellation_prefix_confirmed", False)),
        "Date coverage": (f"{data.order_date.min()} to {data.order_date.max()}" if "order_date" in data and data.order_date.notna().any() else "Unavailable"),
    }


def _render_insights(observations):
    if not observations:
        st.info("The selected records do not contain enough supported information for observations.")
        return
    for observation in observations:
        with st.container(border=True):
            st.markdown('<span class="sq-insight-marker" aria-hidden="true"></span>', unsafe_allow_html=True)
            st.markdown(f"**{observation.area}**")
            st.text(observation.evidence)
            st.caption(observation.recommendation)


def render_insights():
    st.title("Business Insights")
    st.caption("Observations and suggested reviews are calculated from the current prepared records and active filters.")
    state = _current_context()
    if state is None:
        return
    result, data, bounds, tables = state
    with st.expander("Data coverage and limitations"):
        for message in _limits(data, result):
            st.caption(message)
    _render_insights(_insights(data, tables))


def render_reports():
    st.title("Report Center")
    st.caption("Choose sections for an aggregate report. The current business filters apply to every export.")
    state = _current_context()
    if state is None:
        return
    result, data, bounds, tables = state
    if "report_summary" not in tables:
        tables["report_summary"] = summary_tables(data)
    summaries = tables["report_summary"]
    observations = _insights(data, tables)
    choices = list(summaries) + ["Insights and recommendations"]
    selected = st.multiselect("Report sections", choices, default=choices, key="saleq_report_sections")
    st.caption("Dataset information, active filters and limitations are included in every export. Customer-level identifiers are excluded.")
    sections = {name: summaries[name] for name in selected if name in summaries}
    if "Insights and recommendations" in selected:
        sections["Insights"] = pd.DataFrame(
            [{"Area": item.area, "Evidence": item.evidence, "Suggested review": item.recommendation} for item in observations],
            columns=["Area", "Evidence", "Suggested review"],
        )
    sections["Limitations"] = pd.DataFrame({"Important limitations": _limits(data, result)})
    report = Report(_metadata(result, data, bounds), sections)
    with st.expander("Preview report"):
        st.dataframe(pd.DataFrame(report.metadata.items(), columns=["Item","Details"]), hide_index=True, width="stretch")
        for name, frame in sections.items():
            st.markdown(f"**{name}**")
            st.dataframe(frame.head(15), hide_index=True, width="stretch")
            if len(frame)>15:
                st.caption(f"Previewing 15 of {len(frame):,} report rows.")
    if not selected:
        st.info("Choose at least one report section to enable downloads.")
        return
    signature = tuple(selected)
    if st.button("Prepare report downloads", type="primary"):
        with st.spinner("Preparing report formats..."):
            try:
                tables["report_downloads"] = (signature, to_csv(report), to_excel(report), to_pdf(report))
            except Exception as exc:
                tables.pop("report_downloads", None)
                st.error(f"The report could not be generated: {exc}")
    stored = tables.get("report_downloads")
    if stored and stored[0] == signature:
        left, middle, right = st.columns(3)
        with left:
            st.download_button("Download CSV", stored[1], "saleiq-report.csv", "text/csv", on_click="ignore", width="stretch")
        with middle:
            st.download_button("Download Excel", stored[2], "saleiq-report.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", on_click="ignore", width="stretch")
        with right:
            st.download_button("Download PDF", stored[3], "saleiq-report.pdf", "application/pdf", on_click="ignore", width="stretch")
