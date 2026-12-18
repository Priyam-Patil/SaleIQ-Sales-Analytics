# Optional sample: UCI Online Retail

SaleIQ bundles the original, unchanged `UCI_Online_Retail.xlsx` workbook as an optional portfolio sample. The file is loaded only after a user selects **Explore Sample Dataset**; it is never loaded at application startup.

## Provenance and license

- Publisher: [UCI Machine Learning Repository, dataset 352](https://archive.ics.uci.edu/dataset/352/online+retail)
- Official download archive: <https://archive.ics.uci.edu/static/public/352/online+retail.zip>
- Dataset DOI: <https://doi.org/10.24432/C5BW33>
- UCI-listed license: [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/)
- Attribution: Chen, D. (2015). *Online Retail* [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5BW33
- Downloaded from the official UCI archive on 2026-12-18. No rows or fields were added, removed, or edited.
- SHA-256: `43465a06f2ccf7c8b5bd2892bc7defb52f97487934fe93b16ae4c3936424676d`

## Business context and fields

UCI describes transactions from 1 December 2010 through 9 December 2011 for a UK-based, registered, non-store online retailer that sold gifts; many customers were wholesalers. Each row represents a product line associated with an invoice. The workbook contains 541,909 rows and these eight source columns:

| Source column | UCI description |
|---|---|
| `InvoiceNo` | Invoice identifier; values beginning with `C` indicate a cancellation |
| `StockCode` | Product identifier |
| `Description` | Product description |
| `Quantity` | Quantity of the product on the invoice line |
| `InvoiceDate` | Transaction date and time |
| `UnitPrice` | Unit price in sterling (GBP) |
| `CustomerID` | Customer identifier |
| `Country` | Customer country |

## Limitations

- The data covers one historical retailer and is not representative of all businesses or current market conditions.
- UCI reports missing customer identifiers in the source; SaleIQ profiles the actual workbook and surfaces missingness without removing rows.
- The source has no explicit cost, profit, margin, discount, product category, sales channel, or payment method fields. Those capabilities must remain unavailable unless a user supplies fields in another dataset.
- Cancellation-coded invoices and negative quantities may appear. SaleIQ preserves all records by default and only applies explicitly selected cleaning actions. When the user confirms return semantics, C-prefixed invoice identifiers are classified as cancellations before negative quantities or amounts are classified as returns/refunds.
- The sample workbook is about 22.6 MiB, above the 20 MiB custom upload limit. The pre-bundled, licensed sample uses a separate 32 MiB trusted-sample ceiling and still obeys row, column, and cell limits.

## Optimized sample snapshot (Phase 4)

The bundled UCI_Online_Retail.parquet is a lossless Zstandard-compressed representation of the original workbook, with the same CC BY 4.0 attribution. The build script uses original SaleIQ ingestion, preserves mixed scalar values via reversible JSON encoding where required, and checks exact equality after restoration. snapshot.json records hashes and schema. The original workbook remains available for verification; the app uses the checksum-validated snapshot when present. Both contain the same 541,909 rows and eight source columns. See docs/PERFORMANCE.md for the measured speedup.
