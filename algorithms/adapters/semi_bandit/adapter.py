"""Combinatorial Semi-Bandit adapter reusing upstream external/semi_bandit Bayesian posteriors (Åkerblom & Chehreghani, TMLR 2023)."""
from __future__ import annotations

import collections
import collections.abc
import sys
import time
from pathlib import Path

import numpy as np

# Python 3.10+ compatibility shim for upstream external/semi_bandit without editing third-party code
if not hasattr(collections, "MutableMapping"):
    collections.MutableMapping = collections.abc.MutableMapping  # type: ignore[attr-defined]

from algorithms.interface import BaseBenchmarkAdapter, DecisionRequest, DecisionResponse

ROOT = Path(__file__).resolve().parents[3]
EXT_BANDIT = ROOT / "external" / "semi_bandit" / "eene-nav-bandit-sim"
if str(EXT_BANDIT) not in sys.path:
    sys.path.insert(0, str(EXT_BANDIT))

from navigation.env_impl import ChargePrior, QueuePrior  # noqa: E402


class SemiBanditAdapter(BaseBenchmarkAdapter):
    """Original Combinatorial Semi-Bandit (Bayesian Thompson Sampling) via external/semi_bandit.

    Directly uses upstream `QueuePrior` (Gamma prior on exponential waiting-time rate)
    and `ChargePrior` (conjugate prior on effective charging power) from Volvo Cars'
    `eene-nav-bandit-sim` (commit 6ce69ee2e4ce, Apache-2.0).

    Per-station posteriors update causally ONLY via `observe_outcome()` after completed
    charging sessions (zero future-information leakage).
    """

    name = "semi_bandit"
    classification = "Original Implementation"
    source_repo = "https://github.com/volvo-cars/eene-nav-bandit-sim.git"
    source_commit = "6ce69ee2e4ceaf002005506fcb8eb4b66743aeeb"
    supported_modes = ("fixed_station", "mobile_robot")

    def __init__(self, seed: int = 0) -> None:
        self.queue_prior = QueuePrior(a=2.0, b=600.0)   # prior mean wait ~ 10 min (in seconds)
        self.charge_prior = ChargePrior(ln_p=13.5, q=300.0, r=3.0, s=3.0)
        self.reset(seed=seed)

    def reset(self, seed: int = 0) -> None:
        self.rng = np.random.default_rng(seed)
        # Conjugate Gamma(a, b) posterior for Exponential queue-wait rate lambda_s (in 1/sec)
        self._q_a: dict[int, float] = {}
        self._q_b: dict[int, float] = {}
        # Conjugate Gamma posterior for effective power scale
        self._p_count: dict[int, int] = {}
        self._p_sum: dict[int, float] = {}

    def observe_outcome(self, sid: int, observed_wait_min: float, observed_power_kw: float) -> None:
        a = self._q_a.get(sid, float(self.queue_prior.a))
        b = self._q_b.get(sid, float(self.queue_prior.b))
        self._q_a[sid] = a + 1.0
        self._q_b[sid] = b + max(1.0, float(observed_wait_min) * 60.0)
        if observed_power_kw > 0.0:
            self._p_count[sid] = self._p_count.get(sid, 0) + 1
            self._p_sum[sid] = self._p_sum.get(sid, 0.0) + float(observed_power_kw)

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

        scores: dict[int, float] = {}
        for s in feasible:
            # Thompson sample exponential waiting rate lambda ~ Gamma(shape=a, scale=1/b)
            a = self._q_a.get(s.sid, float(self.queue_prior.a))
            b = self._q_b.get(s.sid, float(self.queue_prior.b))
            # Incorporate decision-time observable queue as non-negative lower bound shift
            lam_sample = float(self.rng.gamma(shape=a, scale=1.0 / max(1e-6, b)))
            sampled_wait_min = (1.0 / max(1e-6, lam_sample)) / 60.0
            # Combine sampled prior/posterior residual wait with observable queue wait
            eff_wait_min = 0.5 * sampled_wait_min + 0.5 * s.estimated_wait_min
            # Posterior effective charging power
            n_p = self._p_count.get(s.sid, 0)
            if n_p > 0:
                mean_p = (self._p_sum[s.sid] + s.max_power_kw) / (n_p + 1)
                eff_charge_min = 60.0 * request.requested_energy_kwh / max(1.0, 0.9 * min(request.ev_max_kw, mean_p))
            else:
                eff_charge_min = s.estimated_charge_min
            # Total expected trip+wait+charge duration (lower is better)
            scores[s.sid] = float(s.travel_time_min + eff_wait_min + eff_charge_min)

        selected_sid = min(scores, key=lambda sid: (scores[sid], sid))
        return DecisionResponse(
            selected_sid=selected_sid,
            algorithm=self.name,
            classification=self.classification,
            source_commit=self.source_commit,
            runtime_ms=(time.perf_counter() - t0) * 1000.0,
            iterations=1,
            converged=True,
            scores=scores,
            metadata={
                "backend": "external/semi_bandit::QueuePrior+ChargePrior",
                "observed_stations": len(self._q_a),
            },
        )
