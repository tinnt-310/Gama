# Mode-bound Monte Carlo probes

`benchmarking._probes` now takes `RunConfig`, registers its full temporal profile,
and explicitly supplies world step, coupled/physical substep, P01, charge
efficiency and legacy externality mode to `RanrPredictionBenchmark.gaml`.
Incremental externality defaults off. The fixture now initializes calibrated
energy samples and `GAMA_train` source exactly as Runtime does; the old fixture
kept development defaults for those two fields. Old CSVs remain historical and
are not silently transferred to this corrected predictor.

Each sample count has `registration.json`, emitted `actual_identity.json`, raw
`probes.csv`, source-bound `native_fixture.json` and immutable `receipt.json`.
Native actual identity includes clock/P01/externality settings, seed, sample
count, calibration path/source, energy/arrival prior counts and probe design.
Reuse verifies actual identity, model hash, exact XML parameters, Python/source
provenance, marker/console, XML+simulation resource exits and all artifact hashes.
A changed identity or raw CSV fails before cache reuse. Partial results are
preserved; a complete run interrupted during receipt publication can seal its
receipt without executing another JVM. Fake-executor receipts are marked and
cannot supply native accuracy evidence.

The default command only registers a three-row, station7/probe0, 32-sample smoke:

```sh
python -m ranr.gama.mc_probes register --config CONFIG --output SMOKE
python -m ranr.gama.mc_probes execute --config CONFIG --output SMOKE
```

The smoke uses the actual prediction benchmark root, so its XML compilation and
native instantiation must succeed before a large MC study. It establishes mode
binding, not accuracy, MODEL, within-step physics or official training readiness.
No command starts a native job by import or registration.

The continuation study preserves 165 rows (three methods × eleven stations ×
five probes), tolerances mean1/P955/externality5 minutes and minimum95% pass per
method. The half-tolerance reference check is unchanged. It evaluates the
historically registered8192-sample choice without redoing the small-sample grid:

```sh
python -m ranr.gama.mc_probes study-register --config CONFIG --output STUDY --mode-smoke SMOKE/probes_32
python -m ranr.gama.mc_probes study-execute --config CONFIG --output STUDY --mode-smoke SMOKE/probes_32
```

First compare8192 with16384 at half tolerances. Only if that reference pair is
unstable, compare16384 with32768. Stop at the first stable pair and evaluate
locked8192 against its high-sample reference at the original full tolerances.
If no stable pair exists or8192 fails, preserve failure and stop for diagnosis.
The source-bound native mode-smoke receipt is verified before large dispatch.
`mc_accuracy.json` is MC-only; it cannot replace physical/calibration/predictive
or MODEL acceptance. The general `accuracy` action retains the original adaptive
sample-selection protocol when a new registration scientifically needs it.

A cost upper bound in sample slots is96 for the three-row smoke,4,055,040 for the
first full reference pair and9,461,760 if32768 is required. These are work counts,
not measured runtime; scheduler time estimates must use the actual smoke/native
resource records, and a one-station smoke may not represent the heavy burst and
exposure probes. No fixed72h grant is added. Unchanged kernel bytes may be copied
into an isolated bundle with `scripts.native_temporal_binding.reuse_kernel`;
this preserves hash-linked build origin and performs no Java compilation.

`benchmark(..., standing_authority=PATH, fixed_step_energy=PATH)` consumes existing
current-source native validation and selected-step energy/physical evidence.
It retires only the cross-timestep comparison on that explicit authority path.
Without binding, legacy cross-step and72h behavior remains. MODEL/design,
calibration and native validation are still required by their existing release
contracts. `benchmark_budget` accepts a larger finite registered duration only
with verified authority. Canonical timestep is preserved in concurrency configs.

Engineering tests inject fake execution and guard native launch APIs; they do
not establish native mode correctness or estimator accuracy. Run the registered
minimal native smoke first, under the root resource controller.
