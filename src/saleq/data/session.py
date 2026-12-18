"""Session-local dataset lifecycle; switching data invalidates all derivatives."""

from __future__ import annotations

from collections.abc import MutableMapping
from typing import Any

from saleq.data.ingestion import LoadedDataset


DATASET_KEY = "saleq_dataset"
MAPPING_KEY = "saleq_confirmed_mapping"
PROFILE_KEY = "saleq_dataset_profile"
CAPABILITIES_KEY = "saleq_dataset_capabilities"
FILTERS_KEY = "saleq_dataset_filters"
DERIVED_KEY = "saleq_derived_results"
UPLOAD_EPOCH_KEY = "saleq_upload_epoch"
PREPROCESSING_KEY = "saleq_preprocessing_result"
PREPROCESSING_AUDIT_KEY = "saleq_preprocessing_audit"
PREPARED_CAPABILITIES_KEY = "saleq_prepared_capabilities"

_DATASET_STATE_KEYS = {
    DATASET_KEY,
    MAPPING_KEY,
    PROFILE_KEY,
    CAPABILITIES_KEY,
    FILTERS_KEY,
    DERIVED_KEY,
    PREPROCESSING_KEY,
    PREPROCESSING_AUDIT_KEY,
    PREPARED_CAPABILITIES_KEY,
    "saleq_mapping_suggestions",
    "saleq_mapping_confirmation",
    "saleq_profile_mapping",
    "saleq_sample_requested",
    "saleq_cleaning_recommendations",
}


def clear_preprocessing(state: MutableMapping[str, Any]) -> None:
    """Reset to the immutable uploaded frame and invalidate all later analyses."""
    state["saleq_eda_epoch"] = int(state.get("saleq_eda_epoch", 0)) + 1
    for key in list(state):
        if key.startswith(("eda_filters_", "business_")):
            state.pop(key, None)
    for key in (PREPROCESSING_KEY, PREPROCESSING_AUDIT_KEY, PREPARED_CAPABILITIES_KEY, DERIVED_KEY, FILTERS_KEY):
        state.pop(key, None)


def _clear_derived_state(state: MutableMapping[str, Any]) -> None:
    clear_preprocessing(state)
    for key in _DATASET_STATE_KEYS:
        state.pop(key, None)


def replace_dataset(state: MutableMapping[str, Any], dataset: LoadedDataset) -> None:
    """Replace the session dataset and clear mappings, profiles, and results."""
    _clear_derived_state(state)
    state[DATASET_KEY] = dataset
    state[UPLOAD_EPOCH_KEY] = int(state.get(UPLOAD_EPOCH_KEY, 0)) + 1


def remove_dataset(state: MutableMapping[str, Any]) -> None:
    """Forget the current dataset and all derived state for this session."""
    _clear_derived_state(state)
    state[UPLOAD_EPOCH_KEY] = int(state.get(UPLOAD_EPOCH_KEY, 0)) + 1


def session_dataset(state: MutableMapping[str, Any]) -> LoadedDataset | None:
    value = state.get(DATASET_KEY)
    return value if isinstance(value, LoadedDataset) else None
