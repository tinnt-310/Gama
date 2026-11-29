# Matched-calibration temporal binding after BUILD

`ranr.gama.matched_binding` provides a deterministic post-BUILD diagnostic task.
It transfers no calibration, prediction, MC accuracy, MODEL, canonical or
training gate. The existing `validation.run_model` performs each native XML
export and simulation; `fixed_step.verify_temporal_binding` rechecks the final
four-method native configuration/source/clock proof.

Create an immutable plan after committing the final target source:

```
python -B -m ranr.gama.matched_binding plan \
  --build-job <registered-original-BUILD.json> \
  --authority <STANDING_AUTHORIZATION.json> \
  --protocol <original-R01_R03_PREREGISTRATION.json> \
  --execution-design <original-R01_EXECUTION_DESIGN.json> \
  --output <new-target-binding-directory> --plan <new-plan.json>
```

Plan creation does not require calibration data to exist. Register its command
and environment with the master, using its BUILD dependency, resource envelope
(one native JVM, heap 2 GiB, RAM envelope 4 GiB, two CPU cores) and expected
artifact paths. Do not substitute the historical v5 binding for this task.
The scheduler must wait for actual successful BUILD and run the plan with its
registered environment. `register --plan ...` resolves exact post-BUILD input
counts and hashes without running native; `execute --plan ...` resolves that
same registration and runs all four methods serially.

The post-BUILD registration verifies three complete normal train collections
at seeds 800001–800003, 360/3600/360 minute windows, 4,700 initial actors, sealed
actual P01=true/coupled1/DES=false configurations, completion markers and
original strict F04 receipts. Collection and calibration original sources stay
unchanged. Full raw physical ledger validation is still performed by the
original BUILD; this binding helper does not substitute for it or certify the
statistical adequacy of calibration.

The fixture no longer assumes v5 counts 6475/1408. Four positive count parameters
come independently from hash-bound calibration bytes: energy samples, arrival
priors, snapshots and ETA factors. The fixture asserts the loaded sizes, positive
energy/ETA support, context field dimensions and issuer domain, all 11 station
prior pools, exact selected clocks, 125 ports and 30 fixture actors. Its exported
identity is checked against the registered counts, each station's snapshot
population and numerical summaries of loaded energy/ETA/arrival energy. All
four methods use explicit P01=true, coupled physics at one second, world step
60 seconds, DES=false, 32 MC samples and diagnostic seed 900001.

Raw `native_execution.json` is retained. Enriched native evidence, each method
row, aggregate `temporal_binding.json` and final `receipt.json` are written
immutably. Sealed resume revalidates source, calibration, protocol, original
BUILD identity, native configurations, resources, actual loader identity and
recorded Python before reuse. Partial outputs are preserved and rejected for
blind retry. `verify --receipt ...` is the completion verifier.

Tests can inject an executor, but such runs are permanently labelled engineering
fixtures with `passed=false`; default receipt verification rejects them. Neither
planning nor tests compile Java or launch GAMA.

Changing this temporal fixture makes the old temporal binding projection
inapplicable to the new target. Preserve historical scoped adapters and rebuild
only scientifically justified scopes after the new target-source binding exists.
This module intentionally does not create a matched calibration import
certificate or transfer an old global scientific PASS.
