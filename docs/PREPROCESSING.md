# Phase 3 — Data cleaning and preprocessing

## Operating model

SaleIQ retains the uploaded LoadedDataset.frame as the session's immutable source. Every run of run_preprocessing starts from that source with a shallow Copy-on-Write frame; selected source changes are applied only to the prepared session copy. Re-running settings never runs on the prior prepared result. Reset clears the prepared frame, audit, filters, and derived capability state.

No changes happen until the user submits **Apply accepted actions and prepare fields**. Suggestions include issue counts, affected records/cells, why the issue matters, a recommended action, and its possible impact. Accepted and rejected decisions are stored in the audit. Controls default to retaining rows and source values.

## Cleaning rules and safeguards

- **Missing values:** retain by default. Users may drop rows for a selected column or enter an explicit text fill for eligible descriptive fields. SaleIQ refuses fills for identifiers, dates, and financial fields. Rows missing CustomerID remain available for product, regional, and other non-customer work.
- **Duplicates:** only exact row duplicates across all source columns qualify. Removal is opt-in and keeps the first row. Repeated order IDs do not count as duplicates.
- **Text:** selected descriptive fields can have whitespace collapsed and trimmed; selected categories can be casefolded. Identifier columns cannot be normalized.
- **Numeric values:** mapped quantities, prices, revenue, discounts, costs, and profit are parsed into sq_* columns. Currency symbols/grouping formats are handled, European decimal separators are supported for conventional two-digit decimals, malformed values remain null in the derived field, and source values stay unchanged.
- **Dates:** mapped dates are parsed into derived date columns. If day/month order is ambiguous, Auto mode withholds parsed dates until Month-first or Day-first is selected. Invalid date text remains in the source.
- **Outliers:** 1.5 × IQR is used as a review rule. The user can retain values, clip prepared numeric fields, or exclude rows. Outliers are never removed or clipped automatically. Source numeric columns remain unchanged.
- **Negative values:** negative quantities, prices, discounts, costs, and profits are not automatically invalid. Negative profit is retained. Negative quantity/amount rows default to review; the user can explicitly classify them as returns/refunds or adjustments.

## UCI Online Retail transaction status

When the user maps InvoiceNo and explicitly chooses return semantics:

1. A cancellation flag or InvoiceNo beginning with C is classified Cancelled first.
2. Remaining negative quantity or amount rows are classified Return/refund.
3. Remaining rows, including zero-priced transactions, are classified Completed.
4. Cancelled rows do not also count as returns. CustomerID nulls remain in the prepared dataset.

The sample description identifies C-prefixed invoice identifiers as cancellations. SaleIQ does not independently declare every negative quantity a return; this behavior requires the explicit user setting. Negative profits do not affect status.

## Prepared fields and formulas

Prepared dimensions use names such as sq_order_id, sq_product_id, sq_customer_id, sq_country, and sq_currency. Source identifiers are preserved as strings when their headers identify them as IDs, so CSV/XLS(X) text IDs such as 00042 retain leading zeros.

Date fields are named sq_order_date / sq_shipping_date. A confirmed order date can produce sq_year, sq_quarter, sq_month, ISO sq_week, sq_day, sq_weekday, sq_hour, and sq_year_month.

Financial preparation is withheld unless the user confirms line-level semantics and compatible units:

- sq_line_amount = quantity × unit price only when no explicit revenue field is mapped and both inputs are mapped.
- Otherwise sq_revenue uses the explicitly mapped revenue field.
- sq_gross_sales holds positive completed row amounts when the selected revenue basis is gross-before-discount.
- sq_return_value is the absolute row amount for rows explicitly classified as returns/refunds.
- sq_cancelled_value records cancellation-coded row amounts separately.
- sq_net_sales = gross sales − return value − confirmed discount amount for gross-before-discount inputs.
- For revenue confirmed as already net of discounts, sq_net_sales uses the mapped revenue and SaleIQ does not reconstruct gross sales or subtract discounts again.
- Discount percentage scales must be explicitly selected (0–1 or 0–100); out-of-range rates remain null.
- sq_profit and sq_cost are copies of explicitly mapped fields. sq_profit_margin = profit ÷ positive net sales for completed rows; a missing cost is never inferred.
- sq_units_sold and sq_units_returned use confirmed transaction status and mapped quantity.

Money fields remain row-level with their currency label. SaleIQ does not create cross-currency totals or convert currencies in this phase. A dataset without a currency column is labeled currency-unknown. No order count is calculated; repeated line-level order IDs remain dimensions for later aggregation design.

## Quality comparison and audit

The before/after comparison uses original source columns for the quality score, so adding derived fields cannot raise the score. It displays row counts, retained/modified/excluded records, missing cells, exact duplicates, invalid mapped values, quality score, and score change. A removed row population is shown explicitly.

Each audit item records execution order, operation, affected columns, row counts before/after, affected records/cells, parameters, and reason. Audit and prepared results live in session state and clear when data/mapping/settings are replaced or reset.

## Full sample benchmark

Run the full sample with .venv/Scripts/python.exe scripts/benchmark_preprocessing.py.

The script reports ingestion and preparation wall time, baseline/peak process working set, row counts, transaction-status counts, quality comparison, and a source-column hash comparison. Results from the actual Windows run are recorded in docs/ENVIRONMENT.md.

## Current limits

Phase 3 prepares per-row fields; it does not aggregate EDA or build advanced analytics pages. It does not guess unit systems, exchange rates, discount scope, date locale, or accounting treatment. A manual choice or source documentation is required where those meanings are ambiguous. The full XLSX sample is comparatively slow to parse; profile figures and benchmark results are machine-specific, and production deployment has not been measured.

## Phase 5B analytical safeguards

- Cancellation prefixes require confirmation for custom uploads; the documented UCI sample defaults to the verified C-prefix convention. Explicit cancellation fields remain supported.
- Filter selections that resolve to no source values return no records. Date coverage is not inferred from the first and last transaction; comparison percentage changes require explicit confirmation of complete coverage and valid period bounds.
- Sales totals use completed rows and confirmed line-level amounts. Net sales subtract confirmed returns and discounts; cancellation rows remain separate. Profit/cost and aggregate margin use confirmed completed-line values, with margin based on aggregate completed net sales.
- Customer labels in business tables and selectors use session-scoped pseudonyms. RFM recency is measured from the selected reference date, frequency is distinct completed orders, and monetary value uses identified customer net sales. First observed purchase is limited to the uploaded history. Cohort cells outside full calendar periods remain blank.
- Forecasts compare last-value and four-period mean models chronologically. With at least 30 observations a separate earlier selection window fixes the model before the later evaluation window. Shorter series show selection estimates, not independent evaluation.
- Capability badges reflect mapped field evidence and remain partial until semantics and actual data readiness are reviewed on the relevant page.
