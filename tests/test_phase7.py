"""Phase 7 numerical, privacy and report export checks."""
import csv
import io
from pathlib import Path

import pandas as pd
import pytest
from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

from saleq.analytics.business import ledger
from saleq.analytics.insights import generate_insights, summary_tables
from saleq.data.ingestion import LoadedDataset
from saleq.data.preprocessing import PreprocessingSettings, run_preprocessing
from saleq.data.session import DATASET_KEY, MAPPING_KEY, PREPROCESSING_KEY
from saleq.reports.generation import Report, to_csv, to_excel, to_pdf


@pytest.fixture
def prepared():
    data = pd.DataFrame({
        "id":["1","2","3","C4"],
        "date":pd.to_datetime(["2024-01-01","2024-01-05","2024-02-01","2024-02-05"]),
        "amount":[10.,30.,20.,-5.], "customer":["secret-A","secret-A",None,"secret-B"],
        "product":["=malicious","=malicious","Safe","Safe"], "region":["West","East","West","West"],
        "currency":["GBP"]*4,
    })
    mapping={"order_id":"id","order_date":"date","revenue":"amount","customer_id":"customer",
             "product_name":"product","region":"region","currency":"currency"}
    settings=PreprocessingSettings(confirm_financial_semantics=True, cancellation_prefix_confirmed=True)
    result=run_preprocessing(data,mapping,settings)
    return data,mapping,result,ledger(result,mapping,data.columns)


def test_evidence_and_filtered_aggregate(prepared):
    _,_,_,data=prepared
    observations=generate_insights(data)
    text=" ".join(o.evidence for o in observations)
    assert "60.00" in text
    assert "1 of 1" in text  # one identified buyer has two completed orders
    assert "3 of 4" in text  # selected known customers include cancellation
    assert "1 of 4" in text
    assert "secret-A" not in text and "secret-B" not in text
    tables=summary_tables(data)
    assert tables["KPIs"].set_index("Metric").loc["net_sales","Value"] == 60
    assert tables["Products"].set_index("product_name").loc["=malicious","records"]==2
    assert summary_tables(data.iloc[:1])["KPIs"].set_index("Metric").loc["net_sales","Value"]==10
    assert generate_insights(data.iloc[:0])==[]


def test_incomplete_financial_values_are_not_used_for_breakdowns(prepared):
    _,_,_,data=prepared
    data=data.copy()
    data.loc[0,"net_sales"]=float("nan")
    insights=generate_insights(data)
    assert any("missing" in x.evidence for x in insights if x.area=="Financial coverage")
    assert not any(x.area=="Revenue trend" for x in insights)
    tables=summary_tables(data)
    assert pd.isna(tables["KPIs"].set_index("Metric").loc["net_sales","Value"])
    assert "net_sales" not in tables["Products"]
    assert "net_sales" not in tables["Monthly trend"]


def test_export_roundtrip_and_spreadsheet_formula_safety(prepared):
    _,_,_,data=prepared
    report=Report({"Dataset":"=DANGEROUS", "Active filters":"region: West"},
                  {"Products":summary_tables(data)["Products"],
                   "Limitations":pd.DataFrame({"Important limitations":["Results reflect selected records."]})})
    csv_bytes=to_csv(report)
    rows=list(csv.DictReader(io.StringIO(csv_bytes.decode("utf-8-sig"))))
    assert any(row["Value"]=="'=DANGEROUS" for row in rows)
    assert any(row["Field"] == "Details" and row["Value"] == "SaleIQ — Sales Analytics" for row in rows)
    assert any(row["Value"]=="'=malicious" for row in rows)
    assert not any("secret-" in str(row) for row in rows)
    workbook=load_workbook(io.BytesIO(to_excel(report)),data_only=False)
    assert workbook.sheetnames==["Report information","Products","Limitations"]
    assert workbook["Report information"]["B2"].value=="'=DANGEROUS"
    assert workbook["Report information"]["B4"].value=="SaleIQ — Sales Analytics"
    assert workbook["Products"]["A2"].value=="'=malicious"
    assert all(cell.data_type != "f" for sheet in workbook for row in sheet for cell in row)
    assert workbook["Products"].freeze_panes=="A2"
    pdf=to_pdf(report)
    assert pdf.startswith(b"%PDF-") and b"%%EOF" in pdf[-64:]
    assert b"secret-A" not in pdf


def test_numeric_and_unsafe_headers_in_exports():
    report=Report({"Dataset":"\t=example"}, {"=unsafe":pd.DataFrame({"=formula":["+cmd","  @x",-3]})})
    workbook=load_workbook(io.BytesIO(to_excel(report)))
    sheet=workbook["=unsafe"]
    assert sheet["A1"].value=="'=formula"
    assert sheet["A2"].value=="'+cmd"
    assert sheet["A3"].value=="'  @x"
    assert sheet["A4"].value == -3


def test_insights_and_reports_use_current_session_filters(prepared):
    data,mapping,result,_=prepared
    app=AppTest.from_file(Path(__file__).resolve().parents[1]/"app.py",default_timeout=60)
    app.session_state[DATASET_KEY]=LoadedDataset(data,"orders.csv",100,"abc","upload")
    app.session_state[MAPPING_KEY]=mapping
    app.session_state[PREPROCESSING_KEY]=result
    app.run()
    app.sidebar.radio[0].set_value("Business Insights").run()
    assert not app.exception
    assert any("60.00" in x.value for x in app.get("text"))
    app.sidebar.radio[0].set_value("Report Center").run()
    assert not app.exception
    next(x for x in app.button if x.label=="Prepare report downloads").click().run()
    assert not app.exception
    assert len(app.get("download_button"))==3
    region=next(x for x in app.multiselect if x.label=="Region")
    region.set_value(["East"]).run()
    assert not app.exception
    assert not app.get("download_button")
    next(x for x in app.button if x.label=="Prepare report downloads").click().run()
    assert not app.exception and len(app.get("download_button"))==3
    app.sidebar.radio[0].set_value("Business Insights").run()
    assert any("30.00" in x.value for x in app.get("text"))
    assert not any("60.00" in x.value for x in app.get("text"))

def test_mixed_currency_and_no_customer_fields(prepared):
    _,_,_,data=prepared
    data=data.drop(columns=["customer_id"]).copy()
    data.loc[0,"currency"]="USD"
    observations=generate_insights(data)
    assert not any(item.area in {"Net sales","Customer coverage","Revenue trend"} for item in observations)
    assert "net_sales" not in summary_tables(data)["KPIs"]["Metric"].values


def test_switching_dataset_discards_cached_reports(prepared):
    from saleq.data.session import DERIVED_KEY, FILTERS_KEY, replace_dataset
    raw,_,_,_=prepared
    state={DERIVED_KEY:{"business_tables":{"report_downloads":("old", b"private")}},
           FILTERS_KEY:{"region":["West"]}}
    replace_dataset(state, LoadedDataset(raw.copy(),"replacement.csv",100,"new","upload"))
    assert DERIVED_KEY not in state and FILTERS_KEY not in state
    assert state[DATASET_KEY].filename=="replacement.csv"


def test_empty_and_formula_safe_metadata():
    report=Report({"Dataset":"\t=cmd"}, {"Limitations":pd.DataFrame({"Detail":[]})})
    workbook=load_workbook(io.BytesIO(to_excel(report)))
    assert workbook["Report information"]["B2"].value.startswith("'")
    assert to_pdf(report).startswith(b"%PDF-")
    csv_rows=list(csv.DictReader(io.StringIO(to_csv(report).decode("utf-8-sig"))))
    assert csv_rows[0]["Row"]=="1"
