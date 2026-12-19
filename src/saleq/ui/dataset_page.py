"""Dataset acquisition and validation workspace (Phase 2)."""

from __future__ import annotations

import html
from pathlib import Path

import pandas as pd
import streamlit as st

from saleq.analytics.capabilities import assess_capabilities, assess_prepared_capabilities
from saleq.config import MAX_PREVIEW_ROWS, MAX_UPLOAD_BYTES, SUPPORTED_UPLOAD_SUFFIXES
from saleq.data.ingestion import DatasetLoadError, inspect_dataset, load_dataset
from saleq.data.profiling import profile_dataset
from saleq.data.sample import load_sample
from saleq.data.preprocessing import (
    DATE_FIELDS,
    DIMENSION_FIELDS,
    IDENTIFIER_FIELDS,
    NUMERIC_FIELDS,
    PreprocessingError,
    PreprocessingSettings,
    recommend_cleaning,
    run_preprocessing,
)
from saleq.data.schema import FIELD_LABELS, detect_schema, validate_mapping
from saleq.data.session import (
    CAPABILITIES_KEY,
    DATASET_KEY,
    MAPPING_KEY,
    PREPARED_CAPABILITIES_KEY,
    PREPROCESSING_AUDIT_KEY,
    PREPROCESSING_KEY,
    PROFILE_KEY,
    UPLOAD_EPOCH_KEY,
    clear_preprocessing,
    remove_dataset,
    replace_dataset,
    session_dataset,
)
from saleq.ui.styles import brand_html, status_html

_SAMPLE_PATH = Path(__file__).resolve().parents[3] / "data" / "sample" / "UCI_Online_Retail.xlsx"


def _read_file(uploaded: object) -> bytes:
    return uploaded.getvalue()  # type: ignore[attr-defined,no-any-return]


def _load_sample() -> None:
    try:
        dataset = load_sample()
        replace_dataset(st.session_state, dataset)
        st.session_state["saleq_toast"] = f"Loaded {dataset.filename} for this session."
    except (OSError, DatasetLoadError) as exc:
        st.session_state["saleq_error"] = f"The sample could not be loaded: {exc}"


def _status_card(status: str, label: str, detail: str) -> None:
    st.markdown(
        f'<article class="sq-capability"><div class="sq-capability-top"><strong>{html.escape(label)}</strong>{status_html(status)}</div>'
        f'<p>{html.escape(detail)}</p></article>',
        unsafe_allow_html=True,
    )


def _map_editor(suggestions: list[object], frame: pd.DataFrame) -> dict[str, str | None]:
    prior = st.session_state.get(MAPPING_KEY, {})
    suggestion_by_field = {item.field: item for item in suggestions}  # type: ignore[attr-defined]
    options = [""] + [str(col) for col in frame.columns]
    rows = []
    for field, label in FIELD_LABELS.items():
        suggestion = suggestion_by_field[field]
        selected = prior.get(field, suggestion.column)
        rows.append(
            {
                "Field": label,
                "Map to column": selected if selected in options else "",
                "Suggested confidence": f"{suggestion.confidence:.0%}" if suggestion.column else "—",
                "Review": "Confirm" if suggestion.ambiguous else "Suggested",
            }
        )
    edited = st.data_editor(
        pd.DataFrame(rows),
        hide_index=True,
        width="stretch",
        disabled=["Field", "Suggested confidence", "Review"],
        column_config={"Map to column": st.column_config.SelectboxColumn("Map to column", options=options, required=False)},
        key=f"saleq_mapping_editor_{st.session_state.get(UPLOAD_EPOCH_KEY, 0)}",
    )
    label_to_field = {label: field for field, label in FIELD_LABELS.items()}
    mapping = {label_to_field[row["Field"]]: row["Map to column"] or None for row in edited.to_dict("records")}
    for field, suggestion in suggestion_by_field.items():
        if suggestion.column and suggestion.ambiguous:
            st.caption(f"{FIELD_LABELS[field]} · {suggestion.confidence:.0%} · {suggestion.evidence}")
    return mapping


def _render_preprocessing(current: object, mapping: dict[str, str | None]) -> None:
    """Render recommendations, explicit processing choices, comparison and audit."""
    from saleq.analytics.capabilities import assess_capabilities, assess_prepared_capabilities

    st.divider()
    st.subheader("Smart Cleaning Assistant")
    st.caption("Recommendations are rule-based and source-specific. No recommendation is applied until you accept it and run preprocessing.")
    rec_key = "saleq_cleaning_recommendations"
    if rec_key not in st.session_state:
        st.session_state[rec_key] = recommend_cleaning(current.frame, mapping)  # type: ignore[attr-defined]
    recommendations = st.session_state[rec_key]
    epoch = st.session_state.get(UPLOAD_EPOCH_KEY, 0)
    settings_epoch = st.session_state.get("saleq_preprocessing_settings_epoch", 0)
    missing_recommendations = {item.columns[0]: item for item in recommendations if item.key.startswith("missing:") and item.columns}
    id_columns = {mapping.get(name) for name in IDENTIFIER_FIELDS if mapping.get(name)}
    protected_fill_columns = id_columns | {mapping.get(name) for name in (*NUMERIC_FIELDS, *DATE_FIELDS) if mapping.get(name)}

    with st.form(f"saleq_preprocessing_form_{epoch}_{settings_epoch}"):
        decisions: dict[str, bool] = {}
        for item in recommendations:
            with st.container(border=True):
                st.markdown('<span class="sq-rec-marker" aria-hidden="true"></span>', unsafe_allow_html=True)
                title_col, count_col = st.columns([4, 1])
                with title_col:
                    st.markdown(f"**{item.title}**")
                    st.caption(f"{item.issue} {item.suggested_action} Impact: {item.potential_impact}")
                with count_col:
                    st.metric("Affected records", f"{item.affected_records:,}")
                    if item.affected_cells != item.affected_records:
                        st.caption(f"{item.affected_cells:,} affected cells")
                decisions[item.key] = st.checkbox(
                    f"Accept recommendation: {item.title}",
                    value=False,
                    key=f"saleq_accept_{epoch}_{settings_epoch}_{item.key}",
                )

        with st.expander("Cleaning controls", expanded=True):
            dup_action = st.selectbox("Exact duplicate records", ("Keep all rows", "Remove exact duplicates"), help="Only exact full-row matches qualify. Repeated order IDs by themselves are retained.")
            missing_actions: dict[str, dict[str, object]] = {}
            for column, recommendation in missing_recommendations.items():
                options = ["Keep missing values", "Drop rows missing this value"]
                if column not in protected_fill_columns and column != mapping.get("customer_id"):
                    options.append("Fill with my explicit text value")
                selected = st.selectbox(
                    f"Missing values · {column} ({int(current.frame[column].isna().sum()):,})",
                    options,
                    key=f"saleq_missing_policy_{epoch}_{settings_epoch}_{column}",
                )
                accepted = decisions.get(recommendation.key, False)
                if accepted and selected == "Drop rows missing this value":
                    missing_actions[column] = {"action": "drop_rows"}
                elif accepted and selected == "Fill with my explicit text value":
                    value = st.text_input("Explicit fill value", key=f"saleq_fill_{epoch}_{settings_epoch}_{column}")
                    if value:
                        missing_actions[column] = {"action": "fill", "value": value}
                    else:
                        st.caption("Enter a value to enable this action. No default is inferred.")

            whitespace_recommendation = next((item for item in recommendations if item.key == "trim_whitespace"), None)
            trim_columns = tuple(whitespace_recommendation.columns) if whitespace_recommendation and decisions.get("trim_whitespace", False) else ()
            case_columns = tuple(
                item.columns[0] for item in recommendations
                if item.key.startswith("category:") and decisions.get(item.key, False) and item.columns
            )
            date_option = st.selectbox(
                "Ambiguous date convention",
                ("Auto-detect; withhold ambiguous dates", "Month-first", "Day-first"),
                help="Dates such as 03/04/2025 require a source convention. Auto mode does not choose one.",
            )
            negative_option = st.selectbox(
                "Negative quantity / amount semantics",
                ("Keep for review", "Treat as return/refund", "Treat as adjustment"),
                help="Confirmed cancellation flags take precedence. Negative profits remain valid source values.",
            )
            cancellation_prefix_confirmed = st.checkbox(
                "Order IDs beginning with C indicate cancellations in this dataset",
                value=getattr(current, "sha256", "") == "43465a06f2ccf7c8b5bd2892bc7defb52f97487934fe93b16ae4c3936424676d",
                help="Enable only when documented by the dataset source.",
            )
            financial_confirmed = st.checkbox(
                "I confirm mapped money values are line-level amounts in compatible units, and I reviewed the selected revenue basis.",
                value=False,
            )
            revenue_basis = st.selectbox(
                "Mapped revenue basis",
                ("Gross before discounts", "Net after discounts"),
                help="Discounts are never applied unless you also choose and confirm their explicit meaning.",
            )
            discount_option = st.selectbox(
                "Discount interpretation",
                ("Do not apply discount", "Amount per row", "Percent stored 0–1", "Percent stored 0–100"),
                help="Discounts are not inferred from their magnitude. Select a scale only when documented.",
            )
            outlier_fields = [item.key.split(":", 1)[1] for item in recommendations if item.key.startswith("outlier:")]
            outlier_actions: dict[str, str] = {}
            for field_name in outlier_fields:
                selection = st.selectbox(
                    f"Outliers · {FIELD_LABELS[field_name]}",
                    ("Keep all values", "Clip prepared values at 1.5 × IQR", "Exclude outlier rows"),
                    key=f"saleq_outlier_{epoch}_{settings_epoch}_{field_name}",
                )
                recommendation = next(item for item in recommendations if item.key == f"outlier:{field_name}")
                if decisions.get(recommendation.key, False):
                    outlier_actions[field_name] = {
                        "Keep all values": "keep",
                        "Clip prepared values at 1.5 × IQR": "clip_iqr",
                        "Exclude outlier rows": "remove_iqr",
                    }[selection]

        run = st.form_submit_button("Apply accepted actions and prepare fields", type="primary")

    reset_col, info_col = st.columns([1, 3])
    with reset_col:
        reset = st.button("Reset to original dataset", key=f"saleq_reset_preprocessing_{epoch}_{settings_epoch}")
    with info_col:
        st.caption("Every run starts from the original upload. Reset clears the prepared copy, audit, and derived analysis state.")
    if reset:
        clear_preprocessing(st.session_state)
        st.session_state["saleq_preprocessing_settings_epoch"] = settings_epoch + 1
        st.rerun()

    if run:
        clear_preprocessing(st.session_state)
        settings = PreprocessingSettings(
            trim_whitespace_columns=trim_columns,
            normalize_case_columns=case_columns,
            duplicate_action="remove_exact" if decisions.get("exact_duplicates", False) and dup_action == "Remove exact duplicates" else "keep",
            missing_actions=missing_actions,
            outlier_actions=outlier_actions,
            recommendation_decisions=decisions,
            day_first=True if date_option == "Day-first" else False if date_option == "Month-first" else None,
            negative_quantity_semantics={"Keep for review": "review", "Treat as return/refund": "return", "Treat as adjustment": "adjustment"}[negative_option],
            cancellation_prefix_confirmed=cancellation_prefix_confirmed,
            confirm_financial_semantics=financial_confirmed,
            revenue_basis="net_after_discount" if revenue_basis == "Net after discounts" else "gross_before_discount",
            discount_semantics={
                "Do not apply discount": "ignore",
                "Amount per row": "amount",
                "Percent stored 0–1": "percent_0_1",
                "Percent stored 0–100": "percent_0_100",
            }[discount_option],
        )
        try:
            with st.spinner("Preparing a reversible session copy from the original dataset…"):
                result = run_preprocessing(
                    current.frame,  # type: ignore[attr-defined]
                    mapping,
                    settings,
                    file_size_bytes=current.size_bytes,  # type: ignore[attr-defined]
                )
            st.session_state[PREPROCESSING_KEY] = result
            st.session_state[PREPROCESSING_AUDIT_KEY] = result.audit
            prepared_dates = result.frame.get("sq_order_date")
            valid_dates = prepared_dates.dropna() if prepared_dates is not None else pd.Series(dtype="datetime64[ns]")
            coverage = int((valid_dates.max() - valid_dates.min()).days) if not valid_dates.empty else None
            st.session_state[PREPARED_CAPABILITIES_KEY] = assess_prepared_capabilities(result, mapping)
        except PreprocessingError as exc:
            st.error(str(exc))
        except Exception as exc:
            st.error(f"Preprocessing did not complete. No result was saved. Details: {exc}")

    result = st.session_state.get(PREPROCESSING_KEY)
    if result is None:
        st.info("Choose any recommended or manual actions, then run preprocessing to see the comparison and prepared fields.")
        return

    comparison = result.comparison
    st.divider()
    st.subheader("Before vs After Quality")
    a, b, c, d, e = st.columns(5)
    a.metric("Original rows", f"{comparison.original_rows:,}")
    b.metric("Processed rows", f"{comparison.processed_rows:,}")
    c.metric("Prepared records modified", f"{comparison.modified_rows:,}")
    d.metric("Records excluded", f"{comparison.excluded_rows:,}")
    e.metric("Records retained", f"{comparison.retained_rows:,}")
    a, b, c, d, e = st.columns(5)
    a.metric("Missing cells", f"{comparison.missing_before:,} → {comparison.missing_after:,}")
    b.metric("Exact duplicates", f"{comparison.duplicates_before:,} → {comparison.duplicates_after:,}")
    c.metric("Invalid mapped values", f"{comparison.invalid_before:,} → {comparison.invalid_after:,}")
    d.metric("Quality before", f"{comparison.quality_before:.1f}/100")
    e.metric("Quality after", f"{comparison.quality_after:.1f}/100", delta=f"{comparison.quality_change:+.1f}")
    st.caption("Quality is scored on original source columns. Added prepared fields do not increase the score. The modified count tracks source-value edits and outlier changes to prepared measures; derived-field creation alone is not counted. Record removals change the population and are shown above.")
    if result.warnings:
        for warning in result.warnings:
            st.warning(warning)
    if "sq_transaction_status" in result.frame:
        st.markdown("**Prepared transaction status · row counts**")
        counts = result.frame["sq_transaction_status"].value_counts(dropna=False)
        st.dataframe(counts.rename_axis("status").rename("rows").reset_index(), hide_index=True, width="stretch")
    prepared_columns = [column for column in result.frame.columns if str(column).startswith("sq_")]
    if prepared_columns:
        st.markdown("**Prepared analytical fields**")
        st.dataframe(result.frame[prepared_columns].head(MAX_PREVIEW_ROWS), hide_index=True, width="stretch")
    with st.expander("Transformation audit trail", expanded=True):
        if result.audit:
            st.dataframe(pd.DataFrame(list(result.audit)), hide_index=True, width="stretch")
        else:
            st.caption("No source-changing operation was selected. Reproducible parsing and field preparation are visible above.")
    with st.expander("Current dataset capability assessment"):
        capabilities = st.session_state.get(PREPARED_CAPABILITIES_KEY, [])
        for row_start in range(0, len(capabilities), 2):
            cols = st.columns(2)
            for col, capability in zip(cols, capabilities[row_start:row_start + 2]):
                with col:
                    _status_card(capability.status.value, capability.label, capability.explanation)


def render_dataset_workspace() -> None:
    st.markdown('<div class="sq-eyebrow">WORKSPACE · DATASET</div>', unsafe_allow_html=True)
    st.title("Dataset & Preprocessing")
    st.write("Inspect your source, confirm its meaning, and review what it can support.")
    current = session_dataset(st.session_state)
    toast = st.session_state.pop("saleq_toast", None)
    if toast:
        st.success(toast)
    error = st.session_state.pop("saleq_error", None)
    if error:
        st.error(error)

    with st.expander("Dataset settings", expanded=False):
        st.write(f"Custom uploads are limited to {MAX_UPLOAD_BYTES // (1024 * 1024)} MB. SaleIQ reads up to 750,000 rows, 200 columns, 5 million cells, and 250 MB expanded Excel content.")
        st.write("Uploads remain in the current Streamlit session. SaleIQ does not write them to project storage.")

    with st.container(border=True):
        st.subheader("Add a dataset")
        uploaded = st.file_uploader("Upload Dataset", type=[suffix.lstrip(".") for suffix in SUPPORTED_UPLOAD_SUFFIXES], accept_multiple_files=False, help=f"CSV, XLSX, or XLS · maximum {MAX_UPLOAD_BYTES // (1024 * 1024)} MB")
        left, right = st.columns([1, 2])
        with left:
            st.button("Explore Sample Dataset", on_click=_load_sample, width="stretch")
        with right:
            st.caption("Optional UCI Online Retail workbook · original licensed sample · source and limitations are documented in data/sample/README.md.")

    if uploaded is not None:
        try:
            payload = _read_file(uploaded)
            inspection = inspect_dataset(payload, uploaded.name)
            selected_sheet = None
            if inspection.sheet_names:
                with st.expander("Workbook worksheets", expanded=len(inspection.sheet_names) > 1):
                    selected_sheet = st.selectbox("Worksheet", inspection.sheet_names, key="saleq_selected_sheet")
            if st.button("Load dataset", type="primary", key="saleq_load_upload"):
                loaded = load_dataset(payload, uploaded.name, sheet_name=selected_sheet)
                replace_dataset(st.session_state, loaded)
                st.rerun()
        except DatasetLoadError as exc:
            st.error(str(exc))
        except Exception:
            st.error("SaleIQ could not inspect this file. Try a valid CSV, XLSX, or XLS workbook.")

    current = session_dataset(st.session_state)
    if current is None:
        st.markdown(
            '<section class="sq-welcome"><div><span class="sq-eyebrow">READY WHEN YOU ARE</span><h2>Start with a dataset you trust.</h2>'
            '<p>Upload a sales export or explore the cited UCI sample. Your dataset stays in this browser session.</p></div></section>',
            unsafe_allow_html=True,
        )
        return

    st.divider()
    st.subheader("Current dataset")
    col_a, col_b, col_c = st.columns([3, 1, 1])
    with col_a:
        st.markdown(f"**{html.escape(current.filename)}**")
        st.caption(f"{current.source} · {current.size_bytes:,} bytes · SHA-256 `{current.sha256[:16]}…`" + (f" · worksheet: {html.escape(current.sheet_name)}" if current.sheet_name else ""))
    with col_b:
        if st.button("Replace dataset", width="stretch"):
            remove_dataset(st.session_state)
            st.rerun()
    with col_c:
        if st.button("Remove dataset", width="stretch"):
            remove_dataset(st.session_state)
            st.rerun()
    st.markdown("**Data preview**")
    st.dataframe(current.frame.head(MAX_PREVIEW_ROWS), width="stretch", hide_index=True)
    st.caption(f"Previewing up to {MAX_PREVIEW_ROWS} rows. Source rows are retained in memory without cleaning or deletion.")

    if "saleq_mapping_suggestions" not in st.session_state:
        st.session_state["saleq_mapping_suggestions"] = detect_schema(current.frame)
    suggestions = st.session_state["saleq_mapping_suggestions"]
    mapping = _map_editor(suggestions, current.frame)
    errors = validate_mapping(current.frame, mapping)
    ambiguous_fields = [item.field for item in suggestions if item.ambiguous and mapping.get(item.field) == item.column]
    confirmed = set(st.session_state.get("saleq_mapping_confirmed_fields", []))
    for field in ambiguous_fields:
        confirmed.discard(field) if st.session_state.get(UPLOAD_EPOCH_KEY, 0) != st.session_state.get("saleq_mapping_confirmation_epoch") else None
    if ambiguous_fields:
        all_confirmed = st.checkbox(
            f"I reviewed and confirm the {len(ambiguous_fields)} ambiguous suggested mapping(s).",
            key=f"saleq_confirm_mapping_{st.session_state.get(UPLOAD_EPOCH_KEY, 0)}",
        )
    else:
        all_confirmed = True
    if errors:
        for item in errors:
            st.error(item)
    if st.button("Confirm column mapping", disabled=bool(errors) or not all_confirmed, key="saleq_confirm_mapping_button"):
        clear_preprocessing(st.session_state)
        st.session_state.pop("saleq_cleaning_recommendations", None)
        st.session_state[MAPPING_KEY] = mapping
        st.session_state["saleq_mapping_confirmation_epoch"] = st.session_state.get(UPLOAD_EPOCH_KEY, 0)
        profile = profile_dataset(current.frame, file_size_bytes=current.size_bytes, mapping=mapping)
        capabilities = assess_capabilities(current.frame, mapping, date_coverage_days=profile.date_coverage_days)
        st.session_state[PROFILE_KEY] = profile
        st.session_state[CAPABILITIES_KEY] = capabilities
        st.session_state["saleq_profile_mapping"] = dict(mapping)
        st.success("Column mapping confirmed. Dataset records remain unchanged.")

    mapping = st.session_state.get(MAPPING_KEY)
    if not mapping:
        st.info("Review the suggested mappings and confirm them to calculate a quality profile and dataset capability assessment.")
        return
    profile = st.session_state.get(PROFILE_KEY)
    if profile is None or st.session_state.get("saleq_profile_mapping") != mapping:
        profile = profile_dataset(current.frame, file_size_bytes=current.size_bytes, mapping=mapping)
        capabilities = assess_capabilities(current.frame, mapping, date_coverage_days=profile.date_coverage_days)
        st.session_state[PROFILE_KEY] = profile
        st.session_state[CAPABILITIES_KEY] = capabilities
        st.session_state["saleq_profile_mapping"] = dict(mapping)
    else:
        capabilities = st.session_state.get(CAPABILITIES_KEY, [])

    st.divider()
    st.subheader("Dataset quality")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Rows", f"{profile.rows:,}")
    k2.metric("Columns", f"{profile.columns:,}")
    k3.metric("Exact duplicate rows", f"{profile.duplicate_rows:,}")
    k4.metric("Data quality score", f"{profile.quality_score:.1f}/100")
    st.caption("The score summarizes cell completeness (40%), exact duplicate rows (30%), and confirmed typed-field validity (30%). When typed fields are not mapped, available weights are renormalized. It measures data quality, not analytical completeness.")
    with st.expander("Quality details, column profile, and warnings", expanded=True):
        st.dataframe(pd.DataFrame([item.__dict__ for item in profile.quality_components]), width="stretch", hide_index=True)
        st.dataframe(pd.DataFrame(list(profile.column_profiles)), width="stretch", hide_index=True)
        for warning in profile.quality_warnings:
            st.warning(warning)
        st.write("**Transaction granularity:**", profile.transaction_granularity)
        st.write("**Currency assessment:**", profile.currency_summary)
        if profile.date_coverage:
            st.write("**Date coverage**")
            st.dataframe(pd.DataFrame(list(profile.date_coverage)), width="stretch", hide_index=True)

    st.divider()
    st.subheader("Dataset Capability Intelligence")
    st.caption("Readiness only. Analytical metrics and forecasts are not calculated in this phase.")
    for row_start in range(0, len(capabilities), 2):
        cols = st.columns(2)
        for col, capability in zip(cols, capabilities[row_start:row_start + 2]):
            with col:
                _status_card(capability.status.value, capability.label, capability.explanation)

    _render_preprocessing(current, mapping)
