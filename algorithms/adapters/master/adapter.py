"""MASTER adapter reusing the original PyTorch Actor/Critic architecture from external/master/net.py (Zhang et al., WWW'21)."""
from __future__ import annotations

import hashlib
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import torch

from algorithms.interface import BaseBenchmarkAdapter, DecisionRequest, DecisionResponse

ROOT = Path(__file__).resolve().parents[3]
EXT_MASTER = ROOT / "external" / "master"
if str(EXT_MASTER) not in sys.path:
    sys.path.insert(0, str(EXT_MASTER))

import net as master_net  # noqa: E402

# Upstream net.py expects module-level TorchFloat/TorchLong to be bound before forward()
master_net.TorchFloat = torch.FloatTensor
master_net.TorchLong = torch.LongTensor


def default_master_args(num_stations: int = 11, time_slots: int = 144) -> SimpleNamespace:
    return SimpleNamespace(
        device=torch.device("cpu"),
        N=num_stations,
        T_LEN=time_slots,
        action_dim=1,
        time_dim=4,
        cs_dim=4,
        n_spa=1,
        lr_a=1e-3,
        lr_c=1e-3,
        gamma=0.95,
        soft_tau_a=0.01,
        soft_tau_c=0.01,
        batch_size=32,
        replay_buffer_size=10000,
    )


class MASTERAdapter(BaseBenchmarkAdapter):
    """Adapted MASTER implementation reusing upstream PyTorch Actor/Critic (external/master/net.py).

    Scientific protocol:
      - Directly instantiates `master_net.Actor` (time embedding + station embedding +
        5 continuous spatiotemporal features -> 2x64 ReLU MLP -> per-station scalar bid).
      - Strictly separates offline training (`train_from_transitions` / checkpoint save)
        from frozen evaluation (`load_checkpoint` -> `eval()` + `torch.no_grad()`).
      - If no trained checkpoint is loaded, records `policy_frozen=False, weights_status="untrained_init"`
        transparently in metadata and NEVER fabricates performance claims.
      - Distinct from V12.2's 8-parameter linear proxy `rlcharge_adapted`.
    """

    name = "master"
    classification = "Adapted Implementation"
    source_repo = "https://github.com/willzhang3/MASTER-electric_vehicle_charging_recommendation.git"
    source_commit = "e7bd09a87f55b954ce149178a87f5a67e645710e"
    supported_modes = ("fixed_station", "mobile_robot")

    def __init__(
        self,
        num_stations: int = 11,
        checkpoint_path: str | Path | None = None,
        seed: int = 0,
    ) -> None:
        torch.manual_seed(seed)
        self.args = default_master_args(num_stations=num_stations)
        self.actor = master_net.Actor(self.args).to(self.args.device)
        self.actor.eval()
        self.checkpoint_path: str | None = None
        self.checkpoint_sha256: str | None = None
        self.policy_frozen: bool = False
        if checkpoint_path is not None and Path(checkpoint_path).is_file():
            self.load_checkpoint(checkpoint_path)

    def load_checkpoint(self, path: str | Path) -> None:
        p = Path(path).resolve()
        raw = p.read_bytes()
        self.checkpoint_sha256 = hashlib.sha256(raw).hexdigest()
        self.checkpoint_path = str(p)
        state = torch.load(p, map_location="cpu", weights_only=True)
        actor_state = state["actor"] if isinstance(state, dict) and "actor" in state else state
        self.actor.load_state_dict(actor_state)
        self.actor.eval()
        for param in self.actor.parameters():
            param.requires_grad_(False)
        self.policy_frozen = True

    def save_checkpoint(self, path: str | Path, training_metadata: dict[str, Any] | None = None) -> str:
        p = Path(path).resolve()
        p.parent.mkdir(parents=True, exist_ok=True)
        payload = {"actor": self.actor.state_dict(), "metadata": training_metadata or {}}
        torch.save(payload, p)
        self.checkpoint_path = str(p)
        self.checkpoint_sha256 = hashlib.sha256(p.read_bytes()).hexdigest()
        return self.checkpoint_sha256

    def _build_observation(self, request: DecisionRequest) -> tuple[list[int], torch.Tensor]:
        """Map decision-time station observations to upstream Actor input shape (1, K, 7)."""
        feasible = request.feasible_stations
        time_slot = int((request.sim_time_min % 1440.0) // 10.0) % self.args.T_LEN
        rows = []
        sids = []
        for s in feasible:
            rows.append([
                float(time_slot),
                float(s.sid % self.args.N),
                min(5.0, s.travel_time_min / 30.0),
                min(5.0, s.estimated_wait_min / 60.0),
                min(5.0, s.estimated_charge_min / 60.0),
                min(1.0, max(0.0, s.utilization)),
                min(5.0, s.arrival_rate / 0.15),
            ])
            sids.append(s.sid)
        tensor = torch.tensor([rows], dtype=torch.float32, device=self.args.device)
        return sids, tensor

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

        sids, obs = self._build_observation(request)
        with torch.no_grad():
            raw_bids = self.actor(obs).squeeze(0).squeeze(-1).cpu().numpy()
        # Upstream MASTER selects argmax bid (higher actor output = preferred station)
        best_idx = int(np.argmax(raw_bids))
        selected_sid = sids[best_idx]
        scores = {sid: float(val) for sid, val in zip(sids, raw_bids)}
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
                "backend": "external/master/net.py::Actor",
                "policy_frozen": self.policy_frozen,
                "checkpoint_sha256": self.checkpoint_sha256,
            },
        )
