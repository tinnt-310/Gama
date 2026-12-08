# PREVIOUS CANONICAL (V9 `a6b0d9e`) VS NEW CANONICAL (V11 `9b3792f`) REPORT

- **Status**: **`PRELIMINARY_PILOT_VERIFIED — FULL 7-DAY V11 COLLECT RUNNING`**
  - Automated `ranr-canonical-collect-v11.service` (`canonical_collect_v11/analyze_canonical_collect_v11.py`) will automatically regenerate this file with full 7-day (`10,800 min`) V11 metrics as soon as both V11 episodes (`run_01_fixed_station_seed800001` & `run_02_mobile_robot_seed800001`) reach `VERIFIED_SEALED`.
- **Old Canonical (Preserved Untouched)**: `source-canonical` (`a6b0d9ef71b969bc355b6586397c6ad5bf72194d`, `vinfast-selectable-infrastructure-7-persistent-via-state`, 6/6 sealed V9 datasets in `canonical_collect_v9/`)
- **New Canonical (Frozen Unified)**: `source-v11-unified` (`9b3792f16b7e4b76f20e1676496e0620d7bf0b57`, `vinfast-selectable-infrastructure-8-unified-core`, tag `canonical-unified-v11-20261208`)

---

## 1. Structural & Physical Differences (Root-Cause Repairs in V11)

| Defect / Divergence | Old Canonical V9 (`a6b0d9e`) | New Canonical V11 (`9b3792f`) | Verification Evidence |
|---|---|---|---|
| **OSM Barrier-Trap Building Snapping** (`P0`) | Buildings snapped to undirected `connected_components_of` BEFORE `ranr_kernel_route("configure")` applied 168 closed OSM barrier nodes → **642+ persistent EVs permanently trapped**, **65,889 `route_unavailable` trips**, **8,613 `no_feasible_station`**, **−63% daily demand collapse** (`841` Day 1 → `312` Day 7) | `MotorcarRouting.Engine.accessibleVertices()` computes Kosaraju turn-aware arc SCC + incoming-arc verification (`21,688 / 22,929` trap-free nodes); `main.gaml` configures routing BEFORE building snapping and asserts 11/11 stations inside core | V11 Paired Pilot (`360+360+360 min`, seed `800001`): **`mobility_unserved = 0 / 6,647`**, **`no_feasible_station = 0`**, **0 stranded**, **11/11 active stations** (`cs_5=71`, `cs_6=10`) |
| **Mobile Robot `queue_pressure` Asymmetry** (`P0`) | Used nameplate capacity instead of frozen-state DES clearing rate → inverted `J` (`0.1559` robot vs `0.1810` fixed despite robot having 2.2× higher Wait P95) | `VinfastInfrastructure.java` `shadow` returns `cleared` & `duration`; `ChargingService.gaml` computes frozen-state DES clearing rate identical to `configs/gama/objective.json` | `tests/test_v11_model_unification.py` PASS; pilot `J_fixed = 0.23841`, `J_robot = 0.22986` on same physical scale |
| **Robot Snapshot Load & Completed-Job Bloat** (`P1`) | `busy=[]`, `release_lo/hi=0` in snapshots; serialized all historical completed jobs (`1,868 MB` snapshots, `+18 GB` P2P traffic) | `VinfastInfrastructure.java` `snapshot_state` emits active-only jobs & per-robot `release_minutes`; `robot_ledger.json` preserved intact for exact energy conservation | Pilot: `585/792` nonzero `release_lo`; snapshots `5.61 MB` (~56 MB projected/7d vs 1,868 MB in V9); max energy residual `5.655e-10 kWh` |
| **Drain Energy-Hold Deadlock** (`P1`) | Low-SOC energy hold without open intent could block drain trips while new charging intents were disabled | Scoped `low and charging_intent_id=""` hold to `[0, warmup+measure)` while preserving `insufficient` and `open_intent` guards in Drain | `tests/test_v11_model_unification.py` PASS; pilot 0 unresolved, 0 stranded |
| **7-Day Matched Binding** (`P0`) | Rejected `(360, 10080, 360)` calibration binding (only allowed 60h `(360, 3600, 360)`) | Accepts both `(360, 3600, 360)` and canonical 7-day `(360, 10080, 360)` | `tests/test_v11_model_unification.py` PASS |
| **Windows Headless Launcher & Precollect** (`P0`) | POSIX `file://` URI and extensionless `java/javac` assumptions | `_jdk_tool()` & `_file_uri_prefix()` cross-platform URI/`.exe` helpers + POSIX relative paths in `precollect.py` | Unit tests PASS (`WINDOWS_GUI: NOT_EXECUTED`) |

---

## 2. Dataset Compatibility Rule

- **V9 sealed datasets (`canonical_collect_v9/`)** and **V11 sealed datasets (`canonical_collect_v11/`)** have distinct `environment_version` and `source_provenance_sha256` (`6e35c6b0...` vs `a7812b36...`).
- They **MUST NEVER** be mixed in calibration or RANR-AW training. V9 datasets are preserved strictly as historical provenance; V11 datasets supersede V9 as the unified canonical training/calibration baseline once `VERIFIED_SEALED`.
