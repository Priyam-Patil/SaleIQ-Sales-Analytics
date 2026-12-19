"""Regression fixtures for common sales schemas and conservative assignment."""

import pandas as pd

from saleq.data.schema import detect_schema, validate_mapping


def mapped(frame: pd.DataFrame) -> dict[str, str]:
    return {s.field: s.column for s in detect_schema(frame) if s.column}


def test_diwali_shape_does_not_invent_transaction_ids() -> None:
    frame = pd.DataFrame({
        "User_ID": ["001", "002"], "Product_ID": ["P1", "P2"],
        "Product_Category": ["Clothing", "Food"], "Orders": [2, 1],
        "Amount": [100, 50], "State": ["Delhi", "Goa"],
    })
    result = mapped(frame)
    assert result["customer_id"] == "User_ID"
    assert result["product_id"] == "Product_ID"
    assert result["category"] == "Product_Category"
    assert result["revenue"] == "Amount"
    assert result["state"] == "State"
    assert "order_id" not in result and "transaction_id" not in result
    assert "product_name" not in result and "quantity" not in result
    assert len(result.values()) == len(set(result.values()))
    assert not validate_mapping(frame, result)


def test_superstore_shape_prefers_exact_business_meanings() -> None:
    frame = pd.DataFrame({
        "Row ID": [1, 2], "Order ID": ["A", "B"], "Order Date": ["2025-01-01", "2025-01-02"],
        "Ship Date": ["2025-01-03", "2025-01-04"], "Customer ID": ["C1", "C2"],
        "Product ID": ["P1", "P2"], "Product Name": ["Pen", "Book"],
        "Category": ["Office", "Office"], "Sub-Category": ["Pens", "Paper"],
        "Sales": [10, 20], "Quantity": [1, 2], "Profit": [-2, 5],
    })
    result = mapped(frame)
    for field, column in {
        "order_id": "Order ID", "order_date": "Order Date", "shipping_date": "Ship Date",
        "customer_id": "Customer ID", "product_id": "Product ID", "product_name": "Product Name",
        "category": "Category", "subcategory": "Sub-Category", "revenue": "Sales",
        "quantity": "Quantity", "profit": "Profit",
    }.items():
        assert result[field] == column
    assert "transaction_id" not in result and "unit_price" not in result
    assert len(result.values()) == len(set(result.values()))


def test_online_retail_and_sparse_custom_shape() -> None:
    retail = pd.DataFrame({
        "InvoiceNo": ["0001"], "StockCode": ["001"], "Description": ["Mug"],
        "Quantity": [2], "InvoiceDate": ["2025-01-01"], "UnitPrice": [3.5],
        "CustomerID": ["0009"], "Country": ["UK"],
    })
    result = mapped(retail)
    assert result["order_id"] == "InvoiceNo"
    assert result["product_id"] == "StockCode"
    assert result["product_name"] == "Description"
    assert "revenue" not in result and "profit" not in result
    sparse = mapped(pd.DataFrame({"SKU": ["A"], "Price": [3], "Customer Notes": ["ok"]}))
    assert sparse == {"product_id": "SKU"}


def test_indian_currency_values_support_amount_mapping() -> None:
    frame = pd.DataFrame({"Amount": ["₹1,200", "₹2,400"], "Currency": ["INR", "INR"]})
    result = mapped(frame)
    assert result["revenue"] == "Amount"
    assert result["currency"] == "Currency"
