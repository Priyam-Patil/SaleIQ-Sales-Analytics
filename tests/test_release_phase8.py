"""Release regression scenarios beyond the earlier phase tests."""
import pandas as pd
import numpy as np
import pytest
from pathlib import Path
from streamlit.testing.v1 import AppTest
from saleq.data.preprocessing import parse_numeric, run_preprocessing, PreprocessingSettings, PreprocessingError
from saleq.data.ingestion import LoadedDataset
from saleq.data.session import DATASET_KEY, MAPPING_KEY, PREPROCESSING_KEY


def test_nonfinite_and_reserved_fields():
    for values in ([float("inf"), -float("inf"), 3], ["inf", "-inf", "3"]):
        parsed, invalid = parse_numeric(pd.Series(values))
        assert parsed.isna().tolist()==[True,True,False]
        assert invalid.tolist()==[True,True,False]
    with pytest.raises(PreprocessingError, match="reserved"):
        run_preprocessing(pd.DataFrame({"sq_revenue":[5]}), {}, PreprocessingSettings())


def test_every_business_subworkspace_and_empty_filters():
    source=pd.DataFrame({"Order":list(map(str,range(12))),"Date":pd.date_range("2024-01-01",periods=12,freq="MS"),
        "Amount":np.arange(12)+5.,"Customer":["private"+str(i%6) for i in range(12)],
        "Product":["P"+str(i%3) for i in range(12)],"Country":["GB"]*12,"Profit":[1.]*12,"Discount":[0.]*12})
    mapping=dict(order_id="Order",order_date="Date",revenue="Amount",customer_id="Customer",
                 product_name="Product",country="Country",profit="Profit",discount="Discount")
    result=run_preprocessing(source,mapping,PreprocessingSettings(confirm_financial_semantics=True,discount_semantics="amount"))
    app=AppTest.from_file(Path(__file__).resolve().parents[1]/"app.py",default_timeout=90)
    app.session_state[DATASET_KEY]=LoadedDataset(source,"release.csv",100,"test","upload")
    app.session_state[MAPPING_KEY]=mapping
    app.session_state[PREPROCESSING_KEY]=result
    app.run()
    for page,section in [("Customers and Retention","RFM segmentation"),("Customers and Retention","Monthly retention"),
                         ("Trends and Profitability","Anomalies"),("Trends and Profitability","Forecast"),
                         ("Trends and Profitability","Profit and discounts"),("Business Insights",None),("Report Center",None)]:
        app.sidebar.radio[0].set_value(page).run()
        if section:
            next(x for x in app.radio if x.label in ("Customer analysis","Analysis")).set_value(section).run()
        assert not app.exception,(page,section)
    app.sidebar.radio[0].set_value("Sales and Revenue").run()
    country=next(x for x in app.multiselect if x.label=="Country")
    country.set_value(["unmatched"]).run()
    assert not app.exception
    assert any("No prepared records" in x.value for x in app.info)

def test_public_sample_copy_on_write_isolates_sessions():
    from saleq.data.sample import load_sample
    left, right = load_sample(), load_sample()
    original = right.frame.iloc[0, 0]
    left.frame.iloc[0, 0] = "session-only-change"
    assert right.frame.iloc[0, 0] == original
    assert load_sample().frame.iloc[0, 0] == original
