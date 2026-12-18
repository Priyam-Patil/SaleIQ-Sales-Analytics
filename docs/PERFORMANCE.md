# Phase 4 — Performance verification

## Measurement method and comparison

Windows, existing dedicated Python 3.14.11 environment, full 541,909-row UCI sample. The same benchmark function measures elapsed ingestion, preprocessing, source hash verification, and sampled process working set (50 ms interval). Phase 4 adds an optional full EDA profile, correlations and automated discoveries. Peak working set measures the process and can differ with the test runner and operating-system memory conditions.

| Metric | Phase 3 full-suite benchmark | Phase 4 full-suite preprocessing benchmark |
|---|---:|---:|
| Ingestion | 69.72 s | 2.20 s |
| Preprocessing | 25.45 s | 6.34 s |
| Total before EDA | 96.20 s | 9.47 s |
| Peak process RSS | 653.4 MiB | 577.1 MiB |
| Baseline process RSS | 168.2 MiB | 319.5 MiB |

The independent Phase 4 run with EDA measured 2.34 s ingestion, 6.71 s preprocessing, 2.37 s EDA and 12.33 s total, with 88.3 MiB baseline and 426.5 MiB peak. Source columns remained unchanged and quality remained 98.4/100. All 541,909 records were retained with identical status counts (531,283 completed, 9,288 cancelled, 1,338 return/refund). This includes full-data statistics, correlations and discoveries. Only scatter rendering samples records. The final suite also measured a complete EDA run at 2.23 s ingestion, 7.03 s preprocessing, 2.13 s EDA and 12.36 s total, with a 574.8 MiB peak RSS (355.0 MiB baseline).

## Optimized sample

The licensed source workbook (23,715,344 bytes) remains alongside a Zstandard-compressed Parquet snapshot (3,180,860 bytes). Conversion uses the existing pyarrow package installed with Streamlit. Description has mixed scalar types and Country uses pandas string dtype; reversible JSON scalar encoding preserves their exact values, nulls and original dtypes. The manifest records original and snapshot SHA-256 hashes, expected columns, and decoding metadata. The snapshot is loaded only on explicit selection. Test_optimized_sample_equivalence reads the complete original workbook through the original ingestion path and checks strict dataframe equality including values, order and dtypes.

Run: .venv/Scripts/python.exe scripts/benchmark_preprocessing.py. Rebuild and verify: .venv/Scripts/python.exe scripts/build_sample_snapshot.py.

## Deployment assessment

The faster path and bounded visualizations materially reduce CPU work and data transferred to the browser. Peak memory remains dependent on upload shape, concurrent sessions and host constraints. Private datasets are held in the active session; no global cache is used. Community Cloud cold start, memory and concurrency remain unmeasured until deployment.


Phase 5B performance work bounds displayed trend series to 2,000 periods while calculations retain the full selected data. Existing Phase 5 cohort benchmark records a peak working set of 679.6 MiB; production concurrency remains unmeasured.

Latest Phase 5B sample benchmark (541,909 rows, concurrent test activity): load 4.45 s, preparation 24.08 s, sales 4.57 s, products 1.15 s, ABC 0.03 s, regions 0.77 s, comparison 0.52 s, RFM 0.71 s, cohorts 1.12 s, trends 0.17 s, anomalies 0.02 s, forecast 0.02 s. Sampled peak RSS was 495.5 MiB during RFM and 539.3 MiB during cohorts. Before reducing the columns copied into customer processing, the same benchmark recorded 547.6 MiB and 681.7 MiB respectively. These are separate local runs under different load; they are not controlled capacity tests. Reconciled direct-source totals are recorded in phase5-benchmark.json.
