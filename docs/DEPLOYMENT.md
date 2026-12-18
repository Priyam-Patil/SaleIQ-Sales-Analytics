# SaleIQ deployment record

## Current state

The repository is [SaleIQ-Sales-Analytics](https://github.com/Priyam-Patil/SaleIQ-Sales-Analytics) and local `origin` points to its `.git` URL. The current local and GitHub `main` head is `ed210fc68f04a1cdced26b917ec096b9782204cd`.

The user reports deployment at [https://saleiq.streamlit.app/](https://saleiq.streamlit.app/). On 2026-12-18 UTC, a live HTTP request to `/` returned **404** and redirected to `https://share.streamlit.io/errors/not_found`; `/_stcore/health` also returned **404**. The browser displayed Streamlit's “You do not have access to this app or it does not exist” page. The live deployment therefore cannot currently be verified, and its running commit is unknown.

## Configuration

The intended Community Cloud configuration is this repository, branch `main`, entry point `app.py`, `requirements.txt`, and Python 3.14. The Linux GitHub workflow performs a clean installation, `pip check`, compilation and full tests. The latest recorded clean Linux Python 3.14 CI run is linked below.

## Memory change

Only the licensed public UCI source is cached once per process. Each caller receives a distinct Copy-on-Write dataframe under pinned pandas 3. Uploaded data, mappings, filters, preparation results and reports never enter this shared cache. A regression checks cell mutation cannot alter another sample session. Sample loading is still explicitly initiated by the user.

## Acceptance

Production acceptance is blocked until the supplied URL serves the app. Once it does, verify the deployed commit, custom CSV/XLSX/XLS uploads, optional sample, preprocessing, each analytical workspace, filters, insights, CSV/Excel/PDF downloads, dataset replacement, error handling, independent sessions, memory behavior, and Light/Dark layouts at desktop/mobile widths. None of these production checks are claimed as passed. Streamlit Cloud memory/concurrency behavior has not been measured in production.

## Phase 9 verified preparation

19 affected local tests passed, including public sample mutation isolation. Compilation and pip check passed. Runtime dependency resolution for Linux x86_64 CPython 3.14 succeeded using binary wheels. Linux CI passed a clean Python 3.14 installation, pip check, compilation and all 76 tests (two legacy XLS engine warnings) in 55.73 seconds. Run: https://github.com/Priyam-Patil/SaleIQ-Sales-Analytics/actions/runs/50400418487

The revised benchmark measured 11.88 seconds for a single full-sample pipeline and 16.48 seconds for two concurrent independent pipelines. Peaks were 564.2 MiB and 910.9 MiB respectively. This improves the previous two-session peak of 1,035.4 MiB, but does not establish target-host capacity.

Earlier local browser access was unavailable. In this acceptance attempt the supplied URL resolved to Streamlit's not-found response rather than the SaleIQ app. The GitHub latest commit is confirmed as `ed210fc`; without a reachable app endpoint it is not possible to compare the running production version with GitHub.

The core application was first published at commit 9ccf709; subsequent repository and deployment documentation updates are on main. GitHub's email-privacy rejection was resolved by using the verified account noreply author identity. The source and licensed sample are published; ignored private inputs and audit artifacts are excluded.
