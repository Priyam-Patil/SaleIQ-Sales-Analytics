"""Full-population exploratory calculations for confirmed, prepared data."""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from typing import Mapping

import numpy as np
import pandas as pd

from saleq.data.ingestion import _is_identifier_header
from saleq.data.preprocessing import IDENTIFIER_FIELDS, NUMERIC_FIELDS, DATE_FIELDS

MONEY = {"gross_profit", "net_profit", "unit_price", "revenue", "cost", "profit", "discount", "line_amount",
         "source_amount", "gross_sales", "net_sales", "return_value", "cancelled_value",
         "adjustment_value", "discount_amount", "profit_margin"}
CALENDAR = {"year", "quarter", "month", "week", "day", "hour"}
MAX_CORRELATION_COLUMNS = 20
MAX_SCATTER_POINTS = 3000


@dataclass(frozen=True)
class ExplorerSchema:
    numeric: tuple[str, ...]
    categorical: tuple[str, ...]
    dates: tuple[str, ...]
    withheld: tuple[str, ...]


def explorer_schema(frame: pd.DataFrame, mapping: Mapping[str, str | None],
                    financial_confirmed: bool = False) -> ExplorerSchema:
    """Choose nonduplicated analytical columns and protect numeric identifier fields."""
    numeric, categorical, dates, withheld = [], [], [], []
    represented = {source for field, source in mapping.items() if source and f"sq_{field}" in frame}
    identifier_sources = {mapping.get(field) for field in IDENTIFIER_FIELDS}
    currencies = frame.get("sq_currency")
    mixed = currencies is not None and (currencies.dropna().nunique() > 1 or currencies.isna().any())
    for column in frame:
        if column in represented:
            continue
        field = column.removeprefix("sq_")
        if field in MONEY and column.startswith("sq_") and (mixed or not financial_confirmed):
            withheld.append(column)
            continue
        if column in {mapping.get(f) for f in (*NUMERIC_FIELDS, *DATE_FIELDS)}:
            withheld.append(column)
            continue
        if pd.api.types.is_datetime64_any_dtype(frame[column]):
            dates.append(column)
        elif (column in identifier_sources or field in IDENTIFIER_FIELDS or _is_identifier_header(column)
              or re.search(r"(?:^|[_\s])(id|code|zip|postal|identifier)(?:$|[_\s])", column, re.I)
              or (column.startswith("sq_") and field in CALENDAR)):
            categorical.append(column)
        elif pd.api.types.is_numeric_dtype(frame[column]) and not pd.api.types.is_bool_dtype(frame[column]):
            numeric.append(column)
        else:
            categorical.append(column)
    return ExplorerSchema(tuple(numeric), tuple(categorical), tuple(dates), tuple(withheld))


def numeric_values(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()


def numeric_summary(series: pd.Series) -> dict:
    values = numeric_values(series)
    if values.empty:
        return {"valid": 0, "missing_or_nonfinite": len(series), "outliers": 0}
    q = values.quantile([.05, .25, .5, .75, .95])
    iqr = q.loc[.75] - q.loc[.25]
    low, high = q.loc[.25] - 1.5 * iqr, q.loc[.75] + 1.5 * iqr
    return {"valid": len(values), "missing_or_nonfinite": len(series) - len(values),
            "mean": values.mean(), "std": values.std(), "min": values.min(),
            "p05": q.loc[.05], "q1": q.loc[.25], "median": q.loc[.5],
            "q3": q.loc[.75], "p95": q.loc[.95], "max": values.max(),
            "iqr": iqr, "lower_fence": low, "upper_fence": high,
            "outliers": int(((values < low) | (values > high)).sum()),
            "skew": values.skew() if values.nunique() > 1 else np.nan}


def category_distribution(series: pd.Series, top_n: int = 15) -> pd.DataFrame:
    counts = series.dropna().value_counts()
    return counts.head(top_n).rename_axis("category").reset_index(name="records")


def temporal_distribution(series: pd.Series, frequency: str = "MS") -> pd.Series:
    dates = series.dropna()
    if dates.empty:
        return pd.Series(dtype="int64")
    # Aggregate observed periods first; avoid creating unbounded date ranges.
    period = {"D": "D", "MS": "M", "YS": "Y"}[frequency]
    counts = dates.dt.to_period(period).value_counts().sort_index()
    counts.index = counts.index.to_timestamp()
    return counts


def correlations(frame: pd.DataFrame, columns: tuple[str, ...]) -> pd.DataFrame:
    columns = tuple(c for c in columns[:MAX_CORRELATION_COLUMNS]
                    if frame[c].nunique(dropna=True) > 1)
    if not columns:
        return pd.DataFrame()
    return frame[list(columns)].replace([np.inf, -np.inf], np.nan).corr(method="pearson", min_periods=3)


def profile_eda(frame: pd.DataFrame, schema: ExplorerSchema) -> dict:
    columns = list(frame.columns)
    coverage = pd.DataFrame([{"column": c, "missing": int(frame[c].isna().sum()),
                              "unique": int(frame[c].nunique()), "dtype": str(frame[c].dtype)}
                             for c in columns])
    stats = pd.DataFrame([{"column": c, **numeric_summary(frame[c])} for c in schema.numeric])
    return {"coverage": coverage, "statistics": stats}


def discoveries(frame: pd.DataFrame, schema: ExplorerSchema, profile: dict,
                matrix: pd.DataFrame) -> list[dict]:
    findings = []
    def add(kind, column, evidence):
        findings.append({"Type": kind, "Field": column, "Evidence": evidence})
    if frame.empty:
        return findings
    for row in profile["coverage"].to_dict("records"):
        if row["missing"] / len(frame) >= .2:
            add("Missingness", row["column"], f'{row["missing"]:,}/{len(frame):,} records missing ({row["missing"]/len(frame):.1%}).')
        if row["unique"] <= 1:
            add("Low variability", row["column"], f'{row["unique"]} distinct non-null values.')
    for row in profile["statistics"].to_dict("records"):
        if not row["valid"]:
            continue
        if row["outliers"]:
            add("IQR outliers", row["column"], f'{row["outliers"]:,}/{row["valid"]:,} finite values outside 1.5×IQR fences.')
        if abs(row.get("skew", np.nan)) >= 1:
            add("Skewness", row["column"], f'Sample skewness {row["skew"]:.2f}.')
    for c in schema.categorical:
        top = category_distribution(frame[c], 1)
        valid = int(frame[c].notna().sum())
        if valid and not top.empty and top.iloc[0]["records"] / valid >= .5:
            add("Concentration", c, f'{top.iloc[0]["category"]}: {int(top.iloc[0]["records"]):,}/{valid:,} non-null records ({top.iloc[0]["records"]/valid:.1%}).')
    for c in schema.dates:
        counts = temporal_distribution(frame[c])
        if len(counts):
            span = (counts.index[-1].year-counts.index[0].year)*12 + counts.index[-1].month-counts.index[0].month+1
            if span > len(counts):
                add("Coverage gap", c, f'{span-len(counts):,} of {span:,} calendar months have no dated records.')
    for i, left in enumerate(matrix.columns):
        for right in matrix.columns[i+1:]:
            value = matrix.loc[left, right]
            if abs(value) >= .8:
                pairs = frame[[left, right]].replace([np.inf, -np.inf], np.nan).dropna().shape[0]
                add("Correlation", f"{left} / {right}", f"Pearson r={value:.3f}, {pairs:,} paired finite rows. Association only.")
    return findings


def recommend_charts(schema: ExplorerSchema, dimension: str, measure: str | None = None, *, cardinality: int | None = None) -> tuple[str, ...]:
    if measure is not None and measure not in schema.numeric:
        return ()
    if dimension in schema.numeric:
        return ("Histogram", "Box plot") if measure is None else ("Scatter",)
    if dimension in schema.dates:
        return ("Time series",)
    if dimension in schema.categorical:
        choices = ("Horizontal bar", "Vertical bar")
        if measure is None:
            choices += ("Treemap",)
            if cardinality is None or cardinality <= 12:
                choices += ("Donut",)
        return choices
    return ()


def grouped_distribution(frame: pd.DataFrame, dimension: str, measure: str | None,
                         aggregation: str, top_n: int, ascending: bool = False) -> pd.DataFrame:
    if measure is None:
        values = frame[dimension].value_counts(dropna=True)
    else:
        if aggregation not in {"mean", "median", "min", "max", "sum"}:
            raise ValueError("Unsupported aggregation.")
        usable = frame[[dimension, measure]].dropna()
        usable = usable.loc[np.isfinite(usable[measure])]
        grouped = usable.groupby(dimension, dropna=True, observed=True)[measure]
        values = grouped.sum(min_count=1) if aggregation == "sum" else grouped.agg(aggregation)
    values = values.dropna().sort_values(ascending=ascending).head(top_n)
    return values.rename_axis("category").reset_index(name="value")


def filter_records(frame: pd.DataFrame, *, search: str = "", search_columns: tuple[str, ...] = (),
                   ranges: Mapping[str, tuple] | None = None,
                   categories: Mapping[str, list] | None = None,
                   sort: str | None = None, ascending: bool = True) -> pd.DataFrame:
    if not search and not ranges and not any((categories or {}).values()) and not sort:
        return frame
    mask = pd.Series(True, index=frame.index)
    if search:
        matched = pd.Series(False, index=frame.index)
        for column in search_columns:
            matched |= frame[column].astype("string").str.contains(search, case=False, regex=False, na=False)
        mask &= matched
    for column, (low, high) in (ranges or {}).items():
        mask &= frame[column].between(low, high).fillna(False)
    for column, values in (categories or {}).items():
        if values:
            mask &= frame[column].isin(values)
    result = frame.loc[mask]
    if sort:
        try:
            result = result.sort_values(sort, ascending=ascending, kind="stable")
        except TypeError:
            result = result.sort_values(sort, ascending=ascending, kind="stable", key=lambda column: column.astype("string"))
    return result


def safe_csv(frame: pd.DataFrame) -> bytes:
    """Escape spreadsheet formulas in textual cells and headers, preserve numeric types."""
    def safe(value):
        if isinstance(value, str) and (value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n"))):
            return "'" + value
        return value
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow([safe(c) for c in frame.columns])
    for row in frame.itertuples(index=False, name=None):
        writer.writerow([safe(v) if not pd.isna(v) else "" for v in row])
    return buffer.getvalue().encode("utf-8-sig")
