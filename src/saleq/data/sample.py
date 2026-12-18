"""Verified, project-bundled sample loader; uploads still use standard ingestion."""
import hashlib
import json
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

import pandas as pd
import numpy as np
from saleq.data.ingestion import DatasetLoadError, LoadedDataset, load_dataset

ROOT = Path(__file__).resolve().parents[3] / "data" / "sample"
ORIGINAL_SHA = "43465a06f2ccf7c8b5bd2892bc7defb52f97487934fe93b16ae4c3936424676d"


@lru_cache(maxsize=1)
def _public_sample() -> LoadedDataset:
    workbook = ROOT / "UCI_Online_Retail.xlsx"
    snapshot = ROOT / "UCI_Online_Retail.parquet"
    manifest = ROOT / "snapshot.json"
    if not snapshot.is_file() or not manifest.is_file():
        return load_dataset(workbook.read_bytes(), workbook.name, sheet_name="Online Retail",
                            source="UCI Online Retail sample", trusted_sample=True)
    metadata = json.loads(manifest.read_text(encoding="utf-8"))
    if metadata["source_sha256"] != ORIGINAL_SHA or hashlib.sha256(snapshot.read_bytes()).hexdigest() != metadata["snapshot_sha256"]:
        raise DatasetLoadError("The bundled sample snapshot failed its integrity check.")
    frame = pd.read_parquet(snapshot)
    for column in metadata.get("object_columns", []):
        frame[column] = frame[column].map(lambda value: np.nan if value == "null" else json.loads(value)).astype(metadata.get("object_dtypes", {}).get(column, "object"))
    if frame.shape != (541909, 8) or list(frame) != metadata["columns"]:
        raise DatasetLoadError("The bundled sample snapshot has unexpected dimensions.")
    return LoadedDataset(frame, workbook.name, metadata["source_bytes"], ORIGINAL_SHA,
                         "UCI Online Retail sample (verified snapshot)", "Online Retail")


def load_sample() -> LoadedDataset:
    """Share only the licensed public source buffers; each caller owns its frame.

    Pinned pandas 3 enables Copy-on-Write, so cell or column mutations in a
    returned frame cannot modify the cached public source or another session.
    Uploaded data and prepared results never enter this cache.
    """
    sample = _public_sample()
    return replace(sample, frame=sample.frame.copy(deep=False))
