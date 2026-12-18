"""Bounded Plotly rendering for SaleIQ EDA."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go

from saleq.analytics.eda import (MAX_SCATTER_POINTS, grouped_distribution, numeric_summary,
                                 numeric_values, temporal_distribution)

PALETTE = ["#6366f1", "#119b77", "#2388b5", "#b7791f", "#b85ca9", "#718096"]


def chart(frame, chart_type, dimension, measure=None, aggregation="mean", top_n=15,
          ascending=False, frequency="MS"):
    fig = go.Figure()
    note = "Calculated from all matching prepared records; missing values are excluded."
    if chart_type == "Histogram":
        values = numeric_values(frame[dimension])
        counts, edges = np.histogram(values, bins=30)
        fig.add_bar(x=(edges[:-1]+edges[1:])/2, y=counts, width=np.diff(edges),
                    name="Records", customdata=np.column_stack((edges[:-1], edges[1:])),
                    hovertemplate="%{customdata[0]:.3g}–%{customdata[1]:.3g}<br>Records: %{y}<extra></extra>")
        fig.update_layout(xaxis_title=dimension, yaxis_title="Records")
    elif chart_type == "Box plot":
        s = numeric_summary(frame[dimension])
        if s["valid"]:
            values = numeric_values(frame[dimension])
            inside = values[values.between(s["lower_fence"], s["upper_fence"])]
            fig.add_box(name=dimension, q1=[s["q1"]], median=[s["median"]], q3=[s["q3"]],
                        lowerfence=[inside.min()], upperfence=[inside.max()], boxpoints=False)
            note += f' Whiskers show observed values within 1.5×IQR; {s["outliers"]:,} outlier values omitted from drawing.'
        fig.update_layout(yaxis_title=dimension)
    elif chart_type == "Scatter":
        points = frame[[dimension, measure]].replace([np.inf, -np.inf], np.nan).dropna()
        total = len(points)
        if total > MAX_SCATTER_POINTS:
            points = points.sample(MAX_SCATTER_POINTS, random_state=42)
            note = f"Visualization-only deterministic random sample of {len(points):,} of {total:,} paired finite records."
        fig.add_scattergl(x=points[dimension], y=points[measure], mode="markers",
                          marker={"opacity": .55, "size": 5})
        fig.update_layout(xaxis_title=dimension, yaxis_title=measure)
    elif chart_type == "Time series":
        if measure is None:
            counts = temporal_distribution(frame[dimension], frequency)
        else:
            period = {"D": "D", "MS": "M", "YS": "Y"}[frequency]
            clean = frame[[dimension, measure]].dropna()
            clean = clean.loc[np.isfinite(clean[measure])]
            grouped = clean.groupby(clean[dimension].dt.to_period(period), observed=True)[measure]
            counts = (grouped.sum(min_count=1) if aggregation == "sum" else grouped.agg(aggregation)).dropna().sort_index()
            counts.index = counts.index.to_timestamp()
        if len(counts) > 2000:
            counts = counts.iloc[-2000:]
            note += " Display limited to the latest 2,000 observed periods."
        fig.add_scatter(x=counts.index, y=counts.values, mode="lines+markers", connectgaps=False)
        fig.update_layout(xaxis_title=dimension, yaxis_title=f"{aggregation} {measure}" if measure else "Records")
        note += " Observed periods only; gaps are not zero-filled."
    else:
        grouped = grouped_distribution(frame, dimension, measure, aggregation, top_n, ascending)
        labels, values = grouped["category"].astype(str), grouped["value"]
        label = f"{aggregation} {measure}" if measure else "Records"
        if chart_type == "Horizontal bar":
            fig.add_bar(y=labels, x=values, orientation="h", name=label)
            fig.update_layout(yaxis={"autorange":"reversed"}, xaxis_title=label, yaxis_title=dimension)
        elif chart_type == "Vertical bar":
            fig.add_bar(x=labels, y=values, name=label)
            fig.update_layout(xaxis_title=dimension, yaxis_title=label)
        elif chart_type in {"Treemap", "Donut"}:
            remainder = int(frame[dimension].notna().sum() - values.sum())
            if remainder > 0:
                labels = pd.concat([labels, pd.Series(["(Remaining categories)"])], ignore_index=True)
                values = pd.concat([values, pd.Series([remainder])], ignore_index=True)
            if chart_type == "Treemap":
                fig.add_treemap(labels=labels, parents=[""]*len(labels), values=values)
            else:
                fig.add_pie(labels=labels, values=values, hole=.55)
            note += " Remaining categories are combined for a complete non-null distribution."
        note += f" Up to {top_n} categories shown."
    fig.update_layout(title=f"{chart_type} · {dimension}" + (f" / {measure}" if measure else ""),
                      colorway=PALETTE, height=390, margin={"l":25,"r":25,"t":65,"b":35})
    return fig, note


def missing_chart(coverage):
    data = coverage[coverage["missing"] > 0].nlargest(20, "missing")
    fig = go.Figure(go.Bar(x=data["missing"], y=data["column"], orientation="h", marker_color=PALETTE[0]))
    fig.update_layout(title="Missing values · up to 20 fields", xaxis_title="Missing records",
                      yaxis={"autorange":"reversed"}, height=340)
    return fig


def correlation_chart(matrix):
    fig = go.Figure(go.Heatmap(z=matrix.values, x=matrix.columns, y=matrix.index, zmin=-1, zmax=1,
                               colorscale=[[0,"#087f5b"], [.5,"#e2e8f0"], [1,"#4f46e5"]],
                               colorbar={"title":"Pearson r"}, hovertemplate="%{x} / %{y}<br>r=%{z:.3f}<extra></extra>"))
    fig.update_layout(title="Pearson correlation · paired finite records", height=450)
    return fig
