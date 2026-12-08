# CANONICAL ACCEPTANCE REPORT — GAMA/RANR V11 UNIFIED MODEL

- **Frozen Timestamp**: `2026-12-08T22:22:37+07:00`
- **Canonical Worktree**: `/home/tinnt/Vinuni/research/ranr-context-access-20261205/source-v11-unified`
- **Git Branch**: `research/canonical-unified-v11-20261208`
- **Git Tag**: `canonical-unified-v11-20261208`
- **Git Commit SHA**: `9b3792f16b7e4b76f20e1676496e0620d7bf0b57`
- **Source Provenance SHA256**: `a7812b3669fe6c74073cf42e4f1ebda45d88092a8b83940271c456f7283c20dd`
- **Native Kernel JAR SHA256**: `3d3975be2c3cfc9a9898153e7d4d151a16bf4bf17266d233d57e768b9b684467` (isolated & portable byte-identical)
- **Environment Version**: `vinfast-selectable-infrastructure-8-unified-core`
- **Previous Canonical Preserved Untouched**: `/home/tinnt/Vinuni/research/ranr-context-access-20261205/source-canonical` (`a6b0d9ef71b969bc355b6586397c6ad5bf72194d`) & `/home/tinnt/Vinuni/research/ranr-context-access-20261205/canonical_collect_v9` (6/6 V9 sealed datasets preserved)

---

## 1. Acceptance Gate Scorecard

| Gate | Requirement | V11 Measured Result | Status |
|---|---|---|---|
| **G1. Common Simulation Core** | Shared GIS, OSM motorcar graph, routing, MOBIL, physical clock, EV fleet, SOC, demand, Shortest Path, KPI & objective; differences restricted to charging service mechanism | 26/26 core components `SHARED_IMPLEMENTATION` or `EQUIVALENT_IMPLEMENTATION`; 0 `UNJUSTIFIED_DIVERGENCE`; 0 open `BUG` in `MODEL_CONSISTENCY_MATRIX.json` | **PASS** |
| **G2. Barrier-Trap Reachability Repair** | Zero buildings/trips snapped to barrier-trapped dead-end nodes without modifying OSM/GIS or removing barriers | `MotorcarRouting.Engine.accessibleVertices()` selects `21,688 / 22,929` trap-free strongly connected motorcar nodes; 11/11 stations asserted inside core; pilot `mobility_unserved = 0 / 6,647` (vs 65,889 in V9) and `no_feasible_station = 0` (vs 8,613 in V9) | **PASS** |
| **G3. Objective & Queue Pressure Symmetry** | Both modes measure `queue_pressure` via frozen-state clearing rate per `configs/gama/objective.json` | `VinfastInfrastructure.java` `shadow` returns `cleared` & `duration`; `mobile_robot` `ranr_measure_pressure` uses DES clearing time (`time`, `tail`, `queue` consistent; `J_fixed = 0.2384`, `J_robot = 0.2299` on bounded pilot) | **PASS** |
| **G4. Snapshot Load & Storage Hygiene** | `busy`, `release_lo/hi` populated for both modes; no completed historical job bloat in robot snapshots | `action="snapshot_state"` emits active-only jobs & `release_minutes` (`585/792` nonzero `release_lo` in pilot); robot pilot snapshots compact (`5.61 MB`, projected ~56 MB/7d vs 1,868 MB in V9) while `robot_ledger.json` remains intact | **PASS** |
| **G5. Energy Conservation** | Exact conservation across EV battery, fixed grid (`η=0.90`), and mobile robot 2-step grid+battery+movement (`η_dock=0.90, η_ev=0.90`) | Fixed `ev_all / src_all = 0.900000` exact; Mobile Robot max station residual = `5.655e-10 kWh` across 11/11 stations in pilot (`validate_robot_state()` PASS) | **PASS** |
| **G6. Paired Exogenous Parity (CRN)** | Exact SHA256 match of all 6 exogenous inputs under identical seed (`800001`) | 6/6 SHA256 **MATCH** (`activity_plan`, `traffic_plan`, `initial_fleet`, `vehicle_traits`, `planned_exposure`, `road_graph`) | **PASS** |
| **G7. Full Python Regression Suite** | Zero failures across unit, contract, precollect, unified & V11 regression tests | `pytest -p no:launch_testing tests --ignore=tests/recovery_integration`: **678 passed, 0 failed** (including `test_precollect.py` & `test_v11_model_unification.py`) | **PASS** |
| **G8. GAML Compilation & Native Fixtures** | `main.gaml` compiles on GAMA 1.9.3; all VinFast native fixtures pass | `ranr.gama.launcher -check models/main.gaml`: **`COMPILE_PASS`**; `verify_vinfast_infrastructure.py --suite fixtures`: **7/7 PASS** | **PASS** |
| **G9. Precollect Seal & Provenance** | `station_access_review.json` binds all 308 scientific files & 9/9 evidence receipts | `status = CANONICAL_SIMULATION_READY_20261208`, `ready_for_official_collect = true`, `require_collect_readiness()` PASS | **PASS** |
| **G10. Cross-Platform Readiness** | Portable GAMA 1.9.3 JAR + Windows path/URI/exe fixes verified by static & unit checks | Portable JAR byte-identical; `launcher.py` & `precollect.py` cross-platform unit tests PASS; `WINDOWS_GUI: NOT_EXECUTED` declared honestly | **PASS (Linux Native; Windows GUI NOT_EXECUTED)** |

---

## 2. Paired Bounded Full-Fleet Pilot Verification (`360 + 360 + 360 = 1,080 min`, Seed `800001`)

| Metric | Fixed Station (V11 Pilot) | Mobile Robot (V11 Pilot) | Notes |
|---|---:|---:|---|
| Persistent EVs | 4,700 | 4,700 | Identical `initial_fleet.json` SHA256 |
| Planned Mobility Trips | 6,647 | 6,647 | Identical `activity_plan.json` SHA256 |
| Completed Mobility Trips | **6,647 (100.0%)** | **6,647 (100.0%)** | **0 `route_unavailable`** (V9 had 65,889) |
| Measurement Charging Intents | 318 | 317 | Realized difference due to service dynamics |
| Completed Intents | **318 (100.0%)** | **317 (100.0%)** | 0 unresolved, 0 failed |
| Stranded Vehicles | **0** | **0** | Zero energy-starvation stranding |
| `no_feasible_station` | **0** | **0** | 100% eliminated (V9 had 8,613) |
| Active Stations (demand > 0) | **11 / 11** (`cs_5=71`, `cs_6=10`) | **11 / 11** (`cs_5=71`, `cs_6=10`) | Full 11-station spatial coverage |
| Mean Wait (min) | 11.13 | 16.05 | Unified service-start definition |
| Wait P95 (min) | 80.80 | 81.72 | Unified intent-level P95 |
| Operational Objective `J` | `0.23841` | `0.22986` | Unified DES queue pressure in both modes |
| Fitness Vector | `[0, 0, 0, 0, 0.23841]` | `[0, 0, 0, 0, 0.22986]` | Zero lexicographic violations |

---

## 3. Declared Scope & Scientific Honesty Boundaries

1. **Field / Legal Access**: Remains `UNVERIFIED_SEPARATE_FROM_SIMULATION_READINESS` (portal assumptions on existing public roads per 2026-12-05 protocol; no synthetic connectors invented).
2. **Windows Interactive GUI**: `NOT_EXECUTED` on this Linux host (code-level URI/`.exe`/POSIX repairs are regression-tested).
3. **Training / Calibration Boundary**: Official BUILD calibration, RANR-AW training, hyperparameter search, and held-out evaluation are **NOT** authorized and **NOT** executed in this mission.
4. **Authorization Decision**: **APPROVED** to launch Automated 7-Day Canonical Collect V11 (`fixed_station` + `mobile_robot`, seed `800001`, 10,800 simulated minutes each, Shortest Path advisory-only, RANR-AW predictor OFF) from frozen commit `9b3792f16b7e4b76f20e1676496e0620d7bf0b57`.
