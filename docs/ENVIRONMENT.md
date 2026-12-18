# SaleIQ environment and verification

## Local environment

- OS: Windows.
- Python: 3.14.11.
- Virtual environment: project-local .venv.
- Runtime dependencies: requirements.txt.
- Development dependencies: requirements-dev.txt.
- Planned deployment: Streamlit Community Cloud; no deployment has been performed.

## Installed direct versions

| Package | Version | Purpose |
|---|---:|---|
| Streamlit | 1.68.0 | Interactive application |
| pandas | 3.1.2 | Tabular processing |
| NumPy | 2.5.5 | Numerical operations |
| Plotly | 7.2.0 | Interactive charts |
| OpenPyXL | 3.1.5 | XLSX reader |
| xlrd | 2.0.2 | XLS reader |
| ReportLab | 5.1.3 | Future PDF reports |
| pytest | 9.2.0 | Automated tests |
| Jupyter | 1.1.1 | Notebook environment |
| xlwt | 1.3.0 | Development-only generator for synthetic XLS fixtures |
| SaleIQ package | 0.1.0 | Editable local package |

The Phase 1B runtime pins were retained. xlwt is only in the development requirements and is not a runtime dependency. Windows Python 3.14.11 is the verified local runtime. Community Cloud production installation has not been tested.

## Phase 1B and Phase 2 history

- Dependency and platform wheel compatibility was checked during Phase 1B.
- Phase 2 tests passed, AppTest rendered Overview and Dataset & Preprocessing, and the optional sample loaded as 541,909 rows × 8 columns.
- Phase 2 startup returned HTTP 200 from the app and health endpoints within the local execution context. The controlled browser could not reach the local server.
- Phase 2 initially lacked a valid XLS fixture; Phase 3 resolves that with an in-memory synthetic XLS fixture and a successful xlrd parse.

## Phase 3 verification

Run date: 2026-12-18 (local environment date).

- compileall for app.py, src, tests, and scripts — passed.
- pip check — passed: No broken requirements found.
- Full pytest run — 40 passed in 107.14 seconds. The suite covers preprocessing behavior, a valid XLS fixture, the AppTest form submit, and a full sample performance/integrity run.
- XLS caveat — the valid fixture passes, with two Pandas4Warning notices that pandas will deprecate its xlrd engine in a future pandas major release. Current pinned pandas 3.1.2 XLS parsing succeeds.
- Full UCI Online Retail run — 541,909 rows × 8 columns. Ingestion: 69.72 seconds. Preprocessing: 25.45 seconds. Total: 96.20 seconds.
- Memory — baseline RSS was 168.2 MiB and peak RSS was 653.4 MiB, a 485.2 MiB increase. This pytest process already held test-runner and AppTest allocations.
- Status counts — 531,283 Completed; 9,288 Cancelled; 1,338 Return/refund. All 541,909 source rows were retained. A hash of every original source column matched before and after preprocessing. Quality remained 98.4/100 because the benchmark prepared derived fields but selected no source-changing cleaning action.
- Streamlit startup — a fresh process started on loopback; the health endpoint returned HTTP 200 with body ok and the root page returned HTTP 200 with 7,863 bytes of Streamlit markup. Startup logs reported the expected URL and Uvicorn listener.
- Browser rendering — not verified. The controlled browser timed out connecting to both loopback and the local network address while Streamlit logged successful startup. AppTest covers workspace rendering and form submission; visual theme and responsive review remains manual.
- Git — initialized on main with the user-provided origin. No commit, push, or deployment was made.

## Local commands

Run the tests with .venv/Scripts/python.exe -m pytest -q.
Check dependency integrity with .venv/Scripts/python.exe -m pip check.
Start Streamlit with .venv/Scripts/python.exe -m streamlit run app.py.
Run the full sample benchmark with .venv/Scripts/python.exe scripts/benchmark_preprocessing.py.

## Phase 4 verification

The existing pinned environment was retained. PyArrow 26.0.1 is already installed as a Streamlit dependency and supports the bundled sample snapshot. Compileall and pip check passed. The local health endpoint returned 200 OK and the root returned 200 with 7,863 bytes. Browser navigation to loopback and the network address timed out; theme and responsive visual review remains manual. See PERFORMANCE.md for benchmark measurements.

Final full pytest run: 47 passed in 114.34 seconds, including the strict full-workbook snapshot equivalence test, full sample EDA benchmark, and AppTest navigation. Two existing pandas notices concern future xlrd engine deprecation; valid XLS parsing passed. Focused EDA regression after the overview enhancement: 5 passed, 2 performance tests deselected.
