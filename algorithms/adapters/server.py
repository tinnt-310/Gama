"""Lightweight localhost HTTP/JSON bridge allowing GAMA 1.9.3 to invoke any Python/Java benchmark adapter.

Zero future information is accepted or returned: GAMA sends only the decision-time
observable `DecisionRequest` JSON, and receives `{selected_sid, runtime_ms, ...}`.
"""
from __future__ import annotations

import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from algorithms.adapters.registry import create_adapter
from algorithms.interface import BaseBenchmarkAdapter, DecisionRequest, IncompatibleScenarioError, StationObservation


def parse_request(payload: dict[str, Any]) -> DecisionRequest:
    stations = tuple(
        StationObservation(
            sid=int(s["sid"]),
            name=str(s.get("name", f"cs_{s['sid']}")),
            travel_time_min=float(s["travel_time_min"]),
            travel_distance_m=float(s.get("travel_distance_m", max(0.0, float(s["travel_time_min"])) * 500.0)),
            queue_length=int(s.get("queue_length", 0)),
            capacity_ports=int(s.get("capacity_ports", 1)),
            max_power_kw=float(s.get("max_power_kw", 60.0)),
            mean_power_kw=float(s.get("mean_power_kw", float(s.get("max_power_kw", 60.0)))),
            estimated_wait_min=float(s.get("estimated_wait_min", 0.0)),
            estimated_charge_min=float(s.get("estimated_charge_min", 20.0)),
            utilization=float(s.get("utilization", 0.0)),
            load_index=float(s.get("load_index", 0.0)),
            arrival_rate=float(s.get("arrival_rate", 0.0)),
            pending_exposure=int(s.get("pending_exposure", 0)),
        )
        for s in payload["stations"]
    )
    return DecisionRequest(
        request_id=str(payload.get("request_id", "0")),
        sim_time_min=float(payload.get("sim_time_min", 0.0)),
        scenario_mode=str(payload.get("scenario_mode", "fixed_station")),
        ev_soc=float(payload.get("ev_soc", 0.3)),
        requested_energy_kwh=float(payload.get("requested_energy_kwh", 20.0)),
        ev_max_kw=float(payload.get("ev_max_kw", 60.0)),
        driver_context=str(payload.get("driver_context", "default")),
        stations=stations,
        seed=int(payload.get("seed", 0)),
        cohort_requests=tuple(payload.get("cohort_requests", ())),
    )


class BenchmarkBridgeServer:
    """Thread-safe local HTTP bridge wrapping a single `BaseBenchmarkAdapter`."""

    def __init__(self, adapter: BaseBenchmarkAdapter, host: str = "127.0.0.1", port: int = 0) -> None:
        self.adapter = adapter
        self._lock = threading.Lock()
        self.decision_count = 0
        self.total_runtime_ms = 0.0
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def _send(self, code: int, body: dict[str, Any]) -> None:
                data = json.dumps(body).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self) -> None:  # noqa: N802
                if self.path == "/health":
                    self._send(200, {
                        "status": "ok",
                        "algorithm": parent.adapter.name,
                        "classification": parent.adapter.classification,
                        "source_commit": parent.adapter.source_commit,
                        "decisions": parent.decision_count,
                        "mean_runtime_ms": parent.total_runtime_ms / max(1, parent.decision_count),
                    })
                else:
                    self._send(404, {"error": "not_found"})

            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length", "0"))
                payload = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
                try:
                    if self.path == "/decide":
                        req = parse_request(payload)
                        with parent._lock:
                            resp = parent.adapter.select(req)
                            parent.decision_count += 1
                            parent.total_runtime_ms += resp.runtime_ms
                        self._send(200, {
                            "selected_sid": resp.selected_sid,
                            "algorithm": resp.algorithm,
                            "classification": resp.classification,
                            "source_commit": resp.source_commit,
                            "runtime_ms": resp.runtime_ms,
                            "iterations": resp.iterations,
                            "converged": resp.converged,
                            "scores": {str(k): v for k, v in resp.scores.items()},
                            "metadata": resp.metadata,
                        })
                    elif self.path == "/observe":
                        with parent._lock:
                            parent.adapter.observe_outcome(
                                int(payload["sid"]),
                                float(payload["observed_wait_min"]),
                                float(payload.get("observed_power_kw", 0.0)),
                            )
                        self._send(200, {"status": "ok"})
                    elif self.path == "/reset":
                        with parent._lock:
                            parent.adapter.reset(int(payload.get("seed", 0)))
                            parent.decision_count = 0
                            parent.total_runtime_ms = 0.0
                        self._send(200, {"status": "ok"})
                    else:
                        self._send(404, {"error": "not_found"})
                except IncompatibleScenarioError as exc:
                    self._send(400, {"error": "incompatible_scenario", "message": str(exc)})
                except Exception as exc:  # pragma: no cover
                    self._send(500, {"error": type(exc).__name__, "message": str(exc)})

        self._httpd = ThreadingHTTPServer((host, port), Handler)
        self.host, self.port = self._httpd.server_address
        self._thread: threading.Thread | None = None

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def start(self) -> str:
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        return self.url

    def stop(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run local benchmark decision bridge server for GAMA.")
    parser.add_argument("--method", required=True)
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--checkpoint", default=None)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    kw: dict[str, Any] = {}
    if args.checkpoint:
        kw["checkpoint_path"] = args.checkpoint
    if args.method in ("master", "semi_bandit", "drl_evcs_dqn", "drl_evcs_ddqn", "drl_evcs_ppo"):
        kw["seed"] = args.seed
    adapter = create_adapter(args.method, **kw)
    srv = BenchmarkBridgeServer(adapter, port=args.port)
    print(json.dumps({"url": srv.url, "method": adapter.name, "classification": adapter.classification}), flush=True)
    try:
        srv._httpd.serve_forever()
    except KeyboardInterrupt:
        srv.stop()


if __name__ == "__main__":
    main()
