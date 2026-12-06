# GATE 01 — Full Repository, Physics, GIS, Native Kernel & Collect Audit Report

- **Mission ID**: `gama-ranr-aw-orchestrator-v3-20261206`
- **Generated at**: `2026-12-06T23:59:00+07:00`
- **Host**: Ubuntu 22.04 Linux (`VUNI-CEI-AIREC-01`, 32 cores, 30 GiB RAM, 592 GiB free NVMe)
- **Active Frozen Scientific Source**: `/home/tinnt/Vinuni/research/ranr-context-access-20261205/source-canonical`
- **Git Branch / Commit**: `research/canonical-collect-freeze-20261206` / `a6b0d9ef71b969bc355b6586397c6ad5bf72194d` (base scientific commit `2f961b8422a5eaea9e59ce02751b4443815dcd88`; zero GAML/Java/GIS/physics delta)
- **Source Provenance SHA256**: `81095ad28f47c9b4cbf12f029d41ebeec4e522982f0ea105bace8f49674042ec`
- **Gate 1 Verdict**: **PASS — CASE A (`ZERO P0`, active Collect is authoritative and healthy)**

---

## 1. Source Reconciliation & Runtime Binding (`VERIFIED`)

Full reconciliation artifact: [`SOURCE_RECONCILIATION.json`](file:///home/tinnt/Vinuni/research/ranr-context-access-20261205/orchestrator_v3/SOURCE_RECONCILIATION.json).

| Role | Path / Remote | Branch | Commit | Status |
|---|---|---|---|---|
| **Active Frozen Canonical Collect Source** | `/home/tinnt/Vinuni/research/ranr-context-access-20261205/source-canonical` | `research/canonical-collect-freeze-20261206` | `a6b0d9ef71b969bc355b6586397c6ad5bf72194d` | `VERIFIED` (git clean, frozen) |
| **Active JVM Runtime Binding** | `ranr-canonical-collect-v9.service` (Supervisor PID `676996`, JVM PID `677180`) | `bundles.info` → `source-canonical/extensions/ranrkernel/evstation.ranrkernel_1.0.0.jar` | JAR SHA256 `d3a5b40811b8ff7fa3de79af1a1ea95833922dabe579d66fc8747bcdd1513a40` | `VERIFIED` (exact match) |
| **Maintained Interactive GUI Workspace** | `/home/tinnt/Gama_Workspace/Nha Trang CSs planning` | `feature/project-unified-20261202` | `57b25929289fa3380ae03f337e7f2c8d0454e503` (dirty) | Preserved untouched (`GAMA GUI PID 855603`) |
| **GitHub `origin/main`** | `https://github.com/tinnt-310/Gama.git` | `main` | `ee6853578dbae60dde0cf47e9428884324a410b3` | Read-only; NEVER auto-pushed |
| **GitHub `origin/linux`** | `https://github.com/tinnt-310/Gama.git` | `linux` | `58cad169064053b567556d8ee73de2bd7bcb9255` (pre-sync) | Linux sync target |
| **GitHub `origin/windows`** | `https://github.com/tinnt-310/Gama.git` | `windows` | `9a5bfe73cf965a4984ac3ea0c4e1d8c9732297dc` | Read-only from Linux |

**Why divergence exists**: All motorcar road-network repairs (`roads_motorcar_20261205.shp`), persistent via-way turn-restriction routing (`RanrKernel.java`), bounded 730-min parity/cache proofs (`9670d3d`), typed 5-field routing-context telemetry (`2f961b8`), and canonical evidence freeze (`a6b0d9e`) were executed in isolated Linux research worktrees to guarantee zero interference with active GUI or legacy archives.

---

## 2. GAML, Java Native Kernel, Python & Configuration Audit (`VERIFIED`)

### 2.1. Production GAML Modules
All production models audited directly (`models/main.gaml`, `models/Mobility.gaml`, `models/ChargingService.gaml`, `models/ranr/{Runtime,Fleet,Policy,Prediction,Evaluation,Math}.gaml`):
- **Collect Isolation (`Runtime.gaml:587-602`)**: When `recommendation_method = "Shortest Path"` and `calibrating = true`, `ranr_recommend`, `ranr_estimate`, and `ranr_generate_future` are completely bypassed. Zero predictor leakage; `scenario_generations = 0` confirmed live on Run 01 (`7,226` min).
- **Bounded Query Cache (`Fleet.gaml`)**: `ranr_agent_query_cache` holds 2 bounded lists invalidated on every vehicle creation/deletion via `ranr_fleet_generation`. Bounded 730-min A/B tests (`9670d3d`) proved **29/29** (`fixed_station`, 2.57× speedup) and **31/31** (`mobile_robot`, 2.16× speedup) byte-identical physical/event outputs vs cache OFF.
- **Charging, Queue & Mobile Robot Physics (`ChargingService.gaml`, `VinfastInfrastructure.java`)**:
  - `fixed_station`: 11 stations (`cs_1`–`cs_11`), 125 fixed ports, 7,195 kW nameplate.
  - `mobile_robot`: 11 stations (`cs_1`–`cs_11`), 113 local mobile robots (200 kWh pack, 66.67 kW EV output, 120 kW dock recharge, local depot only).
  - Exact binary64-hex compensated reduction for robot energy accounting; float64 `communication_bytes` counter prevents 32-bit overflow.
- **Typed Routing-Context Telemetry (`Runtime.gaml`, `RanrKernel.java`)**: Emits 5 typed observer fields (`routing_context_schema`, `route_turn_prefix`, `route_via_relations`, `origin_speed_mps`, `origin_path_active`) with proven non-interference (`V8_BOUNDED_FINAL_REVIEW.json`: 28/28 & 30/30 physical/event files byte-identical to `9670d3d`).

### 2.2. Native Java Kernel & Packaging
- Sources audited: `RanrKernel.java`, `NativeRoadDriving.java`, `NativeMobil.java`, `VinfastInfrastructure.java`, `RanrGamlAdditions.java`, `scripts/package_native_kernel.py`.
- Compiled JAR `extensions/ranrkernel/evstation.ranrkernel_1.0.0.jar` (`sha256: d3a5b40811b8ff7fa3de79af1a1ea95833922dabe579d66fc8747bcdd1513a40`) matches `extensions/ranrkernel/build.json` (`sha256: 41f937c8d50b8af5f4cf23fb0567042aae2bbb5e38c1a2fe34d3064ce2ea2178`) and is confirmed loaded by live JVM PID `677180`.

### 2.3. GIS & Shapefile Audit (`includes/`)
- **Production road layer (`includes/roads_motorcar_20261205.shp`)**: Built from `includes/osm_snapshot_20261205.json.gz` + `includes/osm_barriers_20261205.json.gz` under `configs/gama/motorcar_network.json`. Verified against independent raw OSM oracle (`v7_graph/RAW_ROUTE_COMPARISON.json`: 11/11 stations mutually reachable [121/121 pairs], max Dijkstra error `1.76e-7 m`).
- **Historical synthetic `chargeroad=True` polylines reconciled**: Inspected unused legacy `includes/cleaned_road.shp` (contains 2 historical synthetic `chargeroad=True` polylines near `cs_5`) and unused truncated crop `includes/cleaned_road_network.shp` (raises `struct.error` in `pyshp`). Neither file is referenced by production `main.gaml` or `roads_motorcar_20261205.shp`.
- **Station Portal Assumptions (`ASSUMED`/`INFERRED`)**: Station road portals — specifically `cs_5` mapped to OSM service way `196896044` (5.43 m from GPS) — are verified simulation boundaries (`STATION_PORTAL_SENSITIVITY.json`: 11-station sensitivity `40e0b0c`, 121/121 reachable) and explicitly **NOT** certified as legal physical entrance permits.

---

## 3. Verification Execution Summary (`TEST_COVERAGE_MATRIX.json`)

Full inventory and evidence paths: [`TEST_COVERAGE_MATRIX.json`](file:///home/tinnt/Vinuni/research/ranr-context-access-20261205/orchestrator_v3/TEST_COVERAGE_MATRIX.json) and [`EVIDENCE_INDEX.json`](file:///home/tinnt/Vinuni/research/ranr-context-access-20261205/orchestrator_v3/EVIDENCE_INDEX.json).

| Layer | Scope Executed | Result | Evidence |
|---|---|---|---|
| **GAML Compilation** | 86 GAML model roots (`gama.py -check`) | `PASS` (86/86) | `TELEMETRY_ALL_GAML_COMPILE_V2.log` |
| **GAMA 1.9.3 Experiments** | 4/4 `main.gaml` XML bindings + native `Quick Preview` | `PASS` (`PREVIEW_PASS`) | `evidence/canonical_20261206/portable_gama193.json` |
| **Native GAML Regression Fixtures** | 16/16 fixtures on `a6b0d9e` (Endpoint ×2, MOBIL ×3, PhysicalClock ×3, CommCounter ×1, Collect ×3, VinFast ×4, RouteContextTelemetry ×1) | `PASS` (16/16; 1 P1 note on `verify_vinfast_infrastructure.py` flag) | `orchestrator_v3/evidence/native_gate1/` |
| **Python Unit & Contract Suite** | `pytest tests/ -p no:launch_testing --ignore=tests/recovery_integration` | `PASS` (**665/665** on `2f961b8`; **86/86** focused on `a6b0d9e`) | `evidence/canonical_20261206/collect_consumer_schema.json` |
| **Bounded 730-min Parity & Cache Proofs** | 4 runs (`9670d3d`, fixed/robot × cache ON/OFF) + 2 runs (`2f961b8`, telemetry non-interference) | `PASS_BOUNDED` (29/29 & 31/31 cache parity; 28/28 & 30/30 telemetry parity; 6/6 exogenous) | `REPRODUCIBILITY_AND_BENCHMARK.json`, `V8_BOUNDED_FINAL_REVIEW.json` |
| **Calibration Consumer Dry-Run** | Read-only `pipeline.arrival_context` + `validate_recorded_context` on V8 (7+7) & live V9 Run 01 prefix (**8,632** contexts, 4,301 turn-prefix, 18 via-relations) | `PASS` (zero BUILD/training executed) | `orchestrator_v3/EVIDENCE_INDEX.json` (`EV_CONSUMER_V9_PREFIX`) |
| **Interactive GUI** | Linux interactive GUI & Windows interactive GUI | Linux `NOT_RUN_IN_HEADLESS`; Windows `NOT_EXECUTED` | `GUI_CROSS_PLATFORM_CHECKLIST.md` |

---

## 4. Triage Classification & Gate 1 → Gate 2 Decision

Full issue registry: [`ISSUE_REGISTRY.json`](file:///home/tinnt/Vinuni/research/ranr-context-access-20261205/orchestrator_v3/ISSUE_REGISTRY.json).

- **P0 (Simulation-invalidating / scientific / schema / leak / OOM)**: **0**
- **SUSPECTED_P0**: **0**
- **P1 (Non-blocking tooling/cross-machine parity, deferred to post-Collect successor)**:
  1. `P1_VINFAST_FLEET_FIXTURE_CALLER`: `scripts/verify_vinfast_infrastructure.py` omits `ranr_managed_session=false` when invoking `VinfastFleetNative.gaml` (passes cleanly as `VINFAST_NATIVE_FLEET_PASS` when supplied; production `main.gaml` unaffected).
  2. `P1_WINDOWS_SYNC_PARITY`: Maintained GUI repo (`57b2592`) and `origin/windows` (`9a5bfe7`) lag behind frozen canonical `a6b0d9e`; addressed via `origin/linux` sync + `CROSS_MACHINE_SYNC_HANDOFF.md`.
- **P2 (Legacy / out-of-scope / platform boundary)**:
  1. `P1_LEGACY_MC_OPS_TESTS`: 9 stale Oct 2026 tests under `operations/mc_checkpoint_20261023/` and `operations/mc_chunks_20261023/` outside Collect.
  2. `LINUX_GUI_NOT_RUN_IN_HEADLESS` and `WINDOWS_GUI_NOT_EXECUTED`.

**Gate 1 Decision**: **CASE A (`ZERO P0`)** — Proceed directly to Gate 2 confirmation of canonical freeze `a6b0d9ef71b969bc355b6586397c6ad5bf72194d` without restarting or interrupting active Collect Run 01.
