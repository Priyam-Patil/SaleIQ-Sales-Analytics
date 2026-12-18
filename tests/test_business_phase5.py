"""Hand-checked commercial analytics and integration checks."""
import numpy as np
import pandas as pd
import pytest
from pathlib import Path
from streamlit.testing.v1 import AppTest
from saleq.analytics.business import aggregate, ledger, pareto, compare, select_dimensions, date_slice
from saleq.analytics.customers import customer_table, cohorts
from saleq.analytics.temporal import trend, anomalies, forecast, forecast_history
from saleq.data.ingestion import LoadedDataset
from saleq.data.preprocessing import PreprocessingSettings,run_preprocessing
from saleq.data.session import DATASET_KEY,MAPPING_KEY,PREPROCESSING_KEY,DERIVED_KEY,clear_preprocessing
from saleq.ui.business_page import PAGES


@pytest.fixture
def prepared():
    raw=pd.DataFrame(dict(Invoice=["1","1","2","C3","4","5"],Customer=["A","A","B","B","B",None],
        Date=pd.to_datetime(["2024-01-01","2024-01-02","2024-02-01","2024-02-02","2024-02-03","2024-03-31"]),
        Qty=[2,1,3,-2,-1,1],Price=[10,20,5,10,5,10],Profit=[5,-2,3,0,-1,2],
        Product=["X","Y","X","Y","X","Y"],Region=["East","East","West","West","West","East"],Discount=[1,0,0,0,0,0]))
    mapping=dict(order_id="Invoice",customer_id="Customer",order_date="Date",quantity="Qty",unit_price="Price",profit="Profit",category="Product",region="Region",discount="Discount")
    settings=PreprocessingSettings(confirm_financial_semantics=True,negative_quantity_semantics="return",discount_semantics="amount",cancellation_prefix_confirmed=True)
    return raw,mapping,run_preprocessing(raw,mapping,settings)


def test_sales_and_profit(prepared):
    raw,m,r=prepared
    data=ledger(r,m,raw.columns)
    row=aggregate(data).iloc[0]
    assert (row.records,row.orders,row.purchasing_orders,row.units_sold,row.units_returned)==(6,5,3,7,1)
    assert (row.gross_sales,row.revenue,row.net_sales,row.discount_amount)==(65,60,59,1)
    assert row.average_order_value==pytest.approx(64/3)
    assert row.average_selling_price==pytest.approx(64/7)
    assert row.margin_pct==pytest.approx(100*8/64)
    assert row.revenue_per_customer==pytest.approx(49/2)
    assert row.return_record_pct==pytest.approx(100/6)
    assert row.cancelled_record_pct==pytest.approx(100/6)


def test_filters_dimensions_and_currency(prepared):
    raw,m,r=prepared
    data=ledger(r,m)
    assert aggregate(data,"region").net_sales.to_dict()=={"East":49,"West":10}
    assert aggregate(data,"category").net_sales.sum()==59
    selected=select_dimensions(data,{"region":["East"]})
    assert aggregate(date_slice(selected,("2024-01-01","2024-01-31"))).iloc[0].net_sales==39
    data["currency"]=["USD","USD","GBP","GBP","GBP","USD"]
    assert "net_sales" not in aggregate(data)
    assert "net_sales" not in compare(data,("2024-02-01","2024-02-29"),"Month")[2].index
    assert aggregate(select_dimensions(data,{"currency":["USD"]})).iloc[0].net_sales==49


def test_semantics_missing_and_zero(prepared):
    raw,m,_=prepared
    ambiguous=ledger(run_preprocessing(raw,m,PreprocessingSettings()),m)
    assert "net_sales" not in aggregate(ambiguous)
    data=ledger(prepared[2],m)
    data.loc[0,"net_sales"]=np.nan
    assert pd.isna(aggregate(data).iloc[0].net_sales)
    assert aggregate(data.iloc[:0]).empty
    assert aggregate(pd.DataFrame({"order_id":["01","01"]})).iloc[0].orders==1
    with pytest.raises(ValueError): ledger(prepared[2],m,["sq_revenue"])


def test_periods(prepared):
    data=ledger(prepared[2],prepared[1])
    cur,prior,metrics,_=compare(data,("2024-02-01","2024-02-29"),"Month")
    assert prior[0]==pd.Timestamp("2024-01-01") and metrics.loc["net_sales","change"]==-29
    assert pd.isna(metrics.loc["net_sales","change_pct"])
    assert compare(data,("2024-02-01","2024-02-10"),"Month")[2].change_pct.isna().all()
    assert compare(data,("2024-01-01","2024-01-31"),"Year")[2].empty
    assert compare(data,("2024-02-01","2024-02-29"),"Custom",("2024-01-01","2024-01-07"))[2].change_pct.isna().all()


def test_abc_ties_and_exclusions():
    result=pareto(pd.Series([60,20,20,0,-5,np.nan],index=list("abcdef")),.6,.9)
    assert result["class"].tolist()==["A","B","B","Excluded","Excluded","Excluded"]
    assert result.cumulative_pct.iloc[:3].tolist()==[60,100,100]
    with pytest.raises(ValueError): pareto(pd.Series([1]),.9,.8)


def test_customers_and_retention(prepared):
    data=ledger(prepared[2],prepared[1])
    buyers=customer_table(data,data,"2024-03-31")
    assert buyers.loc["A","frequency"]==1 and buyers.loc["B","monetary"]==10
    assert "segment" not in buyers
    extra=data.iloc[[0]].copy()
    extra["order_date"]=pd.Timestamp("2024-02-15")
    extra["order_id"]="6"
    history=pd.concat([data,extra],ignore_index=True)
    grids,sizes=cohorts(history,history,("2024-01-01","2024-03-15"))
    jan=pd.Period("2024-01",freq="M")
    assert sizes[jan]==1 and grids["Retention %"].loc[jan,1]==100
    assert grids["Revenue retention %"].loc[jan,1]==pytest.approx(19/39*100)
    assert pd.isna(grids["Retention %"].loc[jan,2])


def test_rfm_tied_scores():
    data=pd.DataFrame({"customer_id":list("AABBCCDDEE"),"order_date":pd.date_range("2025-01-01",periods=10),
        "transaction_status":["Completed"]*10,"order_id":range(10),"net_sales":[10]*10})
    rfm=customer_table(data,data,"2025-01-10")
    assert set(rfm.F)=={3} and set(rfm.M)=={3} and rfm.loc["E","R"]==5
    assert rfm.loc["E","recency_days"]==0
    with pytest.raises(ValueError): customer_table(data,data,"2024-12-31")


def test_trends_and_anomalies(prepared):
    data=ledger(prepared[2],prepared[1])
    monthly=trend(data,"Monthly")
    assert monthly.net_sales.tolist()==[39,10,10]
    result=anomalies(pd.Series([3]*8+[12]))
    assert result.iloc[0].to_dict()=={"actual":12,"expected_low":3,"expected_high":3,"severity":"Extreme"}


def test_forecast_validation():
    index=pd.period_range("2020-01",periods=25,freq="M")
    series=pd.Series([2]*20+[8]*5,index=index)
    future,scores,method,split=forecast(series,3)
    assert split==index[20] and scores.loc["Last value","MAE"]==6 and scores.loc["Four-period mean","RMSE"]==6
    assert method=="Last value" and future.tolist()==[8,8,8]
    assert future.index[0]==index[-1]+1
    with pytest.raises(ValueError): forecast(series.drop(index[4]))
    with pytest.raises(ValueError): forecast(series.iloc[:5])
    series.iloc[2]=np.nan
    assert forecast_history(series,("2020-01-01","2022-01-12")).index[0]==index[3]


def test_workspace_and_session(prepared):
    raw,m,r=prepared
    at=AppTest.from_file(Path(__file__).resolve().parents[1]/"app.py",default_timeout=90)
    at.session_state[DATASET_KEY]=LoadedDataset(raw,"tiny.csv",100,"abc","upload")
    at.session_state[MAPPING_KEY]=m
    at.session_state[PREPROCESSING_KEY]=r
    at.run()
    for page in PAGES:
        at.sidebar.radio[0].set_value(page).run()
        assert not at.exception, page
    a={DERIVED_KEY:{"business_ledger":1},"business_filter_region":["East"]}
    b={DERIVED_KEY:{"business_ledger":2}}
    clear_preprocessing(a)
    assert DERIVED_KEY not in a and "business_filter_region" not in a and b[DERIVED_KEY]["business_ledger"]==2

def test_unmatched_filter_is_empty():
    from saleq.analytics.business import select_dimensions
    data = pd.DataFrame({"product_id":["A","B"]})
    assert select_dimensions(data, {"product_id":[]}).empty
    assert select_dimensions(data, {"product_id":["unknown"]}).empty


def test_custom_c_prefix_requires_explicit_confirmation():
    data = pd.DataFrame({"Order":["CO-101","C-2"],"Amount":[10.,20.]})
    mapping = {"order_id":"Order","revenue":"Amount"}
    normal = run_preprocessing(data,mapping,PreprocessingSettings(confirm_financial_semantics=True))
    confirmed = run_preprocessing(data,mapping,PreprocessingSettings(confirm_financial_semantics=True,cancellation_prefix_confirmed=True))
    assert normal.frame.sq_transaction_status.tolist() == ["Completed","Completed"]
    assert confirmed.frame.sq_transaction_status.tolist() == ["Cancelled","Cancelled"]


def test_sparse_period_percentage_is_withheld():
    data = pd.DataFrame({"order_date":pd.to_datetime(["2024-01-01","2024-01-31","2024-02-23","2024-02-29"]),
                         "net_sales":[5.,5.,10.,10.], "transaction_status":["Completed"]*4})
    _,_,result,note = compare(data,("2024-02-01","2024-02-29"),"Month")
    assert result.loc["net_sales","change"] == 10
    assert pd.isna(result.loc["net_sales","change_pct"])
    assert "withheld" in note

def test_independent_forecast_and_privacy_mask():
    from saleq.ui.business_page import mask_customer
    index = pd.period_range("2020-01", periods=36, freq="M")
    future, scores, method, split = forecast(pd.Series(range(36), index=index), 2)
    assert scores.attrs["independent_model"] == method
    assert scores.attrs["independent_mae"] >= 0
    assert mask_customer("customer-123") != "customer-123"
    assert mask_customer("customer-123") == mask_customer("customer-123")
