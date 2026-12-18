"""Explicit, reproducible dataset cleaning and sales-field preparation."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any, Mapping

import numpy as np
import pandas as pd

from saleq.data.profiling import profile_dataset
from saleq.data.schema import FIELD_LABELS, validate_mapping

NUMERIC_FIELDS = ("quantity", "unit_price", "revenue", "discount", "cost", "profit", "gross_profit", "net_profit")
DATE_FIELDS = ("order_date", "shipping_date")
IDENTIFIER_FIELDS = ("order_id", "transaction_id", "product_id", "customer_id")
DIMENSION_FIELDS = (
    "order_id", "transaction_id", "product_id", "product_name", "category", "subcategory",
    "customer_id", "customer_segment", "country", "state", "city", "region", "sales_channel",
    "payment_method", "currency",
)


@dataclass(frozen=True)
class PreprocessingSettings:
    """Explicit choices; defaults preserve source values and records."""
    trim_whitespace_columns: tuple[str, ...] = ()
    normalize_case_columns: tuple[str, ...] = ()
    duplicate_action: str = "keep"
    missing_actions: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    outlier_actions: Mapping[str, str] = field(default_factory=dict)
    recommendation_decisions: Mapping[str, bool] = field(default_factory=dict)
    day_first: bool | None = None
    negative_quantity_semantics: str = "review"  # review | return | adjustment
    confirm_financial_semantics: bool = False
    revenue_basis: str = "gross_before_discount"
    discount_semantics: str = "ignore"  # ignore | amount | percent_0_1 | percent_0_100
    cancellation_prefix_confirmed: bool = False

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CleaningRecommendation:
    key: str
    title: str
    issue: str
    affected_records: int
    affected_cells: int
    suggested_action: str
    potential_impact: str
    columns: tuple[str, ...] = ()
    severity: str = "info"


@dataclass(frozen=True)
class PreprocessingComparison:
    original_rows: int
    processed_rows: int
    retained_rows: int
    modified_rows: int
    excluded_rows: int
    missing_before: int
    missing_after: int
    duplicates_before: int
    duplicates_after: int
    invalid_before: int
    invalid_after: int
    quality_before: float
    quality_after: float
    quality_change: float


@dataclass(frozen=True)
class PreprocessingResult:
    frame: pd.DataFrame
    audit: tuple[dict[str, Any], ...]
    comparison: PreprocessingComparison
    warnings: tuple[str, ...]
    settings: PreprocessingSettings
    recommendations: tuple[CleaningRecommendation, ...]


class PreprocessingError(ValueError):
    """A cleaning request conflicts with source meaning or safe processing."""


def parse_numeric(series: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Parse common currency/grouping formats, returning values and invalid mask."""
    native = pd.to_numeric(series, errors="coerce")
    native = native.replace([np.inf, -np.inf], np.nan)
    if pd.api.types.is_numeric_dtype(series):
        return native.astype("float64"), series.notna() & native.isna()
    text = series.astype("string").str.strip()
    parentheses = text.str.match(r"^\(.*\)$", na=False)
    text = text.str.replace(r"^\((.*)\)$", r"\1", regex=True)
    text = text.str.replace(r"[$£€¥₹%\s]", "", regex=True)
    dot = text.str.contains(r"\.", na=False)
    comma = text.str.contains(",", na=False)
    euro = dot & comma & text.str.match(r"^-?[\d.]+,\d{1,2}$", na=False)
    text.loc[euro] = text.loc[euro].str.replace(".", "", regex=False).str.replace(",", ".", regex=False)
    us_grouped = dot & comma & ~euro
    text.loc[us_grouped] = text.loc[us_grouped].str.replace(",", "", regex=False)
    comma_decimal = ~dot & comma & text.str.match(r"^-?\d+,\d{1,2}$", na=False)
    text.loc[comma_decimal] = text.loc[comma_decimal].str.replace(",", ".", regex=False)
    grouped = comma & ~euro & ~comma_decimal & ~us_grouped
    text.loc[grouped] = text.loc[grouped].str.replace(",", "", regex=False)
    parsed = pd.to_numeric(text, errors="coerce")
    parsed = parsed.where(~parentheses, -parsed.abs()).where(native.isna(), native)
    parsed = parsed.replace([np.inf, -np.inf], np.nan)
    return parsed.astype("float64"), series.notna() & parsed.isna()


def _date_ambiguity(series: pd.Series) -> bool:
    pattern = re.compile(r"^\s*(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})(?:\D|$)")
    for value in series.dropna().astype(str).head(20_000):
        match = pattern.match(value)
        if match and int(match.group(1)) <= 12 and int(match.group(2)) <= 12:
            return True
    return False


def _parse_dates(series: pd.Series, day_first: bool | None) -> tuple[pd.Series, pd.Series, bool]:
    if pd.api.types.is_datetime64_any_dtype(series):
        return series, pd.Series(False, index=series.index), False
    ambiguous = _date_ambiguity(series) if day_first is None else False
    if ambiguous:
        return pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]"), series.notna(), True
    parsed = pd.to_datetime(series, errors="coerce", format="mixed", dayfirst=bool(day_first))
    return parsed, series.notna() & parsed.isna(), False


def _identifier_columns(mapping: Mapping[str, str | None]) -> set[str]:
    return {column for name, column in mapping.items() if name in IDENTIFIER_FIELDS and column}


def _mapped_invalid_count(frame: pd.DataFrame, mapping: Mapping[str, str | None]) -> int:
    count = 0
    for name in NUMERIC_FIELDS:
        column = mapping.get(name)
        if column and column in frame:
            _, invalid = parse_numeric(frame[column])
            count += int(invalid.sum())
    for name in DATE_FIELDS:
        column = mapping.get(name)
        if column and column in frame:
            values = frame[column]
            parsed = pd.to_datetime(values, errors="coerce", format="mixed", dayfirst=False)
            count += int((values.notna() & parsed.isna()).sum())
    return count


def recommend_cleaning(frame: pd.DataFrame, mapping: Mapping[str, str | None]) -> list[CleaningRecommendation]:
    """Generate deterministic recommendations with counts and expected impact."""
    recommendations: list[CleaningRecommendation] = []
    id_columns = _identifier_columns(mapping)
    for column in frame.columns:
        if not frame[column].isna().any():
            continue
        name = str(column)
        count = int(frame[column].isna().sum())
        field_name = next((field for field, mapped in mapping.items() if mapped == name), None)
        if field_name == "customer_id":
            action = "Keep anonymous transactions; customer-only analyses can omit unknown identities."
            impact = "Do not fill customer IDs or drop these rows."
        else:
            action = "Choose keep, explicit value, or row exclusion for this column."
            impact = "Filling changes values; row exclusion reduces the dataset population."
        recommendations.append(CleaningRecommendation(
            f"missing:{name}", f"Missing values in {name}", f"{count:,} cells are missing.",
            count, count, action, impact, (name,), "warning",
        ))

    duplicate_count = int(frame.duplicated().sum())
    if duplicate_count:
        recommendations.append(CleaningRecommendation(
            "exact_duplicates", "Exact duplicate rows", f"{duplicate_count:,} rows match across all columns.",
            duplicate_count, duplicate_count * max(frame.shape[1], 1),
            "Optionally remove exact copies after review.", "Repeated order IDs alone are not duplicates.",
            tuple(map(str, frame.columns)), "warning",
        ))

    text_columns: list[str] = []
    whitespace_cells = 0
    whitespace_rows: set[Any] = set()
    for column in frame.select_dtypes(include=["object", "string"]).columns:
        name = str(column)
        if name in id_columns:
            continue
        values = frame[column].astype("string")
        changed = values.notna() & values.ne(values.str.replace(r"\s+", " ", regex=True).str.strip())
        count = int(changed.sum())
        if count:
            text_columns.append(name)
            whitespace_cells += count
            whitespace_rows.update(frame.index[changed])
    if whitespace_cells:
        recommendations.append(CleaningRecommendation(
            "trim_whitespace", "Whitespace around text", f"{whitespace_cells:,} descriptive text cells need normalization.",
            len(whitespace_rows), whitespace_cells, "Trim selected descriptive or categorical values.",
            "Mapped identifiers are excluded to preserve exact source values.", tuple(text_columns),
        ))

    categorical_names = {mapping.get(name) for name in DIMENSION_FIELDS if mapping.get(name)}
    for column in categorical_names:
        if not column or column not in frame or column in id_columns:
            continue
        values = frame[column].dropna().astype("string")
        normalized = values.str.replace(r"\s+", " ", regex=True).str.strip().str.casefold()
        if values.nunique() > normalized.nunique():
            changed = values.ne(normalized).sum()
            recommendations.append(CleaningRecommendation(
                f"category:{column}", f"Inconsistent labels in {column}",
                f"Case or whitespace variants collapse {values.nunique()} labels to {normalized.nunique()} normalized labels.",
                int(changed), int(changed), "Optionally normalize selected labels with whitespace trimming and casefold.",
                "Casefold changes display spelling; review labels before accepting it.", (column,), "info",
            ))

    for field_name in NUMERIC_FIELDS:
        column = mapping.get(field_name)
        if not column or column not in frame:
            continue
        _, invalid = parse_numeric(frame[column])
        count = int(invalid.sum())
        if count:
            recommendations.append(CleaningRecommendation(
                f"numeric:{field_name}", f"Unparseable {FIELD_LABELS[field_name].lower()} values",
                f"{count:,} non-empty values could not be parsed.", count, count,
                "Create a standardized numeric field and retain source values for review.",
                "Malformed values stay missing in the prepared field; they are not replaced with zero.",
                (column,), "warning",
            ))

    for field_name in DATE_FIELDS:
        column = mapping.get(field_name)
        if not column or column not in frame:
            continue
        _, invalid, ambiguous = _parse_dates(frame[column], None)
        count = int(invalid.sum())
        if ambiguous or count:
            recommendations.append(CleaningRecommendation(
                f"date:{field_name}", f"Date review for {column}",
                "Day/month order is ambiguous." if ambiguous else f"{count:,} non-empty values did not parse.",
                count, count, "Choose a date convention before preparing dates." if ambiguous else "Create a standardized date field and review invalid values.",
                "Ambiguous dates are withheld; source text is retained.", (column,), "warning",
            ))

    quantity_column = mapping.get("quantity")
    if quantity_column and quantity_column in frame:
        quantity, _ = parse_numeric(frame[quantity_column])
        negative = int(quantity.lt(0).sum())
        if negative:
            order_column = mapping.get("order_id") or mapping.get("transaction_id")
            cancellations = 0
            if order_column and order_column in frame:
                cancellation_candidates = frame[order_column].astype("string").str.match(r"(?i)^C", na=False) & quantity.lt(0)
                cancellations = int(cancellation_candidates.sum())
            recommendations.append(CleaningRecommendation(
                "negative_quantities", "Negative quantity review",
                f"{negative:,} rows have negative quantities; {cancellations:,} identifiers start with C.",
                negative, negative, "Review cancellation identifiers and confirm their convention; classify negative quantities only after confirming return semantics.",
                "Negative quantities are preserved and are not automatically invalid.",
                tuple(x for x in (quantity_column, order_column) if x), "warning",
            ))

    for field_name in NUMERIC_FIELDS:
        column = mapping.get(field_name)
        if not column or column not in frame:
            continue
        values, _ = parse_numeric(frame[column])
        valid = values.dropna()
        if len(valid) < 4:
            continue
        q1, q3 = valid.quantile([0.25, 0.75])
        spread = q3 - q1
        outlier_count = int((values.notna() & ((values < q1 - 1.5 * spread) | (values > q3 + 1.5 * spread))).sum())
        if outlier_count:
            recommendations.append(CleaningRecommendation(
                f"outlier:{field_name}", f"Potential outliers in {FIELD_LABELS[field_name]}",
                f"{outlier_count:,} values fall outside the 1.5 × IQR review bounds.",
                outlier_count, outlier_count, "Review the values; optional clipping or row exclusion is available in advanced settings.",
                "Extreme values may be legitimate sales, returns, or adjustments; no change is recommended automatically.",
                (column,), "warning",
            ))
    return recommendations


def _audit(
    items: list[dict[str, Any]], operation: str, columns: tuple[str, ...], rows_before: int,
    rows_after: int, affected_records: int, affected_cells: int, parameters: Mapping[str, Any], reason: str,
) -> None:
    items.append({
        "execution_order": len(items) + 1, "operation": operation, "columns": list(columns),
        "rows_before": rows_before, "rows_after": rows_after, "affected_records": int(affected_records),
        "affected_cells": int(affected_cells), "parameters": dict(parameters), "reason": reason,
    })


def _quality(frame: pd.DataFrame, mapping: Mapping[str, str | None], file_size: int) -> tuple[int, int, float, tuple[str, ...]]:
    profile = profile_dataset(frame, file_size_bytes=file_size, mapping=mapping)
    return profile.missing_cells, profile.duplicate_rows, profile.quality_score, profile.quality_warnings


def _prepare_analytical_fields(
    frame: pd.DataFrame,
    mapping: Mapping[str, str | None],
    settings: PreprocessingSettings,
    warnings: list[str],
    audit: list[dict[str, Any]],
) -> pd.DataFrame:
    """Add standardized columns, retaining all original source columns."""
    out = frame.copy(deep=False)
    for name in (
        "order_id", "transaction_id", "product_id", "product_name", "category", "subcategory",
        "customer_id", "customer_segment", "country", "state", "city", "region",
        "sales_channel", "payment_method", "currency",
    ):
        column = mapping.get(name)
        if column and column in out.columns:
            out[f"sq_{name}"] = out[column]

    numeric: dict[str, pd.Series] = {}
    for field_name in NUMERIC_FIELDS:
        column = mapping.get(field_name)
        if column and column in out.columns:
            prepared_column = f"sq_{field_name}"
            if prepared_column in out.columns:
                parsed = out[prepared_column]
                _, invalid = parse_numeric(out[column])
            else:
                parsed, invalid = parse_numeric(out[column])
                out[prepared_column] = parsed
            numeric[field_name] = parsed
            invalid_count = int(invalid.sum())
            if invalid_count:
                warnings.append(f"{invalid_count:,} invalid {FIELD_LABELS[field_name].lower()} values remain in the source field and are null in sq_{field_name}.")
            _audit(audit, "prepare_numeric", (column,), len(out), len(out), invalid_count, invalid_count, {"prepared_field": f"sq_{field_name}"}, "Create a numeric analytical copy; retain source values.")

    dates: dict[str, pd.Series] = {}
    for field_name in DATE_FIELDS:
        column = mapping.get(field_name)
        if column and column in out.columns:
            parsed, invalid, ambiguous = _parse_dates(out[column], settings.day_first)
            out[f"sq_{field_name}"] = parsed
            dates[field_name] = parsed
            if ambiguous:
                warnings.append(f"{column} contains ambiguous day/month dates. Select day-first or month-first before using date dimensions.")
            elif invalid.any():
                warnings.append(f"{int(invalid.sum()):,} invalid dates remain in the original column and are null in sq_{field_name}.")
            _audit(audit, "prepare_date", (column,), len(out), len(out), int(invalid.sum()), int(invalid.sum()), {"prepared_field": f"sq_{field_name}", "day_first": settings.day_first, "ambiguous_count": int(out[column].notna().sum()) if ambiguous else 0}, "Standardize a confirmed date as a derived field.")

    if "order_date" in dates:
        date = dates["order_date"]
        out["sq_year"] = date.dt.year.astype("Int64")
        out["sq_quarter"] = date.dt.quarter.astype("Int64")
        out["sq_month"] = date.dt.month.astype("Int64")
        out["sq_week"] = date.dt.isocalendar().week.astype("Int64")
        out["sq_day"] = date.dt.day.astype("Int64")
        out["sq_weekday"] = date.dt.day_name()
        out["sq_hour"] = date.dt.hour.astype("Int64")
        out["sq_year_month"] = date.dt.to_period("M").astype("string")
        _audit(audit, "prepare_date_dimensions", (mapping["order_date"],), len(out), len(out), int(date.notna().sum()), 0, {"fields": ["sq_year", "sq_quarter", "sq_month", "sq_week", "sq_day", "sq_weekday", "sq_hour", "sq_year_month"]}, "Add calendar fields from the confirmed order date.")

    if not settings.confirm_financial_semantics:
        if any(mapping.get(name) for name in ("revenue", "quantity", "unit_price", "profit", "cost")):
            warnings.append("Financial preparation is withheld until the user confirms line-level amount meaning and common units.")
        return out

    currency_column = mapping.get("currency")
    currencies = out[currency_column].dropna().astype(str).str.strip().unique() if currency_column and currency_column in out else None
    if currencies is not None and len(currencies) > 1:
        warnings.append(f"{len(currencies)} currency labels are present. Amounts remain per-row with currency labels; no cross-currency totals are produced.")
    elif currencies is None:
        warnings.append("Currency is not explicit. Financial fields remain row-level; currency is unknown.")

    revenue_column = mapping.get("revenue")
    quantity = numeric.get("quantity")
    unit_price = numeric.get("unit_price")
    if revenue_column and revenue_column in out.columns:
        amount = numeric.get("revenue")
        amount_source = "mapped revenue"
    elif quantity is not None and unit_price is not None:
        amount = quantity * unit_price
        out["sq_line_amount"] = amount
        amount_source = "quantity × unit price"
        _audit(audit, "derive_line_amount", tuple(mapping[x] for x in ("quantity", "unit_price") if mapping.get(x)), len(out), len(out), int(amount.notna().sum()), 0, {"formula": "quantity × unit price", "output": "sq_line_amount"}, "User confirmed the line amount formula.")
    else:
        amount = None
        amount_source = "unavailable"
    if amount is None:
        warnings.append("Gross and net sales are unavailable: map revenue or both quantity and unit price.")
        return out

    order_column = mapping.get("order_id") or mapping.get("transaction_id")
    invoice = out[order_column].astype("string") if order_column and order_column in out else pd.Series(pd.NA, index=out.index, dtype="string")
    cancelled = invoice.str.match(r"(?i)^C", na=False) if settings.cancellation_prefix_confirmed else pd.Series(False, index=out.index)
    cancellation_column = mapping.get("cancellations")
    if cancellation_column and cancellation_column in out:
        cancelled |= out[cancellation_column].astype("string").str.casefold().isin({"true", "yes", "y", "1", "cancelled", "canceled"})
    return_column = mapping.get("returns")
    explicit_return = out[return_column].astype("string").str.casefold().isin({"true", "yes", "y", "1", "returned", "return"}) if return_column and return_column in out else pd.Series(False, index=out.index)
    negative_quantity = quantity.lt(0) if quantity is not None else pd.Series(False, index=out.index)
    negative_amount = amount.lt(0)
    negative_candidates = negative_quantity | negative_amount
    status = pd.Series("Completed", index=out.index, dtype="string")
    status.loc[cancelled] = "Cancelled"
    is_return = explicit_return | (negative_candidates if settings.negative_quantity_semantics == "return" else False)
    status.loc[is_return & ~cancelled] = "Return/refund"
    if settings.negative_quantity_semantics == "adjustment":
        status.loc[negative_candidates & ~cancelled & ~explicit_return] = "Adjustment"
    if settings.negative_quantity_semantics == "review":
        review = negative_candidates & ~cancelled & ~explicit_return
        status.loc[review] = "Review negative/adjustment"
        if review.any():
            warnings.append(f"{int(review.sum()):,} negative quantity/amount rows are retained for review; return semantics were not assumed.")

    out["sq_transaction_status"] = status
    out["sq_source_amount"] = amount
    gross_mask = status.eq("Completed") & amount.ge(0)
    return_mask = status.eq("Return/refund")
    cancel_mask = status.eq("Cancelled")
    out["sq_gross_sales"] = amount.where(gross_mask, 0.0)
    out["sq_return_value"] = amount.abs().where(return_mask, 0.0)
    out["sq_cancelled_value"] = amount.abs().where(cancel_mask, 0.0)
    out["sq_units_sold"] = quantity.where(gross_mask & quantity.ge(0), 0.0) if quantity is not None else np.nan
    out["sq_units_returned"] = quantity.abs().where(return_mask, 0.0) if quantity is not None else np.nan
    out["sq_revenue"] = amount
    out["sq_adjustment_value"] = amount.where(status.eq("Adjustment"), 0.0)

    discount_amount: pd.Series | float = 0.0
    discount_column = mapping.get("discount")
    if discount_column and discount_column in out and settings.discount_semantics != "ignore":
        discount_values = numeric.get("discount", pd.Series(np.nan, index=out.index))
        if settings.discount_semantics == "amount":
            discount_amount = discount_values
        else:
            rate = discount_values / (100 if settings.discount_semantics == "percent_0_100" else 1)
            valid_rate = rate.between(0, 1, inclusive="both")
            invalid_rates = int((rate.notna() & ~valid_rate).sum())
            if invalid_rates:
                warnings.append(f"{invalid_rates:,} discount rates fall outside the selected scale; those discounts remain null.")
            discount_amount = (amount.abs() * rate).where(valid_rate)
        out["sq_discount_amount"] = discount_amount
    else:
        out["sq_discount_amount"] = np.nan

    if settings.revenue_basis == "gross_before_discount":
        discount_for_net = discount_amount.where(gross_mask, 0.0) if isinstance(discount_amount, pd.Series) else discount_amount
        out["sq_net_sales"] = out["sq_gross_sales"] - out["sq_return_value"] - discount_for_net
    elif settings.revenue_basis == "net_after_discount" and revenue_column:
        out["sq_gross_sales"] = np.nan
        out["sq_net_sales"] = amount.where(gross_mask, 0.0) - out["sq_return_value"]
        warnings.append("Revenue is already net of discounts; gross sales are not reconstructed.")
    else:
        out["sq_net_sales"] = np.nan
        warnings.append("Net-after-discount requires an explicit revenue field; no value was inferred.")

    if "profit" in numeric:
        out["sq_profit"] = numeric["profit"]
        margin_base = out["sq_net_sales"].where(status.eq("Completed") & out["sq_net_sales"].gt(0))
        out["sq_profit_margin"] = numeric["profit"] / margin_base
    if "cost" in numeric:
        out["sq_cost"] = numeric["cost"]
    if quantity is not None:
        out["sq_quantity"] = quantity
    _audit(audit, "prepare_sales_fields", tuple(mapping[x] for x in ("revenue", "quantity", "unit_price", "profit", "cost", "discount") if mapping.get(x)), len(out), len(out), int(status.ne("Completed").sum()), 0, {"amount_source": amount_source, "revenue_basis": settings.revenue_basis, "negative_quantity_semantics": settings.negative_quantity_semantics, "discount_semantics": settings.discount_semantics, "currency_field": currency_column}, "Prepare row-level measures only after explicit financial confirmation.")
    return out


def run_preprocessing(
    source_frame: pd.DataFrame,
    mapping: Mapping[str, str | None],
    settings: PreprocessingSettings,
    *,
    file_size_bytes: int = 0,
) -> PreprocessingResult:
    """Always process from the immutable original, so repeated runs do not stack."""
    if source_frame.empty:
        raise PreprocessingError("The original dataset has no rows to preprocess.")
    if any(str(column).startswith("sq_") for column in source_frame.columns):
        raise PreprocessingError("Rename source columns beginning with sq_ before preprocessing; this prefix is reserved for prepared fields.")
    errors = validate_mapping(source_frame, dict(mapping))
    if errors:
        raise PreprocessingError("Correct the mapping before preprocessing: " + " ".join(errors))
    if settings.duplicate_action not in {"keep", "remove_exact"}:
        raise PreprocessingError("Duplicate handling must be keep or remove_exact.")
    if settings.negative_quantity_semantics not in {"review", "return", "adjustment"}:
        raise PreprocessingError("Choose review, return/refund, or adjustment for negative values.")
    if settings.revenue_basis not in {"gross_before_discount", "net_after_discount"}:
        raise PreprocessingError("Choose a supported revenue basis.")
    if settings.discount_semantics not in {"ignore", "amount", "percent_0_1", "percent_0_100"}:
        raise PreprocessingError("Choose an explicit discount interpretation.")

    recommendations = recommend_cleaning(source_frame, mapping)
    working = source_frame.copy(deep=False)
    audit: list[dict[str, Any]] = []
    warnings: list[str] = []
    _audit(audit, "preprocessing_run", tuple(), len(source_frame), len(source_frame), 0, 0, settings.as_dict(), "Start a reproducible run from the original uploaded source.")
    for key, accepted in settings.recommendation_decisions.items():
        recommendation = next((item for item in recommendations if item.key == key), None)
        if recommendation is None:
            continue
        _audit(audit, "recommendation_decision", recommendation.columns, len(source_frame), len(source_frame), recommendation.affected_records, recommendation.affected_cells, {"key": key, "accepted": bool(accepted)}, "User reviewed and accepted or rejected this cleaning recommendation.")
    identifiers = _identifier_columns(mapping)
    financial_or_date = {mapping.get(key) for key in (*NUMERIC_FIELDS, *DATE_FIELDS) if mapping.get(key)}
    modified: set[Any] = set()
    source_changed = False

    for column, rule in settings.missing_actions.items():
        if column not in working:
            raise PreprocessingError(f"Missing-value rule refers to unknown column {column!r}.")
        action = rule.get("action", "keep")
        missing = working[column].isna()
        count = int(missing.sum())
        if action == "keep" or count == 0:
            continue
        if column in identifiers and action == "fill":
            raise PreprocessingError(f"Missing identifiers in {column!r} cannot be filled.")
        if column == mapping.get("customer_id") and action == "drop_rows":
            raise PreprocessingError("Rows with missing customer IDs stay available for non-customer analyses.")
        if column in financial_or_date and action == "fill":
            raise PreprocessingError(f"SaleIQ will not invent missing financial or date values in {column!r}.")
        rows_before = len(working)
        if action == "drop_rows":
            modified.update(working.index[missing])
            working = working.loc[~missing]
            source_changed = True
        elif action == "fill":
            if "value" not in rule:
                raise PreprocessingError(f"Enter a value for {column!r}; SaleIQ has no default imputation.")
            working[column] = working[column].fillna(rule["value"])
            modified.update(working.index[missing])
            source_changed = True
        else:
            raise PreprocessingError(f"Unsupported missing-value action {action!r}.")
        _audit(audit, "handle_missing", (column,), rows_before, len(working), count, count, {"action": action, "value": rule.get("value") if action == "fill" else None}, "Apply the user's explicit missing-value policy.")

    if settings.duplicate_action == "remove_exact":
        rows_before = len(working)
        duplicate = working.duplicated(keep="first")
        count = int(duplicate.sum())
        if count:
            modified.update(working.index[duplicate])
            working = working.loc[~duplicate]
            source_changed = True
            _audit(audit, "remove_exact_duplicates", tuple(map(str, source_frame.columns)), rows_before, len(working), count, count * source_frame.shape[1], {"keep": "first", "all_columns": True}, "User accepted removal of exact duplicate rows.")

    for column in settings.trim_whitespace_columns:
        if column not in working:
            raise PreprocessingError(f"Whitespace rule refers to unknown column {column!r}.")
        if column in identifiers:
            raise PreprocessingError(f"Whitespace normalization is disabled for identifier {column!r}.")
        values = working[column].astype("string")
        normalized = values.str.replace(r"\s+", " ", regex=True).str.strip()
        changed = values.ne(normalized).fillna(False)
        count = int(changed.sum())
        if count:
            working[column] = normalized.where(working[column].notna(), working[column])
            modified.update(working.index[changed])
            source_changed = True
            _audit(audit, "normalize_whitespace", (column,), len(working), len(working), count, count, {"collapse_internal_whitespace": True}, "User selected text whitespace normalization.")

    for column in settings.normalize_case_columns:
        if column not in working or column in identifiers:
            raise PreprocessingError(f"Case normalization is invalid for column {column!r}.")
        values = working[column].astype("string")
        normalized = values.str.replace(r"\s+", " ", regex=True).str.strip().str.casefold()
        changed = values.ne(normalized).fillna(False)
        count = int(changed.sum())
        if count:
            working[column] = normalized.where(working[column].notna(), working[column])
            modified.update(working.index[changed])
            source_changed = True
            _audit(audit, "normalize_case", (column,), len(working), len(working), count, count, {"case": "casefold"}, "User selected case normalization for a category.")

    for field_name in NUMERIC_FIELDS:
        column = mapping.get(field_name)
        if column and column in working:
            parsed, invalid = parse_numeric(working[column])
            working[f"sq_{field_name}"] = parsed
            _audit(audit, "parse_numeric", (column,), len(working), len(working), int(invalid.sum()), int(invalid.sum()), {"prepared_field": f"sq_{field_name}"}, "Parse into a derived numeric field; preserve source values.")

    for field_name, action in settings.outlier_actions.items():
        if action == "keep":
            continue
        if action not in {"clip_iqr", "remove_iqr"} or field_name not in NUMERIC_FIELDS or f"sq_{field_name}" not in working:
            raise PreprocessingError(f"Outlier action for {field_name!r} requires a supported mapped numeric field.")
        column = f"sq_{field_name}"
        values = working[column]
        valid = values.dropna()
        if valid.empty:
            continue
        q1, q3 = valid.quantile([0.25, 0.75])
        low, high = q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)
        mask = values.notna() & ((values < low) | (values > high))
        count = int(mask.sum())
        if not count:
            continue
        rows_before = len(working)
        modified.update(working.index[mask])
        if action == "clip_iqr":
            working[column] = values.clip(lower=low, upper=high)
        else:
            working = working.loc[~mask]
            source_changed = True
        _audit(audit, action, (column,), rows_before, len(working), count, count, {"method": "1.5 × IQR", "lower": float(low), "upper": float(high)}, "User explicitly selected IQR treatment; source values remain unchanged.")

    before = _quality(source_frame, mapping, file_size_bytes)
    raw_after = working.loc[:, list(source_frame.columns)]
    if raw_after.empty:
        raise PreprocessingError("The selected actions would remove every row; no result was applied.")
    after = _quality(raw_after, mapping, file_size_bytes) if source_changed else before
    invalid_before = _mapped_invalid_count(source_frame, mapping)
    invalid_after = _mapped_invalid_count(raw_after, mapping) if source_changed else invalid_before
    prepared = _prepare_analytical_fields(working, mapping, settings, warnings, audit)
    warnings.extend(f"Remaining quality warning: {warning}" for warning in after[3])
    comparison = PreprocessingComparison(
        original_rows=len(source_frame), processed_rows=len(raw_after), retained_rows=len(raw_after),
        modified_rows=len(modified.intersection(raw_after.index)), excluded_rows=len(source_frame) - len(raw_after),
        missing_before=before[0], missing_after=after[0], duplicates_before=before[1], duplicates_after=after[1],
        invalid_before=invalid_before, invalid_after=invalid_after,
        quality_before=before[2], quality_after=after[2], quality_change=round(after[2] - before[2], 1),
    )
    return PreprocessingResult(prepared, tuple(audit), comparison, tuple(dict.fromkeys(warnings)), settings, tuple(recommendations))
