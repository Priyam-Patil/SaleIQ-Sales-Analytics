"""Release benchmark: full sample, report formats and two concurrent independent sessions."""
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from scripts.benchmark_preprocessing import _working_set_bytes
from saleq.data.sample import load_sample
from saleq.data.preprocessing import PreprocessingSettings, run_preprocessing
from saleq.analytics.business import ledger, aggregate
from saleq.analytics.insights import summary_tables, generate_insights
from saleq.reports.generation import Report, to_csv, to_excel, to_pdf


def session_run():
    start=time.perf_counter()
    sample=load_sample()
    loaded=time.perf_counter()
    mapping=dict(order_id="InvoiceNo",product_id="StockCode",product_name="Description",customer_id="CustomerID",quantity="Quantity",unit_price="UnitPrice",order_date="InvoiceDate",country="Country")
    result=run_preprocessing(sample.frame,mapping,PreprocessingSettings(day_first=False,confirm_financial_semantics=True,negative_quantity_semantics="return",cancellation_prefix_confirmed=True))
    prepared=time.perf_counter()
    data=ledger(result,mapping,sample.frame.columns)
    insights=generate_insights(data)
    sections=summary_tables(data)
    report=Report({"Dataset":sample.filename,"Filters":"None","Selected rows":str(len(data))},sections)
    aggregated=time.perf_counter()
    outputs={}
    for name, fn in (("CSV",to_csv),("Excel",to_excel),("PDF",to_pdf)):
        t=time.perf_counter()
        payload=fn(report)
        outputs[name]={"seconds":round(time.perf_counter()-t,3),"bytes":len(payload)}
    return {"rows":len(data),"load_seconds":round(loaded-start,3),"prepare_seconds":round(prepared-loaded,3),
            "insights_and_tables_seconds":round(aggregated-prepared,3),"insight_count":len(insights),
            "exports":outputs,"net_sales":float(aggregate(data).iloc[0].net_sales)}


def main():
    report={}
    for name,count in (("single_session",1),("two_concurrent_sessions",2)):
        stop=threading.Event()
        peak=[_working_set_bytes()]
        def monitor():
            while not stop.wait(.05):
                peak[0]=max(peak[0],_working_set_bytes())
        worker=threading.Thread(target=monitor)
        worker.start()
        start=time.perf_counter()
        try:
            with ThreadPoolExecutor(max_workers=count) as pool:
                runs=list(pool.map(lambda _:session_run(),range(count)))
        finally:
            stop.set();worker.join()
        report[name]={"seconds":round(time.perf_counter()-start,3),"peak_rss_mib":round(peak[0]/2**20,1),"runs":runs}
    Path("docs/release-benchmark.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
