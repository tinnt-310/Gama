"""EVQUARIUM M/D/c + MSA User Equilibrium baseline (BUILT@NYU).

Fixed Station ONLY — explicitly INCOMPATIBLE with Mobile Robot because M/D/c assumes
stationary fixed-capacity chargers without mobile robot battery depletion or dock recharging.
"""
from __future__ import annotations

import math
import time

import numpy as np

from algorithms.interface import BaseBenchmarkAdapter, DecisionRequest, DecisionResponse


def mdc_wait_minutes(arrival_rate_per_min: float, service_time_min: float, c_ports: int) -> float:
    """Cosmetatos / EVQUARIUM M/D/c expected queueing wait time approximation (minutes)."""
    c = max(1, int(c_ports))
    mu = 1.0 / max(1e-6, service_time_min)
    rho = max(0.0, arrival_rate_per_min / (c * mu))
    if rho >= 0.98:
        # Saturated regime soft barrier matching EVQUARIUM congestion cap
        return service_time_min * (1.0 + 10.0 * (rho - 0.98) + 25.0 * (rho - 0.98) ** 2)
    # Erlang-C M/M/c waiting probability
    a = c * rho
    sum_terms = sum((a**k) / math.factorial(k) for k in range(c))
    last_term = (a**c) / (math.factorial(c) * max(1e-9, 1.0 - rho))
    p_wait = last_term / max(1e-12, sum_terms + last_term)
    wq_mmc = p_wait / max(1e-9, c * mu * (1.0 - rho))
    # Cosmetatos M/D/c correction factor (~0.5 for deterministic service times)
    return 0.5 * wq_mmc


class EVQUARIUMAdapter(BaseBenchmarkAdapter):
    """Adapted Static Equilibrium M/D/c + MSA baseline from external/evquarium (commit 27c8329cf1a5).

    Strictly limited to `fixed_station`. Raises `IncompatibleScenarioError` if called on `mobile_robot`.
    """

    name = "evquarium"
    classification = "Adapted Static Equilibrium Baseline"
    source_repo = "https://github.com/BUILTNYU/EVQUARIUM.git"
    source_commit = "27c8329cf1a5bb5e8f0420890268414878981208"
    supported_modes = ("fixed_station",)

    def __init__(self, msa_iterations: int = 15) -> None:
        self.msa_iterations = int(msa_iterations)

    def select(self, request: DecisionRequest) -> DecisionResponse:
        self.check_compatibility(request.scenario_mode)
        t0 = time.perf_counter()
        feasible = request.feasible_stations
        if not feasible:
            return DecisionResponse(
                selected_sid=-1,
                algorithm=self.name,
                classification=self.classification,
                source_commit=self.source_commit,
                runtime_ms=(time.perf_counter() - t0) * 1000.0,
                converged=True,
                metadata={"reason": "no_feasible_station"},
            )

        # Run Method of Successive Averages (MSA) over current observable arrival rates
        # to compute M/D/c user-equilibrium generalized access time (travel + M/D/c wait + charge)
        n = len(feasible)
        base_rates = np.array([max(1e-4, s.arrival_rate) for s in feasible], dtype=float)
        # Incremental marginal demand represented by this request over a 15-min window
        delta_rate = 1.0 / 15.0
        probs = np.full(n, 1.0 / n, dtype=float)
        costs = np.zeros(n, dtype=float)
        for it in range(1, self.msa_iterations + 1):
            for i, s in enumerate(feasible):
                eff_rate = base_rates[i] + probs[i] * delta_rate
                wq = mdc_wait_minutes(eff_rate, s.estimated_charge_min, s.capacity_ports)
                costs[i] = s.travel_time_min + max(wq, s.estimated_wait_min) + s.estimated_charge_min
            best = int(np.argmin(costs))
            aux = np.zeros(n, dtype=float)
            aux[best] = 1.0
            step = 1.0 / (it + 1.0)
            probs = (1.0 - step) * probs + step * aux

        best_idx = int(np.argmax(probs))
        selected_sid = feasible[best_idx].sid
        scores = {s.sid: float(costs[i]) for i, s in enumerate(feasible)}
        return DecisionResponse(
            selected_sid=selected_sid,
            algorithm=self.name,
            classification=self.classification,
            source_commit=self.source_commit,
            runtime_ms=(time.perf_counter() - t0) * 1000.0,
            iterations=self.msa_iterations,
            converged=True,
            scores=scores,
            metadata={
                "backend": "external/evquarium (M/D/c + MSA)",
                "equilibrium_prob": float(probs[best_idx]),
                "mobile_robot_compatible": False,
            },
        )
