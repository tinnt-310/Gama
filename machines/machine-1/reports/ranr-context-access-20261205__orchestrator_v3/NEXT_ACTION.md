# NEXT ACTION (V10 Live Status)

Updated: `2026-12-07T15:32:00+07:00`

- **Overall Status**: **`RUNNING`** (**3 / 6 episodes `VERIFIED_SEALED`**, **1 `RUNNING`**, **2 `PENDING`**, **0 `FAILED`** — NOT `COMPLETE`).
- **Durable Supervisor**: `ranr-canonical-collect-v9.service` (`systemd --user`, `Linger=yes`, PID `676996`), frozen source `a6b0d9ef71b969bc355b6586397c6ad5bf72194d` (`git clean`, JAR SHA256 `d3a5b408...` untouched).
- **Episode Queue**:
  - `run_01_fixed_station_seed800001`: **`VERIFIED_SEALED`** (`5.43 h`, `0` stranded, `13,695` contexts, consumer `PASS`)
  - `run_02_mobile_robot_seed800001`: **`VERIFIED_SEALED`** (`6.16 h`, `0` stranded, `12,816` contexts, consumer `PASS`, energy residual `-9.0e-8 kWh`)
  - **Seed `800001` Paired Exogenous Parity**: **`PASS` (6/6 bit-for-bit identical)**
  - `run_03_fixed_station_seed800002`: **`VERIFIED_SEALED`** (`5.90 h`, `0` stranded, `15,000` contexts, consumer `PASS`)
  - `run_04_mobile_robot_seed800002`: **`RUNNING`** (worker `2454526`, JVM `2454675`, `2,564 / 10,800` min = **23.74%**, `3.22 GiB` RSS, `17.33 GiB` RAM free, `589.33 GiB` disk free)
  - `run_05_fixed_station_seed800003` & `run_06_mobile_robot_seed800003`: **`PENDING`** (auto-dispatched sequentially by supervisor; auto-generates final 6-of-6 English + Vietnamese reports and 8 charts upon completion).
- **V10 Independent Engineering Completed (While Collect Runs)**:
  - Isolated dev branch `dev/v10-readiness-and-fixes-20261207` (`a22574e`) fixed & verified `verify_vinfast_infrastructure.py` (**7/7 native PASS**), Windows `precollect.py` POSIX/UTF-8 P0, `long_collection.py` mode pointer, `pipeline.py` turn-context guard (**99/99 pytest PASS**).
  - Calibration/training readiness dry-run harness **`DRY_RUN_PASS`** across `41,511` sealed contexts, `8` disjoint seed splits, and reproducible V8 fixture extraction.
  - Full experimental design audit (`EXPERIMENTAL_DESIGN_AUDIT.md`), interim 3-episode Vietnamese report + 8 charts (`INTERIM_3_EPISODE_REPORT_VI.md`), and Windows verification runbook + PS1 (`WINDOWS_VERIFICATION_RUNBOOK.md`, `verify_windows_parity.ps1`).
- **GitHub `origin/linux` Sync**:
  - Run `python3 -B /home/tinnt/Vinuni/scripts/gama_sync.py push` (or `/home/tinnt/Vinuni/pushgama`) in terminal to publish verified canonical source + V10 reports to `refs/heads/linux` (`main` and `windows` never touched; no raw datasets uploaded).
- **Strict Scope Boundary**: Official BUILD calibration, RANR-AW training, hyperparameter optimization, and held-out evaluation remain **NOT EXECUTED** until all 6 episodes are `VERIFIED_SEALED`, pre-BUILD successor gates are resolved, and explicit authorization is granted.
