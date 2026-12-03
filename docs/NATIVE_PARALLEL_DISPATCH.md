# Native training and evaluation dispatch

This implementation prepares real headless GAMA execution. It does not start a
campaign by import or preflight. Engineering test episodes are explicitly marked
and cannot be supplied to official training.

## Supervisor integration

Use this checkout's Python modules (`RANR_WORKSPACE` and `PYTHONPATH=source/src`)
and the pinned interpreter. The deterministic entry point is:

```sh
python -m ranr.gama.parallel_campaign preflight --config CONFIG --budget BUDGET --standing-authority AUTHORITY
python -m ranr.gama.parallel_campaign train --config CONFIG --budget BUDGET --output OPTIMIZER --standing-authority AUTHORITY --workers N
python -m ranr.gama.parallel_campaign train --config CONFIG --budget BUDGET --output OPTIMIZER --standing-authority AUTHORITY --workers N --resume
python -m ranr.gama.parallel_campaign evaluate --config CONFIG --models OPTIMIZER --output HELDOUT --standing-authority AUTHORITY --workers N
```

`preflight` is read-only and exits unsuccessfully when prerequisites fail.
`train` repeats verification before acquiring the existing exclusive CMA owner
lock. It uses the existing four-method/three-optimizer-seed loop, full native
candidate evaluations, strict fitness validation, lexicographic ranks, fixed
validation selection, and registered stopping criteria. There is no second
optimizer owner. The existing evidence contracts remain mandatory. Optional DES
acceptance is not introduced as a prerequisite.

Only pass a config whose temporal mode, source, objective and calibration are
accepted. The legacy official `RunConfig` rejects experimental coupled physics;
the W02 temporal-mode integration is required for the physical/P01 candidate.
This branch does not remove that guard or claim scientific readiness.

`train(..., standing_authority=Path, before_launch=callback)` and
`evaluate_models(..., standing_authority=Path, before_launch=callback)` are direct
Python integration points. The root resource controller should set workers from
measured throughput and call its current admission check in `before_launch`.
That callback executes before each admission, including resumed evaluations.
A fixed bounded batch waits for admitted workers on failure and stops admitting
new work. Set a new worker count on resume to reflect measured capacity; source,
config, budget, seeds and authority must retain their registered identities.

Without explicit authority, legacy 1–2 concurrency and 72-hour limits remain.
With authority, any positive integer concurrency and finite positive registered
training hours are permitted. Hours remain a durable accounting boundary;
registered candidate/validation convergence criteria remain unchanged. A larger
finite campaign budget must be registered before initial checkpoint creation.
Changing a budget to extend an existing checkpoint requires explicit compatible
migration rather than changing its hash in place. Authority binds the approved
mission record and hash-linked user decision. Its hash is in new checkpoint and
evaluation registrations and is rechecked before dispatch. Authority does not
satisfy scientific evidence.

## Dispatch and durable recovery

`NativeDispatcher.map([(RunConfig, theta, target[, wall_limit_or_callable]), ...], workers)`
returns in input order while executing at most `workers` evaluations. Duplicate
output targets fail before admission. `evaluate` returns only sealed metrics.
The production executor is `headless.run`, including its output lock, strict raw
F04 acceptance, source/config/calibration checks, and live-process reuse guard.
Tests may inject a runner; its receipts have `engineering_fixture: true`.

For target `.../case`, the immutable receipt is
`.../.evaluation_receipts/case.json`. It binds source, complete configuration,
method/parameters, episode seed, calibration/import/station-event hashes,
manifest hash and sealed result hash. A complete temporary file is fsynced,
linked atomically without overwrite, then its directory is fsynced. A conflicting
receipt or changed input/artifact fails closed. Receipt publication can fail
after a native run seals; resume uses the existing complete manifest without
relaunching its JVM, then seals the missing receipt. Incomplete native work is
only retried through existing headless ownership checks and archival behavior.
An episode has no physical-state checkpoint: interrupted episodes restart from
the beginning after their old process group is gone.

Only the trainer calls CMA ask/tell. Ask is saved with pending candidates and RNG
before dispatch. Tell uses a private optimizer copy, and only succeeds after all
candidate groups validate and pair correctly. An exception inside ask or tell
cannot save a partly mutated optimizer. The existing atomic checkpoint and
training journal are retained. Immutable checkpoint snapshots reuse the
`fd82d7f` snapshot primitive, so acceptance references do not bind mutable
`checkpoint.pkl`. Checkpoint schema 6 is retained; strict source identity rejects
old-source checkpoints. Never copy a historical checkpoint into the new official
output or turn it into an exact resume. An old candidate is warm-start material
only after compatible reevaluation and registration.

History includes objective, validation, sigma, covariance condition number,
candidate diversity and completed native evaluation counts. These are
engineering telemetry, not generalization evidence.

## Held-out lock and seed separation

Simulation partitions retain the registered designs: candidate seeds 11001–11006
(one per case), fixed validation seeds 21001–21006, and held-out seeds 31001–31030.
Optimizer seeds 41001–41003 seed CMA, not physical episodes. The held-out grid
remains six cases × thirty seeds × four methods = 720. No held-out outcomes are
read by preflight or training.

Evaluation first verifies completed matching research training and all four
models, then takes an exclusive evaluation owner lock and seals
`model_protocol_lock.json` with source/config/models/calibration/protocol/seeds.
Only then does it dispatch through the shared native dispatcher. Model/source
changes, duplicate grid rows, invalid fitness or broken paired exogenous demand
prevent completion. Native generalization acceptance remains unperformed until
this matrix runs with a locked validated model.

## Engineering validation and remaining acceptance

`tests/test_parallel_native_dispatch.py` injects explicitly fake episodes into
real dispatch/CMA code. It covers bounded concurrency, failure admission,
publication crash recovery, duplicate/live ownership, tampered seed/artifact,
immutable conflicts, authority revocation, legacy limits, exception after CMA
ask/tell mutation, and model locking before held-out dispatch. The existing real
CMA/checkpoint suite checks full four-method grids, interruption, strict fitness
rejection, seeded resume equivalence, duplicate owners and durable timing.
These tests do not establish native throughput or scientific PASS.

Before native adoption: integrate reviewed W02 temporal projection; accept and
freeze canonical source/timestep/P01 configuration; supply current-source
physical/energy/FIFO/RNG/predictive/calibration/objective/design evidence and
optimizer native smoke/resume evidence; complete protected A/B; and run the
registered isolated concurrency benchmark. The root supervisor owns scheduling
these dependencies and automatic official dispatch once verified.
