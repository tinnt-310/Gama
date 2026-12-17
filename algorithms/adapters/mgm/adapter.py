"""MGM (Maximum Gain Message) DCOP adapter directly running external/pydcop (Maheswaran et al. 2004)."""
from __future__ import annotations

import collections
import random
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

from algorithms.interface import BaseBenchmarkAdapter, DecisionRequest, DecisionResponse

ROOT = Path(__file__).resolve().parents[3]
EXT_PYDCOP = ROOT / "external" / "pydcop"
if str(EXT_PYDCOP) not in sys.path:
    sys.path.insert(0, str(EXT_PYDCOP))

from pydcop.algorithms import AlgorithmDef, ComputationDef  # noqa: E402
from pydcop.algorithms.mgm import MgmComputation  # noqa: E402
from pydcop.computations_graph.constraints_hypergraph import VariableComputationNode  # noqa: E402
from pydcop.dcop.objects import Domain, Variable  # noqa: E402
from pydcop.dcop.relations import NAryMatrixRelation  # noqa: E402


class _InMemorySyncBus:
    """Deterministic in-memory message bus driving genuine pyDCOP MgmComputation agents."""

    def __init__(self, computations: dict[str, MgmComputation]) -> None:
        self.computations = computations
        self.queue: collections.deque[tuple[str, str, Any]] = collections.deque()
        self.messages_sent = 0

    def make_sender(self, sender_name: str):
        def _send(src: str, dest: str, msg: Any, prio: Any = None, on_error: Any = None) -> None:
            self.messages_sent += 1
            self.queue.append((sender_name, dest, msg))

        return _send

    def run(self, max_deliveries: int = 5000) -> int:
        for name, comp in self.computations.items():
            comp._msg_sender = self.make_sender(name)
            comp._finished = False
            comp.on_start()
        delivered = 0
        while self.queue and delivered < max_deliveries:
            sender, dest, msg = self.queue.popleft()
            target = self.computations.get(dest)
            if target is not None and not target._finished:
                target.on_message(sender, msg, delivered)
            delivered += 1
        return delivered


class MGMAdapter(BaseBenchmarkAdapter):
    """Original MGM implementation via external/pydcop (commit a51cc3f7d8ef, BSD-3-Clause).

    Models EV charging station coordination as a Distributed Constraint Optimization
    Problem (DCOP) with:
      - Decision variables: requesting EV `ev_0` (+ concurrent cohort EVs, or a
        congestion-coupled peer representing active pending station exposure), each
        with domain = feasible station IDs.
      - Unary cost relations: observable decision-time cost (travel + queue wait +
        charging time in minutes) per feasible station.
      - Binary congestion-coupling relations: pairwise congestion penalty when two
        coordinating EVs select the same station `s`, proportional to incremental
        queueing delay `charge_min / capacity_ports`.
    Executes genuine `pydcop.algorithms.mgm.MgmComputation` VALUE / GAIN cycles.
    """

    name = "mgm"
    classification = "Original Implementation"
    source_repo = "https://github.com/Orange-OpenSource/pyDcop.git"
    source_commit = "a51cc3f7d8ef9ee1f863beeca4ad60490862d2ed"
    supported_modes = ("fixed_station", "mobile_robot")

    def __init__(self, stop_cycle: int = 12, break_mode: str = "lexic", congestion_weight: float = 1.0) -> None:
        self.stop_cycle = int(stop_cycle)
        self.break_mode = str(break_mode)
        self.congestion_weight = float(congestion_weight)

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

        rng_state = random.getstate()
        random.seed(request.seed + hash(request.request_id) % (2**31))
        try:
            feasible_sids = [s.sid for s in feasible]
            domain = Domain("stations", "station_id", feasible_sids)
            unary_costs = np.array(
                [s.travel_time_min + s.estimated_wait_min + s.estimated_charge_min for s in feasible],
                dtype=float,
            )
            # Initial value = lowest-cost feasible station (or deterministic seed choice)
            init_sid = feasible_sids[int(np.argmin(unary_costs))]
            var0 = Variable("ev_0", domain, initial_value=init_sid)
            u0 = NAryMatrixRelation([var0], unary_costs, name="u_ev_0")

            variables = [var0]
            constraints_by_var: dict[str, list[Any]] = {"ev_0": [u0]}

            # Add pairwise congestion peers if cohort requests exist OR pending exposure > 0
            peers_spec: list[tuple[str, list[float], int]] = []
            if request.cohort_requests:
                for idx, peer in enumerate(request.cohort_requests, start=1):
                    p_costs = peer.get("unary_costs")
                    if p_costs and len(p_costs) == len(feasible_sids):
                        peers_spec.append((f"ev_{idx}", [float(x) for x in p_costs], feasible_sids[int(np.argmin(p_costs))]))
            else:
                # Represent highest-exposure competing station load as a coordinating peer agent
                exposed = [s for s in feasible if s.pending_exposure > 0]
                if exposed:
                    # Peer prefers stations with currently active exposure (models competing concurrent demand)
                    p_costs = [
                        (0.0 if s.pending_exposure > 0 else 10.0) + s.travel_time_min + s.estimated_wait_min
                        for s in feasible
                    ]
                    peers_spec.append(("peer_exposure", p_costs, feasible_sids[int(np.argmin(p_costs))]))

            n_dom = len(feasible_sids)
            for pname, p_costs, p_init in peers_spec:
                pvar = Variable(pname, domain, initial_value=p_init)
                variables.append(pvar)
                up = NAryMatrixRelation([pvar], np.asarray(p_costs, dtype=float), name=f"u_{pname}")
                # Pairwise congestion coupling: penalty when both agents pick same station s
                mat = np.zeros((n_dom, n_dom), dtype=float)
                for i, s in enumerate(feasible):
                    mat[i, i] = self.congestion_weight * (s.estimated_charge_min / max(1, s.capacity_ports))
                pair_rel = NAryMatrixRelation([var0, pvar], mat, name=f"cong_ev_0_{pname}")
                constraints_by_var["ev_0"].append(pair_rel)
                constraints_by_var[pname] = [up, pair_rel]

            algo_def = AlgorithmDef.build_with_default_param(
                "mgm",
                params={"stop_cycle": self.stop_cycle, "break_mode": self.break_mode},
                mode="min",
            )
            comps: dict[str, MgmComputation] = {}
            for var in variables:
                node = VariableComputationNode(var, constraints_by_var[var.name])
                cdef = ComputationDef(node, algo_def)
                comps[var.name] = MgmComputation(cdef)

            bus = _InMemorySyncBus(comps)
            delivered = bus.run()
            selected_sid = int(comps["ev_0"].current_value)
            scores = {s.sid: float(unary_costs[i]) for i, s in enumerate(feasible)}
            converged = bool(comps["ev_0"]._finished or len(bus.queue) == 0)
            return DecisionResponse(
                selected_sid=selected_sid,
                algorithm=self.name,
                classification=self.classification,
                source_commit=self.source_commit,
                runtime_ms=(time.perf_counter() - t0) * 1000.0,
                iterations=int(getattr(comps["ev_0"], "cycle_count", 1)),
                converged=converged,
                scores=scores,
                metadata={
                    "backend": "external/pydcop/pydcop/algorithms/mgm.py",
                    "num_variables": len(variables),
                    "messages_delivered": delivered,
                    "current_cost": float(comps["ev_0"].current_cost) if comps["ev_0"].current_cost is not None else None,
                },
            )
        finally:
            random.setstate(rng_state)
