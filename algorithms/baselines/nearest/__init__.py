"""Canonical Nearest (Shortest Directed Road-Network Distance) baseline specification."""
from __future__ import annotations

METHOD_SPEC = {
    "id": "nearest",
    "display_name": "Nearest (Shortest Path)",
    "classification": "Native Baseline (GAMA Directed Road-Network Distance)",
    "supported_modes": ("fixed_station", "mobile_robot"),
    "native_gama_policy": {
        "method": "RANR-AW",
        "recommendation_method": "Shortest Path",
        "incremental_externality": False,
    },
    "definition": "Shortest feasible directed road-network distance; not Euclidean and not queue-aware.",
}
