"""Unified benchmark adapter registry."""
from __future__ import annotations

from typing import Any

from algorithms.interface import BaseBenchmarkAdapter


def create_adapter(name: str, **kwargs: Any) -> BaseBenchmarkAdapter:
    """Instantiate a benchmark adapter by canonical ID."""
    key = name.strip().lower()
    if key == "cohda":
        from algorithms.adapters.cohda import COHDAAdapter
        return COHDAAdapter(**kwargs)
    if key in ("decharge", "iepos"):
        from algorithms.adapters.decharge import DEChargeAdapter
        return DEChargeAdapter(**kwargs)
    if key == "mgm":
        from algorithms.adapters.mgm import MGMAdapter
        return MGMAdapter(**kwargs)
    if key == "master":
        from algorithms.adapters.master import MASTERAdapter
        return MASTERAdapter(**kwargs)
    if key == "semi_bandit":
        from algorithms.adapters.semi_bandit import SemiBanditAdapter
        return SemiBanditAdapter(**kwargs)
    if key == "evquarium":
        from algorithms.adapters.evquarium import EVQUARIUMAdapter
        return EVQUARIUMAdapter(**kwargs)
    if key in ("drl_evcs_dqn", "dqn"):
        from algorithms.adapters.drl_evcs import DRLEVCSAdapter
        return DRLEVCSAdapter(variant="dqn", **kwargs)
    if key in ("drl_evcs_ddqn", "ddqn"):
        from algorithms.adapters.drl_evcs import DRLEVCSAdapter
        return DRLEVCSAdapter(variant="ddqn", **kwargs)
    if key in ("drl_evcs_ppo", "ppo"):
        from algorithms.adapters.drl_evcs import DRLEVCSAdapter
        return DRLEVCSAdapter(variant="ppo", **kwargs)
    raise ValueError(f"Unknown external benchmark adapter: {name!r}")


AVAILABLE_ADAPTERS = (
    "cohda",
    "decharge",
    "mgm",
    "master",
    "semi_bandit",
    "evquarium",
    "drl_evcs_dqn",
    "drl_evcs_ddqn",
    "drl_evcs_ppo",
)
