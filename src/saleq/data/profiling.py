"""Read-only dataset profiling and transparent data-quality assessment."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any, Mapping

import pandas as pd


@dataclass(frozen=True)
class QualityComponent:
    key: str
    label: str
    weight: int
    score: float | None
    explanation: str


@dataclass(frozen=True)
class DatasetProfile:
    rows: int
    columns: int
    column_profiles: tuple[dict[str, Any], ...]
    file_size_bytes: int
    duplicate_rows: int
    duplicate_row_percent: float
    missing_cells: int
    missing_cell_percent: float
    date_coverage: tuple[dict[str, Any], ...]
    date_coverage_days: int | None
    transaction_granularity: str
    currency_summary: str
    invalid_values: tuple[dict[str, Any], ...]
    quality_score: float
    quality_components: tuple[QualityComponent, ...]
    quality_warnings: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "quality_components": [asdict(item) for item in self.quality_components],
        }


_AMBIGUOUS_DATE_RE = re.compile(r"^\s*(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})(?:\D|$)")
_ISO_DATE_RE = re.compile(r"^\s*\d{4}-\d{1,2}-\d{1,2}")


def _coerce_numeric(series: pd.Series) -> pd.Series:
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_numeric(series, errors="coerce")
    values = series.astype("string").str.replace(r"[$£€,%\s]", "", regex=True).str.replace(",", "", regex=False)
    return pd.to_numeric(values, errors="coerce")


def _date_stats(series: pd.Series) -> dict[str, Any]:
    nonempty = series.dropna()
    if nonempty.empty:
        return {"valid_count": 0, "invalid_count": 0, "ambiguous": False, "start": None, "end": None, "coverage_days": None}
    if pd.api.types.is_datetime64_any_dtype(series):
        parsed = pd.to_datetime(nonempty, errors="coerce")
        ambiguous = False
        alternate = parsed
    else:
        values = nonempty.astype(str)
        samples = values.head(20_000)
        ambiguous_count = sum(
            bool(match and int(match.group(1)) <= 12 and int(match.group(2)) <= 12 and not _ISO_DATE_RE.match(value))
            for value in samples
            for match in [_AMBIGUOUS_DATE_RE.match(value)]
        )
        ambiguous = ambiguous_count > 0
        parsed = pd.to_datetime(nonempty, errors="coerce", format="mixed", dayfirst=False)
        alternate = pd.to_datetime(nonempty, errors="coerce", format="mixed", dayfirst=True) if ambiguous else parsed
    valid = parsed.dropna()
    alternate_valid = alternate.dropna()
    valid_count = int(max(len(valid), len(alternate_valid)))
    invalid_count = max(0, len(nonempty) - valid_count)
    if valid.empty and alternate_valid.empty:
        return {"valid_count": 0, "invalid_count": len(nonempty), "ambiguous": ambiguous, "start": None, "end": None, "coverage_days": None}
    if ambiguous:
        starts = [series.min() for series in (valid, alternate_valid) if not series.empty]
        ends = [series.max() for series in (valid, alternate_valid) if not series.empty]
        return {
            "valid_count": valid_count,
            "invalid_count": invalid_count,
            "ambiguous": True,
            "start": None,
            "end": None,
            "coverage_days": None,
            "candidate_ranges": [
                {"start": str(item.min()), "end": str(item.max())} for item in (valid, alternate_valid) if not item.empty
            ],
            "candidate_bounds": (min(starts), max(ends)) if starts and ends else None,
        }
    start, end = valid.min(), valid.max()
    return {
        "valid_count": int(len(valid)),
        "invalid_count": invalid_count,
        "ambiguous": False,
        "start": str(start),
        "end": str(end),
        "coverage_days": int((end - start).days) if pd.notna(start) and pd.notna(end) else None,
    }


def _column_profile(name: str, series: pd.Series) -> dict[str, Any]:
    missing = int(series.isna().sum())
    nonempty = series.dropna()
    unique = int(nonempty.nunique(dropna=True))
    row: dict[str, Any] = {
        "column": name,
        "dtype": str(series.dtype),
        "inferred_type": "datetime" if pd.api.types.is_datetime64_any_dtype(series) else "numeric" if pd.api.types.is_numeric_dtype(series) else "categorical",
        "missing": missing,
        "missing_percent": round(100 * missing / max(len(series), 1), 2),
        "unique": unique,
        "cardinality": round(unique / max(len(nonempty), 1), 4),
    }
    if pd.api.types.is_numeric_dtype(series):
        numeric = pd.to_numeric(series, errors="coerce").dropna()
        if not numeric.empty:
            quantiles = numeric.quantile([0.25, 0.5, 0.75])
            row["distribution"] = {
                "min": float(numeric.min()),
                "p25": float(quantiles.loc[0.25]),
                "median": float(quantiles.loc[0.5]),
                "p75": float(quantiles.loc[0.75]),
                "max": float(numeric.max()),
                "mean": float(numeric.mean()),
            }
    elif not pd.api.types.is_datetime64_any_dtype(series):
        counts = nonempty.astype(str).value_counts().head(5)
        row["distribution"] = {
            "top_value_counts": [{"value": value[:120], "count": int(count)} for value, count in counts.items()],
            "distinct_count": unique,
        }
    return row


def _transaction_grain(frame: pd.DataFrame, mapping: Mapping[str, str | None]) -> str:
    order_col = mapping.get("order_id") or mapping.get("transaction_id")
    product_col = mapping.get("product_id")
    if not order_col or order_col not in frame.columns:
        return "Unknown: map an order or transaction ID to assess row grain."
    nonnull = frame[order_col].dropna()
    if nonnull.empty:
        return "Unknown: the mapped order ID has no non-empty values."
    repeat_rate = 1 - nonnull.nunique() / len(nonnull)
    if repeat_rate < 0.01:
        return "Likely one row per order/transaction; confirm against the source documentation."
    if product_col and product_col in frame.columns:
        composite = frame[[order_col, product_col]].dropna()
        uniqueness = composite.drop_duplicates().shape[0] / max(composite.shape[0], 1)
        if uniqueness >= 0.95:
            return "Likely one row per order-product line; order IDs repeat across products."
        return "Multiple rows per order; order-product pairs repeat, so the exact line grain needs review."
    return "Multiple rows share order IDs; likely line-level or split transactions. No aggregation grain is assumed."


def profile_dataset(
    frame: pd.DataFrame,
    *,
    file_size_bytes: int,
    mapping: Mapping[str, str | None] | None = None,
) -> DatasetProfile:
    """Summarize a dataset without editing, dropping, or replacing any record."""
    if frame.empty:
        raise ValueError("A profile requires at least one data row.")
    mapping = mapping or {}
    rows, columns = frame.shape
    missing_cells = int(frame.isna().sum().sum())
    missing_percent = 100 * missing_cells / max(rows * columns, 1)
    duplicate_rows = int(frame.duplicated().sum())
    duplicate_percent = 100 * duplicate_rows / max(rows, 1)
    column_stats = tuple(_column_profile(str(name), frame[name]) for name in frame.columns)
    warnings: list[str] = []
    if missing_cells:
        warnings.append(f"{missing_cells:,} cells ({missing_percent:.2f}%) are missing; no rows or values were changed.")
    if duplicate_rows:
        warnings.append(f"{duplicate_rows:,} exact duplicate rows ({duplicate_percent:.2f}%) were found; none were removed.")

    invalid_values: list[dict[str, Any]] = []
    quality_components = [
        QualityComponent("completeness", "Cell completeness", 40, max(0.0, 100 - missing_percent), "40% weight. Score is 100 minus the percentage of missing cells across the entire table."),
        QualityComponent("duplicates", "Exact duplicate rows", 30, max(0.0, 100 - duplicate_percent), "30% weight. Score is 100 minus the percentage of rows exactly duplicated across all columns."),
    ]
    typed_fields = ("order_date", "shipping_date", "quantity", "unit_price", "revenue", "discount", "cost", "profit")
    invalid_total = 0
    inspected_total = 0
    date_coverage: list[dict[str, Any]] = []
    date_coverage_days: int | None = None
    for field in typed_fields:
        name = mapping.get(field)
        if not name or name not in frame.columns:
            continue
        series = frame[name]
        nonempty = series.notna()
        if field in {"order_date", "shipping_date"}:
            stats = _date_stats(series)
            invalid = stats["invalid_count"]
            inspected = int(nonempty.sum())
            date_coverage.append({"field": field, "column": str(name), **stats})
            if field == "order_date":
                date_coverage_days = stats["coverage_days"]
            if stats["ambiguous"]:
                warnings.append(f"The mapped {field.replace('_', ' ')} column “{name}” has ambiguous day/month date values; coverage is withheld until the date format is confirmed.")
            if stats["invalid_count"]:
                warnings.append(f"{stats['invalid_count']:,} non-empty values in “{name}” did not parse as dates under the inspected formats.")
        else:
            parsed = _coerce_numeric(series)
            invalid = int((nonempty & parsed.isna()).sum())
            inspected = int(nonempty.sum())
            if invalid:
                warnings.append(f"{invalid:,} non-empty values in mapped numeric field “{name}” are not numeric.")
        invalid_total += int(invalid)
        inspected_total += inspected
        invalid_values.append({"field": field, "column": str(name), "invalid_count": int(invalid), "inspected_count": inspected})

    if inspected_total:
        validity_score = max(0.0, 100 * (1 - invalid_total / inspected_total))
        quality_components.append(QualityComponent("mapped_validity", "Confirmed-field validity", 30, round(validity_score, 2), "30% weight when typed fields are confirmed. Score is 100 minus invalid non-empty mapped date/numeric values divided by all inspected mapped values."))

    total_weight = sum(item.weight for item in quality_components if item.score is not None)
    quality_score = round(sum(item.score * item.weight for item in quality_components if item.score is not None) / total_weight, 1)
    weights_message = "Cell completeness (40%) and exact duplicate rows (30%) are always scored. Confirmed typed-field validity (30%) is added after mappings; when it is not assessed, remaining weights are renormalized."
    warnings.insert(0, weights_message)

    currency_col = mapping.get("currency")
    if currency_col and currency_col in frame.columns:
        currencies = frame[currency_col].dropna().astype(str).str.strip().unique()
        currency_summary = f"{len(currencies)} distinct currency labels observed." if len(currencies) else "Mapped currency column has no non-empty values."
        if len(currencies) > 1:
            warnings.append("Multiple currency labels are present; amounts must not be combined until currency handling is defined.")
    elif any(mapping.get(field) for field in ("revenue", "unit_price")):
        currency_summary = "No explicit currency field is mapped; SaleIQ does not assume a currency."
        warnings.append("Currency is not explicit; monetary values must not be combined across currencies without confirmation.")
    else:
        currency_summary = "No monetary field is mapped; currency is not assessed."

    for field in ("quantity", "unit_price", "revenue"):
        name = mapping.get(field)
        if name and name in frame.columns and frame[name].notna().any() and field == "quantity":
            negatives = int((_coerce_numeric(frame[name]) < 0).sum())
            if negatives:
                warnings.append(f"{negatives:,} negative quantity values are present; they may represent returns or adjustments and were preserved.")
    if rows < 2:
        warnings.append("Only one data row is present; trend and distribution summaries are limited.")

    return DatasetProfile(
        rows=rows,
        columns=columns,
        file_size_bytes=int(file_size_bytes),
        duplicate_rows=duplicate_rows,
        duplicate_row_percent=round(duplicate_percent, 2),
        missing_cells=missing_cells,
        missing_cell_percent=round(missing_percent, 2),
        date_coverage=tuple(date_coverage),
        date_coverage_days=date_coverage_days,
        transaction_granularity=_transaction_grain(frame, mapping),
        currency_summary=currency_summary,
        invalid_values=tuple(invalid_values),
        quality_score=quality_score,
        quality_components=tuple(quality_components),
        quality_warnings=tuple(warnings),
        column_profiles=column_stats,
    )
