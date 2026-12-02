# GAMA — unified configurable project

Implementation source: `43d58eaf3f8384b1fc04dc9e919f26ca0d85e070` on `feature/project-unified-20261202`.

Open `models/main.gaml` through `MO_GAMA_RANR.sh`. GUI and headless use the same model. Run me, Quick Preview, Collect training data and Scientific Evaluation are separate session presets.

| Verification | Observed result |
|---|---|
| GAML / Python | COMPILE_PASS; 575 Python tests passed |
| Native configurations | 23 cases; 6 physical parity comparisons; 8 research-method bindings |
| Physical/event fixtures | 9 native fixtures passed |
| Full population | 4700 resident vehicles; 361 minutes per charging mode; physical/fitness checks passed |
| Actual GUI | Run me / Collect on final source, matched GUI-headless physical files identical; prior Play/Pause/Reload checks retained |
| Historical Collect | 4320 minutes per mode on 9b00329; one train seed per mode; mobile CSV analysis recovered without rerun |
| Scientific acceptance | Unresolved; no official training or held-out |

Calibration acceptance, predictive validity and MODEL acceptance remain unresolved. No official training or held-out evaluation is claimed by this integration. Historical frozen experiments retain their own source identities and receipts.

[Usage guide](HUONG_DAN_GAMA.txt) · [Machine-readable snapshot](docs/work_status/snapshot.json).
