# GAMA — incremental Congestion Externality DES

Mission `gama-ranr-exploratory-20261121`. Experimental branch only; canonical and current frozen E0 value evaluations remain unchanged.

**RUNNING:** implemented shared-prefix DES, explicit left-limit fork at probe arrival, independent branch arrays/cursors/ready heap, legacy scheduler fallback for unsorted job priority/horizon/iteration limits. `ranr_incremental_externality=false` by default. Scenario construction and RNG remain outside the paired scheduler. No cross-request cache was introduced. Mode is part of prediction cache identity and immutable live settings.

Physical correctness and prediction/externality agreement remain required. Cross-timestep equivalence is `OUT_OF_SCOPE_BY_RESEARCH_DECISION` under the latest user research decision; historical FAIL evidence is unchanged. No canonical timestep has been approved by this optimization change.

Verification executes only after the five frozen C jobs are COMPLETE and no Java process is active. Standalone actual Java queue methods are extracted from this source, compared against untouched `scheduleRaw`, and timed with copying/setup included. Edge coverage: occupied heterogeneous ports, aggregate caps, taper/SOC, cancellations, tied arrivals/completions, zero energy/zero capacity, horizon truncation, unsorted fallback and both forecast-clock modes. The verifier uses an existing diagnostic numerical allowance 1e-7, not a relaxed scientific threshold. It does not compute fitness or launch GAMA.

Floating point: splitting one energy integration interval at the fork may change final bits. Raw arrays, per-probe waits/services, total waits, cleared state and signed H must agree within the registered diagnostic precision; bitwise equivalence is not asserted. Event iterations are telemetry, not a forecast output.

Timing: legacy `externality_ms` covered only the separate baseline call; opt-in paired execution covers both branches in that counter. These two telemetry scopes must not be compared as a speedup. The paired-method benchmark times both computations for both implementations. Full forecast/operator and full-episode native performance remain NOT STARTED until separate source-bound native registration/budget is available.

Canonical integration requires actual parity results, a measured benefit for representative forecast workloads, GAML compilation, native forecasts/results agreement and a controlled performance comparison. No MODEL/official-training gate is closed by this branch.

[Live engineering status](../STATUS.json) · [Actual Java results](../RESULTS.md). Both update independently after C completion; no speedup is claimed before those results exist.
