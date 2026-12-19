"""Phase 6 dashboard and Phase 5B safeguards."""
from pathlib import Path
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest
from saleq.analytics.business import compare
from saleq.analytics.capabilities import assess_prepared_capabilities
from saleq.data.ingestion import LoadedDataset
from saleq.data.preprocessing import PreprocessingSettings, run_preprocessing
from saleq.data.session import DATASET_KEY, MAPPING_KEY, PREPROCESSING_KEY


def fixture_data():
    frame = pd.DataFrame({"id":["1","2","3","4"],"date":pd.to_datetime(["2024-01-01","2024-01-31","2024-02-01","2024-02-29"]),
                          "amount":[10.,10.,20.,20.], "buyer":["private-a","private-a","private-b",None],
                          "product":["A","A","B","B"], "currency":["USD"]*4})
    mapping = {"order_id":"id","order_date":"date","revenue":"amount","customer_id":"buyer","product_name":"product","currency":"currency"}
    result = run_preprocessing(frame,mapping,PreprocessingSettings(confirm_financial_semantics=True))
    return frame,mapping,result


def test_growth_requires_confirmed_complete_periods():
    frame,mapping,result=fixture_data()
    from saleq.analytics.business import ledger
    history=ledger(result,mapping)
    args=(history,("2024-02-01","2024-02-29"),"Month")
    assert pd.isna(compare(*args)[2].loc["net_sales","change_pct"])
    assert compare(*args,coverage_confirmed=True)[2].loc["net_sales","change_pct"]==pytest.approx(100)
    assert pd.isna(compare(history,("2024-02-01","2024-02-10"),"Month",coverage_confirmed=True)[2].loc["net_sales","change_pct"])


def test_prepared_capabilities_respect_currency_and_coverage():
    frame,mapping,result=fixture_data()
    assert {x.key:x.status.value for x in assess_prepared_capabilities(result,mapping)}["revenue"]=="Available"
    frame.loc[1,"currency"]="EUR"
    result=run_preprocessing(frame,mapping,PreprocessingSettings(confirm_financial_semantics=True))
    assert {x.key:x.status.value for x in assess_prepared_capabilities(result,mapping)}["revenue"]!="Available"
    frame.loc[1,"currency"]="USD"
    frame.loc[1,"amount"]=None
    result=run_preprocessing(frame,mapping,PreprocessingSettings(confirm_financial_semantics=True))
    assert {x.key:x.status.value for x in assess_prepared_capabilities(result,mapping)}["revenue"]!="Available"


def test_landing_actions_and_dashboard_filter_privacy():
    frame,mapping,result=fixture_data()
    app=AppTest.from_file(Path(__file__).resolve().parents[1]/"app.py",default_timeout=60).run()
    assert not app.exception
    assert {x.label for x in app.button} >= {"Upload Dataset","Explore Sample Dataset"}
    with pytest.raises(KeyError):
        _ = app.session_state[DATASET_KEY]
    app.session_state[DATASET_KEY]=LoadedDataset(frame,"test.csv",100,"abc","upload")
    app.session_state[MAPPING_KEY]=mapping
    app.session_state[PREPROCESSING_KEY]=result
    app.run()
    assert not app.exception
    assert any(x.label=="Net sales" and x.value=="60.00" for x in app.metric)
    customer_filter=next(x for x in app.multiselect if x.label=="Customer id")
    assert all("private-" not in x for x in customer_filter.options)
    customer_filter.set_value([customer_filter.options[0]]).run()
    assert not app.exception
    assert any(x.label=="Net sales" and x.value in {"20.00","40.00"} for x in app.metric)
    assert "private-" not in " ".join(x.value for x in app.caption)


def test_upload_button_opens_dataset_workspace():
    app = AppTest.from_file(Path(__file__).resolve().parents[1]/"app.py", default_timeout=60).run()
    next(button for button in app.button if button.label == "Upload Dataset").click().run()
    assert not app.exception
    assert any(title.value == "Dataset & Preprocessing" for title in app.title)


def test_feature_guide_navigation_redirects_to_dataset_setup_when_empty():
    app = AppTest.from_file(Path(__file__).resolve().parents[1]/"app.py", default_timeout=60).run()
    next(button for button in app.button if button.label == "Explore All Features").click().run()
    assert not app.exception
    assert any(title.value == "Explore all features" for title in app.title)
    next(button for button in app.button if button.label == "Open Sales and Revenue").click().run()
    assert not app.exception
    assert any(title.value == "Dataset & Preprocessing" for title in app.title)
    assert any("This workspace needs a dataset" in element.value for element in app.info)


def test_saleiq_monogram_footer_and_favicon_are_consistent():
    project = Path(__file__).resolve().parents[1]
    app = AppTest.from_file(project / "app.py", default_timeout=60).run()
    assert not app.exception
    rendered = "\n".join(element.value for element in app.markdown)
    assert "SIQ" in rendered
    assert "SaleIQ — Sales Analytics" in rendered
    assert rendered.count("SaleIQ — Sales Analytics") == 1
    assert "SaleQ" not in rendered
    assert (project / "assets/images/saleiq-mark.png").is_file()
    styles = (project / "assets/css/saleq.css").read_text(encoding="utf-8")
    assert '[data-testid="stBaseButton-header"]:has([data-testid="stToolbarActionButtonLabel"])' in styles
    assert '[data-testid="stBaseButton-header"][aria-label="favorite"]' in styles
    assert '[data-testid="stBaseButton-header"][aria-label="edit"]' in styles
    assert '[data-testid="stBaseButton-header"][aria-label="source"]' in styles
    assert "[data-testid=\"stMainMenuButton\"]" not in styles
    assert '[data-testid="stMainBlockContainer"]' in styles
    assert "min-height: 100dvh" in styles
    assert ":has(.sq-footer)" in styles
    assert "margin-top: auto" in styles
    assert ".sq-feature h3" in styles
    assert "font-size: clamp(1.18rem, 1.55vw, 1.35rem)" in styles
    assert ".st-key-saleiq_landing_page .sq-landing" in styles
    assert "stHeaderActionElements" in styles


def test_business_page_does_not_stop_before_shared_footer_renders():
    from saleq.ui import business_page

    assert "st.stop(" not in open(business_page.__file__, encoding="utf-8").read()


def test_all_empty_state_workspace_routes_render():
    from saleq.ui.business_page import PAGES as BUSINESS_PAGES
    from saleq.ui.reports_page import PAGES as REPORT_PAGES

    project = Path(__file__).resolve().parents[1]
    app = AppTest.from_file(project / "app.py", default_timeout=60).run()
    pages = ("Overview", "Feature Guide", "Dataset & Preprocessing", "Exploratory Analysis", "Data Explorer", *BUSINESS_PAGES, *REPORT_PAGES)
    for page in pages:
        app.session_state["saleq_nav"] = page
        app.run()
        assert not app.exception, f"Workspace failed to render: {page}"
