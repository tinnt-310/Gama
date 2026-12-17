"""Standardized decision interface shared by RANR-AW, Nearest, and all external benchmark adapters.

Guarantees identical decision-time inputs (no future-information leakage), explicit
scenario compatibility enforcement, and uniform decision/runtime metadata.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


class IncompatibleScenarioError(ValueError):
    """Raised when an algorithm is scientifically incompatible with the requested infrastructure mode."""


@dataclass(frozen=True)
class StationObservation:
    """Decision-time observable state of a single charging station (zero future knowledge)."""

    sid: int
    name: str
    travel_time_min: float          # < 0.0 means unreachable / infeasible
    travel_distance_m: float
    queue_length: int
    capacity_ports: int             # fixed ports or available mobile robot count
    max_power_kw: float
    mean_power_kw: float
    estimated_wait_min: float       # queue-based wait estimate observable at decision time
    estimated_charge_min: float     # energy / (eta * min(ev_max_kw, station_max_kw))
    utilization: float              # busy_ratio in [0, 1]
    load_index: float               # normalized workload observable at decision time
    arrival_rate: float = 0.0       # observed recent arrival rate (veh/min)
    pending_exposure: int = 0       # active recommended EVs observable via protocol (0 if none)


@dataclass(frozen=True)
class DecisionRequest:
    """Single EV charging request (or synchronous cohort of simultaneous requests) at time `sim_time_min`."""

    request_id: str
    sim_time_min: float
    scenario_mode: str              # "fixed_station" or "mobile_robot"
    ev_soc: float                   # state of charge in [0, 1]
    requested_energy_kwh: float
    ev_max_kw: float
    driver_context: str             # "private", "taxi", or "default"
    stations: tuple[StationObservation, ...]
    seed: int = 0
    # Optional batch peers arriving within the same decision step (for multi-agent DCOP/COHDA/I-EPOS)
    cohort_requests: tuple[dict[str, Any], ...] = ()

    @property
    def feasible_stations(self) -> list[StationObservation]:
        return [s for s in self.stations if s.travel_time_min >= 0.0 and s.capacity_ports > 0]


@dataclass
class DecisionResponse:
    """Standardized output returned to the GAMA simulation environment."""

    selected_sid: int               # -1 if no feasible station exists
    algorithm: str
    classification: str             # Original Implementation | Faithful Reproduction | Adapted Implementation | Incompatible
    source_commit: str
    runtime_ms: float
    iterations: int = 0
    converged: bool = True
    scores: dict[int, float] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)


class BaseBenchmarkAdapter(ABC):
    """Base class for all benchmark decision adapters."""

    name: str = ""
    classification: str = ""
    source_repo: str = ""
    source_commit: str = ""
    supported_modes: tuple[str, ...] = ("fixed_station", "mobile_robot")

    def check_compatibility(self, scenario_mode: str) -> None:
        if scenario_mode not in self.supported_modes:
            raise IncompatibleScenarioError(
                f"Algorithm '{self.name}' is incompatible with scenario '{scenario_mode}' "
                f"(supported: {self.supported_modes}). Never force an incompatible method."
            )

    def reset(self, seed: int = 0) -> None:
        """Reset per-episode internal state (e.g., online bandit posteriors or caches)."""

    def observe_outcome(self, sid: int, observed_wait_min: float, observed_power_kw: float) -> None:
        """Optional causal feedback hook invoked ONLY after a charging session completes (no future info)."""

    @abstractmethod
    def select(self, request: DecisionRequest) -> DecisionResponse:
        """Select a feasible charging station using only information present in `request`."""
