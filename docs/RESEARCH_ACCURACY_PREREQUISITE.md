# Research MC accuracy before canonical freeze

`RunConfig(development=False, coupled_physics=True)` correctly requires the
canonical temporal freeze. Historically `benchmark(stage='accuracy')` also
rejected every development configuration. Because prediction review and design
freeze depend on MC accuracy, the two requirements prevented prerequisite
research from running.

Use the explicit `benchmark(..., stage='accuracy', research_accuracy=True,
standing_authority=..., fixed_step_energy=...)` path with a development
configuration to produce MC prerequisite evidence. Current-source native
validation and within-step energy evidence remain required. Alternatively pass
`fixed_step_compatibility=...` for the existing current-target scoped physics
adapter. Its historical calibration load binding is not transferred: the new
calibration candidate is checked separately against three sealed train-only
collections at seeds 800001–800003, matching the selected physical/temporal
configuration and strict raw collection validation.

The researcher must supply a current-source calibration or a legitimately
verified calibration import. The helper rejects historical uncoupled v5 data
for the coupled candidate even if an old source-import certificate exists.
W03's collector predates the Python P01 field; an absent manifest field can be
bound only to the actual native P01 field in sealed `configuration.json`.
Neither historical JSON nor a default value is substituted for that identity.

Research mode is accuracy-only and cannot request performance or the combined
stage. It requires active hash-bound authority, rechecked before each native
probe, and preserves the estimator design, thresholds and reference checks.
Its evidence explicitly says `MODEL=False`, `official_training=False` and
`calibration_acceptance=False`; it is not predictive or calibration acceptance.
The ordinary official constructor/freeze and training guards are unchanged.

The W03 425ae71 collections and the integration checkout have different source
identities. A readiness file cannot bridge this difference. A future typed
matched-calibration import must validate original sealed raw collections in
their original source context, review exact executable/data-calibration
dependency projections, and require new target-source native temporal binding
with the newly loaded calibration. The historical binding fixture currently
has fixed v5 prior lengths (6475/1408), so it must be made data-bound and rerun
before claiming a new calibration binding. No such import is fabricated by
this API change.

This prerequisite lock preserves the development configuration actually used.
After freeze, any transfer to an official `development=False` configuration
still needs an explicit, narrow applicability review: current
`acceptance.verify_accuracy`, performance-stage locked-config equality and
`mc_probes.verify_accuracy_cache` enforce exact configurations. This change
does not silently relax those checks or label a research fixture as training.
