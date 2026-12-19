"""Dataset Capability Intelligence: availability only, never fabricated metrics."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import StrEnum
from typing import Mapping

import pandas as pd


class CapabilityStatus(StrEnum):
    AVAILABLE = "Available"
    PARTIAL = "Partially Available"
    UNAVAILABLE = "Unavailable"


@dataclass(frozen=True)
class Capability:
    key: str
    label: str
    status: CapabilityStatus
    explanation: str
    supported_fields: tuple[str, ...] = ()
    missing_fields: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, object]:
        value = asdict(self)
        value["status"] = self.status.value
        return value


def _actual_columns(frame: pd.DataFrame, mapping: Mapping[str, str | None]) -> dict[str, str]:
    available = {str(column) for column in frame.columns}
    typed_numeric = {"quantity", "unit_price", "revenue", "discount", "cost", "profit"}
    typed_date = {"order_date", "shipping_date"}
    result: dict[str, str] = {}
    for field, column in mapping.items():
        if not column or column not in available:
            continue
        series = frame[column].dropna().head(5_000)
        if series.empty:
            continue
        if field in typed_numeric:
            values = series.astype("string").str.replace(r"[$£€¥₹,%\s]", "", regex=True).str.replace(",", "", regex=False)
            evidence = pd.to_numeric(values, errors="coerce").notna().mean()
            if evidence < 0.8:
                continue
        elif field in typed_date:
            evidence = pd.to_datetime(series, errors="coerce", format="mixed").notna().mean()
            if evidence < 0.8:
                continue
        result[field] = column
    return result


def assess_capabilities(
    frame: pd.DataFrame,
    mapping: Mapping[str, str | None],
    *,
    date_coverage_days: int | None = None,
) -> list[Capability]:
    """Report what the confirmed schema supports; no aggregations are calculated."""
    columns = _actual_columns(frame, mapping)

    def has(*fields: str) -> bool:
        return any(field in columns for field in fields)

    def label_fields(*fields: str) -> tuple[str, ...]:
        return tuple(field for field in fields if field in columns)

    def require(
        key: str,
        label: str,
        required: tuple[str, ...],
        explanation: str,
        *,
        alternative: tuple[str, ...] = (),
        partial_reason: str | None = None,
    ) -> Capability:
        present = tuple(field for field in required if field in columns)
        missing = tuple(field for field in required if field not in columns)
        if not missing:
            status = CapabilityStatus.AVAILABLE
            detail = explanation
        elif present or (alternative and has(*alternative)):
            status = CapabilityStatus.PARTIAL
            detail = partial_reason or (explanation + " Missing mapped fields: " + ", ".join(missing) + ".")
        else:
            status = CapabilityStatus.UNAVAILABLE
            detail = "Unavailable: " + explanation + " Required mapped fields: " + ", ".join(required) + "."
        return Capability(key, label, status, detail, present, missing)

    revenue = has("revenue") or (has("quantity") and has("unit_price"))
    order = has("order_id", "transaction_id")
    customer = has("customer_id")
    product = has("product_id", "product_name")
    location = has("country", "state", "city", "region")
    date = has("order_date")
    measure = revenue or has("quantity")
    date_range_ready = date and date_coverage_days is not None and date_coverage_days >= 180

    result: list[Capability] = []
    if has("revenue"):
        result.append(Capability("revenue", "Revenue and sales analysis", CapabilityStatus.AVAILABLE, "A mapped revenue / sales amount column is present. Values and totals are not calculated in Phase 2.", label_fields("revenue")))
    elif has("quantity") and has("unit_price"):
        result.append(Capability("revenue", "Revenue and sales analysis", CapabilityStatus.AVAILABLE, "Quantity and unit price support a documented line amount formula (quantity × unit price). No values are calculated in Phase 2.", label_fields("quantity", "unit_price")))
    else:
        missing = tuple(field for field in ("revenue", "quantity", "unit_price") if field not in columns)
        result.append(Capability("revenue", "Revenue and sales analysis", CapabilityStatus.UNAVAILABLE, "A sales amount or both quantity and unit price are required. SaleIQ will not invent sales values.", (), missing))

    result.append(
        Capability(
            "orders",
            "Order and transaction analysis",
            CapabilityStatus.AVAILABLE if order else CapabilityStatus.UNAVAILABLE,
            "Order or transaction identifiers are mapped." if order else "Map an order ID or transaction ID to support order-level analysis.",
            label_fields("order_id", "transaction_id"),
            () if order else ("order_id or transaction_id",),
        )
    )
    if product and (revenue or has("quantity")):
        product_status = CapabilityStatus.AVAILABLE if has("category") else CapabilityStatus.PARTIAL
        product_detail = "Product and category fields plus a supported measure are present." if has("category") else "Product-level analysis is supported; category and subcategory fields are not mapped."
        result.append(Capability("products", "Product and category performance", product_status, product_detail, label_fields("product_id", "product_name", "category", "subcategory", "quantity", "revenue", "unit_price"), () if has("category") else ("category",)))
    else:
        result.append(Capability("products", "Product and category performance", CapabilityStatus.UNAVAILABLE, "A product identifier or name and a supported quantity or sales measure are required.", label_fields("product_id", "product_name"), tuple(field for field in ("product_id or product_name", "quantity or revenue") if not (product and measure))))

    customer_fields = has("customer_id")
    rfm_ready = customer and date and revenue and has("order_id")
    missing_rfm = tuple(field for field in ("customer_id", "order_date", "revenue or quantity + unit_price") if not ((field == "customer_id" and customer) or (field == "order_date" and date) or (field.startswith("revenue") and revenue)))
    result.append(Capability("rfm", "Customer segmentation and RFM readiness", CapabilityStatus.AVAILABLE if rfm_ready else CapabilityStatus.PARTIAL if customer_fields else CapabilityStatus.UNAVAILABLE, "Customer ID, date, and a revenue measure are mapped; RFM calculations are deferred to a later phase." if rfm_ready else "Customer IDs are present, but one or more date / revenue prerequisites are missing. RFM values are not calculated.", label_fields("customer_id", "order_date", "revenue", "quantity", "unit_price"), missing_rfm))

    regional_ready = location and measure
    regional_status = CapabilityStatus.AVAILABLE if regional_ready else CapabilityStatus.PARTIAL if location or measure else CapabilityStatus.UNAVAILABLE
    regional_missing = tuple(field for field, present in (("geographic field", location), ("sales / quantity measure", measure)) if not present)
    regional_detail = "A geographic dimension and supported sales / quantity measure are mapped." if regional_ready else "Regional performance needs a geographic field and a supported sales / quantity measure."
    result.append(Capability("regional", "Regional performance", regional_status, regional_detail, label_fields("country", "state", "city", "region", "revenue", "quantity", "unit_price"), regional_missing))

    growth_fields = date and revenue
    growth_status = CapabilityStatus.AVAILABLE if growth_fields and date_coverage_days is not None and date_coverage_days >= 365 else CapabilityStatus.PARTIAL if date or revenue else CapabilityStatus.UNAVAILABLE
    growth_explanation = "Date and sales measure are mapped; time coverage will be checked before any seasonal comparison." if growth_fields else "Time trends need a mapped date and sales measure."
    if growth_fields and date_coverage_days is not None and date_coverage_days < 365:
        growth_explanation = f"Date and sales measure are mapped, but coverage is only {date_coverage_days} days; recurring seasonality is not supported yet."
    result.append(Capability("growth", "Growth and seasonality readiness", growth_status, growth_explanation, label_fields("order_date", "revenue", "quantity", "unit_price"), () if growth_fields else tuple(field for field in ("order_date", "revenue or quantity + unit_price") if not ((field == "order_date" and date) or (field.startswith("revenue") and revenue)))))

    profitability = has("profit") or (has("cost") and revenue)
    result.append(Capability("profitability", "Profitability and margins", CapabilityStatus.AVAILABLE if profitability else CapabilityStatus.PARTIAL if has("cost") or has("profit") else CapabilityStatus.UNAVAILABLE, "An explicit profit field or both cost and revenue are mapped. Margin calculations are deferred." if profitability else "Profitability needs an explicit profit field, or both cost and a supported revenue measure. SaleIQ will not infer costs.", label_fields("profit", "cost", "revenue", "quantity", "unit_price"), () if profitability else tuple(field for field in ("cost or profit", "revenue") if not ((field == "cost or profit" and has("cost", "profit")) or (field == "revenue" and revenue)))))
    discount_ready = has("discount") and revenue
    result.append(Capability("discounts", "Discount effectiveness", CapabilityStatus.AVAILABLE if discount_ready else CapabilityStatus.PARTIAL if has("discount") or revenue else CapabilityStatus.UNAVAILABLE, "Discount and sales amount fields are mapped; effectiveness calculations are deferred." if discount_ready else "A discount field and a supported sales amount are needed.", label_fields("discount", "revenue", "quantity", "unit_price"), () if discount_ready else tuple(field for field in ("discount", "revenue") if not ((field == "discount" and has("discount")) or (field == "revenue" and revenue)))))

    cancellation_evidence = has("returns", "cancellations")
    if not cancellation_evidence and order:
        order_values = frame[columns.get("order_id", columns.get("transaction_id"))].dropna().astype(str).head(5000)
        cancellation_evidence = bool(order_values.str.match(r"(?i)^C").any())
    result.append(Capability("returns", "Returns and cancellations", CapabilityStatus.AVAILABLE if cancellation_evidence else CapabilityStatus.UNAVAILABLE, "A returns / cancellations field or a cancellation-coded transaction identifier is present." if cancellation_evidence else "No explicit returns/cancellations field or recognizable cancellation-coded transaction ID was found.", label_fields("returns", "cancellations", "order_id", "transaction_id"), () if cancellation_evidence else ("returns / cancellations evidence",)))

    channel_ready = has("sales_channel") and measure
    channel_status = CapabilityStatus.AVAILABLE if channel_ready else CapabilityStatus.PARTIAL if has("sales_channel") or measure else CapabilityStatus.UNAVAILABLE
    channel_missing = tuple(field for field, present in (("sales_channel", has("sales_channel")), ("sales / quantity measure", measure)) if not present)
    channel_detail = "A channel dimension and supported sales / quantity measure are mapped." if channel_ready else "Channel performance needs an explicit sales channel field and a supported sales / quantity measure; channels are not inferred."
    result.append(Capability("channels", "Sales channel performance", channel_status, channel_detail, label_fields("sales_channel", "revenue", "quantity", "unit_price"), channel_missing))
    abc_ready = product and measure
    result.append(Capability("abc", "Pareto and ABC readiness", CapabilityStatus.AVAILABLE if abc_ready else CapabilityStatus.PARTIAL if product or measure else CapabilityStatus.UNAVAILABLE, "A product dimension and a supported measure are present; Pareto / ABC calculations are deferred." if abc_ready else "A product dimension and quantity or sales amount are needed.", label_fields("product_id", "product_name", "quantity", "revenue", "unit_price"), () if abc_ready else ("product dimension", "quantity or revenue")))

    cohort_ready = customer and date
    result.append(Capability("retention", "Customer retention and cohort readiness", CapabilityStatus.AVAILABLE if cohort_ready else CapabilityStatus.PARTIAL if customer or date else CapabilityStatus.UNAVAILABLE, "Customer IDs and dates are mapped; retention and cohort calculations are deferred." if cohort_ready else "Both customer ID and transaction date are required.", label_fields("customer_id", "order_date"), () if cohort_ready else tuple(field for field in ("customer_id", "order_date") if not ((field == "customer_id" and customer) or (field == "order_date" and date)))))

    anomaly_ready = date and measure
    result.append(Capability("anomalies", "Anomaly detection readiness", CapabilityStatus.AVAILABLE if anomaly_ready else CapabilityStatus.PARTIAL if date or measure else CapabilityStatus.UNAVAILABLE, "A date and numeric sales / quantity measure are present; anomaly scores are deferred." if anomaly_ready else "A mapped date and numeric sales or quantity measure are required.", label_fields("order_date", "revenue", "quantity", "unit_price"), () if anomaly_ready else tuple(field for field in ("order_date", "numeric measure") if not ((field == "order_date" and date) or (field == "numeric measure" and measure)))))

    if date and measure and date_coverage_days is not None and date_coverage_days >= 730:
        forecast_status = CapabilityStatus.AVAILABLE
        forecast_explanation = f"Date and measure fields span {date_coverage_days} days (at least two years); forecasting may be assessed later."
    elif date and measure and date_coverage_days is not None and date_coverage_days >= 180:
        forecast_status = CapabilityStatus.PARTIAL
        forecast_explanation = f"Date and measure fields span {date_coverage_days} days; less than two years of history is available."
    elif date and measure:
        forecast_status = CapabilityStatus.PARTIAL
        forecast_explanation = "Date and measure fields are mapped, but coverage is short or has not yet been profiled."
    else:
        forecast_status = CapabilityStatus.UNAVAILABLE
        forecast_explanation = "Forecast readiness needs a mapped date and numeric sales or quantity measure."
    result.append(Capability("forecasting", "Forecasting readiness", forecast_status, forecast_explanation, label_fields("order_date", "revenue", "quantity", "unit_price"), () if date and measure else ("order_date", "numeric measure")))
    result.append(Capability("payments", "Payment method analysis", CapabilityStatus.AVAILABLE if has("payment_method") else CapabilityStatus.UNAVAILABLE, "A payment method field is mapped." if has("payment_method") else "Payment method is not present in the confirmed mapping.", label_fields("payment_method"), () if has("payment_method") else ("payment_method",)))
    result.append(Capability("currency", "Currency / unit consistency", CapabilityStatus.AVAILABLE if has("currency") else CapabilityStatus.PARTIAL if revenue else CapabilityStatus.UNAVAILABLE, "An explicit currency field is mapped." if has("currency") else "Sales values exist, but no currency column is mapped; SaleIQ will not assume one.", label_fields("currency", "revenue", "unit_price"), () if has("currency") else ("currency",)))
    # Mapping evidence alone cannot establish confirmed financial semantics or
    # the complete history required by these computations.
    for index, item in enumerate(result):
        if item.key in {"revenue", "rfm", "growth", "profitability", "discounts", "abc", "retention", "anomalies", "forecasting"} and item.status == CapabilityStatus.AVAILABLE:
            result[index] = Capability(item.key, item.label, CapabilityStatus.PARTIAL,
                "Mapped fields are present. Confirm preprocessing semantics and inspect the analysis page for data coverage and readiness.",
                item.supported_fields, item.missing_fields)
    return result


def assess_prepared_capabilities(result, mapping):
    """Evaluate the fields and usable records exposed by the prepared ledger."""
    from saleq.analytics.business import ledger, money_allowed
    frame = ledger(result, mapping)
    statuses = assess_capabilities(result.frame, mapping)
    monetary = money_allowed(frame) and "net_sales" in frame and frame.net_sales.notna().all() and not frame.empty
    dated = "order_date" in frame and frame.order_date.notna().any()
    identified = "customer_id" in frame and frame.customer_id.notna().any()
    orders = "order_id" in frame and frame.order_id.notna().any()
    classified = "transaction_status" in frame
    product = any(c in frame and frame[c].notna().any() for c in ("product_id", "product_name"))
    rules = {
        "revenue": (monetary, "Confirmed net sales with complete financial coverage and one compatible currency."),
        "rfm": (monetary and dated and identified and orders and classified, "Requires dated, identified completed purchases, order IDs and complete net sales; scoring also requires five buyers and repeat purchases."),
        "retention": (dated and identified and classified, "Requires dated, identified completed purchases; incomplete cohort periods remain blank."),
        "abc": (monetary and product, "Requires a product dimension and complete positive net sales."),
        "growth": (monetary and dated, "Requires dated net sales; percentage changes also require explicit completeness confirmation."),
        "anomalies": (dated and classified, "Requires dated classified records and eight complete preceding periods."),
        "forecasting": (monetary and dated, "Requires at least 20 consecutive complete periods; the forecast page checks the selected interval."),
        "profitability": (monetary and any(c in frame and frame[c].notna().any() for c in ("profit", "gross_profit", "net_profit", "cost")), "Requires explicit profit or cost and a supported sales amount; line-total confirmation is required."),
        "discounts": (monetary and "discount_amount" in frame and frame.discount_amount.notna().any(), "Requires confirmed discount amounts and supported sales."),
    }
    output = []
    for item in statuses:
        if item.key in rules:
            ready, detail = rules[item.key]
            # History-dependent analyses remain conditional until the page checks its data.
            conditional = item.key in {"rfm", "retention", "growth", "anomalies", "forecasting", "profitability"}
            status = CapabilityStatus.AVAILABLE if ready and not conditional else CapabilityStatus.PARTIAL if ready or item.supported_fields else CapabilityStatus.UNAVAILABLE
            output.append(Capability(item.key, item.label, status, detail, item.supported_fields, item.missing_fields))
        elif item.key == "returns" and not mapping.get("returns") and not mapping.get("cancellations") and not result.settings.cancellation_prefix_confirmed:
            output.append(Capability(item.key, item.label, CapabilityStatus.PARTIAL, "No cancellation convention confirmed. Negative values follow the selected review or return rule."))
        else:
            output.append(item)
    return output
