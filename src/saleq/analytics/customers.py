"""Observed customer history, tie-preserving RFM and censored monthly cohorts."""
import numpy as np
import pandas as pd

from saleq.analytics.business import DATE, STATUS, money_allowed


def purchases(data):
    if not {"customer_id",DATE,STATUS}.issubset(data):
        return data.iloc[:0]
    columns = [column for column in ("customer_id", DATE, STATUS, "order_id", "net_sales") if column in data]
    return data.loc[data.customer_id.notna() & data[DATE].notna() & data[STATUS].eq("Completed"), columns]


def customer_table(current, history, reference):
    sales = purchases(current)
    if sales.empty:
        return pd.DataFrame()
    reference = pd.Timestamp(reference).normalize()
    if reference < sales[DATE].max().normalize():
        raise ValueError("Reference date must cover the latest selected purchase.")
    groups = sales.groupby("customer_id", observed=True)
    out = groups[DATE].max().rename("last_purchase").to_frame()
    out["recency_days"] = (reference-out.last_purchase.dt.normalize()).dt.days
    first = purchases(history).groupby("customer_id",observed=True)[DATE].min()
    out["first_observed"] = first.reindex(out.index)
    out["history"] = np.where(out.first_observed.eq(groups[DATE].min()),"New in selection","Returning")
    if "order_id" in sales:
        out["frequency"] = groups.order_id.nunique().where(groups.order_id.count()==groups.size())
    if "net_sales" in current and money_allowed(current):
        money = current.groupby("customer_id",observed=True).net_sales
        out["monetary"] = money.sum(min_count=1).where(money.count()==money.size()).reindex(out.index)
    if not {"frequency","monetary"}.issubset(out):
        return out
    eligible = out.dropna(subset=["frequency","monetary"])
    if len(eligible)<5 or eligible.frequency.max()<2:
        return out
    for col, role, ascending in [("recency_days","R",False),("frequency","F",True),("monetary","M",True)]:
        ranks = eligible[col].rank(method="average", ascending=ascending)
        out[role] = (1+np.floor(4*(ranks-1)/(len(ranks)-1))).astype("Int64")
    r,f,m = (out[c].fillna(0) for c in "RFM")
    out["segment"] = np.select([r.eq(0), (r>=4)&(f>=4)&(m>=4), (r<=2)&(f>=3),
                                r<=2, f>=4, (r>=4)&out.frequency.eq(1)],
                               ["Insufficient data","Champions","At risk","Inactive","Loyal customers","New customers"],
                               default="Potential loyalists")
    return out


def cohorts(current, history, bounds):
    """Retention denominators include every identified buyer in the original cohort."""
    observed = purchases(history)
    if observed.empty:
        return {}, pd.Series(dtype=int)
    first = observed.groupby("customer_id",observed=True)[DATE].min().dt.to_period("M")
    start,end = map(pd.Timestamp,bounds)
    sizes = first.value_counts().sort_index()
    period_start,period_end = start.to_period("M"),end.to_period("M")
    sizes = sizes.loc[(sizes.index>=period_start)&(sizes.index<=period_end)]
    if sizes.empty:
        return {},sizes
    current_sales = purchases(current)
    def grid(rows, revenue=False):
        activity = rows[DATE].dt.to_period("M")
        cohort = rows.customer_id.map(first)
        age = activity.astype("int64")-cohort.astype("int64")
        valid = cohort.isin(sizes.index) & activity.notna() & age.ge(0)
        groups = rows.loc[valid].groupby([cohort[valid].rename("cohort"),age[valid].rename("age")], observed=True)
        values = groups.net_sales.sum(min_count=1).where(groups.net_sales.count()==groups.size()) if revenue else groups.customer_id.nunique()
        width = min(120,period_end.ordinal-sizes.index[0].ordinal+1)
        matrix = values.unstack().reindex(index=sizes.index,columns=range(width)).astype(float)
        # Empty observed cells mean no purchase; preserve missing measured amounts.
        presence = groups.size().unstack().reindex_like(matrix)
        matrix = matrix.where(presence.notna(),0)
        for age_months in matrix:
            month = matrix.index + age_months
            complete = (month.start_time>=start) & (month.end_time.normalize()<=end)
            matrix.loc[~complete,age_months] = np.nan
        return matrix
    counts = grid(current_sales)
    result = {"Customers":counts, "Retention %":counts.div(sizes,axis=0)*100}
    if "net_sales" in current and money_allowed(current):
        revenues = grid(current[[DATE,"customer_id","net_sales"]].dropna(subset=[DATE,"customer_id"]),True)
        result["Revenue retention %"] = revenues.div(revenues[0].where(revenues[0]>0),axis=0)*100
    return result,sizes
