"""Hand-verified Phase 4 regression fixtures."""
import pandas as pd
import numpy as np
import pytest

from saleq.analytics.eda import (explorer_schema, numeric_summary, category_distribution,
    temporal_distribution, correlations, profile_eda, discoveries, recommend_charts,
    filter_records, safe_csv, grouped_distribution)
from saleq.data.session import clear_preprocessing, DERIVED_KEY
from saleq.ui.eda_charts import chart


@pytest.fixture
def prepared():
    return pd.DataFrame({"sq_order_id": [1,2,3,4,5], "sq_quantity": [1,2,3,4,100],
        "score": [2,4,6,8,200], "sq_country": ["UK","UK","UK","FR",None],
        "sq_order_date": pd.to_datetime(["2024-01-01","2024-01-02","2024-03-01","2024-03-02",None]),
        "constant": [1]*5, "empty": [np.nan]*5})


def test_statistics_identifiers_and_outliers(prepared):
    schema = explorer_schema(prepared, {})
    assert "sq_order_id" not in schema.numeric
    stats = numeric_summary(prepared["sq_quantity"])
    assert stats["median"] == 3 and stats["q1"] == 2 and stats["q3"] == 4
    assert stats["iqr"] == 2 and stats["outliers"] == 1
    assert stats["mean"] == 22
    assert numeric_summary(prepared["empty"])["valid"] == 0
    matrix = correlations(prepared, schema.numeric)
    assert matrix.loc["sq_quantity","score"] == pytest.approx(1)
    assert "constant" not in matrix


def test_distributions_and_discovery(prepared):
    schema = explorer_schema(prepared, {})
    assert category_distribution(prepared["sq_country"]).iloc[0]["records"] == 3
    assert temporal_distribution(prepared["sq_order_date"]).tolist() == [2,2]
    findings = discoveries(prepared, schema, profile_eda(prepared,schema), correlations(prepared,schema.numeric))
    assert {"Concentration","Coverage gap","Correlation","Missingness","IQR outliers"} <= {f["Type"] for f in findings}
    assert grouped_distribution(prepared, "sq_country", "sq_quantity", "mean", 10).set_index("category").loc["UK","value"] == 2


def test_filters_csv_and_session(prepared):
    filtered = filter_records(prepared, search="uk", search_columns=("sq_country",),
                              ranges={"sq_quantity": (2,3)}, sort="sq_quantity", ascending=False)
    assert filtered["sq_order_id"].tolist() == [3,2]
    assert filter_records(prepared, categories={"sq_country":["FR"]}).shape[0] == 1
    assert filter_records(prepared,ranges={"sq_order_date":(pd.Timestamp("2024-03-01"),pd.Timestamp("2024-03-31"))}).shape[0] == 2
    payload = safe_csv(pd.DataFrame({"=header":[" =1+1","@SUM(1)"], "amount":[-5,3]})).decode("utf-8-sig")
    assert "'=header" in payload and "' =1+1" in payload and "'@SUM(1)" in payload and ",-5" in payload
    a,b = {DERIVED_KEY: {"profile":1}, "eda_filters_0_search":"private"}, {DERIVED_KEY: {"profile":2}}
    clear_preprocessing(a)
    assert DERIVED_KEY not in a and "eda_filters_0_search" not in a and DERIVED_KEY in b


def test_charts_and_currency_guard(prepared):
    prepared["sq_currency"] = ["GBP","USD","GBP","GBP","GBP"]
    prepared["sq_revenue"] = [2,3,4,5,6]
    schema = explorer_schema(prepared, {}, True)
    assert "sq_revenue" in schema.withheld
    assert recommend_charts(schema, "sq_quantity") == ("Histogram","Box plot")
    assert not recommend_charts(schema,"sq_quantity","sq_country")
    for kind, dim, measure in [("Histogram","sq_quantity",None), ("Box plot","sq_quantity",None),
                  ("Scatter","sq_quantity","score"), ("Time series","sq_order_date",None),
                  ("Horizontal bar","sq_country",None), ("Vertical bar","sq_country",None),
                  ("Treemap","sq_country",None), ("Donut","sq_country",None)]:
        fig,note = chart(prepared,kind,dim,measure)
        assert len(fig.data) == 1 and note
    assert profile_eda(prepared.iloc[:0], schema)["statistics"]["valid"].sum() == 0


def test_eda_app_navigation():
    from pathlib import Path
    from streamlit.testing.v1 import AppTest
    from saleq.data.ingestion import LoadedDataset
    from saleq.data.preprocessing import run_preprocessing, PreprocessingSettings
    from saleq.data.session import DATASET_KEY, MAPPING_KEY, PREPROCESSING_KEY
    source = pd.DataFrame({"qty":[3,5,6], "product":["A","A","B"]})
    mapping = {"quantity":"qty", "product_name":"product"}
    app = AppTest.from_file(Path(__file__).resolve().parents[1]/"app.py", default_timeout=60)
    app.session_state[DATASET_KEY] = LoadedDataset(source,"tiny.csv",10,"abc","upload")
    app.session_state[MAPPING_KEY] = mapping
    app.session_state[PREPROCESSING_KEY] = run_preprocessing(source,mapping,PreprocessingSettings())
    app.run()
    assert not app.exception
    app.sidebar.radio[0].set_value("Exploratory Analysis").run()
    assert not app.exception and app.dataframe
    app.sidebar.radio[0].set_value("Data Explorer").run()
    assert not app.exception and app.dataframe


@pytest.mark.performance
def test_optimized_sample_equivalence():
    from saleq.data.sample import ROOT, load_sample
    from saleq.data.ingestion import load_dataset
    workbook = ROOT / "UCI_Online_Retail.xlsx"
    original = load_dataset(workbook.read_bytes(), workbook.name, sheet_name="Online Retail", trusted_sample=True)
    fast = load_sample()
    pd.testing.assert_frame_equal(original.frame, fast.frame, check_exact=True)
    assert original.sha256 == fast.sha256

@pytest.mark.performance
def test_full_sample_eda_performance():
    from scripts.benchmark_preprocessing import run_benchmark
    result = run_benchmark(include_eda=True)
    assert result["processed_rows"] == 541_909
    assert result["source_unchanged"] is True
    assert 0 < result["eda_seconds"] < 300
    print("Full EDA benchmark:", result)
