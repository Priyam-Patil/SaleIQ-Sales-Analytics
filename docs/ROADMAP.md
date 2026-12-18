# SaleIQ implementation roadmap

## Phase 1 — Planning and project foundation (complete)

- Inspect and record the development environment.
- Establish a modular application layout, virtual environment convention, dependency pins, ignore rules, README, and a minimal launch shell.
- Document dataset policy, analytical capability gates, roadmap, and foundation checks.
- Exit gate: foundation tests pass; runtime start is recorded as verified or clearly blocked by unavailable dependencies/network.

## Phase 2 — Dataset acquisition and validation (complete)

- Accept user-provided CSV and Excel uploads, including selection among multiple Excel worksheets.
- Bound uploads, spreadsheet expansion, row/column/cell counts, and workbook archives; reject invalid or malformed input with actionable errors.
- Detect CSV encoding and delimiter; validate row width and worksheet headers.
- Include the optional unchanged UCI Online Retail sample after documenting publisher, attribution, CC BY 4.0 license, checksum, fields, context, and limitations.
- Suggest schema mappings from column names, types, and observed values; show confidence, require review of ambiguous suggestions, and support manual mapping.
- Profile schema, distributions, missingness, duplicates, date coverage, transaction granularity, currency observations, invalid mapped values, and warnings without changing records.
- Explain a reproducible data-quality score and distinguish it from analytical completeness.
- Report analysis capability status and explanations from confirmed fields; do not calculate analytics or fabricate business data.
- Preserve a dataset within the current session and clear derived state on replacement/removal.
- Verify foundation and Phase 2 behavior with automated tests, Streamlit AppTest, and server checks where available.

## Phase 3 — Transparent data cleaning and preprocessing (complete)

- Add rule-based cleaning recommendations, opt-in missing/duplicate/text/outlier actions, and parsing into derived numeric/date columns.
- Confirm ambiguous date and financial semantics; distinguish completed, cancellation-coded, return/refund, adjustment, and review rows.
- Prepare explicit per-row sales fields and date dimensions; retain unknown customer transactions and mixed currency labels without combining amounts.
- Show before/after quality and record comparisons with a session audit trail and reset-to-original behavior.
- Keep optional fields optional; never infer missing revenue, profit, cost, customer, product, or geography values.
- Test with hand-checked fixtures, a valid test-only XLS fixture, the full 541,909-row UCI workbook, and measured working-set/time.

## Phase 4 — Exploratory data analysis (complete)

- Build dataset-aware summaries, distributions, missingness and outlier inspection, and dimension/time coverage.
- Explain exclusions and aggregation grain; guard against double-counting line-item versus order-level values.
- Add Chart Explorer, Data Discovery, filtered and paginated Data Explorer, and prepared dataset overview.
- Verify the lossless licensed sample snapshot and compare its profiling/preparation performance with Phase 3.

## Original Phase 5 — Sales and revenue analytics (implemented, Phase 5B review in progress)

- Enable sales totals, order counts, units, average order value, and revenue trends only when relevant mapped fields and a valid grain are available.
- Make currency and date assumptions visible; don't silently combine incompatible currencies.

## Original Phase 6 — Product and category performance (included in current Phase 5)

- Support product/category contribution, units, mix, rankings, and trend views when fields exist.
- Clearly distinguish unavailable fields from zero performance.

## Original Phase 7 — Customer analytics (included in current Phase 5)

- Support customer counts, repeat activity, cohorts/retention, and concentration only when customer identity and dates/order keys are sufficient.
- Avoid displaying personally identifying values by default.

## Original Phase 8 — Regional and temporal analysis (included in current Phase 5)

- Analyze mapped region/location fields at their actual granularity; do not geocode or imply a location hierarchy without evidence.
- Add calendar trends, seasonality, and period comparisons when valid dates and adequate coverage exist.

## Original Phase 9 — Profitability analysis (included in current Phase 5)

- Enable profit, margin, cost contribution, and related comparisons only from explicit supported columns or clearly documented, user-approved formulas.
- Keep revenue separate from profit and show formula, currency, and missing-data coverage.

## Original Phase 10 — Business insights and recommendations (implemented in current Phase 7)

- Produce traceable, dataset-specific observations with supporting metrics, comparison basis, coverage, and caveats.
- Recommendations must follow observed patterns and avoid causal claims unsupported by the data.

## Phase 11 — Interactive dashboard and responsive experience

- Build the workspace around Overview; Dataset & Preprocessing; Sales & Revenue; Products & Categories; Customers; Regions; Trends & Profitability; and Insights & Reports.
- Hide or disable unsupported analysis with a plain explanation of the missing fields.
- Develop the SaleIQ visual identity, landing page, responsive layouts, light/dark themes, accessible color and keyboard behavior, coordinated CSS, adaptive Plotly charts, and opacity-only transitions.
- Keep the footer unobtrusive: “SaleIQ — Sales Analytics.”

## Original Phase 12 — Exports and reports (aggregate reports implemented in current Phase 7)

- Export filtered/cleaned tables as CSV and Excel; create PDF summaries with ReportLab.
- Clearly label source filters, applied transformations, metric definitions, and unsupported sections.
- Avoid embedding unrequested raw personal data in reports.

## Phase 13 — Comprehensive testing and hardening

- Add unit, integration, file-format, data-quality, mapping, analytical capability, export, accessibility, and UI smoke tests.
- Cover malformed files, missing/optional columns, multiple sheets, large inputs, date ambiguity, edge cases, and privacy handling.

## Phase 14 — GitHub publishing

- Review licensing, documentation, secrets, sample data permissions, dependency lock/resolution, and repository hygiene.
- Publish only after explicit project approval; this phase does not publish anything.

## Phase 15 — Free production deployment

- Deploy to Streamlit Community Cloud from the reviewed GitHub repository.
- Pin a supported Python version and dependencies; verify cold start, upload limits, memory behavior, and user-facing errors.
- Document limitations of ephemeral local storage and free-tier resource constraints.

## Phase sequencing note

The dashboard and reports stages can proceed incrementally once the ingestion and metric contracts are stable. Testing is continuous during implementation and receives a separate hardening phase before publishing. Phase 4 adds exploratory workspaces; Phase 5 analytics are implemented and undergoing Phase 5B accuracy work.


## Current phase alignment

The original phases 5–10 were combined into the later Phase 5 advanced business analytics brief. Phase 5B accuracy corrections and the Phase 6 landing page and dashboard are implemented. Current Phase 7 adds Business Insights and aggregate CSV, Excel, and PDF reports. Visual browser verification remains pending. Phase 8 is comprehensive release testing and hardening; publishing and deployment follow separately.


## Phase 8 — Release verification

Full regression and sample performance checks, input hardening, report validations, advisory audit, independent concurrent pipeline measurement and release documentation are implemented. Browser visual acceptance and clean Linux execution remain blocked by the local environment. See RELEASE.md. Publishing and deployment require separate approval.
