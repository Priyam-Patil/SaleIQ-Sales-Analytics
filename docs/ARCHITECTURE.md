# SaleIQ architecture

## Current runtime flow

1. `app.py` presents the overview and Dataset & Preprocessing workspace. No dataset is loaded at startup.
2. `saleq.data.ingestion` validates file type, byte size, CSV structure, workbook structure, sheet choice, and safe processing dimensions before returning a `LoadedDataset`.
3. `saleq.data.schema` proposes only column-name-supported mappings, ranks them with type/value evidence, flags ambiguous suggestions, and validates user overrides.
4. The user confirms a mapping before profiling and capability status are calculated.
5. `saleq.data.profiling` reports schema, missingness, duplicates, distributions, mapped-field validity, date coverage, grain, currency observations, and warnings without mutating records.
6. `saleq.data.preprocessing` recommends explicit actions, builds a fresh prepared copy from the source, records its audit, compares quality, and prepares row-level/date dimensions only from confirmed mappings.
7. `saleq.analytics.capabilities` exposes readiness against the active prepared session dataset. `saleq.analytics.eda` provides full-population statistics, correlations, distributions, discovery rules and session-local filtering. `saleq.ui.eda_page` renders the overview, EDA, and bounded data explorer.
8. `saleq.data.session` owns per-session dataset replacement, reset, and invalidation of profile, preprocessing, filters, audit, and derived state.
9. `saleq.ui` renders Streamlit pages and injects the reusable stylesheet in `assets/css/saleq.css`.

## Package boundaries

- `src/saleq/config.py`: upload and processing limits and brand constants.
- `src/saleq/data/ingestion.py`: bounded CSV/XLSX/XLS acquisition; raw values are retained.
- `src/saleq/data/schema.py`: conservative field aliases, evidence, confidence, ambiguity, and manual validation.
- `src/saleq/data/profiling.py`: read-only quality/profile functions.
- `src/saleq/data/session.py`: lifecycle helpers for session-local data and derivatives.
- `src/saleq/data/preprocessing.py`: recommendation rules, reversible transforms, status semantics, per-row metric fields, comparison, and transformation audit.
- `src/saleq/analytics/capabilities.py`: dataset capability status registry.
- `src/saleq/analytics/eda.py`: exploratory schema, statistical functions, discovery, filtering and safe CSV export.
- `src/saleq/ui/eda_charts.py`: bounded Plotly figures.
- `src/saleq/data/sample.py`: integrity-checked licensed Parquet snapshot loader.
- `src/saleq/ui/`: workspace components and reusable styling integration.
- `src/saleq/reports/`: reserved for later CSV, Excel, and PDF export services.
- `assets/css/`: original SaleIQ theme tokens and reusable visual components.

## Dataset safety and preprocessing

Custom files are capped at 20 MiB. Processing is bounded to 750,000 rows, 200 columns, 5 million cells, and 250 MiB of expanded Excel content; Excel archives are checked for entry count and high compression ratios. Empty, malformed, unsupported, ragged, duplicate-header, damaged, and incompatible inputs produce a validation error. Multiple worksheets require an explicit choice.

The uploaded source frame stays unchanged. Preprocessing starts from a Copy-on-Write view of that source, only changes the prepared copy after explicit user selection, and resets by discarding the prepared copy. Uploads are held in the current Streamlit session; state replacement clears mapping, profile, capability, recommendation, audit, filter, and result state. Source previews show at most 25 rows. Prepared data explorer previews show 100 records per page. EDA profiles and observations are cached in the current session and invalidated on dataset/mapping/preprocessing changes. Application logs do not include source rows.

## Dataset-dependent capability policy

Field mapping alone does not create business meaning. Revenue preparation requires a mapped revenue field or mapped quantity and unit price; profitability preparation requires explicit profit or cost plus a sales measure; customer analysis requires a customer key; regional analysis requires an explicit geography field; date analysis requires a confirmed date convention. Incomplete prerequisites are shown as partially available or unavailable with explanations. Currency is not assumed. Phase 3 produces row-level fields, not aggregated dashboards.

Financial preparation requires explicit confirmation of line-level amount meaning. Discounts have a separately selected basis and scale; the pipeline does not subtract a discount twice. When the C-prefix convention is confirmed, matching invoice IDs are classified as cancellations before explicitly confirmed negative-quantity returns. Negative profits remain valid. Mixed currency amounts remain row-level with their label and are not combined.

SaleIQ must never infer missing business facts or use zero to represent an unavailable measure.

## Sample provenance

The optional sample is the unchanged UCI Online Retail workbook, licensed by UCI under CC BY 4.0. The attribution, source link, checksum, fields, context, and limitations are documented in `data/sample/README.md`. The sample is not loaded automatically. The optimized snapshot preserves original values, missing values, row order and dtypes and is verified against the workbook in the full test suite.

## Deployment boundaries

The planned target is Streamlit Community Cloud with runtime dependencies from `requirements.txt`. This local Windows environment is not proof of a production deployment. Deployment, persistent storage, external services, and credentials are not implemented.


Phase 5B: business pages consume confirmed prepared fields through the session-local ledger. Custom cancellation prefix interpretation requires explicit confirmation. Customer pseudonyms are scoped to the current Streamlit session. The prepared frame and cached business calculations are discarded on dataset or preprocessing replacement.
