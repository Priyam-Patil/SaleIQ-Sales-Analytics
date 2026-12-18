# SaleIQ deployment record

## Current state

The repository is configured as https://github.com/Priyam-Patil/Sales-Data-Analysis.git. Initial publishing is authorized. Streamlit Community Cloud currently presents a sign-in page, so no application has yet been deployed. saleiq.streamlit.app is the preferred name, not a verified live URL.

## Configuration

Use main, app.py, requirements.txt and Python 3.14 in the Community Cloud deployment dialog. The Linux GitHub workflow performs a clean installation, pip check, compilation and full tests. Its result must be checked after the initial push.

## Memory change

Only the licensed public UCI source is cached once per process. Each caller receives a distinct Copy-on-Write dataframe under pinned pandas 3. Uploaded data, mappings, filters, preparation results and reports never enter this shared cache. A regression checks cell mutation cannot alter another sample session. Sample loading is still explicitly initiated by the user.

## Acceptance

A live URL will be recorded only after deployment. Browser desktop/mobile Light/Dark checks, production uploads and exports, independent sessions, health and memory behavior remain pending. Windows tests and Linux wheel resolution are distinct from a successful Linux execution.
