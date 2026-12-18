"""Calendar aggregation and forward-only statistical models."""
import numpy as np
import pandas as pd
from saleq.analytics.business import DATE, money_allowed

FREQUENCIES = {"Daily":"D","Weekly":"W-SUN","Monthly":"M","Quarterly":"Q","Yearly":"Y"}


def trend(data, frequency):
    dated = data.dropna(subset=[DATE])
    if dated.empty:
        return pd.DataFrame()
    grouped = dated.groupby(dated[DATE].dt.to_period(FREQUENCIES[frequency]), observed=True)
    out = grouped.size().rename("records").to_frame()
    if "net_sales" in dated and money_allowed(data):
        out["net_sales"] = grouped.net_sales.sum(min_count=1).where(grouped.net_sales.count()==grouped.size())
    # Expose interior gaps as unknown, never as imputed zero sales.
    if out.index[-1].ordinal-out.index[0].ordinal>100000:
        raise ValueError("Choose a shorter interval to show this calendar frequency.")
    return out.reindex(pd.period_range(out.index[0],out.index[-1],freq=out.index.freq))


def anomalies(series, window=8):
    history = series.shift(1).rolling(window,min_periods=window)
    q1,q3 = history.quantile(.25),history.quantile(.75)
    iqr = q3-q1
    low,high = q1-1.5*iqr,q3+1.5*iqr
    mask = series.lt(low)|series.gt(high)
    out = pd.DataFrame({"actual":series,"expected_low":low,"expected_high":high}).loc[mask]
    out["severity"] = np.where((series.lt(q1-3*iqr)|series.gt(q3+3*iqr))[mask],"Extreme","Unusual")
    return out


def forecast(series, horizon=4):
    """Compare fixed-origin, recursive four-period means with a last-value baseline."""
    if not 1<=horizon<=12:
        raise ValueError("Forecast horizon must be between 1 and 12 periods.")
    if not isinstance(series.index,pd.PeriodIndex) or len(series)<20 or not series.index.equals(pd.period_range(series.index[0],periods=len(series),freq=series.index.freq)) or not np.isfinite(series.to_numpy(dtype=float)).all():
        raise ValueError("Forecasting requires at least 20 consecutive complete periods with finite net sales.")
    holdout = max(4,min(12,len(series)//5))
    train,test = series.iloc[:-holdout],series.iloc[-holdout:]
    def predict(values,n,method):
        history = list(values.iloc[-4:])
        for _ in range(n):
            history.append(history[-1] if method=="Last value" else float(np.mean(history[-4:])))
        return np.array(history[-n:])
    evaluations = []
    for name in ("Last value","Four-period mean"):
        prediction = predict(train,len(test),name)
        error = prediction-test.values
        evaluations.append({"model":name,"MAE":np.abs(error).mean(),"RMSE":np.sqrt(np.mean(error**2))})
    scores = pd.DataFrame(evaluations).set_index("model")
    method = scores.MAE.idxmin()
    if len(series) >= 30:
        # Select using an earlier validation window, then evaluate that fixed
        # choice on a separate, later holdout with no information from it.
        selection_train = train.iloc[:-holdout]
        selection_test = train.iloc[-holdout:]
        if len(selection_train) >= 4:
            selection_mae = {name: np.abs(predict(selection_train, len(selection_test), name) - selection_test.values).mean()
                             for name in ("Last value", "Four-period mean")}
            method = min(selection_mae, key=selection_mae.get)
            scores.attrs["independent_model"] = method
            scores.attrs["independent_mae"] = float(scores.loc[method, "MAE"])
            scores.attrs["independent_rmse"] = float(scores.loc[method, "RMSE"])
    future = pd.period_range(series.index[-1]+1,periods=horizon,freq=series.index.freq)
    return pd.Series(predict(series,horizon,method),index=future,name="forecast"),scores,method,test.index[0]

def forecast_history(series, bounds):
    """Use only fully covered buckets after the most recent missing observation."""
    start,end = map(pd.Timestamp,bounds)
    full = series.loc[(series.index.start_time >= start) & (series.index.end_time.normalize() <= end)]
    gaps = np.flatnonzero(~np.isfinite(full.to_numpy(dtype=float)))
    return full.iloc[gaps[-1]+1:] if len(gaps) else full
