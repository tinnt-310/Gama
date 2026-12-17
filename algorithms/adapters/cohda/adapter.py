"""COHDA adapter directly executing upstream distributed-resource-optimization (Hinrichs et al. 2014)."""
from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

from algorithms.interface import BaseBenchmarkAdapter, DecisionRequest, DecisionResponse

ROOT = Path(__file__).resolve().parents[3]
EXT_COHDA = ROOT / "external" / "cohda_dro"
if str(EXT_COHDA) not in sys.path:
    sys.path.insert(0, str(EXT_COHDA))

from distributed_resource_optimization import (  # noqa: E402
    create_cohda_participant,
    create_cohda_start_message,
    start_distributed_optimization,
)


class COHDAAdapter(BaseBenchmarkAdapter):
    """Original COHDA implementation via external/cohda_dro (commit 06d6a5b057cc).

    Formulates EV station selection as a multi-agent combinatorial schedule matching
    problem: the requesting EV (plus any concurrent cohort EVs or virtual active-load
    background agent) chooses a discrete station schedule vector of length S+1:
      - dims 0..S-1: normalized post-assignment station load increment (to match a
        uniform balanced target load profile across stations);
      - dim S: local discomfort (travel + estimated wait + charging time, hours)
        with target 0.0 and weight `discomfort_weight`.
    Runs the genuine Hinrichs et al. (2014) COHDA perceive -> decide -> act protocol
    over `SimpleCarrier` until convergence.
    """

    name = "cohda"
    classification = "Original Implementation"
    source_repo = "https://github.com/Digitalized-Energy-Systems/distributed-resource-optimization.git"
    source_commit = "06d6a5b057ccc68f9fb71c40e7eb11974ce0b42e"
    supported_modes = ("fixed_station", "mobile_robot")

    def __init__(self, discomfort_weight: float = 1.0, balance_weight: float = 1.0) -> None:
        self.discomfort_weight = float(discomfort_weight)
        self.balance_weight = float(balance_weight)

    def _build_schedules(self, request: DecisionRequest) -> tuple[list[int], list[list[float]], list[float], list[float]]:
        n_stations = len(request.stations)
        feasible = request.feasible_stations
        base_loads = np.array([max(0.0, s.load_index) for s in request.stations], dtype=float)
        # Target: evenly balanced station loads + zero local discomfort
        avg_added = np.mean([
            (s.estimated_charge_min / 60.0) / max(1, s.capacity_ports) for s in feasible
        ])
        target_load = float(np.mean(base_loads)) + float(avg_added) / max(1, n_stations)
        target_schedule = [target_load] * n_stations + [0.0]
        weights = [self.balance_weight] * n_stations + [self.discomfort_weight]

        feasible_sids: list[int] = []
        ev_schedules: list[list[float]] = []
        for s in feasible:
            added_load = (s.estimated_charge_min / 60.0) / max(1, s.capacity_ports)
            discomfort_hr = (s.travel_time_min + s.estimated_wait_min + s.estimated_charge_min) / 60.0
            vec = [0.0] * (n_stations + 1)
            vec[s.sid] = added_load
            vec[n_stations] = discomfort_hr
            feasible_sids.append(s.sid)
            ev_schedules.append(vec)
        return feasible_sids, ev_schedules, target_schedule, weights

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

        n_stations = len(request.stations)
        feasible_sids, ev_schedules, target_schedule, weights = self._build_schedules(request)
        base_loads = [max(0.0, s.load_index) for s in request.stations] + [0.0]

        # 1-indexed participant IDs (cohda_dro maps participant_id k -> row k-1):
        # Participant 1: fixed background network load state (single schedule = current observable station loads)
        # Participant 2: requesting EV with one schedule per feasible station
        # Participants 3..: any simultaneous cohort EVs in the same tick
        participants = [
            create_cohda_participant(1, [base_loads]),
            create_cohda_participant(2, ev_schedules),
        ]
        for idx, peer in enumerate(request.cohort_requests, start=3):
            peer_schedules = peer.get("schedules")
            if peer_schedules:
                participants.append(create_cohda_participant(idx, peer_schedules))

        start_msg = create_cohda_start_message(target_schedule, weights)

        async def _run() -> Any:
            await start_distributed_optimization(participants, start_msg)
            return participants[1].memory.solution_candidate

        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None
        if loop and loop.is_running():
            # Fallback if invoked inside an already-running event loop
            new_loop = asyncio.new_event_loop()
            try:
                candidate = new_loop.run_until_complete(_run())
            finally:
                new_loop.close()
        else:
            candidate = asyncio.run(_run())

        chosen_vec = candidate.schedules[1]
        # Match chosen schedule back to its feasible station ID
        best_idx = 0
        best_dist = float("inf")
        for idx, sched in enumerate(ev_schedules):
            dist = float(np.sum(np.abs(np.asarray(sched) - np.asarray(chosen_vec))))
            if dist < best_dist:
                best_dist = dist
                best_idx = idx
        selected_sid = feasible_sids[best_idx]

        # Compute per-station COHDA performance for diagnostic transparency
        target_arr = np.asarray(target_schedule, dtype=float)
        w_arr = np.asarray(weights, dtype=float)
        base_arr = np.asarray(base_loads, dtype=float)
        scores = {}
        for sid, sched in zip(feasible_sids, ev_schedules):
            agg = base_arr + np.asarray(sched, dtype=float)
            scores[sid] = float(np.sum(w_arr * np.abs(agg - target_arr)))

        runtime_ms = (time.perf_counter() - t0) * 1000.0
        return DecisionResponse(
            selected_sid=selected_sid,
            algorithm=self.name,
            classification=self.classification,
            source_commit=self.source_commit,
            runtime_ms=runtime_ms,
            iterations=int(participants[1].memory.system_config.schedule_choices[2].counter),
            converged=candidate is not None,
            scores=scores,
            metadata={
                "cohda_perf": float(candidate.perf) if candidate is not None else None,
                "num_participants": len(participants),
                "backend": "external/cohda_dro",
            },
        )
