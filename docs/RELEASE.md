# Release verification and deployment notes

The Windows runtime is Python 3.14.11. Local dependency integrity passes. The advisory audit in dependency-audit.json found no known third-party vulnerabilities; the editable SaleIQ package is excluded from advisory lookup. This is an advisory snapshot, not a proof of absence of security defects.

The full regression suite includes CSV/XLSX/XLS ingestion, invalid inputs, schema and capability gates, missingness, cleaning, immutable source checks, dataset/session switching, numerical business fixtures, forecast validation, report export and formula escaping, AppTest navigation, and full original-workbook/snapshot equivalence.

Release corrections reject nonfinite numeric inputs and reserved sq_ source columns, reset stale paginated tables, and bound forecast/anomaly chart payloads. CSS uses system fonts and supports reduced motion, focus indicators and responsive wrapping.

## Local resource measurements

See release-benchmark.json. A full 541,909-row single-session preparation/insights/report run took 24.21 seconds with 569.1 MiB peak process RSS. CSV/Excel/PDF generation took 0.029/0.343/0.434 seconds. Two independent concurrent pipeline sessions took 44.54 seconds and peaked at 1,035.4 MiB. This is a thread-based pipeline simulation, not an actual multi-browser load test. Both produced the same net sales (10,644,560.424). The existing full-sample reconciliation separately checks direct source calculations.

## Remaining acceptance gates

Browser navigation to the local server timed out. All-page Light/Dark desktop/mobile screenshots, physical download interaction and visual PDF review remain unverified. Docker's Linux daemon is not running and WSL access was denied. A clean Linux install and execution have not passed here.

To review locally, run the Streamlit command in README, open its URL, use the optional sample or a custom upload, confirm mappings and preprocessing, and visit each workspace in Light/Dark at desktop and narrow widths. Download and visually inspect all report formats.

For Linux staging after approval, choose a Python version supported by both the dependency pins and hosting platform, create a fresh virtual environment, install requirements-dev.txt, run pip check and the full pytest suite, then launch Streamlit. Do not assume the Windows run establishes Linux compatibility.

For Streamlit Community Cloud after publishing approval, use app.py as the main file and requirements.txt as runtime requirements. Select a verified Python version in the deployment UI. Keep .streamlit/secrets.toml out of Git. Test cold start, concurrent sessions and upload limits on the actual hosting plan; the measured concurrent pipeline peak can exceed 1 GiB. No deployment has occurred.

## Final local verification

75 tests passed, with two existing XLS engine deprecation warnings, in 215.03 seconds. All performance tests were included. Final preprocessing benchmark: 4.53 seconds load, 14.03 seconds preparation, 20.56 seconds total and 555.0 MiB peak RSS. The EDA-inclusive test measured 22.25 seconds total. Compilation and pip check passed. Fresh root and health endpoint requests returned HTTP 200, with health body ok. The advisory scan checked 121 third-party distributions with no known advisories. No commit, push or deployment was made.

UI refinement: new browser sessions start in Light mode. The sun/moon header shortcut uses the existing Streamlit native theme menu, keeping charts and widgets on the same theme during navigation. Feature cards are keyboard-accessible navigation buttons in a responsive three/two/one-column grid. The theme bridge uses the pinned Streamlit header selectors and must be browser-checked when upgrading Streamlit. No uploaded data enters the static bridge script.
