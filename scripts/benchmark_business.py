"""Full UCI reconciliation and per-module elapsed time with sampled process RSS."""
import json
import threading
import time
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.benchmark_preprocessing import _working_set_bytes
from saleq.data.sample import load_sample
from saleq.data.preprocessing import PreprocessingSettings, run_preprocessing
from saleq.analytics.business import aggregate, ledger, pareto, compare
from saleq.analytics.customers import customer_table, cohorts
from saleq.analytics.temporal import trend, anomalies, forecast, forecast_history


def main():
    report = {}
    def measure(name,fn):
        start=time.perf_counter()
        peak=[_working_set_bytes()]
        stop=threading.Event()
        def monitor():
            while not stop.wait(.025):
                peak[0]=max(peak[0],_working_set_bytes())
        thread=threading.Thread(target=monitor)
        thread.start()
        try:
            value=fn()
        finally:
            stop.set()
            thread.join()
        report[name]={"seconds":round(time.perf_counter()-start,3),"rss_mib":round(max(peak[0],_working_set_bytes())/2**20,1)}
        return value
    sample=measure("load",load_sample)
    raw=sample.frame
    mapping=dict(order_id="InvoiceNo",product_id="StockCode",product_name="Description",customer_id="CustomerID",
                 quantity="Quantity",unit_price="UnitPrice",order_date="InvoiceDate",country="Country")
    prepared=measure("prepare",lambda:run_preprocessing(raw,mapping,PreprocessingSettings(day_first=False,negative_quantity_semantics="return",confirm_financial_semantics=True,cancellation_prefix_confirmed=True)))
    data=measure("ledger",lambda:ledger(prepared,mapping,raw.columns))
    totals=measure("sales",lambda:aggregate(data)).iloc[0]
    products=measure("products",lambda:aggregate(data,"product_id"))
    measure("ABC",lambda:pareto(products.net_sales))
    measure("regions",lambda:aggregate(data,"country"))
    bounds=(data.order_date.min().normalize(),data.order_date.max().normalize())
    measure("comparison",lambda:compare(data,(pd.Timestamp("2011-10-01"),pd.Timestamp("2011-10-31")),"Month"))
    measure("RFM",lambda:customer_table(data,data,bounds[1]))
    measure("cohorts",lambda:cohorts(data,data,bounds))
    weekly=measure("trends",lambda:trend(data,"Weekly"))
    measure("anomalies",lambda:anomalies(weekly.net_sales))
    measure("forecast",lambda:forecast(forecast_history(weekly.net_sales,bounds)))
    value=raw.Quantity*raw.UnitPrice
    cancelled=raw.InvoiceNo.str.startswith("C")
    returned=~cancelled & (raw.Quantity.lt(0)|value.lt(0))
    completed=~(returned|cancelled)
    expected={"records":len(raw),"orders":raw.InvoiceNo.nunique(),"purchasing_orders":raw.InvoiceNo[completed].nunique(),
              "gross_sales":value[completed].sum(),"net_sales":value[completed].sum()-value[returned].abs().sum(),
              "units_sold":raw.Quantity[completed].sum(),"units_returned":raw.Quantity[returned].abs().sum(),
              "customers":raw.CustomerID.nunique(),"cancelled_records":cancelled.sum(),"return_records":returned.sum()}
    for key,target in expected.items():
        np.testing.assert_allclose(totals[key],target,rtol=1e-12)
    report["reconciled"]={key:float(totals[key]) for key in expected}
    print(json.dumps(report,indent=2))
    Path("docs/phase5-benchmark.json").write_text(json.dumps(report,indent=2),encoding="utf-8")


if __name__=="__main__":
    main()
