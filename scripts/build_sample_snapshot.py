"""Rebuild the licensed sample snapshot and verify round-trip equality."""
import hashlib
import json
from pathlib import Path

import pandas as pd
import numpy as np
from saleq.data.ingestion import load_dataset

ROOT = Path(__file__).resolve().parents[1] / "data" / "sample"
if __name__ == "__main__":
    original = ROOT / "UCI_Online_Retail.xlsx"
    payload = original.read_bytes()
    dataset = load_dataset(payload, original.name, trusted_sample=True, sheet_name="Online Retail")
    target = ROOT / "UCI_Online_Retail.parquet"
    encoded = dataset.frame.copy(deep=False)
    object_columns = [c for c in encoded if str(encoded[c].dtype) in {"object", "str"}]
    object_dtypes = {c: str(encoded[c].dtype) for c in object_columns}
    for column in object_columns:
        encoded[column] = encoded[column].map(lambda value: json.dumps(None if pd.isna(value) else value, ensure_ascii=False))
    encoded.to_parquet(target, compression="zstd", index=False)
    restored = pd.read_parquet(target)
    for column in object_columns:
        restored[column] = restored[column].map(lambda value: np.nan if value == "null" else json.loads(value)).astype(object_dtypes[column])
    pd.testing.assert_frame_equal(dataset.frame, restored, check_exact=True)
    manifest = {"source_sha256": hashlib.sha256(payload).hexdigest(),
                "source_bytes": len(payload), "snapshot_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                "rows": len(restored), "columns": list(restored.columns), "object_columns": object_columns, "object_dtypes": object_dtypes}
    (ROOT / "snapshot.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(manifest)
    print(dataset.frame.dtypes)
