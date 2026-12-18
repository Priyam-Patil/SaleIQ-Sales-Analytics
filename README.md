# SaleIQ — Sales Analytics

**Understand Sales. Drive Growth.**

![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-1.68-FF4B4B?logo=streamlit&logoColor=white)
![Pandas](https://img.shields.io/badge/Pandas-3.1-150458?logo=pandas&logoColor=white)
![Plotly](https://img.shields.io/badge/Plotly-7.2-3F4F75?logo=plotly&logoColor=white)

Developed as part of my Data Analyst Internship at Codec Technologies.

SaleIQ turns your own CSV or Excel sales data into a prepared, filterable analytics workspace. It detects likely column mappings, explains data quality, and enables analyses supported by confirmed fields and business meaning.

[GitHub repository](https://github.com/Priyam-Patil/SaleIQ-Sales-Analytics) · [Methodology](docs/PREPROCESSING.md) · [Deployment status](docs/DEPLOYMENT.md)

## Features

- Custom CSV, XLSX and XLS uploads, with worksheet selection and a 20 MiB upload limit.
- Intelligent column mapping, dataset profiles and analytical capability indicators.
- Explicit cleaning actions, before/after quality comparison and transformation history.
- Filtered sales dashboard, product/category rankings, Pareto and ABC analysis.
- Customer contribution, RFM segments, cohort retention and regional/channel summaries.
- Temporal trends, transparent anomaly rules and lightweight forecast validation.
- Evidence-based insights and configurable aggregate CSV, Excel and PDF reports.
- Coordinated Light/Dark styling and responsive workspace components.
- SIQ monogram identity, feature directory with direct workspace access, and a five-step Upload → Prepare → Analyze → Discover → Export introduction.

The optional [UCI Online Retail sample](data/sample/README.md) is licensed under CC BY 4.0. It loads only when selected. The original workbook and an exactly verified Parquet representation are included.

## Methodology and safeguards

Uploaded records stay in the current session. Cleaning starts from the preserved source and requires explicit choices. Original identifiers and meaningful negative values are retained. Currency groups are kept separate, missing financial values restrict totals, and period growth requires explicit completeness confirmation.

RFM uses observed history rather than an assumed acquisition date. Forecasts use chronological validation, with independent model selection/evaluation windows when history permits. Recommendations are traceable observations and suggested reviews. See [analytical methods](docs/EDA.md) and [preprocessing contracts](docs/PREPROCESSING.md).

Customer identifiers are masked in analytical views. Source inspection remains available to the uploading session. CSV and Excel exports escape spreadsheet formulas; aggregate reports exclude customer-level identifiers. Product/region report tables show up to 15 groups, monthly reports show 120 periods, and PDF text is abbreviated after 300 characters per cell.

## Technology stack

Python, Streamlit, Pandas, NumPy, Plotly, OpenPyXL, xlrd, ReportLab, Pytest, Jupyter, HTML and CSS. No external database or API key is required.

The Python package remains named saleq for compatibility with the existing modular architecture.

## Run locally

Use Python 3.14. From the project root:

~~~powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
~~~

On Linux, create and activate a virtual environment, then run the equivalent commands with python:

~~~bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m streamlit run app.py
~~~

## Tests and verification

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m compileall -q app.py src tests scripts
~~~

The latest local suite passed **79 tests** (two existing XLS engine deprecation warnings), including workspace route and SaleIQ identity checks. The clean Linux Python 3.14 suite passed 76 tests before the latest UI refresh; the pushed workflow should verify the current commit. The dependency advisory scan checked 121 third-party distributions without known advisories at scan time. Current production verification notes are in [deployment documentation](docs/DEPLOYMENT.md).

## Deployment

Streamlit Community Cloud uses `requirements.txt` and `app.py`. The reported production URL is [saleiq.streamlit.app](https://saleiq.streamlit.app/). The root and Streamlit health route returned HTTP 200 to direct requests, but this environment could not establish an interactive browser session or confirm the running commit. See [deployment notes](docs/DEPLOYMENT.md) for the verification limits and remaining checks.

Private uploads, environment files, credentials, generated reports, caches and audit tooling are excluded from Git. Deployment needs GitHub and Streamlit account access.

## Project structure

- app.py — application entry point
- src/saleq/data — acquisition, mapping, profiling and preparation
- src/saleq/analytics — reusable calculations, capabilities and insights
- src/saleq/ui — landing page, dashboard and workspaces
- src/saleq/reports — CSV, Excel and PDF generation
- assets/css — design tokens and components
- data/sample — licensed sample and provenance
- tests — numerical, file-format, UI, privacy and performance checks

The landing page and Feature Guide do not show preset sales statistics. Analytics begin only after a dataset is prepared, and unavailable capabilities are explained from the confirmed schema.

## Learning outcomes

This project demonstrates schema-adaptive analysis, transparent financial definitions, reproducible cleaning, customer analytics, chronological validation, privacy-conscious reporting, performance measurement, and testable Python application design.

## Limits

Large independent sessions can consume substantial memory. Free-tier concurrency, browser visual acceptance and production behavior require verification on the deployment host. Clean Linux Python 3.14 CI passed. See [release evidence](docs/RELEASE.md) for measured results and outstanding checks.
