# GUI & Cross-Platform Verification Checklist (Linux + Windows)

- **Generated at**: `2026-12-06T23:59:00+07:00`
- **Canonical Scientific Source**: `research/canonical-collect-freeze-20261206` / `a6b0d9ef71b969bc355b6586397c6ad5bf72194d`
- **Source Provenance SHA256**: `81095ad28f47c9b4cbf12f029d41ebeec4e522982f0ea105bace8f49674042ec`
- **Native Kernel JAR SHA256**: `d3a5b40811b8ff7fa3de79af1a1ea95833922dabe579d66fc8747bcdd1513a40`

---

## 1. Platform Verification Matrix (Honest Status — Zero Fabrication)

| Target | Mode | Status | Evidence / Reason |
|---|---|---|---|
| **Linux GAMA 1.9.3 Headless** (`models/main.gaml` 4/4 XML bindings) | Headless | **`VERIFIED`** | `source-canonical/evidence/canonical_20261206/portable_gama193.json` |
| **Linux GAMA 1.9.3 Headless `Quick Preview`** | Headless | **`VERIFIED`** (`PREVIEW_PASS`) | `source-canonical/evidence/canonical_20261206/portable_gama193.json` |
| **Linux GAMA 1.9.3 Headless `Collect training data`** | Headless | **`RUNNING`** (67% on Run 01; 730-min bounded `PASS_BOUNDED`) | `COLLECT_STATUS.json`, `V8_BOUNDED_FINAL_REVIEW.json` |
| **Linux Interactive GAMA GUI** (mouse/display/inspector/charts) | Interactive GUI | **`NOT_RUN_IN_HEADLESS`** | Headless automation cannot drive Eclipse SWT GUI; existing user GUI PID `855603` left untouched |
| **Windows Checkout Byte Parity Audit** (LF/CRLF/encoding check) | Static check | **`VERIFIED`** | `WINDOWS_SUCCESSOR_CHECKOUT_BYTES.json` |
| **Windows GAMA 1.9.3 Interactive GUI & Headless Run** | Windows Host | **`NOT_EXECUTED`** | No Windows host accessible from this Linux session |

---

## 2. Linux Interactive GUI Manual Checklist (Post-Collect / Interactive Session)

When opening `source-canonical/models/main.gaml` in GAMA 1.9.3 GUI on Linux:
- [ ] Verify GAMA imports `evstation.ranrkernel_1.0.0.jar` matching SHA256 `d3a5b40811b8ff7fa3de79af1a1ea95833922dabe579d66fc8747bcdd1513a40` (no stale JAR in GAMA workspace plugins).
- [ ] Launch **`Quick Preview`** → confirm road network (`roads_motorcar_20261205.shp`), 11 charging stations (`cs_1`–`cs_11`, including `cs_5` on service road `196896044`), moving EVs, and zero red console exceptions.
- [ ] Switch `charging_system_mode` between `fixed_station` and `mobile_robot` → confirm robots render/dispatch at local depots in `mobile_robot` mode and fixed ports charge in `fixed_station` mode.
- [ ] Launch **`Run me`** with default parameters → verify live monitors/charts update smoothly with no UI freeze.
- [ ] Launch **`Collect training data`** briefly (scratch output path) → verify parameter defaults (`Shortest Path`, `calibrating=true`, `agent_query_cache=true`) and clean exit.

---

## 3. Windows Cross-Machine GUI & Parity Checklist

Before running on Windows (see [`CROSS_MACHINE_SYNC_HANDOFF.md`](file:///home/tinnt/Vinuni/research/ranr-context-access-20261205/orchestrator_v3/CROSS_MACHINE_SYNC_HANDOFF.md)):
- [ ] Pull/fetch from `origin/linux` snapshot (`machines/machine-1/sources/canonical-20261206`) into an isolated Windows worktree (never overwrite active Windows simulations).
- [ ] Verify SHA256 of `extensions/ranrkernel/evstation.ranrkernel_1.0.0.jar` (`d3a5b40811b8ff7fa3de79af1a1ea95833922dabe579d66fc8747bcdd1513a40`), `includes/roads_motorcar_20261205.shp` (`e94bd1ff96dddff280a47b27cd3a8f6b63b877faf3c3f884cec9daf7c258618b`), and all 35 files in `INPUT_SHA256SUMS.txt`.
- [ ] Verify `git status` and `.gitattributes` preserve LF/binary integrity (no CRLF corruption on `.json`, `.gaml`, `.shp`, `.jar`).
- [ ] Execute GAMA 1.9.3 headless `-check models/main.gaml` and `Quick Preview` on Windows.
- [ ] Execute 1 short bounded parity check (`730 min`, `seed=800001`, `fixed_station`) on Windows and compare 6 exogenous SHA256 hashes against Linux canonical Run 01.
- [ ] Open `models/main.gaml` in Windows GAMA 1.9.3 GUI and complete the interactive display/parameter checklist above.
