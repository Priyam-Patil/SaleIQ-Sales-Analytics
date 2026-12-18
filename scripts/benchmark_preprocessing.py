"""Measure full UCI sample ingestion and preprocessing wall time and peak RSS."""

from __future__ import annotations

import ctypes
import hashlib
import os
import threading
import time
from pathlib import Path

import pandas as pd

from saleq.data.ingestion import load_dataset
from saleq.data.sample import load_sample
from saleq.analytics.eda import explorer_schema, profile_eda, correlations, discoveries
from saleq.data.preprocessing import PreprocessingSettings, run_preprocessing


def _working_set_bytes() -> int:
    if os.name == "nt":
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        kernel = ctypes.windll.kernel32
        psapi = ctypes.windll.psapi
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        psapi.GetProcessMemoryInfo.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
        psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        handle = kernel.GetCurrentProcess()
        if not psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
            raise OSError("GetProcessMemoryInfo failed")
        return int(counters.WorkingSetSize)
    if os.name == "posix":
        with open("/proc/self/status", encoding="utf-8") as status:
            for line in status:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) * 1024
    raise RuntimeError("RSS monitoring is not supported on this operating system.")


def run_benchmark(*, include_eda: bool = False, original: bool = False) -> dict[str, object]:
    sample = Path(__file__).resolve().parents[1] / "data" / "sample" / "UCI_Online_Retail.xlsx"
    baseline = _working_set_bytes()
    peak = [baseline]
    stop = threading.Event()

    def sample_memory() -> None:
        while not stop.is_set():
            peak[0] = max(peak[0], _working_set_bytes())
            stop.wait(0.05)

    monitor = threading.Thread(target=sample_memory, name="saleq-rss-monitor", daemon=True)
    monitor.start()
    started = time.perf_counter()
    output: dict[str, object] = {}
    try:
        dataset = load_dataset(
            sample.read_bytes(), sample.name, sheet_name="Online Retail",
            source="UCI Online Retail sample", trusted_sample=True,
        ) if original else load_sample()
        ingestion_seconds = time.perf_counter() - started
        source_digest = hashlib.sha256()
        for column in dataset.frame.columns:
            source_digest.update(pd.util.hash_pandas_object(dataset.frame[column], index=True).values.tobytes())
        source_digest_before = source_digest.hexdigest()
        mapping = {
            "order_id": "InvoiceNo", "product_id": "StockCode", "product_name": "Description",
            "quantity": "Quantity", "order_date": "InvoiceDate", "unit_price": "UnitPrice",
            "customer_id": "CustomerID", "country": "Country",
        }
        prep_started = time.perf_counter()
        result = run_preprocessing(
            dataset.frame,
            mapping,
            PreprocessingSettings(
                day_first=False,
                negative_quantity_semantics="return",
                cancellation_prefix_confirmed=True,
                confirm_financial_semantics=True,
            ),
            file_size_bytes=dataset.size_bytes,
        )
        preprocessing_seconds = time.perf_counter() - prep_started
        result_digest = hashlib.sha256()
        for column in dataset.frame.columns:
            result_digest.update(pd.util.hash_pandas_object(dataset.frame[column], index=True).values.tobytes())
        source_unchanged = source_digest_before == result_digest.hexdigest()
        status_counts = result.frame["sq_transaction_status"].value_counts(dropna=False).to_dict()
        preprocessing_peak = peak[0]
        eda_seconds = 0.0
        if include_eda:
            eda_start = time.perf_counter()
            schema = explorer_schema(result.frame, mapping, True)
            profile = profile_eda(result.frame, schema)
            observations = discoveries(result.frame, schema, profile, correlations(result.frame, schema.numeric))
            eda_seconds = time.perf_counter() - eda_start
            print(f"EDA profile rows={len(profile['coverage'])}, observations={len(observations)}")
        if not source_unchanged:
            raise AssertionError("Preprocessing changed the original sample source frame.")
        output = {
            "file_bytes": dataset.size_bytes,
            "rows": dataset.frame.shape[0],
            "source_columns": dataset.frame.shape[1],
            "ingestion_seconds": ingestion_seconds,
            "preprocessing_seconds": preprocessing_seconds,
            "eda_seconds": eda_seconds,
            "preprocessing_peak_rss_bytes": preprocessing_peak,
            "total_seconds": time.perf_counter() - started,
            "baseline_rss_bytes": baseline,
            "peak_rss_bytes": peak[0],
            "processed_rows": result.frame.shape[0],
            "prepared_columns": result.frame.shape[1],
            "status_counts": status_counts,
            "quality_before": result.comparison.quality_before,
            "quality_after": result.comparison.quality_after,
            "source_unchanged": source_unchanged,
        }
    finally:
        stop.set()
        monitor.join(timeout=2)
    output["peak_rss_bytes"] = max(int(output["peak_rss_bytes"]), peak[0])
    return output


def main() -> None:
    result = run_benchmark(include_eda=True)
    print(f"Source file bytes: {result['file_bytes']:,}")
    print(f"Rows x columns: {result['rows']:,} x {result['source_columns']}")
    print(f"Ingestion seconds: {result['ingestion_seconds']:.2f}")
    print(f"Preprocessing seconds: {result['preprocessing_seconds']:.2f}")
    print(f"EDA seconds: {result['eda_seconds']:.2f}")
    print(f"Preprocessing peak RSS MiB: {result['preprocessing_peak_rss_bytes'] / 1024**2:.1f}")
    print(f"Total seconds: {result['total_seconds']:.2f}")
    print(f"Baseline RSS MiB: {result['baseline_rss_bytes'] / 1024**2:.1f}")
    print(f"Peak RSS MiB: {result['peak_rss_bytes'] / 1024**2:.1f}")
    print(f"Peak RSS increase MiB: {(result['peak_rss_bytes'] - result['baseline_rss_bytes']) / 1024**2:.1f}")
    print(f"Processed shape: {result['processed_rows']:,} x {result['prepared_columns']}")
    print(f"Status counts: {result['status_counts']}")
    print(f"Quality score before/after: {result['quality_before']:.1f}/{result['quality_after']:.1f}")
    print(f"Original source columns unchanged: {result['source_unchanged']}")


if __name__ == "__main__":
    main()
