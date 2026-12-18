"""Deterministic, evidence-based summaries for the current filtered ledger."""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from saleq.analytics.business import MONEY, STATUS, aggregate
from saleq.analytics.temporal import anomalies, trend


@dataclass(frozen=True)
class Observation:
    area: str
    evidence: str
    recommendation: str


def generate_insights(data: pd.DataFrame) -> list[Observation]:
    if data.empty:
        return []
    results: list[Observation] = []
    totals = aggregate(data)
    if totals.empty:
        return results
    row = totals.iloc[0]
    n = len(data)
    results.append(Observation("Sales activity", f"{n:,} records are selected. "
                               + (f"{int(row.purchasing_orders):,} distinct completed order IDs are present." if "purchasing_orders" in row else "Order identifiers are unavailable."),
                               "Review the selected records alongside the active filters and transaction grain."))
    if "net_sales" in row and pd.notna(row.net_sales):
        results.append(Observation("Net sales", f"Net sales for classified completed and return records total {row.net_sales:,.2f} in the selected currency or confirmed source units across {n:,} selected records.",
                                   "Compare this amount with another complete period after confirming coverage."))
    elif "net_sales" in data:
        missing = int(data.net_sales.isna().sum())
        results.append(Observation("Financial coverage", f"{missing:,} of {n:,} net sales values are missing; the overall net sales total is withheld.",
                                   "Review the missing amounts and their source before comparing financial performance."))
    if STATUS in data:
        for status, title in (("Return/refund", "Returns"), ("Cancelled", "Cancellations")):
            count = int(data[STATUS].eq(status).sum())
            if count:
                results.append(Observation(title, f"{count:,} of {n:,} records ({count/n:.1%}) are classified as {status.lower()}.",
                                           "Review the underlying records and confirmed status rules for recurring patterns."))
    for candidates, area in [(("product_name", "product_id", "category"), "Product performance"),
                             (("country", "region", "state", "city"), "Regional performance")]:
        dimension = next((c for c in candidates if c in data and data[c].notna().any()), None)
        if dimension is None:
            continue
        counts = data[dimension].dropna().astype(str).value_counts()
        label = str(counts.index[0])[:120]
        count = int(counts.iloc[0])
        total = int(counts.sum())
        results.append(Observation(area, f"{label} appears in {count:,} of {total:,} records with a known {dimension.replace('_',' ')} ({count/total:.1%}).",
                                   "Review the leading group and compare it with other groups before making allocation decisions."))
    if "customer_id" in data:
        identified = data.customer_id.notna()
        count = int(identified.sum())
        unique = int(data.loc[identified, "customer_id"].nunique())
        results.append(Observation("Customer coverage", f"{unique:,} distinct identified customers appear in {count:,} of {n:,} records.",
                                   "Review customer-specific results with the unidentified share and available history in mind."))
        if STATUS in data and "order_id" in data:
            purchases = data.loc[identified & data[STATUS].eq("Completed"), ["customer_id", "order_id"]]
            if not purchases.empty:
                groups = purchases.groupby("customer_id", observed=True).order_id
                complete = groups.nunique().where(groups.count().eq(groups.size())).dropna()
                if len(complete):
                    repeat = int(complete.gt(1).sum())
                    results.append(Observation("Repeat purchasing", f"{repeat:,} of {len(complete):,} identified completed buyers with complete order IDs have more than one observed order.",
                                               "Investigate the observed repeat buyers while accounting for incomplete customer history."))
    if "order_date" in data and data.order_date.notna().any():
        monthly = trend(data, "Monthly")
        if "net_sales" in monthly and data.net_sales.notna().all() and monthly.net_sales.notna().any():
            known = monthly.net_sales.dropna()
            period = known.idxmax()
            results.append(Observation("Revenue trend", f"The largest observed monthly net sales amount is {known.loc[period]:,.2f} in {period}.",
                                       "Review that month's products and record coverage before drawing conclusions."))
            results.append(Observation("Time coverage", "Monthly values describe observed records; boundary months and gaps may be incomplete.",
                                       "Confirm source coverage before calculating growth or seasonality."))
            # Only complete interior calendar months are candidates, using past periods only.
            dates = data.order_date.dropna()
            complete = monthly.net_sales.where((monthly.index.start_time >= dates.min().normalize()) &
                                                (monthly.index.end_time.normalize() <= dates.max().normalize()))
            flagged = anomalies(complete)
            if not flagged.empty:
                period = flagged.index[-1]
                item = flagged.iloc[-1]
                results.append(Observation("Statistical anomaly", f"{period} net sales were {item.actual:,.2f}, outside the previous eight-month IQR range {item.expected_low:,.2f} to {item.expected_high:,.2f}.",
                                           "Inspect source records and coverage for that period; the flag alone does not establish a business problem."))
    if "profit" in row and pd.notna(row.profit) and row.profit < 0:
        results.append(Observation("Profit risk", f"Confirmed completed-line profit totals {row.profit:,.2f}.",
                                   "Review the supporting profit and sales records by product or region."))
    return results


def summary_tables(data: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Small aggregate tables, with no customer-level identifiers."""
    tables = {}
    total = aggregate(data)
    if not total.empty:
        tables["KPIs"] = total.T.rename(columns={total.index[0]: "Value"}).rename_axis("Metric").reset_index()
    incomplete = [name for name in MONEY if name in data and data[name].isna().any()]
    safe_data = data.drop(columns=incomplete)
    for candidates, title in [(("product_name","product_id","category"),"Products"),
                              (("country","region","state","city"),"Regions")]:
        dimension = next((c for c in candidates if c in data and data[c].notna().any()), None)
        if dimension is None:
            continue
        grouped = aggregate(safe_data, dimension)
        if grouped.empty:
            continue
        metric = "net_sales" if "net_sales" in grouped and grouped.net_sales.notna().all() else "records"
        tables[title] = grouped.sort_values(metric, ascending=False).head(15).rename_axis(dimension).reset_index()
    if "order_date" in data and data.order_date.notna().any():
        monthly = trend(safe_data, "Monthly").tail(120).copy()
        monthly.index = monthly.index.astype(str)
        tables["Monthly trend"] = monthly.rename_axis("Month").reset_index()
    return tables
