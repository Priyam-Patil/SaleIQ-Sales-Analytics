"""Five business workspaces sharing one prepared dataset and filter context."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import hashlib
import secrets

from saleq.analytics.business import (DATE, STATUS, MONEY, aggregate, compare, date_slice,
                                      ledger, money_allowed, pareto, select_dimensions)
from saleq.analytics.customers import cohorts, customer_table
from saleq.analytics.temporal import FREQUENCIES, anomalies, forecast, forecast_history, trend
from saleq.data.session import FILTERS_KEY, MAPPING_KEY, session_dataset
from saleq.ui.eda_page import guidance, plot, prepared_context

PAGES = ("Sales and Revenue","Products and Categories","Customers and Retention",
         "Regional and Channel Performance","Trends and Profitability")
FILTERS = ("currency","product_id","product_name","category","subcategory","customer_id","customer_segment",
           "country","region","state","city","sales_channel","payment_method",STATUS)


def label(name):
    return str(name).replace("_"," ").capitalize()


def mask_customer(value):
    salt = st.session_state.setdefault("business_privacy_salt", secrets.token_hex(16))
    digest = hashlib.sha256((salt + str(value)).encode("utf-8")).hexdigest()[:10]
    return "Customer " + digest


def table(frame, name):
    if frame.empty:
        st.info("No eligible observations in this selection.")
        return
    pages = (len(frame)+99)//100
    page_key = "business_page_" + name
    if page_key in st.session_state and st.session_state[page_key] > pages:
        st.session_state[page_key] = 1
    page = st.number_input("Table page",1,pages,1,key="business_page_"+name) if pages>1 else 1
    visible = frame.iloc[(page-1)*100:page*100].copy()
    if visible.index.name == "customer_id":
        visible.index = pd.Index([mask_customer(value) for value in visible.index], name="Customer")
    if "customer_id" in visible.columns:
        visible["customer_id"] = visible["customer_id"].map(lambda value: mask_customer(value) if pd.notna(value) else value)
    st.dataframe(visible.rename(columns=label),width="stretch")
    if pages>1:
        st.caption(f"{len(frame):,} rows · 100 per page")


def bars(series,title,key):
    if series.empty:
        return
    fig=go.Figure(go.Bar(x=series.to_numpy(),y=series.index.astype(str),orientation="h",marker_color="#5554bf"))
    fig.update_layout(title=title,xaxis_title=label(series.name or "Records"),yaxis={"type":"category","autorange":"reversed"},height=390)
    plot(fig,key)


def context(result,cache):
    if "business_ledger" not in cache:
        cache["business_ledger"]=ledger(result,st.session_state[MAPPING_KEY],session_dataset(st.session_state).frame.columns)
    base=cache["business_ledger"]
    saved=st.session_state.setdefault(FILTERS_KEY,{})
    def widget_key(name):
        key="business_filter_"+name
        if key not in st.session_state and name in saved:
            st.session_state[key]=saved[name]
        return key
    selections={}
    bounds=None
    with st.expander("Global business filters"):
        if st.button("Reset business filters"):
            st.session_state.pop(FILTERS_KEY,None)
            for key in list(st.session_state):
                if key.startswith("business_filter_"):
                    del st.session_state[key]
            st.rerun()
        for col in FILTERS:
            if col not in base:
                continue
            opts=cache.setdefault("business_options",{})
            if col not in opts:
                opts[col]=base[col].dropna().astype(str).value_counts().head(250).index.tolist()
            option_values = opts[col]
            if col == "customer_id":
                aliases = {mask_customer(value): value for value in option_values}
                option_values = list(aliases)
            chosen=st.multiselect(label(col),option_values,key=widget_key(col),accept_new_options=col != "customer_id",
                                            help="Common values shown. Enter an exact value to select any other identifier or label.")
            saved[col]=chosen
            selections[col]=[aliases[value] for value in chosen] if col == "customer_id" else chosen
        if DATE in base and base[DATE].notna().any():
            first,last=base[DATE].min().date(),base[DATE].max().date()
            use_dates=st.checkbox("Limit records by date",key=widget_key("limit"))
            saved["limit"]=use_dates
            if use_dates:
                dates=st.date_input("Inclusive dates",(first,last),min_value=first,max_value=last,key=widget_key("dates"))
                saved["dates"]=dates
                if len(dates)!=2:
                    st.info("Choose an end date to apply this range.")
                    empty = base.iloc[:0]
                    return base, empty, None, cache.setdefault("business_tables", {})
                bounds=dates
        confirmed=True
        if any(c in base for c in ("cost","profit","gross_profit","net_profit")):
            confirmed=st.checkbox("Cost and profit fields are line totals in the sales currency",key=widget_key("totals"))
            saved["totals"]=confirmed
    signature=(tuple((c,tuple(v)) for c,v in selections.items() if v),bounds,confirmed)
    if cache.get("business_signature")!=signature:
        # Selector labels are text; match their original typed values.
        typed={c:base.loc[base[c].astype("string").isin(v),c].unique() for c,v in selections.items() if v}
        history=select_dimensions(base,{c:list(v) for c,v in typed.items()})
        if not money_allowed(history):
            history=history.drop(columns=list(MONEY),errors="ignore")
        if not confirmed:
            history=history.drop(columns=["cost","profit","gross_profit","net_profit"],errors="ignore")
        cache["business_context"]=(history,date_slice(history,bounds))
        cache["business_signature"]=signature
        cache["business_tables"]={}
    history,current=cache["business_context"]
    active=[f"{label(c)} = {', '.join(mask_customer(x) for x in v[:4]) if c == 'customer_id' else ', '.join(v[:4])}" for c,v in selections.items() if v]
    if bounds:
        active.append(f"{bounds[0]} — {bounds[1]}")
    st.caption(" · ".join([f"{len(current):,} prepared records",*active]) if active else f"All {len(current):,} prepared records")
    if not money_allowed(history):
        st.info("Select one known currency to enable monetary analysis.")
    elif "revenue" in history:
        unit=history.currency.iloc[0] if "currency" in history and len(history) else "confirmed source units (currency unspecified)"
        st.caption(f"Monetary amounts in {unit}.")
    if not bounds and DATE in history and history[DATE].notna().any():
        bounds=(history[DATE].min().normalize(),history[DATE].max().normalize())
    return history,current,bounds,cache["business_tables"]


def comparison(history,bounds,dimension=None):
    if not bounds or DATE not in history:
        st.info("A confirmed transaction date is required for period comparisons.")
        return
    mode=st.selectbox("Comparison period",["Previous equivalent","Month","Quarter","Year","Custom"])
    custom=None
    if mode=="Custom":
        custom=st.date_input("Earlier date range",value=tuple(pd.Timestamp(d).date() for d in bounds))
        if len(custom)!=2:
            return
    confirmed = st.checkbox("I confirm both periods contain complete transaction data", help="Confirm this from source records, including days with no transactions.")
    cur,prior,metrics,note=compare(history,bounds,mode,custom,coverage_confirmed=confirmed)
    st.caption(f"{cur[0]:%Y-%m-%d} – {cur[1]:%Y-%m-%d} versus {prior[0]:%Y-%m-%d} – {prior[1]:%Y-%m-%d}. {note}")
    if metrics.empty:
        return
    if dimension and "net_sales" in history:
        left,right=(aggregate(date_slice(history,p),dimension) for p in (cur,prior))
        if "net_sales" not in left or "net_sales" not in right:
            return
        metrics=pd.concat([left.net_sales.rename("current"),right.net_sales.rename("previous")],axis=1)
        metrics["change"]=metrics.current-metrics.previous
        metrics["change_pct"]=100*metrics.change/metrics.previous.where(metrics.previous>0) if note.startswith("Within") else np.nan
    if dimension is None and "net_sales" in metrics.index:
        row=metrics.loc["net_sales"]
        if pd.notna(row.current):
            st.metric("Net sales in comparison period of interest", f"{row.current:,.2f}", delta=f"{row.change_pct:+.1f}%" if pd.notna(row.change_pct) else None)
    table(metrics,"comparison")


def sales_page(data,history,bounds,cache):
    if "total" not in cache:
        cache["total"]=aggregate(data)
    totals=cache["total"].iloc[0]
    keys=[c for c in ("net_sales","purchasing_orders","units_sold","average_order_value","customers","records") if c in totals][:4]
    for col,key in zip(st.columns(len(keys)),keys):
        value=totals[key]
        col.metric(label(key),f"{value:,.2f}" if pd.notna(value) else "Unavailable")
    st.caption("Purchasing orders use distinct completed order IDs. Gross sales use completed amounts; net sales subtract confirmed discounts and returns. Profit and cost use confirmed completed-line amounts. Margin divides aggregate profit by completed net sales. Rates count records.")
    for field in MONEY:
        if field in data:
            missing = int(data[field].isna().sum())
            if missing:
                st.warning(f"{label(field)} is missing for {missing:,} of {len(data):,} records. Its total is withheld until all values are available.")
    table(totals.rename("Value").to_frame(),"metrics")
    st.subheader("Period comparison")
    comparison(history,bounds)


def concentration(grouped):
    if "net_sales" not in grouped:
        st.info("Pareto and ABC need confirmed net sales in one currency.")
        return
    a,b=st.slider("ABC boundaries (% of positive net sales)",1,99,(80,95))
    if a>=b:
        st.info("Select two distinct boundaries.")
        return
    abc=pareto(grouped.net_sales,a/100,b/100)
    eligible=abc[abc["class"]!="Excluded"]
    if eligible.empty:
        st.info("No positive net sales in this selection.")
        return
    top=eligible.head(30)
    fig=go.Figure(go.Bar(x=top.index.astype(str),y=top.net_sales,name="Net sales"))
    fig.add_scatter(x=top.index.astype(str),y=top.cumulative_pct,yaxis="y2",name="Cumulative %")
    fig.update_layout(title="Revenue concentration · first 30 contributors",xaxis_type="category",yaxis_title="Net sales",
                      yaxis2={"overlaying":"y","side":"right","range":[0,101],"title":"Cumulative %"})
    plot(fig,"business_pareto")
    st.caption(f"Class A contains {(abc['class']=='A').sum():,} contributors and {abc.loc[abc['class']=='A','share_pct'].sum():.1f}% of positive sales. Equal values share a class; nonpositive and unknown amounts are excluded.")
    table(abc,"abc")


def rankings(data,dimensions,cache):
    options=[c for c in dimensions if c in data]
    if not options:
        st.info("This view needs a mapped dimension such as "+label(dimensions[0])+".")
        return None,None
    dim=st.selectbox("Group records by",options,format_func=label)
    if dim not in cache:
        cache[dim]=aggregate(data,dim)
    grouped=cache[dim]
    if grouped.empty:
        st.info("No identified groups in this selection.")
        return dim,grouped
    measures=[c for c in ("net_sales","units_sold","orders","records","profit","gross_profit","net_profit","margin_pct","average_selling_price","return_record_pct") if c in grouped]
    metric=st.selectbox("Ranking measure",measures,format_func=label)
    n=st.slider("Number of ranked groups",1,50,10)
    ascending=st.checkbox("Show lowest first")
    ranked=grouped.dropna(subset=[metric]).sort_values(metric,ascending=ascending).head(n)
    chart_values = ranked[metric]
    if dim == "customer_id":
        chart_values = chart_values.rename(index=mask_customer)
    bars(chart_values,"Lowest observed groups" if ascending else "Leading groups","business_rank")
    table(ranked,"rank")
    st.caption("Rankings use identified groups. Contribution uses their combined net sales; missing group labels are excluded.")
    return dim,grouped.rename(index=mask_customer) if dim == "customer_id" else grouped


def customers_page(data,history,bounds,cache):
    if "customer_id" not in data:
        st.info("Confirm a customer identifier to analyze purchasing history.")
        return
    section=st.radio("Customer analysis",["Contribution","RFM segmentation","Monthly retention"],horizontal=True)
    st.caption("History begins with the first observed purchase under the active dimension filters. Anonymous purchases remain in sales totals.")
    if section=="Contribution":
        _,groups=rankings(data,["customer_id","customer_segment"],cache)
        if groups is not None:
            concentration(groups)
        return
    if not bounds or STATUS not in data:
        st.info("Customer history requires dated, classified purchases.")
        return
    if section=="Monthly retention":
        effective=(max(pd.Timestamp(bounds[0]),history[DATE].min().normalize()),min(pd.Timestamp(bounds[1]),history[DATE].max().normalize()))
        if "cohorts" not in cache:
            cache["cohorts"]=cohorts(data,history,effective)
        grids,sizes=cache["cohorts"]
        if not grids:
            st.info("No first-observed purchase cohorts in the selected interval.")
            return
        key=st.selectbox("Cohort measure",list(grids))
        grid=grids[key]
        plot(go.Figure(go.Heatmap(z=grid.tail(36).values,x=grid.columns,y=grid.index.astype(str)[-36:],colorscale="Viridis",hoverongaps=False)).update_layout(title=key,xaxis_title="Months since first observed purchase",yaxis_title="First purchase month"),"business_cohort")
        table(grid.assign(customers=sizes),"cohorts")
        st.caption("Blank cells indicate incomplete periods or an undefined revenue denominator. Heatmap shows the latest 36 cohorts, up to 120 months.")
        return
    reference=st.date_input("RFM reference date",value=pd.Timestamp(bounds[1]).date(),min_value=pd.Timestamp(bounds[1]).date())
    if cache.get("reference")!=reference:
        cache["rfm"]=customer_table(data,history,reference)
        cache["reference"]=reference
    rfm=cache["rfm"]
    if rfm.empty:
        st.info("No identified, dated completed purchases.")
        return
    st.write(rfm.history.value_counts().rename("Customers"))
    if "frequency" in rfm:
        freq=rfm.frequency.dropna()
        if len(freq):
            st.metric("Repeat purchase rate",f"{freq.gt(1).mean():.1%}",help="Share of identified buyers with more than one distinct completed order among buyers with complete order IDs.")
    if "monetary" in rfm:
        st.write(f"Average observed spending among buyers with known amounts: {rfm.monetary.mean():,.2f}")
    if "segment" in rfm:
        groups=rfm.groupby("segment",observed=True)
        seg=groups.size().rename("customers").to_frame()
        seg["net_sales"]=groups.monetary.sum(min_count=1).where(groups.monetary.count().eq(groups.size()))
        if seg.net_sales.notna().all() and seg.net_sales.sum()>0:
            seg["share_pct"]=100*seg.net_sales/seg.net_sales.sum()
        actions={"Champions":"Offer early access to frequent, recent high spenders.","At risk":"Review lapsed frequent buyers for re-engagement.","Inactive":"Check whether low recent activity warrants outreach.","New customers":"Support a second purchase.","Potential loyalists":"Review recent purchase interests.","Loyal customers":"Recognize repeat purchasing."}
        seg["suggested_review"]=seg.index.map(actions)
        bars(seg.customers,"Customers by RFM segment","business_segments")
        table(seg,"segments")
        table(rfm[list("RFM")].apply(pd.Series.value_counts),"scores")
    else:
        st.info("RFM scoring needs order IDs, net sales, five eligible buyers and observed repeat purchasing.")
    table(rfm.sort_values("monetary",ascending=False) if "monetary" in rfm else rfm,"buyers")


def trends_page(data,bounds):
    section=st.radio("Analysis",["Temporal patterns","Anomalies","Forecast","Profit and discounts"],horizontal=True)
    if section=="Profit and discounts":
        if not any(c in data for c in ("cost","profit","gross_profit","net_profit","discount_amount")):
            st.info("Map explicit cost, profit or discount fields and confirm their financial meaning.")
            return
        totals=aggregate(data).T
        table(totals.loc[totals.index.intersection(["cost","profit","gross_profit","net_profit","margin_pct","gross_margin_pct","net_margin_pct","discount_amount"])],"finance")
        dims=[c for c in ("product_id","product_name","category","customer_segment","region","country") if c in data]
        if dims:
            dim=st.selectbox("Financial breakdown",dims,format_func=label)
            breakdown=aggregate(data,dim)
            profits=[c for c in ("net_profit","profit","gross_profit") if c in breakdown]
            if profits and st.checkbox("Only loss-making groups"):
                breakdown=breakdown.loc[breakdown[profits[0]]<0]
            table(breakdown,"profitability")
        if "discount_amount" in data:
            lines=data.loc[data[STATUS].eq("Completed")]
            st.write("Completed-line discount amounts")
            table(lines.discount_amount.describe().to_frame(),"discount")
            for col in ("net_sales","profit","gross_profit","net_profit"):
                if col in lines:
                    pairs=lines[["discount_amount",col]].replace([np.inf,-np.inf],np.nan).dropna()
                    if len(pairs)>=3 and pairs.nunique().min()>1:
                        st.write(f"Discount amount and {label(col)}: Pearson r = {pairs.corr().iloc[0,1]:.3f} across {len(pairs):,} paired lines. This describes association only.")
        return
    if not bounds or DATE not in data:
        st.info("Map and prepare a valid transaction date to analyze time.")
        return
    freq=st.selectbox("Time interval",list(FREQUENCIES),index=1)
    if section=="Anomalies" and "product_id" in data:
        product=st.selectbox("Product series",[None,*data.product_id.value_counts().head(250).index],format_func=lambda x:"All filtered products" if x is None else str(x))
        if product is not None:
            data=data.loc[data.product_id.eq(product)]
    periods=trend(data,freq)
    if periods.empty:
        st.info("No dated records in this selection.")
        return
    metric=st.selectbox("Time series measure",list(periods),index=len(periods.columns)-1,format_func=label) if section!="Forecast" else "net_sales"
    if metric not in periods:
        st.info("Forecasting requires confirmed net sales.")
        return
    values=periods[metric]
    # Observation bounds can be narrower than the chosen global dates.
    start=max(pd.Timestamp(bounds[0]),data[DATE].min().normalize())
    end=min(pd.Timestamp(bounds[1]),data[DATE].max().normalize())
    complete=values.where((values.index.start_time>=start)&(values.index.end_time.normalize()<=end))
    display_values = values.iloc[-2000:]
    if len(values) > len(display_values):
        st.caption("Chart displays the latest 2,000 periods. Calculations use all selected records.")
    fig=go.Figure(go.Scatter(x=display_values.index.to_timestamp(),y=display_values,name=label(metric),connectgaps=False))
    fig.update_layout(title=f"{freq} {label(metric)}",xaxis_title="Period starting",yaxis_title=label(metric))
    if section=="Forecast":
        horizon=st.slider("Forecast horizon (periods)",1,12,4)
        series=forecast_history(values,(start,end))
        prediction,scores,method,split=forecast(series,horizon)
        # Only show the training history and continuation from the forecast origin.
        shown_history = series.iloc[-2000:]
        fig=go.Figure(go.Scatter(x=shown_history.index.to_timestamp(),y=shown_history,name="History"))
        fig.add_scatter(x=prediction.index.to_timestamp(),y=prediction,name=method,line={"dash":"dash"})
        fig.update_layout(title=f"{freq} net sales forecast",yaxis_title="Net sales")
        plot(fig,"business_forecast")
        table(scores,"scores_forecast")
        if "independent_mae" in scores.attrs:
            st.caption(f"Independent holdout for the model selected on an earlier window: MAE {scores.attrs['independent_mae']:.2f}, RMSE {scores.attrs['independent_rmse']:.2f}.")
        else:
            st.caption("History is too short for a separate model-selection window; these validation errors are selection estimates.")
        st.caption(f"{len(series)} consecutive complete periods through {series.index[-1]}. Fixed-origin validation starts {split}. Lowest MAE selects the model; a tie favors the last value. Predictions assume recent levels persist. No calibrated uncertainty interval is available.")
    elif section=="Anomalies":
        evidence=anomalies(complete)
        shown_evidence = evidence.iloc[-2000:]
        fig.add_scatter(x=shown_evidence.index.to_timestamp(),y=shown_evidence.actual,mode="markers",marker={"symbol":"diamond","size":10},name="Flagged")
        plot(fig,"business_anomaly")
        table(evidence.rename_axis("Period").set_axis(evidence.index.astype(str)),"anomalies")
        st.caption("Each complete period is compared with its preceding eight complete observations. Fences use 1.5 × IQR, or 3 × IQR for extreme observations. Flags warrant review.")
    else:
        window=st.slider("Rolling window (periods)",2,12,4)
        rolling = complete.rolling(window).mean().iloc[-2000:]
        fig.add_scatter(x=rolling.index.to_timestamp(),y=rolling,name=f"{window}-period mean")
        plot(fig,"business_trend")
        if complete.notna().any():
            st.write(f"Peak complete {freq.lower()} period: {complete.idxmax()} · {complete.max():,.2f}")
        st.caption("Missing calendar buckets remain blank. Boundary periods may be partial; the rolling average requires complete consecutive periods.")
        dated=data.dropna(subset=[DATE])
        has_clock=dated[DATE].dt.normalize().ne(dated[DATE]).any()
        options=["Weekday","Month of year"]+(["Hour"] if has_clock else [])
        cycle=st.selectbox("Seasonal grouping",options)
        key={"Weekday":dated[DATE].dt.day_name(),"Month of year":dated[DATE].dt.month,"Hour":dated[DATE].dt.hour}[cycle]
        seasonal=aggregate(dated.assign(season=key),"season")
        bars(seasonal[metric],f"{label(metric)} by {cycle.lower()}","business_season")
        daily=trend(dated,"Daily")[metric].dropna().tail(366)
        if len(daily):
            dates=daily.index.to_timestamp()
            grid=pd.DataFrame({"week":dates.to_period("W").start_time,"weekday":dates.day_of_week,"value":daily.values}).pivot(index="weekday",columns="week",values="value").reindex(range(7))
            plot(go.Figure(go.Heatmap(z=grid.values,x=grid.columns,y=["Mon","Tue","Wed","Thu","Fri","Sat","Sun"],colorscale="Viridis",hoverongaps=False)).update_layout(title=f"Calendar · latest 366 observed days · {label(metric)}"),"business_calendar")


def render_business(page):
    st.title(page)
    active=prepared_context()
    if active is None:
        guidance()
        return
    try:
        history,data,bounds,cache=context(*active)
        if data.empty:
            st.info("No prepared records match the global filters.")
        elif page==PAGES[0]:
            sales_page(data,history,bounds,cache)
        elif page==PAGES[1]:
            dim,groups=rankings(data,["product_id","product_name","category","subcategory"],cache)
            if groups is not None and not groups.empty:
                concentration(groups)
                st.subheader("Product and category period comparison")
                comparison(history,bounds,dim)
        elif page==PAGES[2]:
            customers_page(data,history,bounds,cache)
        elif page==PAGES[3]:
            dim,_=rankings(data,["country","region","state","city","sales_channel","payment_method"],cache)
            if dim:
                comparison(history,bounds,dim)
        else:
            trends_page(data,bounds)
    except ValueError as exc:
        st.info(str(exc))
