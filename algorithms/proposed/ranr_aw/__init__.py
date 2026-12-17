"""Canonical RANR-AW proposed method specification (native GAMA + Java kernel)."""
from __future__ import annotations

METHOD_SPEC = {
    "id": "ranr_aw",
    "display_name": "RANR-AW",
    "classification": "Proposed Method (Native GAMA + Java Kernel)",
    "supported_modes": ("fixed_station", "mobile_robot"),
    "native_gama_policy": {
        "method": "RANR-AW",
        "recommendation_method": "RANR-AW",
        "incremental_externality": True,
        "p2p_protocol": "delta_ttl",
        "p2p_keyframe_every": 6,
        "state_mode": "repaired",
        "cost_mode": "k0_linear",
        "policy_mode": "r2_exposure_argmin",
        "use_nominal_prior": False,
        "margin_delta": 0.015,
    },
    "components": [
        "Decentralized coordination",
        "Delta-TTL P2P",
        "Monte Carlo prediction",
        "Incremental DES (M4)",
        "Counterfactual congestion externality",
        "Risk-aware cost function",
        "Non-compliance-aware recommendation",
        "Probabilistic exposure update",
        "Adaptive Linear-Softmax weights (Separate 20p)",
        "Offline CMA-ES training",
    ],
}
