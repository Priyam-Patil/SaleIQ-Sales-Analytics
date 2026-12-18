"""Phase 2 dataset ingestion, mapping, profiling and session safeguards."""

from __future__ import annotations

import io
import zipfile

import pandas as pd
import pytest

from saleq.analytics.capabilities import CapabilityStatus, assess_capabilities
from saleq.config import MAX_UPLOAD_BYTES
from saleq.data.ingestion import DatasetLoadError, inspect_dataset, load_dataset
from saleq.data.profiling import profile_dataset
from saleq.data.schema import detect_schema, validate_mapping
from saleq.data.session import DATASET_KEY, MAPPING_KEY, PROFILE_KEY, remove_dataset, replace_dataset


def csv_bytes(value: str, encoding: str = "utf-8") -> bytes:
    return value.encode(encoding)


def xlsx_bytes(sheets: dict[str, pd.DataFrame]) -> bytes:
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for name, frame in sheets.items():
            frame.to_excel(writer, sheet_name=name, index=False)
    return buffer.getvalue()


def test_csv_detects_delimiter_encoding_and_preserves_values() -> None:
    payload = csv_bytes("InvoiceNo;Quantity;UnitPrice\nA1;2;4.5\n", "cp1252")
    inspection = inspect_dataset(payload, "sales.csv")
    loaded = load_dataset(payload, "sales.csv")
    assert inspection.csv_delimiter == ";"
    assert loaded.csv_delimiter == ";"
    assert loaded.frame.to_dict("records") == [{"InvoiceNo": "A1", "Quantity": 2, "UnitPrice": 4.5}]
    assert loaded.frame.shape == (1, 3)


@pytest.mark.parametrize(
    ("payload", "filename", "message"),
    [
        (b"", "empty.csv", "empty"),
        (b"a,a\n1,2\n", "duplicate.csv", "duplicate"),
        (b"not an excel workbook", "bad.xlsx", "ZIP-based Excel"),
        (b"random bytes", "bad.xls", "signature"),
        (b"name\n", "empty-data.csv", "no data rows"),
        (b"a,b\n1,2,3\n", "malformed.csv", "header has 2"),
        (b"a\n1\n", "not-supported.json", "Choose a CSV"),
    ],
)
def test_invalid_file_inputs_raise_actionable_error(payload: bytes, filename: str, message: str) -> None:
    with pytest.raises(DatasetLoadError, match=message):
        load_dataset(payload, filename)


def test_custom_upload_limit_is_enforced() -> None:
    with pytest.raises(DatasetLoadError, match="20 MB"):
        inspect_dataset(b"a" * (MAX_UPLOAD_BYTES + 1), "large.csv")


def test_excel_requires_explicit_sheet_when_workbook_is_multisheet() -> None:
    payload = xlsx_bytes({"Orders": pd.DataFrame({"Order ID": ["1"]}), "Returns": pd.DataFrame({"Order ID": ["2"]})})
    inspection = inspect_dataset(payload, "book.xlsx")
    assert inspection.sheet_names == ("Orders", "Returns")
    with pytest.raises(DatasetLoadError, match="Choose a worksheet"):
        load_dataset(payload, "book.xlsx")
    assert load_dataset(payload, "book.xlsx", sheet_name="Returns").frame.iloc[0, 0] == "2"


def test_excel_duplicate_headers_are_rejected_without_silent_renaming() -> None:
    payload = xlsx_bytes({"Orders": pd.DataFrame([[1, 2]], columns=["Sales", "Sales"])})
    with pytest.raises(DatasetLoadError, match="duplicate column names"):
        load_dataset(payload, "duplicate.xlsx")


def test_xlsx_container_integrity_is_checked() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("other.txt", "not a workbook")
    with pytest.raises(DatasetLoadError, match="valid Excel workbook"):
        inspect_dataset(buffer.getvalue(), "fake.xlsx")


def test_schema_detection_uses_name_and_value_evidence_and_manual_validation() -> None:
    frame = pd.DataFrame(
        {
            "InvoiceNo": ["A-1", "A-2"],
            "InvoiceDate": ["2025-01-01", "2025-01-02"],
            "Quantity": [1, 3],
            "UnitPrice": [2.5, 4.0],
            "CustomerID": [10, 20],
            "Country": ["IN", "US"],
        }
    )
    suggestions = {item.field: item for item in detect_schema(frame)}
    assert suggestions["order_id"].column == "InvoiceNo"
    assert suggestions["order_date"].column == "InvoiceDate"
    assert suggestions["order_date"].confidence > 0.85
    generic = {item.field: item for item in detect_schema(pd.DataFrame({"date": ["2025-01-01"]}))}
    assert generic["order_date"].ambiguous is True
    assert validate_mapping(frame, {"order_id": "missing"})
    assert validate_mapping(frame, {"order_id": "InvoiceNo", "transaction_id": "InvoiceNo"})
    assert not validate_mapping(frame, {"order_id": "InvoiceNo", "quantity": "Quantity"})


def test_capabilities_are_data_dependent_and_do_not_fabricate_fields() -> None:
    frame = pd.DataFrame({"date": ["2025-01-01"], "quantity": [3], "product": ["pen"]})
    mapped = {"order_date": "date", "quantity": "quantity", "product_name": "product"}
    caps = {item.key: item for item in assess_capabilities(frame, mapped, date_coverage_days=0)}
    assert caps["revenue"].status is CapabilityStatus.UNAVAILABLE
    assert caps["products"].status is CapabilityStatus.PARTIAL
    assert caps["profitability"].status is CapabilityStatus.UNAVAILABLE
    assert caps["regional"].status is CapabilityStatus.PARTIAL
    assert "will not invent" in caps["revenue"].explanation


def test_profile_is_read_only_and_quality_components_are_documented() -> None:
    frame = pd.DataFrame({"Order ID": [1, 1, 2], "Quantity": [2, None, -1], "Date": ["2025-01-01", "bad", "2025-01-03"]})
    before = frame.copy(deep=True)
    profile = profile_dataset(frame, file_size_bytes=123, mapping={"order_id": "Order ID", "quantity": "Quantity", "order_date": "Date"})
    pd.testing.assert_frame_equal(frame, before)
    assert profile.rows == 3
    assert profile.columns == 3
    assert profile.missing_cells == 1
    assert 0 <= profile.quality_score <= 100
    assert {item.key for item in profile.quality_components} == {"completeness", "duplicates", "mapped_validity"}
    assert profile.invalid_values[0]["invalid_count"] == 1
    assert any("negative quantity" in item for item in profile.quality_warnings)


def test_session_replacement_clears_derived_state_and_sessions_are_isolated() -> None:
    first = {MAPPING_KEY: {"revenue": "Sales"}, PROFILE_KEY: object(), "saleq_derived_results": [1]}
    second: dict[str, object] = {}
    dataset = load_dataset(csv_bytes("Sales\n10\n"), "sales.csv")
    replace_dataset(first, dataset)
    assert first[DATASET_KEY] is dataset
    assert MAPPING_KEY not in first and PROFILE_KEY not in first
    assert "saleq_derived_results" not in first
    assert DATASET_KEY not in second
    remove_dataset(first)
    assert DATASET_KEY not in first


def test_streamlit_overview_and_dataset_workspace_render_without_exceptions() -> None:
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    app_path = Path(__file__).resolve().parents[1] / "app.py"
    overview = AppTest.from_file(app_path, default_timeout=30).run()
    assert not overview.exception
    assert any("Understand sales" in item.value for item in overview.markdown)
    workspace = AppTest.from_file(app_path, default_timeout=30).run()
    workspace.radio[0].set_value("Dataset & Preprocessing").run()
    assert not workspace.exception
    assert workspace.title[0].value == "Dataset & Preprocessing"
    assert [item.label for item in workspace.get("file_uploader")] == ["Upload Dataset"]
    assert "Explore Sample Dataset" in [item.label for item in workspace.button]


def test_design_system_has_light_dark_responsive_and_accessible_tokens() -> None:
    from pathlib import Path

    css = (Path(__file__).resolve().parents[1] / "assets" / "css" / "saleq.css").read_text(encoding="utf-8")
    assert "prefers-color-scheme: dark" in css
    assert "max-width: 768px" in css
    assert "focus-visible" in css
    assert "--sq-indigo" in css and "--sq-emerald" in css
    assert "scale(" not in css and "translate(" not in css
