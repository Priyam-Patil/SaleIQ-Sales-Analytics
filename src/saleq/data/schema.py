"""Conservative sales-schema suggestions with evidence and manual overrides."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

import pandas as pd


FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "order_id": ("order id", "order number", "order no", "order #", "invoice no", "invoice number", "invoice #", "receipt id"),
    "transaction_id": ("transaction id", "transaction number", "transaction no", "transaction #", "txn id"),
    "order_date": ("order date", "invoice date", "purchase date", "sale date", "transaction date", "date ordered", "order timestamp", "date"),
    "shipping_date": ("ship date", "shipping date", "shipped date", "delivery date", "dispatch date"),
    "product_id": ("product id", "prod id", "product code", "sku", "stock code", "item id", "item code"),
    "product_name": ("product name", "product", "description", "item name", "item description"),
    "category": ("category", "product category", "product type"),
    "subcategory": ("subcategory", "sub category", "product subcategory"),
    "quantity": ("quantity", "qty", "units sold", "units", "item quantity"),
    "unit_price": ("unit price", "price per unit", "selling price", "item price"),
    "revenue": ("revenue", "sales", "sales amount", "total sales", "line total", "extended price", "gross sales", "amount"),
    "discount": ("discount", "discount amount", "discount percent", "discount percentage", "discount rate"),
    "cost": ("cost", "total cost", "cost amount", "unit cost"),
    "profit": ("profit", "profit amount"),
    "gross_profit": ("gross profit",),
    "net_profit": ("net profit",),
    "customer_id": ("customer id", "user id", "customer number", "client id", "buyer id", "customer #"),
    "customer_segment": ("customer segment", "segment", "customer group", "buyer segment"),
    "country": ("country", "customer country", "ship country", "billing country"),
    "state": ("state", "province", "region state", "customer state"),
    "city": ("city", "customer city", "ship city", "billing city"),
    "region": ("region", "sales region", "territory", "market region"),
    "sales_channel": ("sales channel", "channel", "order channel", "channel name"),
    "payment_method": ("payment method", "payment type", "tender type", "pay method"),
    "returns": ("return", "returns", "returned", "return status", "return flag", "is returned"),
    "cancellations": ("cancellation", "cancellations", "cancelled", "canceled", "cancel status", "cancellation flag"),
    "currency": ("currency", "currency code", "currency symbol", "transaction currency"),
}

FIELD_LABELS = {
    "order_id": "Order ID",
    "transaction_id": "Transaction ID",
    "order_date": "Order / transaction date",
    "shipping_date": "Shipping date",
    "product_id": "Product ID",
    "product_name": "Product name",
    "category": "Category",
    "subcategory": "Subcategory",
    "quantity": "Quantity",
    "unit_price": "Unit price",
    "revenue": "Revenue / sales amount",
    "discount": "Discount",
    "cost": "Cost",
    "profit": "Profit",
    "gross_profit": "Gross profit",
    "net_profit": "Net profit",
    "customer_id": "Customer ID",
    "customer_segment": "Customer segment",
    "country": "Country",
    "state": "State / province",
    "city": "City",
    "region": "Region",
    "sales_channel": "Sales channel",
    "payment_method": "Payment method",
    "returns": "Returns",
    "cancellations": "Cancellations",
    "currency": "Currency",
}

_DATE_FIELDS = {"order_date", "shipping_date"}
_NUMERIC_FIELDS = {"quantity", "unit_price", "revenue", "discount", "cost", "profit", "net_profit", "gross_profit"}
_GENERIC_LABELS = {"date", "product", "description", "amount", "sales", "price", "name", "number", "id"}


@dataclass(frozen=True)
class MappingSuggestion:
    field: str
    label: str
    column: str | None
    confidence: float
    evidence: str
    ambiguous: bool = False

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def normalize_name(value: object) -> str:
    """Normalize a label only for matching; the original label is preserved."""
    return re.sub(r"[^a-z0-9]", "", str(value).casefold())


def _numeric_ratio(series: pd.Series) -> float:
    values = series.dropna().astype(str).head(250)
    if values.empty:
        return 0.0
    cleaned = values.str.replace(r"[$£€¥₹,%\s]", "", regex=True).str.replace(",", "", regex=False)
    return float(pd.to_numeric(cleaned, errors="coerce").notna().mean())


def _date_ratio(series: pd.Series) -> float:
    values = series.dropna().head(250)
    if values.empty:
        return 0.0
    if pd.api.types.is_datetime64_any_dtype(series):
        return 1.0
    try:
        parsed = pd.to_datetime(values, errors="coerce", format="mixed")
        return float(parsed.notna().mean())
    except (TypeError, ValueError):
        return 0.0


def _pattern_ratio(series: pd.Series, pattern: re.Pattern[str]) -> float:
    values = series.dropna().astype(str).head(250)
    if values.empty:
        return 0.0
    return float(values.map(lambda item: bool(pattern.fullmatch(item.strip()))).mean())


def _name_match(column: str, field: str) -> tuple[float, str] | None:
    aliases = FIELD_ALIASES[field]
    normalized_column = normalize_name(column)
    exact = [alias for alias in aliases if normalized_column == normalize_name(alias)]
    if exact:
        return 0.88, f"Column name exactly matches alias “{exact[0]}”."
    # Match whole words in longer labels. A substring match incorrectly treated
    # "Customer Notes" as "Customer No" and "Product Category" as "Product".
    words = re.findall(r"[a-z0-9]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", column).casefold())
    contained = []
    for alias in aliases:
        alias_words = re.findall(r"[a-z0-9]+", alias.casefold())
        if len(normalize_name(alias)) < 7 or len(alias_words) < 2 or len(alias_words) > len(words):
            continue
        if any(words[i : i + len(alias_words)] == alias_words for i in range(len(words) - len(alias_words) + 1)):
            contained.append(alias)
    if contained:
        return 0.76, f"Column name contains alias “{contained[0]}”."
    return None


def _candidate_score(field: str, column: str, series: pd.Series) -> tuple[float, str] | None:
    name_match = _name_match(column, field)
    if name_match is None:
        return None
    score, evidence = name_match
    if field in _DATE_FIELDS:
        ratio = _date_ratio(series)
        if ratio >= 0.8:
            score += 0.10
            evidence += f" Values parse as dates ({ratio:.0%} of inspected non-empty values)."
        elif ratio == 0:
            score -= 0.25
            evidence += " Inspected values did not parse as dates."
        else:
            score += 0.02
            evidence += f" Date parsing was partial ({ratio:.0%}); review required."
    elif field in _NUMERIC_FIELDS:
        ratio = _numeric_ratio(series)
        if ratio >= 0.8:
            score += 0.08
            evidence += f" Values appear numeric ({ratio:.0%} of inspected non-empty values)."
        else:
            score -= 0.28
            evidence += f" Numeric evidence is weak ({ratio:.0%}); review required."
    elif field == "currency":
        ratio = max(
            _pattern_ratio(series, re.compile(r"(?i)([A-Z]{3}|[$£€¥₹])")),
            _pattern_ratio(series, re.compile(r"(?i)(USD|EUR|GBP|CAD|AUD|JPY|INR|CNY)")),
        )
        if ratio >= 0.7:
            score += 0.08
            evidence += " Values resemble currency codes or symbols."
    elif field in {"returns", "cancellations"}:
        words = ("return", "refund", "yes", "true", "1") if field == "returns" else ("cancel", "cancelled", "canceled", "yes", "true", "1")
        values = series.dropna().astype(str).str.casefold().head(250)
        if not values.empty and values.map(lambda value: any(word in value for word in words)).mean() >= 0.5:
            score += 0.07
            evidence += " Values include return/cancellation indicators."
    return max(0.0, min(score, 0.99)), evidence


def detect_schema(frame: pd.DataFrame) -> list[MappingSuggestion]:
    """Suggest only name-supported mappings, strengthened by observed values."""
    columns = [str(column) for column in frame.columns]
    candidates: dict[str, list[tuple[float, str, str]]] = {field: [] for field in FIELD_ALIASES}
    by_column: dict[str, list[tuple[float, str]]] = {column: [] for column in columns}
    for field in FIELD_ALIASES:
        for original, column in zip(frame.columns, columns):
            result = _candidate_score(field, column, frame[original])
            if result is not None:
                score, evidence = result
                candidates[field].append((score, column, evidence))
                by_column[column].append((score, field))

    # A physical column can represent only one business meaning. Resolve strong
    # exact names first, then assign weaker supported names to remaining fields.
    assignments: dict[str, tuple[float, str, str]] = {}
    used: set[str] = set()
    choices = sorted(
        ((score, normalize_name(column) in {normalize_name(a) for a in FIELD_ALIASES[field]},
          field, column, evidence)
         for field, items in candidates.items() for score, column, evidence in items
         if score >= 0.70),
        key=lambda item: (item[1], item[0], -list(FIELD_ALIASES).index(item[2])),
        reverse=True,
    )
    for score, _exact, field, column, evidence in choices:
        if field not in assignments and column not in used:
            assignments[field] = (score, column, evidence)
            used.add(column)

    suggestions: list[MappingSuggestion] = []
    for field in FIELD_ALIASES:
        ranked = sorted(candidates[field], reverse=True)
        if field not in assignments:
            suggestions.append(MappingSuggestion(field, FIELD_LABELS[field], None, 0.0, "No sufficiently supported column-name match."))
            continue
        best_score, best_column, evidence = assignments[field]
        near_columns = [item for item in ranked if item[1] != best_column and abs(best_score - item[0]) < 0.08]
        competitors = [item for item in by_column[best_column] if item[1] != field and abs(best_score - item[0]) < 0.08]
        generic_label = normalize_name(best_column) in _GENERIC_LABELS
        ambiguous = bool(near_columns or competitors or best_score < 0.78 or generic_label)
        if near_columns:
            evidence += " Multiple columns are similarly plausible."
        if competitors:
            other_fields = ", ".join(FIELD_LABELS[item[1]] for item in competitors)
            evidence += f" This column also resembles {other_fields}."
        if generic_label:
            evidence += " The column label is broad and may have multiple business meanings."
        if ambiguous:
            evidence += " Confirm or override this suggestion before use."
        suggestions.append(
            MappingSuggestion(
                field=field,
                label=FIELD_LABELS[field],
                column=best_column,
                confidence=round(best_score, 2),
                evidence=evidence,
                ambiguous=ambiguous,
            )
        )
    return suggestions


def validate_mapping(frame: pd.DataFrame, mapping: dict[str, str | None]) -> list[str]:
    """Return mapping validation errors; no mapping is silently accepted."""
    errors: list[str] = []
    unknown_fields = set(mapping) - set(FIELD_ALIASES)
    if unknown_fields:
        errors.append("Unknown SaleIQ fields: " + ", ".join(sorted(unknown_fields)))
    columns = {str(column) for column in frame.columns}
    selected: dict[str, list[str]] = {}
    for field, column in mapping.items():
        if column is None or column == "":
            continue
        if column not in columns:
            errors.append(f"{FIELD_LABELS.get(field, field)} refers to missing column “{column}”.")
            continue
        selected.setdefault(column, []).append(field)
    for column, fields in selected.items():
        if len(fields) > 1:
            labels = ", ".join(FIELD_LABELS[field] for field in fields)
            errors.append(f"Column “{column}” is assigned more than once ({labels}). Choose one meaning.")
    return errors
