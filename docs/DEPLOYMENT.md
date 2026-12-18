# SaleIQ deployment record

## Current state

The repository is configured as https://github.com/Priyam-Patil/SaleIQ-Sales-Analytics.git. The repository was renamed to SaleIQ-Sales-Analytics and the local origin now points to the renamed repository. The published main branch and CI history are preserved. Streamlit Community Cloud currently presents a sign-in page, so no application has yet been deployed. saleiq.streamlit.app is the preferred name, not a verified live URL.

## Configuration

Use main, app.py, requirements.txt and Python 3.14 in the Community Cloud deployment dialog. The Linux GitHub workflow performs a clean installation, pip check, compilation and full tests. The latest recorded clean Linux Python 3.14 CI run is linked below.

## Memory change

Only the licensed public UCI source is cached once per process. Each caller receives a distinct Copy-on-Write dataframe under pinned pandas 3. Uploaded data, mappings, filters, preparation results and reports never enter this shared cache. A regression checks cell mutation cannot alter another sample session. Sample loading is still explicitly initiated by the user.

## Acceptance

A live URL will be recorded only after deployment. Browser desktop/mobile Light/Dark checks, production uploads and exports, independent sessions, health and memory behavior remain pending. Windows tests and Linux wheel resolution are distinct from a successful Linux execution.

## Phase 9 verified preparation

19 affected local tests passed, including public sample mutation isolation. Compilation and pip check passed. Runtime dependency resolution for Linux x86_64 CPython 3.14 succeeded using binary wheels. Linux CI passed a clean Python 3.14 installation, pip check, compilation and all 76 tests (two legacy XLS engine warnings) in 55.73 seconds. Run: https://github.com/Priyam-Patil/SaleIQ-Sales-Analytics/actions/runs/50400418487

The revised benchmark measured 11.88 seconds for a single full-sample pipeline and 16.48 seconds for two concurrent independent pipelines. Peaks were 564.2 MiB and 910.9 MiB respectively. This improves the previous two-session peak of 1,035.4 MiB, but does not establish target-host capacity.

Local browser access again timed out. Streamlit sign-in is required before deployment. Preferred app name availability, live uploads, report downloads, production isolation and health remain unverified.

The published application commit is 9ccf709. GitHub's email-privacy rejection was resolved by using the verified account noreply author identity. The source and licensed sample are published; ignored private inputs and audit artifacts are excluded.
