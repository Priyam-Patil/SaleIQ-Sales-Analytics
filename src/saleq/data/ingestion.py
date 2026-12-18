"""Bounded, non-mutating CSV and Excel dataset ingestion."""

from __future__ import annotations

import csv
import hashlib
import io
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

import pandas as pd

from saleq.config import (
    MAX_CELLS,
    MAX_COLUMNS,
    MAX_EXCEL_UNCOMPRESSED_BYTES,
    MAX_EXCEL_ZIP_ENTRIES,
    MAX_ROWS,
    MAX_SAMPLE_BYTES,
    MAX_UPLOAD_BYTES,
)


class DatasetLoadError(ValueError):
    """A user-facing dataset validation or load error."""


@dataclass(frozen=True)
class DatasetInspection:
    filename: str
    suffix: str
    size_bytes: int
    sheet_names: tuple[str, ...] = ()
    csv_encoding: str | None = None
    csv_delimiter: str | None = None


@dataclass(frozen=True)
class LoadedDataset:
    frame: pd.DataFrame
    filename: str
    size_bytes: int
    sha256: str
    source: str
    sheet_name: str | None = None
    csv_encoding: str | None = None
    csv_delimiter: str | None = None


def _payload_bytes(upload: bytes | bytearray | BinaryIO) -> bytes:
    if isinstance(upload, (bytes, bytearray)):
        return bytes(upload)
    if hasattr(upload, "getvalue"):
        return upload.getvalue()  # type: ignore[no-any-return]
    current = upload.tell() if hasattr(upload, "tell") else None
    if hasattr(upload, "seek"):
        upload.seek(0)
    data = upload.read()
    if current is not None:
        upload.seek(current)
    return data


def _validate_name_size(payload: bytes, filename: str, *, trusted_sample: bool) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix not in {".csv", ".xlsx", ".xls"}:
        raise DatasetLoadError("Choose a CSV, XLSX, or XLS file.")
    if not payload:
        raise DatasetLoadError("The selected file is empty.")
    limit = MAX_SAMPLE_BYTES if trusted_sample else MAX_UPLOAD_BYTES
    if len(payload) > limit:
        limit_mb = limit / (1024 * 1024)
        label = "bundled sample" if trusted_sample else "upload"
        raise DatasetLoadError(f"This {label} is larger than the {limit_mb:.0f} MB processing limit.")
    return suffix


def _validate_excel_container(payload: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_EXCEL_ZIP_ENTRIES:
                raise DatasetLoadError("The workbook contains too many embedded files to process safely.")
            if "[Content_Types].xml" not in archive.namelist() or "xl/workbook.xml" not in archive.namelist():
                raise DatasetLoadError("This XLSX file does not contain a valid Excel workbook.")
            total_size = sum(item.file_size for item in entries)
            total_compressed = max(sum(item.compress_size for item in entries), 1)
            if total_size > MAX_EXCEL_UNCOMPRESSED_BYTES:
                raise DatasetLoadError("The expanded workbook exceeds the safe 250 MB processing limit.")
            if total_size / total_compressed > 200:
                raise DatasetLoadError("This workbook has an unsafe compression ratio and was rejected.")
            if any(item.flag_bits & 0x1 for item in entries):
                raise DatasetLoadError("Password-protected workbooks are not supported.")
    except zipfile.BadZipFile as exc:
        raise DatasetLoadError("The XLSX file is damaged or is not a valid ZIP-based Excel workbook.") from exc


def _validate_xls_signature(payload: bytes) -> None:
    if not payload.startswith(bytes.fromhex("D0CF11E0A1B11AE1")):
        raise DatasetLoadError("The XLS file signature is invalid or the file is corrupted.")


def _csv_format(payload: bytes) -> tuple[str, str, list[str]]:
    encodings = ("utf-8-sig", "utf-8", "cp1252", "latin-1")
    decoded: str | None = None
    encoding_used: str | None = None
    for encoding in encodings:
        try:
            decoded = payload.decode(encoding, errors="strict")
            encoding_used = encoding
            break
        except UnicodeDecodeError:
            continue
    if decoded is None or encoding_used is None:
        raise DatasetLoadError("The CSV encoding could not be detected. Save the file as UTF-8 and try again.")
    if "\x00" in decoded:
        raise DatasetLoadError("This file contains binary data and cannot be read as CSV text.")

    sample = decoded[:128_000]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        delimiter = dialect.delimiter
    except csv.Error:
        first_line = next((line for line in decoded.splitlines() if line.strip()), "")
        counts = {char: first_line.count(char) for char in ",;\t|"}
        delimiter = max(counts, key=counts.get) if counts and max(counts.values()) else ","

    try:
        header = next(csv.reader(io.StringIO(decoded, newline=""), delimiter=delimiter))
    except (csv.Error, StopIteration) as exc:
        raise DatasetLoadError("The CSV header is missing or malformed.") from exc
    if not header or not any(item.strip() for item in header):
        raise DatasetLoadError("The CSV has no usable header row.")
    if any(not item.strip() for item in header):
        raise DatasetLoadError("Every CSV column needs a non-empty header name.")
    normalized = [re.sub(r"\W+", "", item.casefold()) for item in header]
    if len(set(normalized)) != len(normalized):
        raise DatasetLoadError("The CSV has duplicate column names. Rename them so each column is unique.")
    if len(header) > MAX_COLUMNS:
        raise DatasetLoadError(f"The file has more than the safe limit of {MAX_COLUMNS} columns.")
    return encoding_used, delimiter, header


def _is_identifier_header(value: object) -> bool:
    normalized = re.sub(r"[^a-z0-9]", "", str(value).casefold())
    concepts = ("order", "invoice", "transaction", "receipt", "customer", "client", "buyer", "product", "item", "stock", "sku", "account")
    markers = ("id", "no", "number", "code")
    return normalized in {"sku", "stockcode"} or any(
        concept in normalized and any(marker in normalized for marker in markers)
        for concept in concepts
    )


_DEFAULT_MISSING_TOKENS = (
    "", "#N/A", "#N/A N/A", "#NA", "-1.#IND", "-1.#QNAN", "-NaN", "-nan",
    "1.#IND", "1.#QNAN", "N/A", "NA", "NULL", "NaN", "None", "n/a", "nan", "null",
)


def _missing_tokens_by_column(header: list[object]) -> dict[str, list[str]]:
    values: dict[str, list[str]] = {}
    for name in header:
        if _is_identifier_header(name):
            values[str(name)] = [""]
        else:
            values[str(name)] = list(_DEFAULT_MISSING_TOKENS)
    return values


def _validate_csv_rows(payload: bytes, encoding: str, delimiter: str, expected_columns: int) -> None:
    """Reject ragged rows before pandas can reinterpret extra fields as an index."""
    try:
        text = payload.decode(encoding, errors="strict")
        for line_number, row in enumerate(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter), start=1):
            if not row:
                continue
            if len(row) != expected_columns:
                raise DatasetLoadError(
                    f"CSV row {line_number} has {len(row)} fields; the header has {expected_columns}. "
                    "Correct the delimiter or malformed rows and try again."
                )
    except csv.Error as exc:
        raise DatasetLoadError("The CSV contains malformed quoting or delimiter syntax.") from exc


def inspect_dataset(
    upload: bytes | bytearray | BinaryIO,
    filename: str,
    *,
    trusted_sample: bool = False,
) -> DatasetInspection:
    """Validate file envelope and report sheets/CSV format without loading records."""
    payload = _payload_bytes(upload)
    suffix = _validate_name_size(payload, filename, trusted_sample=trusted_sample)
    if suffix == ".csv":
        encoding, delimiter, header = _csv_format(payload)
        return DatasetInspection(filename, suffix, len(payload), csv_encoding=encoding, csv_delimiter=delimiter)
    if suffix == ".xlsx":
        _validate_excel_container(payload)
    elif suffix == ".xls":
        _validate_xls_signature(payload)
    try:
        book = pd.ExcelFile(io.BytesIO(payload), engine="openpyxl" if suffix == ".xlsx" else "xlrd")
        names = tuple(book.sheet_names)
        book.close()
    except ImportError as exc:
        raise DatasetLoadError("The Excel reader dependency is unavailable. Reinstall SaleIQ's requirements.") from exc
    except Exception as exc:
        raise DatasetLoadError("The workbook could not be opened. Check that it is not corrupted or password-protected.") from exc
    if not names:
        raise DatasetLoadError("The workbook does not contain any worksheets.")
    return DatasetInspection(filename, suffix, len(payload), sheet_names=names)


def _excel_dimensions(payload: bytes, suffix: str, sheet_name: str) -> tuple[int, int]:
    if suffix == ".xlsx":
        try:
            from openpyxl import load_workbook

            workbook = load_workbook(io.BytesIO(payload), read_only=True, data_only=True, keep_links=False)
            try:
                sheet = workbook[sheet_name]
                return int(sheet.max_row or 0), int(sheet.max_column or 0)
            finally:
                workbook.close()
        except (KeyError, OSError, ValueError, zipfile.BadZipFile) as exc:
            raise DatasetLoadError("The selected worksheet could not be read.") from exc
    try:
        import xlrd
    except ImportError as exc:
        raise DatasetLoadError("The legacy XLS reader dependency is unavailable. Reinstall SaleIQ's requirements.") from exc
    try:
        workbook = xlrd.open_workbook(file_contents=payload, on_demand=True)
        try:
            sheet = workbook.sheet_by_name(sheet_name)
            return sheet.nrows, sheet.ncols
        finally:
            workbook.release_resources()
    except (xlrd.XLRDError, KeyError, ValueError) as exc:
        raise DatasetLoadError("The selected XLS worksheet could not be read.") from exc


def _excel_header(payload: bytes, suffix: str, sheet_name: str) -> list[object]:
    try:
        if suffix == ".xlsx":
            from openpyxl import load_workbook

            workbook = load_workbook(io.BytesIO(payload), read_only=True, data_only=True, keep_links=False)
            try:
                return list(next(workbook[sheet_name].iter_rows(min_row=1, max_row=1, values_only=True), ()))
            finally:
                workbook.close()
        import xlrd

        workbook = xlrd.open_workbook(file_contents=payload, on_demand=True)
        try:
            sheet = workbook.sheet_by_name(sheet_name)
            return sheet.row_values(0) if sheet.nrows else []
        finally:
            workbook.release_resources()
    except DatasetLoadError:
        raise
    except Exception as exc:
        raise DatasetLoadError("The selected worksheet header could not be read.") from exc


def _validate_excel_header(header: list[object]) -> None:
    names = ["" if value is None else str(value).strip() for value in header]
    if not names or not any(names):
        raise DatasetLoadError("The selected worksheet has no usable header row.")
    if any(not name for name in names):
        raise DatasetLoadError("Every worksheet column needs a non-empty header name.")
    normalized = [re.sub(r"\W+", "", name.casefold()) for name in names]
    if len(set(normalized)) != len(normalized):
        raise DatasetLoadError("The worksheet has duplicate column names. Rename them so each column is unique.")


def load_dataset(
    upload: bytes | bytearray | BinaryIO,
    filename: str,
    *,
    sheet_name: str | None = None,
    source: str = "upload",
    trusted_sample: bool = False,
) -> LoadedDataset:
    """Load one validated CSV or Excel sheet without cleaning or changing records."""
    payload = _payload_bytes(upload)
    inspection = inspect_dataset(payload, filename, trusted_sample=trusted_sample)
    frame: pd.DataFrame
    chosen_sheet: str | None = None
    encoding: str | None = None
    delimiter: str | None = None
    try:
        if inspection.suffix == ".csv":
            encoding, delimiter, header = _csv_format(payload)
            _validate_csv_rows(payload, encoding, delimiter, len(header))
            row_limit = min(MAX_ROWS, MAX_CELLS // len(header))
            frame = pd.read_csv(
                io.BytesIO(payload),
                sep=delimiter,
                encoding=encoding,
                dtype={name: "string" for name in header if _is_identifier_header(name)},
                keep_default_na=False,
                na_values=_missing_tokens_by_column(header),
                engine="python",
                on_bad_lines="error",
                skip_blank_lines=False,
                nrows=row_limit + 1,
            )
            if len(frame) > row_limit:
                raise DatasetLoadError(
                    f"This CSV exceeds the safe processing limit of {row_limit:,} rows for its {len(header)} columns."
                )
        else:
            if sheet_name is None:
                if len(inspection.sheet_names) > 1:
                    raise DatasetLoadError("Choose a worksheet before loading this workbook.")
                chosen_sheet = inspection.sheet_names[0]
            else:
                if sheet_name not in inspection.sheet_names:
                    raise DatasetLoadError("The selected worksheet does not exist in this workbook.")
                chosen_sheet = sheet_name
            nrows, ncols = _excel_dimensions(payload, inspection.suffix, chosen_sheet)
            if ncols > MAX_COLUMNS:
                raise DatasetLoadError(f"The worksheet has more than the safe limit of {MAX_COLUMNS} columns.")
            worksheet_header = _excel_header(payload, inspection.suffix, chosen_sheet)
            _validate_excel_header(worksheet_header)
            row_limit = min(MAX_ROWS, MAX_CELLS // max(ncols, 1))
            if nrows > row_limit + 1:
                raise DatasetLoadError(
                    f"This worksheet exceeds the safe processing limit of {row_limit:,} rows for its {ncols} columns."
                )
            frame = pd.read_excel(
                io.BytesIO(payload),
                sheet_name=chosen_sheet,
                engine="openpyxl" if inspection.suffix == ".xlsx" else "xlrd",
                dtype={name: "string" for name in worksheet_header if name and _is_identifier_header(name)},
                keep_default_na=False,
                na_values=_missing_tokens_by_column(worksheet_header),
                nrows=row_limit + 1,
            )
            if len(frame) > row_limit:
                raise DatasetLoadError("The worksheet exceeds SaleIQ's safe row/cell processing limit.")
    except DatasetLoadError:
        raise
    except (ImportError, UnicodeDecodeError) as exc:
        raise DatasetLoadError("A required file reader is unavailable or the file encoding is unsupported.") from exc
    except Exception as exc:
        raise DatasetLoadError("The file could not be parsed. Check its format, delimiter, and worksheet content.") from exc

    if frame.shape[1] == 0:
        raise DatasetLoadError("No columns were found in the selected dataset.")
    if frame.shape[1] > MAX_COLUMNS or frame.shape[0] * frame.shape[1] > MAX_CELLS:
        raise DatasetLoadError("The dataset exceeds SaleIQ's safe row, column, or total-cell processing limit.")
    if frame.empty:
        raise DatasetLoadError("The selected dataset has headers but no data rows.")

    return LoadedDataset(
        frame=frame,
        filename=Path(filename).name,
        size_bytes=len(payload),
        sha256=hashlib.sha256(payload).hexdigest(),
        source=source,
        sheet_name=chosen_sheet,
        csv_encoding=encoding,
        csv_delimiter=delimiter,
    )
