# TRAINING & CALIBRATION READINESS REPORT (V10 — DRY-RUN VERIFIED, NO OFFICIAL BUILD/TRAINING EXECUTED)

- **Updated at**: `2026-12-07T15:30:00+07:00`
- **Overall Status**: **`DRY_RUN_PASS — PENDING_REMAINING_3_COLLECT_EPISODES_AND_PREBUILD_GATES`**
- **Canonical Collect Source (Frozen)**: `a6b0d9ef71b969bc355b6586397c6ad5bf72194d` (`source_provenance_sha256: 81095ad28f47c9b4cbf12f029d41ebeec4e522982f0ea105bace8f49674042ec`)
- **Isolated Dev Readiness Fixes (`source-dev-v10`)**: `a22574e012f9cb58e99472796b1289eb48bb817a`
- **Strict Scope Boundary**: `official_BUILD_calibration = false`, `official_RANR_AW_training = false`, `official_heldout_evaluation = false`. **No model has been trained and no predictive quality is claimed.**

---

## 1. Live Canonical 7-Day Dataset Readiness (3/6 `VERIFIED_SEALED`, 1 `RUNNING`, 2 `PENDING`)

| Run ID | Mode | Seed | Status | Contexts Ingested | Turn-Prefix Nonempty | Via-Relation Nonempty | Censored Violations | Leakage Clean |
|---|---|---:|---|---:|---:|---:|---:|---|
| `run_01_fixed_station_seed800001` | `fixed_station` | `800001` | **`VERIFIED_SEALED`** | `13,695` | `8,173` | `24` | `0` | `PASS` |
| `run_02_mobile_robot_seed800001` | `mobile_robot` | `800001` | **`VERIFIED_SEALED`** | `12,816` | `7,263` | `25` | `0` | `PASS` |
| `run_03_fixed_station_seed800002` | `fixed_station` | `800002` | **`VERIFIED_SEALED`** | `15,000` | `8,915` | `22` | `0` | `PASS` |
| `run_04_mobile_robot_seed800002` | `mobile_robot` | `800002` | **`RUNNING`** | — | — | — | — | — |
| `run_05_fixed_station_seed800003` | `fixed_station` | `800003` | **`PENDING`** | — | — | — | — | — |
| `run_06_mobile_robot_seed800003` | `mobile_robot` | `800003` | **`PENDING`** | — | — | — | — | — |

- **Paired Exogenous Parity**: Seed `800001` = **`PASS` (6/6 bit-for-bit identical)**; Seeds `800002` & `800003` = `PENDING`.

---

## 2. Executable Pipeline Dry-Run Verification (`TRAINING_READINESS_VERIFICATION.json`)

Executed [`verify_training_readiness_pipeline.py`](file:///home/tinnt/Vinuni/research/ranr-context-access-20261205/orchestrator_v3/v10/verify_training_readiness_pipeline.py) (`source-dev-v10`, read-only on sealed data + V8 fixtures):
- **Calibration Consumer & Schema Ingestion**: **`PASS`** across all **`41,511`** recorded contexts (`run_01` + `run_02` + `run_03`) through both `validate_recorded_context()` and `arrival_context()`.
- **Censoring Policy Enforcement**: **`PASS`** — `0` fabricated completion times across all `111` right-censored measured intents (`37 + 32 + 42`); all unresolved intents preserve `completion_time_min = null`.
- **Seed Split & Leakage Prevention**: **`PASS`** — `0` overlaps across all 8 disjoint seed partitions (`collect_train {800001..800003}`, `design_freeze {24001..24003}`, `development {700001..700003}`, `predictive_validation {920001..920006}`, `cmaes_train {11001..11006}`, `cmaes_val {21001..21006}`, `cmaes_optimizer {41001..41003}`, `heldout_test {31001..31030}`). Predictor isolation verified (`scenario_generations = 0`, `future_calls = 0`, `prediction_ms = 0.0`).
- **Fixture Extraction Reproducibility**: **`DRY_RUN_PASS`** — bit-identical SHA256 across consecutive runs on both `fixed_station` (`v8_bounded`) and `mobile_robot` (`v8_bounded`).

---

## 3. Pre-BUILD Engineering Gates to Close Before Official BUILD / Training

Audited by Agent 07+08 & Agent 03-06 (none invalidate the active 7-day Collect datasets):

1. **`P0_7DAY_VS_60H_BINDING_MISMATCH`** (`research_accuracy.py:13-16,69`, `matched_binding.py:83-84`, `long_collection.py:24,93-95`): Downstream 60h binding gates hardcode `measure_minutes=3600` & `collection_policy="legacy_randomized"`, rejecting 7-day `Shortest Path` Collect unless updated on the post-Collect successor before official BUILD.
2. **`P0_CALIBRATION_POINTER_PATH_MISMATCH`** (`long_collection.py:247`, `cli.py:121`): `long_collection.py` fixed on `source-dev-v10` (`a22574e`) to write `gui_calibration/<mode>/latest.json` matching `headless.py:243`.
3. **`P1_PIPELINE_TURN_CONTEXT_GUARD`** (`pipeline.py:160`): Fixed on `source-dev-v10` (`a22574e`) to enforce `validate_recorded_context(context)` inside `collect_calibration()`.
4. **`P1_SHORTEST_PATH_MISSING_FROM_HELDOUT_METHODS`** (`headless.py:25`, `evaluation.py:13-23`): Add `Shortest Path` to held-out `METHODS` so formal Holm-corrected statistical tests compare `RANR-AW` against `Shortest Path` (as well as `No-P2P`, `No-Prediction`, `Fixed-Weights`).
5. **`P1_RESPONSE_PRIOR_SHORTEST_PATH_SHIFT`** (`pipeline.py:235-244`, `Math.gaml:350-365`): Document and evaluate sensitivity of `response_prior["match"]` collected under nearest-station `Shortest Path` offers before locking RANR-AW training.
6. **`P1_ROBOT_QUEUE_PRESSURE_AND_SNAPSHOT_LOAD_ASYMMETRY`** (`ChargingService.gaml:360-377,426-431`) + **`P1_ROBOT_UNBOUNDED_JOB_HISTORY`** (`VinfastInfrastructure.java:109-124,248-255`): Fix on post-Collect successor before official `mobile_robot` RANR-AW training (fixes `snapshot_load=0` blinding, `queue_pressure` downward bias, and $O(T^2)$ shadow/broadcast overhead).
7. **`P1_SINGLE_SEED_VALIDATION_OVERFITTING`** (`training.py:109-110,181`): Expand validation checkpoint seeds beyond 1 fixed seed/case if computational budget permits.
