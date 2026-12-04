# Active task — complete two verified seven-measurement-day Collect datasets

User attachment /home/tinnt/.codex/attachments/38ab32f4-7230-441f-8bcf-d5eaf1892152/Pasted text.txt is the authoritative current request. Execute end to end, no calibration/training/heldout. Preserve original datasets and physics/resource allocation.

Canonical input project /home/tinnt/Gama_Workspace/Nha Trang CSs planning has uncommitted Windows fixes and a paused/open GUI. Do not modify that source while a Collect uses it. Work isolated under this directory/source, copied all 552 eligible source files using the existing publisher snapshot function. No GitHub push.

Source branch research/seven-day-collect-20261203. Baseline commit 6fe4486. Repair commit e2f31f9. Source currently clean except untracked .venv symlink pointing to canonical environment. PYTHONPATH=src:tests, RANR_WORKSPACE=source, PYTHONDONTWRITEBYTECODE=1. Kernel is ../kernel/ranrkernel.jar, built from this source. Portable package also rebuilt.

Changes implemented:
- Runtime message accumulator float64, UTF-8 byte size via new native operator, compute serialization once per broadcast.
- New utf8 native entry point, manual GAML registration, ABI/path marker.
- CRITICAL discovered real native isolation bug: cascaded OSGi config loaded /opt/gama-platform/dropins/evstation.ranrkernel_1.0.0.jar instead of the bound private jar. Actual JVM class-load traces in /tmp/ranr-kernel-classload.log and /tmp/ranr-kernel-isolated-classload.log prove before/after. launcher.py disables osgi.configuration.cascaded and sharedConfiguration.area. New operator compilation and 5 native fixtures now verify actual private ABI path.
- Added calibration_7day.json with warmup360, measure10080, drain360, seed800001, full fleet, Shortest Path, predictor disabled. Legacy 3-day configuration unchanged.
- Registered seven-day profile in session.protocol_deviations and collection_protocol identity. Day validator now uses floor(total/1440), measurement coverage validates all 22176 sid/time snapshots.
- Collection payload validator catches JSON/CSV NaN/Inf/schema errors and underreported/overflowed communication counters before sealing. Both managed eligible full collections and experimental Collect smoke paths use it.
- Updated synthetic GUI metric fixture to include genuine zero communication/message counts.

Verified:
- 591 root Python tests passed, one optional Matplotlib Axes3D warning. First full recursive pytest collection failed because recovery_integration imports external historical control modules. Preserve original logs, do not claim these tests passed. Root test_scoped_evidence initially needed trusted commit object, fetched read-only from canonical Git into isolated Git, now PASS.
- All 82 GAML models compile. 5 native fixtures passed including physical, protocol, outage, driver behavior, overflow/Unicode. Native ABI identity verified.
- Latest targeted suite 64 passed after payload/protocol metadata changes.
- First two full-fleet smoke episodes (0 warmup +1 measure +360 drain, seed800001, each mode) completed, outputs under preflight/<mode>_r1.
- Second pair running under preflight/<mode>_r2, includes final payload validator and final committed source. Logs SMOKE_FIXED_R2.log, SMOKE_ROBOT_R2.log. Must monitor to completion, compare exogenous and physical outputs r1/r2 for reproducibility. Do not modify source while running.
- Independent cs5 diagnosis: station node6482 has no incoming arc, one outgoing oneway=yes way196896042 to node4127. Reverse reachable nodes exactly1, forward8799. Original SHP directions match. Keep station IDs/location/roads unchanged.
- cs6 bottleneck from prior read-only analysis remains model design. Keep fleet/robot/driver/resource configurations unchanged.
- Single seed even with7 measurement days does not establish predictive/calibration scientific acceptance. No automatic prior build.

NEXT:
1. Wait for r2 smoke completion and inspect payload/physical validation receipts.
2. Verify r1/r2 deterministic exogenous + physical artifact equality and pair input matching.
3. Run final targeted tests if changes require, do not modify source after this commit unless a real failure is diagnosed.
4. Generate SOURCE_FREEZE.json, including all tracked source file hashes + local kernel registration artifacts, commit and provenance. Generate COLLECT_PLAN.json programmatically only after gates actually pass. Configs for both modes in registered_configs/<mode>.json. Native heaps 4096MiB serial GC, enough memory measured: both smoke JVM RSS ~1GiB, MemAvailable~17GiB with GUI open.
5. campaign.py in this directory is prepared deterministic stdlib controller/worker. Requires SOURCE_FREEZE.json {files:[{path,sha256,symlink?}]} and COLLECT_PLAN.json {preflight_passed:true,jobs:{mode:{configuration,configuration_sha256,output}}}. Review before use. Uses own fcntl lock, exact PID/start ticks, native workers, SHA sealing and exogenous pair verification. No AI. Waits resource-admitted, no wall timeout. Native output container should be new directory under source/outputs/gama_ranr/collection/<mode>/seven_day_seed800001, actual session folder will nest collection/<mode>/<runid>.
6. Start persistent user service using systemd-run --user with require_escalated as needed. KillMode=process preserves native workers across controller restart, Restart=on-failure RestartSec60. No force kill, no changes to global GAMA installation. campaign.py worker uses source .venv, source-private launcher/kernel, environment and output isolation.
7. Monitor actual progress/process/resources through completion. No arbitrary deadline, healthy jobs continue. Repair recoverable errors in scope without mutating frozen active source. If interruption, controller reconciliation is process reattachment only, NOT physical checkpoint/resume.
8. Perform final raw integrity, coverage analysis, paired comparison, scientific readiness and limitations, write final report with actual results. Do not stop at launching jobs. Consider safe integration of source changes into canonical project after all active source usage is reconciled; GUI stock extension is old and new operator requires matching bundle, so do not silently break user's GUI/install.

## Long execution is now actually running

- Source e2f31f9e14d096de84c6064a4f91941cf3df936f is frozen, 561 source/kernel files hashed and read-only.
- Both r2 smoke episodes COMPLETE with final payload checks. r1/r2 native exogenous/physical/CSV artifacts identical bitwise for both modes. See REPRODUCIBILITY.json, SOURCE_FREEZE.json, COLLECT_PLAN.json.
- Mandatory collection preflight PASS. User service ranr-seven-day-collect-20261203.service started successfully.
- Actual workers 1813388 (fixed) and 1813389 (robot), Python children1813390/1813391. Native JVMs observed1813675 and1813692. Exact identities/startticks and observed descendant RSS/CPU stored by controller in CAMPAIGN_STATE.json.
- Output containers are source/outputs/gama_ranr/collection/<mode>/seven_day_seed800001, with actual native session nested collection/<mode>/<runid>.
- Both native jobs passed initialization and are advancing. Monitor CAMPAIGN_STATE.json and actual native_progress.json. Do not stop at launch. Wait through completion.
- Source itself must stay unchanged. campaign.py/register_campaign.py/analyze_completed.py also made read-only, hashes in EXECUTION_PROGRAMS.json. No edit of these running executor files.
- Controller service already verifies sealed artifacts, source/config freeze, 22176 measurement snapshots and six paired exogenous files before marking COMPLETE. It supports process reconciliation after controller restart, not physical checkpoint/resume.
- On completion run source/.venv/bin/python -B analyze_completed.py from this task directory (or absolute script path). This script reads sealed outputs, checks hashes, produces FINAL_ANALYSIS.json and FINAL_REPORT.md including coverage and calibration readiness. It does not simulate or calibrate.
- Need final independent review of final report, code changes, resource receipts and any failure. Still no calibration/training/held-out.
- 7 days per mode at one seed remains one independent episode each. Existing BUILD requires three seeds; do not claim calibration/training acceptance.
- Archived tests were retried with src:tests:scripts/recovery_pipeline path. PYTEST_RECOVERY.log has42PASS/55FAIL due missing historical certificate/authorization paths and an outdated training rejection text expectation. Preserve these real failures and explain they are outside active Collect path, not PASS and not reason to relax current guards. Root suite591PASS plus final changed-module targeted64PASS. No simulation was run by historical recovery tests.
- cs5 precise root cause saved in CS5_DIAGNOSIS.json: zero incoming arcs at node6482, one outbound arc on oneway yes ĐT.657B. Source GIS unchanged.
- New positive UTF-8 counter checks and full JSON/CSV schema/nonfinite checks are part of session verification now; old 3-day datasets remain untouched.
- Canonical /home/tinnt/Gama_Workspace/Nha Trang CSs planning has not been modified during this task. The repaired code and data execution use isolated source. Final response must disclose actual source/data locations and this isolation decision. Global GAMA installation/GUI has not been changed.

## Registration metadata amendment and actual controller reattachment

ACTUAL_LAUNCH_VERIFICATION.json confirms frozen source, actual native configuration and all six exogenous inputs match. The original COLLECT_PLAN expected timeout_seconds=None from the driver JSON, while the native config decoder records its default21600 because that field is not transported via GAML. The managed run_model driver has no wall timeout. All physical/configuration parameters were identical.

Preserved initial registration in COLLECT_PLAN.initial.json and documented a metadata-only revision2 in REGISTRATION_METADATA_AMENDMENT.json. Revised expected_configuration timeout to the actual decoder default21600 and explicitly recorded driver_wall_timeout_seconds=None. Actual input config files, frozen source and native parameters did not change.

Verified user service KillMode=process and restarted ONLY its controller to load corrected expectations. Actual worker PIDs1813388/1813389 and JVM PIDs1813675/1813692 remained unchanged and simulation progress advanced through405min. This is real controller process reattachment, not a native simulation restart or physical checkpoint resume.

Do not rerun register_campaign.py now: its original generation logic predates this metadata amendment. Use current revision2 COLLECT_PLAN. Its output expectations are now exact and campaign.verify_job remains strict.

Observer unified exec session16366 streams CAMPAIGN_STATE milestones until COMPLETE/FAILED. Use write_stdin with yield_time_ms55000 inside functions.exec pragma yield_time_ms60000 to wait without exceeding60-second blocking guidance. Keep working through actual collection completion. No final readiness handoff.

## Deterministic completion and resource observers added during the long run

User services ranr-seven-day-finalize-20261203 and ranr-seven-day-resources-20261203 are running. finalize_when_complete.py waits for CAMPAIGN_STATE COMPLETE then executes the previously frozen analyze_completed.py; FINALIZATION_STATE.json and FINAL_ANALYSIS.log record actual analysis status. observe_resources.py records controller process/progress identities, host memory/PSI and disk availability every60sec in RUNTIME_HISTORY.jsonl. Neither controls or attaches to JVMs. Both script hashes are recorded in EXECUTION_SUPPLEMENTS.json and files are read-only. Do not edit running source or these executors.

functions.exec read-only monitor cell519 yields milestone updates; use functions.wait cell_id519 yield_time_ms60000 max_tokens300. It exits for collection failure or finalization COMPLETE/REQUIRES_REVIEW. The original observer exec session16366 also exists but is redundant and read-only.

Last explicit state around2026-12-04T00:22+07: fixed3975min, robot3482min. Both JVMs/worker identities unchanged. Latest MemAvailable12GiB, PSI instantaneous rolling CPU/memory/IO0, JavaRSS fixed4.12GiB and robot3.97GiB. Increasing RSS alone is not proof of leak/OOM. Continue through10800min and full sealing; if actual failure preserve partial data and diagnose, do not restart healthy workers or change frozen source. No final completion claim yet.

## Fixed collection completed; robot still active

Fixed actual10800physical minutes completed and worker exited0. CAMPAIGN_STATE jobs.fixed_station=COMPLETED. Folder is in state.result.folder; manifest status complete/dataset_verified true/scientific_acceptance false. Source SHA fbd827a6758a02a513141d07b070557044d0fea68470cc3b1b5d4db40e6e0846.44artifact hashes independently reread/verified in FIXED_SEALED_REVIEW.json; data size477847303bytes. Native simulation wall29072.8496sec, maxRSS4577624KiB, exit0. Correct private ABI path explicitly confirmed from saved console.log in output container root, next to resources.json. Physical372683SOCrows/6601service starts/4700persistent vehicles/125ports, measurement22176snapshots and7full measurement days; collection_audit independent73908directed source segments and6930contexts all matched Dijkstra/driver behavior. Context counts per7days985/1095/1060/982/938/926/944, arrivals6565/service starts6435. All7fleet models observed: Minio/Herio/Limo Green, VF3/5/6/8. No station sid6=cs5 contexts, as graph diagnosis predicted.

IMPORTANT actual technical warning: fixed console contains1941 lines of exact existing MEMORY_WARNING, no other error marker. This is NOT proof of OOM, and do not call every warning false positive. Installed GAMA core bytecode is saved in GAMA_MEMORY_TIMER_BYTECODE.log with jar SHA and GAMA_MEMORY_PREFERENCES_BYTECODE.log. MemoryUtils.availableMemory returns floor((free+max-total)/1e7); PlatformAgent$1 incorrectly divides this by1e6 again for display, so0megabytes is a display unit bug. Warning predicate still detects low heap headroom; default threshold20percent. Existing guards already exempt this exact warning, but still reject OOM/fatal/model errors. No guard was weakened in this task. Native completion, physical/provenance checks passed; report the warning/GC data honestly. Do not patch installed GAMA while robot runs.

Fixed metrics:6559measurement intents,6425completed intents,134unresolved,983not_on_time, meanwait242.00215645min, observed-contractP951982.17155753min, unmet2334.26693878kWh, mobility_unserved15877. Deadline360 is an on-time target, not hard queue cancellation; long waits and right-censored intervals are retained, so do NOT claim complete drain resolves every request or interpret observed censored P95 as unconditional true quantile. Source objective.json/Evaluation.gaml define this existing contract.

Communication counters cover WHOLE10800physical-minute episode, including warm-up/drain, not just measurement. Fixed sent269430, logged/received269387, inferred43inflight at end; counter21017457800bytes positive, payload validation passes. CSV logs terminal delivery/loss, not every send immediately; pending packet identities not exported independently. Smoke2and22pending cases confirmed earlier. See SMOKE_COMMUNICATION_CENSORING.json.

AUDIT_FINDINGS.json now documents14changed source files, original bugs, cs5/cs6, single-seed/archived tests, optionalAxes3D warning, communication-window/inflight limitations, and installed GAMA memory display bug. Complete this report status after BOTH datasets and final analysis actually finish.

Remaining robot JVM1813692/worker1813389 continue same run. Last notify around8405min, not complete. Do not stop at fixed success. Continue functions.wait cell519 yield60000 max_tokens250. Finalizer service automatically runs frozen analyze_completed.py only after BOTH are verified; FINALIZATION_STATE.json records outcome. After robot completes independently inspect its receipt/console/resources/hash/coverage as fixed, then review FINAL_ANALYSIS.json and FINAL_REPORT.md and augment final report with actual runtime/resources, warnings, station/model/hour/SOC coverage, censoring and readiness limits. Current frozen analysis report alone omits detailed resources and warnings, so human/assistant review remains required. Final evidence manifest should hash auxiliary logs/resources/reports as well as the sealed raw datasets. No calibration/training/heldout or additional seeds.

## Additional completed fixed audits while robot continues

Read-only audit_consumer_schema.py fixed_station passed, CONSUMER_SCHEMA_fixed_station.json. It calls validate_collection and pure arrival_context schema, streams calibration snapshots/contexts/fractions and joins arrival labels; NEVER calls collect_calibration/build/training.6930unique context tokens,22176snapshots,35950busy rows,200216release fractions,1702860energy fractions,6551nonzero-route ETA labels and0unobserved accepted-route labels. ETAfactor mean1.2035321167/max13.44382622/min1.00618918, no factors<1. The topfactor is8.678m route, base1.04137seconds versus14actual seconds; see FIXED_ETA_TAIL_DIAGNOSIS.json. Do not clip or claim motion defect; short denominator clearly enlarges ratio, precise physical delay cause is not isolated. AUDIT_FINDINGS records calibration-model risk.

Read-only audit_state_coverage.py fixed_station passed, STATE_COVERAGE_fixed_station.json. It checks snapshot queue/occupancy coverage and exact event duplicate rows. No duplicate events; no fixed snapshot with a nonempty queue and an idle powered port. cs6 has2008of2016snapshots with queue, maximum snapshot queue205 (continuous metric206). Otherstations idle capacity is spatial imbalance, not same-station scheduling failure in observed5minute grids. Do not confuse snapshot appearances with time utilization or independent replications. For robot it also checks sid/sequence uniqueness and duplicate event payload excluding sequence, plus robot state/SOC appearances. Run BOTH new scripts for mobile_robot only after its manifest is sealed. Programs are read-only with hashes in EXECUTION_SUPPLEMENTS.json.

Last observed robot10315.0min (controller timestamp1796347832.9816413), fixedCOMPLETED. functions.wait cell519 continues until finalizer finishes or a failure. Remaining485.0physical minutes at that observation; keep waiting to10800and verification. Then run consumer/state audits on robot, independent console/resources/hash review, final read-only pipeline contract check as needed, and final report enhancement with all actual evidence. Current FINAL_REPORT generator omits detailed memory warning/resources and censored-tail semantics, so amend final report after automatic output. No newcalibration/BUILD/training/heldout/seeds.

## CRITICAL UPDATE — robot failed final verification, source successor being repaired

DO NOT claim both datasets complete. Robot native physical execution DID reach10800 (completion.json), but dataset manifest statusverification_failed/dataset_verifiedfalse: Per-robot telemetry differs from station ledger:grid_kwh. Workerreturn1, controllerCAMPAIGN_STATEFAILED, finalizerCOLLECTION_REQUIRES_REVIEW. OriginalFailedrobot rawinventory hashes preserved ROBOT_FAILED_INVENTORY.json. No raw was modified. Fixed remains COMPLETE/verified exactly as before. All original native JVMs exited. Failedcontroller was stopped to prevent repeating same receipt failure; no healthysimulation killed.

ActualDecimaldiagnosis: cs6 stationgrid17956.30004486 vs sumperrobot17956.30004502 =>1.6e-7kWh >existing1e-7. cs8 stationglobal energyresidual-1.9e-7, andcs9 serviceseconds aggregate mismatch-1.07e-6 >1e-6. Eachindividualrobotenergy residual <=2e-8. Code VinfastInfrastructure.Engine.advance independently accumulated station/per-robot identical increments in differentorders; stationenergy/time telemetry drifts. Do NOT increase tolerance, repair raw fields or promote originalFAILED.

Successor worktree created at recovery_telemetry_v2/source, branchresearch/seven-day-telemetry-20261204 basede2f31f9. Existingfrozenoriginalsource/kernel untouched. Newsource/.venv symlinkcanonical. Uncommittedfixes now implemented:
- JavaVinfastInfrastructure removes duplicate stationincrements; synchronizeTelemetry does compensated reduction ofperrobot11energy/time totals at everyEngine.advance return. No event/SOC/job/perrobot/control/RNG updates changed.
- Javaexport_telemetry action deep-copiesfinalstate and adds binary64hex companions for finalcriticalcounter/energy values, preserving producer precision throughGAMA8decimalJSON. Runtime.gaml robotledger export uses this action ONLY in mobile branch. No livecompanionfield/P2Ppayload overhead; physicaltimestamps unchanged.
- Pythoninfrastructure canonicalizer validates everydisplayednumeric field within known8decimalJSON quantizationbound5e-9+ULP ofproducerhex; then runs SAME physical tolerance1e-7energy/1e-6time. Legacyledgerwithnoencoding staysstrict and failsunchanged. Alsofixed energy_residual_kwh returnedlastrobot residual instead ofstationresidual.
- VinfastHarness testtransport addsT incrementalphysicalclock loop andE exactexport (doesnot mutate live state). Newtests/test_robot_telemetry_precision.py.

Executedtest_robot_telemetry_precision+test_vinfast_mobile:40passed in3.40s. Tests coverDecimalindependentstationreduce,64,800one-secondsteps,nonmutatingexport,8decimaltransport,forgedcompanionrejection,legacystrictguard. Buildinitialcommandwithout--build correctlyrejected staleportableproof; no oldbundle used. Actualpackage_native_kernel.py nowRUNNINGexecsession700? obtain currenttoolresult sessionid. It builds newprivatekernelunderrecovery_telemetry_v2/kernel (neveroverwriteoriginalBASE/kernel) and portablebundle; outputrecovery_telemetry_v2/BUILD.log.

NEXT CRITICAL:
1. Finishbuild, commitnewsource, fullrootPythonregressions595ish, requiredNativeGAMA fixtures and actualnewfull-fleet361smokesbothmodes. Preservelogs.
2. Minimizeold/new numerical failure with actualJavaEngine source old/new, ideally648000one-secondsteps700jobs stress; compare ALLphysicalstate/jobs/robotfields/events bitwise after removing ONLY11stationtotals. IndependentDecimal reference; oldfailsstream/newpassesstrict. No thresholdrelaxation.
3. Need freshVALIDrobotCollect on correctedsource; originalrobot remainsFAILED anddiagnostic-only. Do not repairitsrawoutputtogreen. Newoutputdirectory, source/configfreeze, ownkernel. Consider8GiBheap with actualresourceadmission; current4GiBheadroom warnings are notOOM, actualfailureisnumericaltelemetry.
4. Preservevalidfixedcollection. Avoid rerunningit unless scientificallyneeded. Possible scopedfixedsourcecompatibility proof: changesrobot-only numericaltelemetry and finalexportguardedmobile; fixedfleet/driving/policy/codebranchesunchanged; actualnewfixed361smokebitwisephysical/exoplan parityvs originalpreflight r2 supportsnoninterference. Existingstrictpaircontroller expectsidenticalsourcehash and originalplanFAILED; do NOT silentlyoverwriteit ordropgate. Createproperlyversioned recoveryregistration/certificatebasedon realdiff/binary/nativeevidence to reusefixed only if defensible. Otherwisefreshpairedrunupdatedsource. Rawfixedremainsatoldsourceidentity. Do notfabricateimportacceptance.
5. Deterministicexecutionlayernewregistration/outputs required; do not rerunoriginalcampaign.py orregister_campaign.py (wouldreusefailedoutputandobsoleteplan). No actualcalibration/BUILD/training/heldout.
6. After bothusablevalidateddatasetsavailable, consumer/schema/stateauditsandfinalreport. render_final_report.py preparedbutNOTexecuted, assumesbothnewdatasetvalidated/strictpairedreceipt; mustadaptfor anylegitfixedcompatibilityinstead ofsilentlychangingoriginalevidence. FINAL_REPORTdoesnotexistyet.

Originalfunctions.execmonitor519 completedFAILED; oldobserver16366 mayalsoexit. Do notwait519again. Nativecurrentnone exceptunrelatedGUI. Needcontinueactualrepair/research, not endgenericreadiness.

## CURRENT EXECUTION MOVED TO RECOVERY V2
FreshrobotnowactuallyRUNNING onsource d01f628. See recovery_telemetry_v2/HANDOFF.md for current authoritativecontinuation. OriginalCAMPAIGN_STATE remainsFAILEDandmuststayhistorical. Oldfixedvalidretained; oldrobotfailedpreserved.

FINAL: recovery_telemetry_v2/FINAL_TASK_REVIEW.json and FINAL_REPORT.md document actualcompletion ofbothverified7measurementday datasets. OriginalCAMPAIGNFAILED remains historicalfirstrobotfailure; do not confuse it withcurrentCOMPLETE. No Nativeworkerfromthis task remainsactive. No BUILD/training/heldout.
