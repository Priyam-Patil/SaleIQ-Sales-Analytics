# SaleIQ deployment record

## Current state

The repository is [SaleIQ-Sales-Analytics](https://github.com/Priyam-Patil/SaleIQ-Sales-Analytics) and local `origin` points to its `.git` URL. The refreshed interface is published on `main`; check the repository history for its commit SHA. Streamlit Cloud should rebuild from the push, but the running production revision must be verified separately.

The user reports that the landing page is deployed at [https://saleiq.streamlit.app/](https://saleiq.streamlit.app/). On 2026-12-18 UTC, direct HTTP requests to `/` and `/_stcore/health` returned **200**, but both responses contained the generic Streamlit Community Cloud HTML shell. The available browser provider was unavailable, so no interactive app session could be inspected. The live app rendering, its running commit, and user workflows therefore remain unverified by this environment.

## Configuration

The intended Community Cloud configuration is this repository, branch `main`, entry point `app.py`, `requirements.txt`, and Python 3.14. The Linux GitHub workflow performs a clean installation, `pip check`, compilation and full tests. The latest recorded clean Linux Python 3.14 CI run is linked below.

## Memory change

Only the licensed public UCI source is cached once per process. Each caller receives a distinct Copy-on-Write dataframe under pinned pandas 3. Uploaded data, mappings, filters, preparation results and reports never enter this shared cache. A regression checks cell mutation cannot alter another sample session. Sample loading is still explicitly initiated by the user.

## UI refresh verification

The landing page now presents upload and optional sample actions, supported formats and size, the five-step workflow, privacy guidance, and a navigable feature directory. Sidebar branding uses the SIQ monogram, browser metadata uses the SaleIQ title and PNG mark, and reports/exports use SaleIQ filenames. AppTest verifies empty-state navigation to every workspace and the feature-directory dataset gate. CSS provides responsive one-column mobile cards, selected-page navigation styling, visible focus states, reduced-motion handling, and targeted toolbar action selectors. At the time of the original UI refresh record, browser confirmation was pending; production results are appended below.

## Acceptance

The production acceptance list is tracked below. Historical checks recorded in this section apply only to the builds and dates named there; they do not establish the state of a later deployment.

## Theme and responsive acceptance update

The native Streamlit theme menu is available because `.streamlit/config.toml` now defines both `[theme.light]` and `[theme.dark]` instead of pinning one theme. SaleIQ's custom design tokens follow the active theme immediately using the pinned Streamlit 1.68.0 app's dark-mode marker; changing theme does not trigger an app rerun or clear the current dataset. The palette uses the matching light and dark colors from the app config. The CSS no longer follows the operating-system preference independently, avoiding disagreement with the native selector.

Isolated Playwright verification on 2026-12-19 confirmed actual Light/Dark menu selection and matching SaleIQ background/sidebar colors. On the landing page, document width matched the viewport at 320, 360, 390, 430, 768, and 1440 pixels in both themes; no horizontal page overflow or browser page errors were observed. These were local checks, not production browser results. The theme selector uses a Streamlit-generated class name and should be rechecked after Streamlit frontend upgrades.

The local full regression suite passed 82 tests, including full sample performance coverage. `compileall`, `pip check`, and `git diff --check` passed. Two existing Pandas 4 warnings remain for `xlrd` parsing of legacy XLS workbooks.

An isolated local browser loaded the explicitly generated 4-row synthetic CSV, displayed an ambiguous product-name warning, required user confirmation, completed preprocessing, and rendered the Sales and Revenue workspace with monetary totals withheld because financial semantics were not confirmed. The Report Center generated CSV, XLSX, and PDF downloads. CSV/XLSX structure and PDF signature were inspected; report output contained no raw customer IDs, and the platform metadata field now labels CSV and Excel exports as SaleIQ. XLSX included Report information, KPIs, Products, Regions, Monthly trend, Insights, and Limitations worksheets. Local synthetic XLS and XLSX upload flows and explicit sample loading were also exercised.

## Public production acceptance after commit 97ba2bd

The public app returned HTTP 200 and rendered its embedded Streamlit frame. The newly added Light and Dark choices were visible in Streamlit's native menu; selecting each changed the active page palette token and body background. The live SIQ mark, SaleIQ page title, feature guide, and centered footer were visible. The selected theme changed without an app rerun in the pinned frontend.

The no-dataset state was navigated through all 12 workspaces in Light and Dark themes at 320, 360, 390, 430, 768, and 1440 pixels: 144 page/viewport/theme cases. Every expected workspace heading rendered, no Streamlit exception appeared, no horizontal overflow was measured, and each mode showed its matching canvas token. Mobile sidebar expansion and navigation were clicked successfully.

On the live app, an explicitly uploaded four-row synthetic CSV completed mapping confirmation, financial semantics confirmation, preprocessing, and Sales and Revenue. Hand-checked totals matched: USD 80 net sales, 8 units, 4 distinct order IDs, 3 identified customers, and USD 20 average order value. The live Report Center generated CSV, XLSX, and PDF files. The exported CSV/XLSX included SaleIQ platform metadata; the XLSX had seven organized sheets; the PDF had a valid PDF header and EOF; these exports contained none of the fixture's raw customer IDs. Live XLSX and legacy XLS uploads were each accepted; XLS worksheet `Sales` was selected automatically. The optional UCI sample loaded only after its explicit action and displayed 541,909 source records with setup still required. Two separate browser contexts showed independent session state: the uploader saw its file while the second remained at “No dataset loaded”. Each analytical workspace was opened after preparation; no Streamlit exception was observed. The report used currently selected defaults; active-filtered production exports were not separately exercised.

GitHub's public API reports the workflow for `97ba2bdc950fb4d65b7d867800b365a373390f47` completed successfully: [SaleIQ verification](https://github.com/Priyam-Patil/SaleIQ-Sales-Analytics/actions/runs/50447615065). Local full suite: 82 passed; compileall, pip check, and diff check passed. Streamlit Cloud memory/concurrency telemetry was unavailable; session isolation was tested, but cloud memory headroom was not measured. Invalid-file recovery was verified locally/automatically, not on the production host. Production filtering and filtered exports were not separately exercised. The sample was loaded but not fully preprocessed on the production host. Visual responsive checks used no dataset across all workspaces; the prepared dataset check covered Sales/Revenue and report flows, not every chart/table at every viewport.

## Phase 9 verified preparation

19 affected local tests passed, including public sample mutation isolation. Compilation and pip check passed. Runtime dependency resolution for Linux x86_64 CPython 3.14 succeeded using binary wheels. Linux CI passed a clean Python 3.14 installation, pip check, compilation and all 76 tests (two legacy XLS engine warnings) in 55.73 seconds. Run: https://github.com/Priyam-Patil/SaleIQ-Sales-Analytics/actions/runs/50400418487

The revised benchmark measured 11.88 seconds for a single full-sample pipeline and 16.48 seconds for two concurrent independent pipelines. Peaks were 564.2 MiB and 910.9 MiB respectively. This improves the previous two-session peak of 1,035.4 MiB, but does not establish target-host capacity.

At the time of this earlier Phase 9 entry, the local full suite passed 79 tests (two existing XLS engine warnings); compileall and `pip check` passed. Interactive browser access had not yet been available, and the public HTTP shell was not treated as an app session. The later isolated browser verification below supersedes that pending status for the checks it explicitly lists.

The core application was first published at commit 9ccf709; subsequent repository and deployment documentation updates are on main. GitHub's email-privacy rejection was resolved by using the verified account noreply author identity. The source and licensed sample are published; ignored private inputs and audit artifacts are excluded.
