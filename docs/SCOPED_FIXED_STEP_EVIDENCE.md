# Reusing selected-step native evidence

The optional `scoped_evidence` adapter retains the actual historical execution
sources. It checks the target checkout and committed source, immutable native
artifacts, trusted original commits, raw F04/FIFO, finite physical fixtures and
exact scientific dependency projections every time it is verified. It transfers
no Monte Carlo, predictive, calibration-applicability or global model gate.

After committing the target source, bind its own unchanged native kernel bundle
using `scripts/native_temporal_binding.py`'s `reuse_kernel` function. This copies
and registers identical verified bytes in the target's parent `kernel` directory;
it does not compile Java or modify the original bundle.

Run `scripts/scoped_evidence_compatibility.py build --output <adapter.json>
--temporal-binding <original W02 temporal_binding.json> --finite-validation
<original pressure validation.json> --energy-regression <original pressure
energy_regression.json> --ab-registration <original NATIVE_AB_REGISTRATION.json>`.
Use the pinned Python interpreter with `RANR_WORKSPACE` and `PYTHONPATH` pointing
to this checkout. The `verify` action requires only `--output <adapter.json>`.

Production APIs accept the adapter explicitly:

- `fixed_step.verify_fixed_step_physics(config, compatibility=path)` checks the
  selected temporal/calibration identity and returns finite physical scope.
- `acceptance.model_acceptance(config, physical_compatibility=path)` uses that
  finite scope while retaining every existing native, MC, calibration and
  predictive prerequisite.
- `design.freeze_design(folder, decision, temporal_compatibility=path)` links
  the original native binding and adapter into the existing scientific freeze.
  All previous scientific flags and freeze dependencies remain mandatory.

After an integration commit, rebuild the adapter against that target source.
Exact dependency comparisons are recomputed; historical native artifacts and
their execution source are never edited. A missing projection, foreign source,
modified native input or attempt to transfer global scientific gates fails.

The nested worker layout also needs explicit registered paths for the R01
protocol and execution-design files before the legacy canonical runner is used.
Those files are in `work_end_to_end`, whereas legacy modules derive `BASE` from
the checkout's parents. This adapter does not repair location assumptions,
copy historical data, or override `RANR_WORKSPACE` to import foreign modules.

The independently run `models/tests/RanrPredictionBenchmark.gaml` fixture may
differ after MC mode-binding work without invalidating these physical scopes.
That one exception is permitted only when import closures computed from the
actual immutable temporal, finite-physics and full-native receipts demonstrate
that neither historical nor target native execution reaches the fixture.
The proof retains both fixture hashes and both import closures and explicitly
transfers no MC-fixture evidence. Other GAML files and executed dependencies
still require their existing exact projections. Missing/ambiguous imports,
imports escaping the checkout, or making this fixture reachable are rejected.
