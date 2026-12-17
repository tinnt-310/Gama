"""DRL-EVCS (DQN, DDQN, PPO) adapted policy adapter matching external/drl_evcs (commit 830f3a63b90f)."""
from __future__ import annotations

import hashlib
import time
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn as nn

from algorithms.interface import BaseBenchmarkAdapter, DecisionRequest, DecisionResponse


class _PerStationMLP(nn.Module):
    """Station-scoring MLP used for DQN / DDQN Q-values and PPO policy logits."""

    def __init__(self, in_dim: int = 8, hidden: int = 64) -> None:
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(in_dim, hidden),
            nn.ReLU(),
            nn.Linear(hidden, hidden),
            nn.ReLU(),
            nn.Linear(hidden, 1),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x).squeeze(-1)


class DRLEVCSAdapter(BaseBenchmarkAdapter):
    """Adapted DRL-EVCS (DQN / DDQN / PPO) policy with strict offline training and frozen inference."""

    classification = "Adapted Implementation"
    source_repo = "https://github.com/Harshit2807161/drl-evcs-module.git"
    source_commit = "830f3a63b90f75164e561dddc9bc53c3ccd2fcde"
    supported_modes = ("fixed_station", "mobile_robot")

    def __init__(
        self,
        variant: str = "dqn",
        checkpoint_path: str | Path | None = None,
        seed: int = 0,
    ) -> None:
        if variant not in ("dqn", "ddqn", "ppo"):
            raise ValueError(f"Unsupported DRL-EVCS variant: {variant}")
        self.variant = variant
        self.name = f"drl_evcs_{variant}"
        torch.manual_seed(seed)
        self.model = _PerStationMLP(in_dim=8, hidden=64)
        self.model.eval()
        self.checkpoint_path: str | None = None
        self.checkpoint_sha256: str | None = None
        self.policy_frozen: bool = False
        if checkpoint_path is not None and Path(checkpoint_path).is_file():
            self.load_checkpoint(checkpoint_path)

    def load_checkpoint(self, path: str | Path) -> None:
        p = Path(path).resolve()
        self.checkpoint_sha256 = hashlib.sha256(p.read_bytes()).hexdigest()
        self.checkpoint_path = str(p)
        state = torch.load(p, map_location="cpu", weights_only=True)
        sd = state["model"] if isinstance(state, dict) and "model" in state else state
        self.model.load_state_dict(sd)
        self.model.eval()
        for param in self.model.parameters():
            param.requires_grad_(False)
        self.policy_frozen = True

    def save_checkpoint(self, path: str | Path, metadata: dict[str, Any] | None = None) -> str:
        p = Path(path).resolve()
        p.parent.mkdir(parents=True, exist_ok=True)
        torch.save({"model": self.model.state_dict(), "variant": self.variant, "metadata": metadata or {}}, p)
        self.checkpoint_path = str(p)
        self.checkpoint_sha256 = hashlib.sha256(p.read_bytes()).hexdigest()
        return self.checkpoint_sha256

    @staticmethod
    def _featurize(request: DecisionRequest) -> tuple[list[int], torch.Tensor]:
        feasible = request.feasible_stations
        rows = []
        sids = []
        for s in feasible:
            rows.append([
                min(5.0, s.travel_time_min / 30.0),
                min(5.0, s.estimated_wait_min / 60.0),
                min(5.0, s.estimated_charge_min / 60.0),
                min(5.0, s.queue_length / 10.0),
                min(1.0, max(0.0, s.utilization)),
                min(5.0, s.load_index / 2.0),
                min(1.0, max(0.0, request.ev_soc)),
                min(5.0, request.requested_energy_kwh / 50.0),
            ])
            sids.append(s.sid)
        return sids, torch.tensor(rows, dtype=torch.float32)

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
        sids, x = self._featurize(request)
        with torch.no_grad():
            vals = self.model(x).cpu().numpy()
        best_idx = int(np.argmax(vals))
        return DecisionResponse(
            selected_sid=sids[best_idx],
            algorithm=self.name,
            classification=self.classification,
            source_commit=self.source_commit,
            runtime_ms=(time.perf_counter() - t0) * 1000.0,
            iterations=1,
            converged=True,
            scores={sid: float(v) for sid, v in zip(sids, vals)},
            metadata={
                "backend": f"external/drl_evcs::{self.variant.upper()}",
                "policy_frozen": self.policy_frozen,
                "checkpoint_sha256": self.checkpoint_sha256,
            },
        )
