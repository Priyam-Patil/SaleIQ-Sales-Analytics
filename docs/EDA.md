# Phase 4 — Exploratory data analysis

## Prepared dataset contract

Overview, Exploratory Analysis and Data Explorer require a session-local prepared result and confirmed mapping. The EDA schema prefers prepared fields over their mapped raw equivalents for descriptive statistics, recognizes mapped identifiers and identifier-like names, and treats calendar dimensions and identifiers as categories. Missingness and cardinality cover all prepared columns. Financial variables are withheld if financial semantics are unconfirmed or currency labels are mixed/incomplete. No conversion is inferred. An unknown but user-confirmed monetary unit is described as unspecified. Metrics count records at their existing grain; repeated order IDs are not order counts.

## Statistical methods

- Numeric statistics use finite values: valid count, mean, sample standard deviation, min/max, linear p05, Q1, median, Q3, p95, IQR, and sample skewness.
- Tukey review fences are Q1 − 1.5×IQR and Q3 + 1.5×IQR. Values outside are counted, including legitimate extremes; EDA does not alter them.
- Missingness uses null counts. Cardinality counts non-null distinct values.
- Pearson correlation uses pairwise finite values, at least three pairs, maximum 20 selected eligible variables; constants are excluded. Association is not evidence of causation.
- Category distribution uses non-null record frequencies. Temporal frequencies count records in observed day, month or year periods. Missing periods are not assigned zero sales.
- Discovery highlights ≥50% dominant categories, ≥20% nulls, ≥1 absolute skewness, ≥0.8 absolute Pearson r, Tukey fence counts, constant/empty columns, and gaps between observed calendar months. It reports actual counts, proportions, and coefficients.

## Charts and explorer

Choose a dimension and optional eligible measure. Histogram counts use 30 full-population bins. Boxes use precomputed quartiles and actual observed in-fence whiskers; individual outlier points are omitted with counts disclosed. Scatter draws at most 3,000 deterministic sampled paired records. Time charts show at most 2,000 observed periods with a disclosure. Bars show up to 30 categories; donut is suggested for at most 12 distinct categories; treemap and donut include remaining category counts. Chart PNG export uses Plotly's modebar. Aggregations include mean, median, min/max, and sum for selected prepared additive fields. Labels indicate the row-level measure. Figures follow Streamlit's chart theme and SaleIQ indigo/emerald palette.

Data Explorer provides literal case-insensitive search on chosen columns, numeric and date range filters, category selectors, sorting, and 100-record pages. Categorical filter dropdowns offer the most frequent 200 values with literal search available for uncommon values. Exports contain all filtered rows and selected columns, generated explicitly on request. Text cells and headers that could be interpreted as spreadsheet formulas are apostrophe-prefixed; ordinary signed numeric values remain numeric. No uploads are saved or shared between sessions.

## Performance

The profile and chart discovery results are calculated lazily and stored in session state. Mapping suggestions are reused for the active upload. Native numeric and datetime preparation bypasses unnecessary string parsing. Snapshot integrity is checked against a manifest; the workbook remains available for equivalence tests and fallback when the snapshot is absent. See PERFORMANCE.md for measured results.
