"""Full-scale performance and integrity regression for the bundled UCI sample."""

from __future__ import annotations

import pytest

from scripts.benchmark_preprocessing import run_benchmark


@pytest.mark.performance
def test_complete_uci_sample_preprocessing_performance(record_property: object) -> None:
    result = run_benchmark()
    print(
        "UCI benchmark: "
        f"ingest={result['ingestion_seconds']:.2f}s, "
        f"preprocess={result['preprocessing_seconds']:.2f}s, "
        f"total={result['total_seconds']:.2f}s, "
        f"baseline_RSS={result['baseline_rss_bytes'] / 1024**2:.1f}MiB, "
        f"peak_RSS={result['peak_rss_bytes'] / 1024**2:.1f}MiB, "
        f"status={result['status_counts']}, source_unchanged={result['source_unchanged']}"
    )
    record_property("full_sample_seconds", round(float(result["total_seconds"]), 2))  # type: ignore[operator]
    record_property("peak_working_set_mib", round(int(result["peak_rss_bytes"]) / 1024**2, 1))  # type: ignore[operator]
    assert result["rows"] == 541_909
    assert result["source_columns"] == 8
    assert result["processed_rows"] == 541_909
    assert result["source_unchanged"] is True
    counts = result["status_counts"]
    assert counts["Completed"] > 0  # type: ignore[index]
    assert counts["Cancelled"] > 0  # type: ignore[index]
    assert counts["Return/refund"] > 0  # type: ignore[index]
    assert result["quality_before"] == result["quality_after"]
    assert float(result["total_seconds"]) < 600
