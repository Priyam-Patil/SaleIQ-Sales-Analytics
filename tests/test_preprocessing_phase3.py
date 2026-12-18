"""Hand-checked Phase 3 cleaning, semantic safeguards, and audit tests."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

import pandas as pd
import pytest

from saleq.data.ingestion import LoadedDataset, load_dataset
from saleq.data.preprocessing import (
    PreprocessingError,
    PreprocessingSettings,
    parse_numeric,
    recommend_cleaning,
    run_preprocessing,
)
from saleq.data.session import DATASET_KEY, MAPPING_KEY, PREPROCESSING_KEY, PROFILE_KEY, replace_dataset


def xls_fixture() -> bytes:
    import xlwt

    workbook = xlwt.Workbook()
    sheet = workbook.add_sheet("Orders")
    for column, value in enumerate(("Order ID", "Quantity", "UnitPrice")):
        sheet.write(0, column, value)
    sheet.write(1, 0, "0007")
    sheet.write(1, 1, 2)
    sheet.write(1, 2, 4.5)
    stream = BytesIO()
    workbook.save(stream)
    return stream.getvalue()


def test_valid_xls_fixture_loads_and_preserves_text_identifier() -> None:
    dataset = load_dataset(xls_fixture(), "orders.xls")
    assert dataset.sheet_name == "Orders"
    assert dataset.frame.loc[0, "Order ID"] == "0007"
    assert dataset.frame.loc[0, "UnitPrice"] == 4.5


def test_csv_loader_keeps_leading_zeros_in_identifier_columns() -> None:
    dataset = load_dataset(b"Order ID,Customer ID,Quantity\n00042,NA,2\n", "orders.csv")
    assert dataset.frame.loc[0, "Order ID"] == "00042"
    assert dataset.frame.loc[0, "Customer ID"] == "NA"


def test_numeric_parser_handles_currency_grouping_parentheses_and_invalid_values() -> None:
    values, invalid = parse_numeric(pd.Series(["$1,234.50", "€1.234,50", "(£2.00)", "bad", None]))
    assert values.iloc[:3].tolist() == [1234.5, 1234.5, -2.0]
    assert invalid.tolist() == [False, False, False, True, False]


def test_preprocessing_preserves_original_identifiers_and_builds_date_dimensions() -> None:
    original = pd.DataFrame({
        "InvoiceNo": ["000123", "000124"],
        "InvoiceDate": ["2025-03-04 09:30", "2025-03-05 10:15"],
        "Description": ["  Gift  ", "Product"],
        "Quantity": [1, 2],
        "UnitPrice": [5.0, 3.0],
    })
    snapshot = original.copy(deep=True)
    mapping = {"order_id": "InvoiceNo", "order_date": "InvoiceDate", "product_name": "Description", "quantity": "Quantity", "unit_price": "UnitPrice"}
    result = run_preprocessing(
        original, mapping,
        PreprocessingSettings(trim_whitespace_columns=("Description",), day_first=False, confirm_financial_semantics=True),
    )
    pd.testing.assert_frame_equal(original, snapshot)
    assert result.frame["InvoiceNo"].tolist() == ["000123", "000124"]
    assert result.frame["sq_order_id"].tolist() == ["000123", "000124"]
    assert result.frame["Description"].tolist()[0] == "Gift"
    assert result.frame["sq_gross_sales"].tolist() == [5.0, 6.0]
    assert result.frame["sq_year"].tolist() == [2025, 2025]
    assert result.frame["sq_quarter"].tolist() == [1, 1]
    assert result.frame["sq_month"].tolist() == [3, 3]
    assert result.frame["sq_day"].tolist() == [4, 5]
    assert result.frame["sq_hour"].tolist() == [9, 10]
    assert result.frame["sq_weekday"].tolist() == ["Tuesday", "Wednesday"]
    assert result.frame["sq_year_month"].tolist() == ["2025-03", "2025-03"]
    assert result.audit[0]["operation"] == "preprocessing_run"
    assert any(item["operation"] == "normalize_whitespace" for item in result.audit)
    assert all(item["execution_order"] == i for i, item in enumerate(result.audit, 1))


def test_ambiguous_dates_are_withheld_until_user_confirms_convention() -> None:
    frame = pd.DataFrame({"InvoiceDate": ["01/02/2025", "03/04/2025"]})
    mapping = {"order_date": "InvoiceDate"}
    withheld = run_preprocessing(frame, mapping, PreprocessingSettings())
    assert withheld.frame["sq_order_date"].isna().all()
    assert any("ambiguous day/month" in warning for warning in withheld.warnings)
    confirmed = run_preprocessing(frame, mapping, PreprocessingSettings(day_first=False))
    assert confirmed.frame["sq_order_date"].iloc[0].month == 1
    assert confirmed.frame["sq_order_date"].iloc[0].day == 2


def test_exact_duplicates_and_missing_values_are_opt_in_and_comparable() -> None:
    frame = pd.DataFrame({"Order ID": ["0001", "0001", "0002"], "Category": [" A ", " A ", None]})
    mapping = {"order_id": "Order ID", "category": "Category"}
    before = run_preprocessing(frame, mapping, PreprocessingSettings())
    assert before.comparison.original_rows == 3
    assert before.comparison.processed_rows == 3
    assert before.comparison.duplicates_before == 1
    assert before.comparison.duplicates_after == 1
    actions = PreprocessingSettings(
        duplicate_action="remove_exact",
        missing_actions={"Category": {"action": "fill", "value": "Unknown"}},
        trim_whitespace_columns=("Category",),
        recommendation_decisions={"exact_duplicates": True, "missing:Category": True},
    )
    after = run_preprocessing(frame, mapping, actions)
    assert after.comparison.processed_rows == 2
    assert after.comparison.excluded_rows == 1
    assert after.comparison.missing_after == 0
    assert after.frame["Category"].tolist() == ["A", "Unknown"]
    assert [item["execution_order"] for item in after.audit] == list(range(1, len(after.audit) + 1))
    assert after.comparison.quality_after >= after.comparison.quality_before


def test_customer_id_missing_rows_are_retained_and_cannot_be_filled_or_dropped() -> None:
    frame = pd.DataFrame({"CustomerID": ["0042", None], "Sales": [20.0, 10.0]})
    mapping = {"customer_id": "CustomerID", "revenue": "Sales"}
    suggestions = recommend_cleaning(frame, mapping)
    item = next(record for record in suggestions if record.key == "missing:CustomerID")
    assert "anonymous transactions" in item.suggested_action
    assert len(run_preprocessing(frame, mapping, PreprocessingSettings()).frame) == 2
    with pytest.raises(PreprocessingError, match="non-customer analyses"):
        run_preprocessing(frame, mapping, PreprocessingSettings(missing_actions={"CustomerID": {"action": "drop_rows"}}))
    with pytest.raises(PreprocessingError, match="cannot be filled"):
        run_preprocessing(frame, mapping, PreprocessingSettings(missing_actions={"CustomerID": {"action": "fill", "value": "unknown"}}))


def test_identifiers_cannot_be_trimmed_and_financial_fields_cannot_be_imputed() -> None:
    frame = pd.DataFrame({"Order ID": [" 001 "], "Revenue": [None]})
    with pytest.raises(PreprocessingError, match="identifier"):
        run_preprocessing(frame, {"order_id": "Order ID"}, PreprocessingSettings(trim_whitespace_columns=("Order ID",)))
    with pytest.raises(PreprocessingError, match="will not invent"):
        run_preprocessing(frame, {"revenue": "Revenue"}, PreprocessingSettings(missing_actions={"Revenue": {"action": "fill", "value": 0}}))


def test_uci_cancellation_return_and_zero_price_are_distinguished_without_double_count() -> None:
    frame = pd.DataFrame({
        "InvoiceNo": ["A-1", "C-2", "A-3", "A-4"],
        "Quantity": [2, -2, -1, 1],
        "UnitPrice": [10.0, 10.0, 10.0, 0.0],
        "Profit": [3.0, -2.0, -1.0, 0.0],
        "CustomerID": ["0001", None, "0003", "0004"],
        "Currency": ["GBP", "GBP", "EUR", "EUR"],
    })
    mapping = {"order_id": "InvoiceNo", "quantity": "Quantity", "unit_price": "UnitPrice", "profit": "Profit", "customer_id": "CustomerID", "currency": "Currency"}
    result = run_preprocessing(
        frame, mapping,
        PreprocessingSettings(confirm_financial_semantics=True, negative_quantity_semantics="return", cancellation_prefix_confirmed=True),
    )
    out = result.frame
    assert out["sq_transaction_status"].tolist() == ["Completed", "Cancelled", "Return/refund", "Completed"]
    assert out["sq_gross_sales"].tolist() == [20.0, 0.0, 0.0, 0.0]
    assert out["sq_return_value"].tolist() == [0.0, 0.0, 10.0, 0.0]
    assert out["sq_cancelled_value"].tolist() == [0.0, 20.0, 0.0, 0.0]
    assert out["sq_units_sold"].tolist() == [2.0, 0.0, 0.0, 1.0]
    assert out["sq_units_returned"].tolist() == [0.0, 0.0, 1.0, 0.0]
    assert out.loc[1, "sq_profit"] == -2.0
    assert pd.isna(out.loc[3, "sq_profit_margin"])
    assert out["CustomerID"].isna().sum() == 1
    assert any("currency labels" in warning for warning in result.warnings)
    assert result.comparison.processed_rows == 4


def test_mapped_revenue_net_of_discount_is_not_discounted_twice() -> None:
    frame = pd.DataFrame({"Sales": [90.0], "Discount": [10.0]})
    result = run_preprocessing(
        frame, {"revenue": "Sales", "discount": "Discount"},
        PreprocessingSettings(confirm_financial_semantics=True, revenue_basis="net_after_discount", discount_semantics="amount"),
    )
    assert result.frame.loc[0, "sq_net_sales"] == 90.0
    assert pd.isna(result.frame.loc[0, "sq_gross_sales"])


def test_negative_values_default_to_review_not_invalid_or_returns() -> None:
    frame = pd.DataFrame({"InvoiceNo": ["A1"], "Quantity": [-2], "UnitPrice": [5], "Profit": [-7]})
    result = run_preprocessing(
        frame, {"order_id": "InvoiceNo", "quantity": "Quantity", "unit_price": "UnitPrice", "profit": "Profit"},
        PreprocessingSettings(confirm_financial_semantics=True),
    )
    assert result.frame.loc[0, "sq_transaction_status"] == "Review negative/adjustment"
    assert result.frame.loc[0, "sq_profit"] == -7
    assert result.frame.loc[0, "sq_gross_sales"] == 0
    assert result.frame.loc[0, "sq_return_value"] == 0


def test_financial_preparation_waits_for_explicit_semantic_confirmation() -> None:
    frame = pd.DataFrame({"Quantity": [2], "UnitPrice": [10.0], "Revenue": [18.0]})
    result = run_preprocessing(
        frame,
        {"quantity": "Quantity", "unit_price": "UnitPrice", "revenue": "Revenue"},
        PreprocessingSettings(),
    )
    assert "sq_quantity" in result.frame
    assert "sq_revenue" in result.frame
    assert "sq_gross_sales" not in result.frame
    assert any("Financial preparation is withheld" in warning for warning in result.warnings)


def test_recommendations_report_actual_whitespace_and_numeric_issue_counts() -> None:
    frame = pd.DataFrame({"Product Name": [" A  B ", "C"], "Quantity": ["2", "invalid"], "Order ID": ["0001", "0002"]})
    recs = {item.key: item for item in recommend_cleaning(frame, {"product_name": "Product Name", "quantity": "Quantity", "order_id": "Order ID"})}
    assert recs["trim_whitespace"].affected_records == 1
    assert recs["trim_whitespace"].affected_cells == 1
    assert recs["numeric:quantity"].affected_records == 1
    assert recs["numeric:quantity"].affected_cells == 1


def test_outlier_actions_change_only_prepared_values_and_reset_reprocesses_source() -> None:
    frame = pd.DataFrame({"Quantity": [1, 2, 2, 100], "Order ID": ["1", "2", "3", "4"]})
    mapping = {"quantity": "Quantity", "order_id": "Order ID"}
    snapshot = frame.copy(deep=True)
    clipped = run_preprocessing(frame, mapping, PreprocessingSettings(outlier_actions={"quantity": "clip_iqr"}))
    repeated = run_preprocessing(frame, mapping, PreprocessingSettings(outlier_actions={"quantity": "clip_iqr"}))
    pd.testing.assert_frame_equal(frame, snapshot)
    pd.testing.assert_frame_equal(clipped.frame, repeated.frame)
    assert clipped.frame.loc[3, "sq_quantity"] < 100
    assert clipped.frame.loc[3, "Quantity"] == 100
    assert clipped.comparison.processed_rows == 4
    reset = run_preprocessing(frame, mapping, PreprocessingSettings())
    assert reset.frame.loc[3, "sq_quantity"] == 100


def test_accepted_rejected_recommendations_are_in_the_audit() -> None:
    frame = pd.DataFrame({"Category": ["A", "a "]})
    mapping = {"category": "Category"}
    result = run_preprocessing(
        frame, mapping,
        PreprocessingSettings(recommendation_decisions={"category:Category": True, "missing:Category": False}, normalize_case_columns=("Category",)),
    )
    decisions = [item for item in result.audit if item["operation"] == "recommendation_decision"]
    assert {item["parameters"]["key"]: item["parameters"]["accepted"] for item in decisions}["category:Category"] is True
    assert result.frame["Category"].tolist() == ["a", "a"]


def test_dataset_switch_clears_preprocessing_and_cached_recommendations() -> None:
    from saleq.data.ingestion import LoadedDataset

    state = {
        PREPROCESSING_KEY: object(),
        "saleq_preprocessing_audit": [1],
        "saleq_cleaning_recommendations": [1],
        PROFILE_KEY: object(),
    }
    source = pd.DataFrame({"Sales": [1]})
    new_dataset = LoadedDataset(source, "next.csv", 10, "abc", "upload")
    replace_dataset(state, new_dataset)
    assert state[DATASET_KEY] is new_dataset
    assert PREPROCESSING_KEY not in state
    assert "saleq_preprocessing_audit" not in state
    assert "saleq_cleaning_recommendations" not in state
    assert PROFILE_KEY not in state
    assert MAPPING_KEY not in state


def test_preprocessing_workspace_app_test_runs_and_saves_prepared_session_copy() -> None:
    from streamlit.testing.v1 import AppTest

    source = pd.DataFrame({"Order ID": ["0001", "0002"], "Order Date": ["2025-01-01", "2025-01-02"], "Quantity": [1, 2], "UnitPrice": [3.0, 5.0]})
    snapshot = source.copy(deep=True)
    dataset = LoadedDataset(source, "tiny.csv", 100, "abc", "upload")
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py", default_timeout=60)
    app.session_state[DATASET_KEY] = dataset
    app.session_state[MAPPING_KEY] = {"order_id": "Order ID", "order_date": "Order Date", "quantity": "Quantity", "unit_price": "UnitPrice"}
    app.run()
    app.radio[0].set_value("Dataset & Preprocessing").run()
    financial_confirmation = next(item for item in app.checkbox if item.label.startswith("I confirm mapped money values"))
    financial_confirmation.set_value(True)
    submit = next(item for item in app.button if item.label == "Apply accepted actions and prepare fields")
    submit.click().run()
    assert not app.exception
    assert PREPROCESSING_KEY in app.session_state
    assert app.session_state[PREPROCESSING_KEY].frame.loc[0, "sq_line_amount"] == 3.0
    pd.testing.assert_frame_equal(source, snapshot)
