# PERFORMANCE REPORT — GAMA/RANR-AW Canonical Collect Readiness

Updated: `2026-12-06T20:56:00+07:00`  
Canonical source: `/home/tinnt/Vinuni/research/ranr-context-access-20261205/source-canonical`  
Git branch / commit: `research/canonical-collect-freeze-20261206` / `a6b0d9ef71b969bc355b6586397c6ad5bf72194d`

## 1. Profiling Findings Inherited & Verified

- **JFR 30s sample (`V7_FIXED_PROFILE_SUMMARY.json`)**: 2,124 execution samples, 2,970 allocation samples, 48 GC events on `source-way-state` (`9670d3d`, cache OFF).
- Dominant sampled frames:
  - `java/util/HashMap$TreeNode.getTreeNode` (564 samples)
  - `msi/gama/metamodel/agent/GamlAgent.getAgents` (240 samples)
  - `msi/gaml/species/AbstractSpecies.extendsSpecies` (214 samples)
  - `msi/gaml/types/GamaAgentType.cast` (192 samples)
  - `msi/gama/metamodel/population/IPopulation$IsLiving.apply` (148 samples)
- Root cause: repeated `agents of_generic_species vehicle` and `agents of_generic_species elecar` full-population scans across ticks.

## 2. Verified Zero-Delta Optimization: `agent_query_cache = true`

- **Mechanism (`models/ranr/Fleet.gaml`)**: Maintains generation-invalidated lists `ranr_cached_vehicles` and `ranr_cached_evs` preserving exact native generic-species order; `ranr_fleet_generation` increments on every vehicle creation (`ranr_configure_vehicle`) and exit (`do unregister; do die`). Bounded memory (≤ 6,110 agent refs), zero cross-run state.
- **Paired Bounded 730-min Benchmarks (`v7_analysis_recovery/REPRODUCIBILITY_AND_BENCHMARK.json`)**:

| Mode | Cache OFF Wall (s) | Cache ON Wall (s) | Speedup | Cache OFF Peak RSS (GiB) | Cache ON Peak RSS (GiB) | Byte-Identical Physical/Event Files |
|---|---:|---:|---:|---:|---:|---:|
| `fixed_station` | 2,510.35 | 976.54 | **2.57x** | 1.84 | 2.15 | **29 / 29** |
| `mobile_robot` | 2,163.25 | 1,001.60 | **2.16x** | 1.87 | 1.95 | **31 / 31** |

- **Successor `source-telemetry` (`2f961b8`) 730-min Cache-ON Verification (`V8_BOUNDED_FINAL_REVIEW.json`)**:
  - `fixed_station`: 857.93 s wall, 2.16 GiB peak RSS, 28/28 physical/event files byte-identical to `source-way-state`, 5 new observer telemetry fields typed.
  - `mobile_robot`: 861.68 s wall, 2.15 GiB peak RSS, 30/30 physical/event files byte-identical to `source-way-state`, 5 new observer telemetry fields typed.
- **Policy Decision**: `agent_query_cache = true` is **APPROVED** for all 6 canonical 7-day Collect episodes.

## 3. Seven-Day Resource Envelope & Concurrency Plan

- **Host capacity observed (`2026-12-06`)**: 32 CPU cores, 30.46 GiB RAM (~20.0 GiB `MemAvailable` with GAMA GUI PID `855603` untouched at 2.06 GiB RSS), 592 GiB free NVMe disk.
- **Historical 7-day 10,800-min measurements (`ranr-seven-day-collect-20261203`, cache OFF)**:
  - `fixed_station`: 8.08 h wall, 4.37 GiB peak RSS, 455.7 MiB disk.
  - `mobile_robot`: 10.67 h wall, 4.98 GiB peak RSS, 2,928.7 MiB disk (0 memory warnings with `-Xmx8192m -XX:+UseSerialGC`).
- **Canonical Collect Projection (cache ON, 6 episodes)**:
  - Estimated wall time per episode: ~3.5–4.5 h (`fixed_station`), ~4.5–5.5 h (`mobile_robot`).
  - Estimated total disk across 6 episodes: ~10.5 GiB (vs 592 GiB free).
  - Admission policy: `-Xmx8192m -XX:+UseSerialGC`, up to 2 concurrent JVMs only when `MemAvailable - uncommitted >= 9 GiB + 4 GiB reserve` and free disk `>= 40 GiB`; dynamically serializes to 1 JVM under current 20 GiB `MemAvailable` to prevent swap pressure.
