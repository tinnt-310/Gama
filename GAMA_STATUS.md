# GAMA — unified configurable project

Implementation source: `57b25929289fa3380ae03f337e7f2c8d0454e503` on `feature/project-unified-20261202`.

Open `models/main.gaml` through `MO_GAMA_RANR.sh`. GUI and headless use the same model. Run me, Quick Preview, Collect training data and Scientific Evaluation are separate session presets.

| Verification | Observed result |
|---|---|
| Direct stock GAMA | Native extension installed through Eclipse dropins; two normal boots verified without private -configuration or -clean |
| Reported compiler errors | 1336 errors resolved; stock Validation has no Errors or Warnings |
| Python / GAML | 581 Python tests passed; 89 GAML roots compiled |
| Runtime | Stock Run me advanced two cycles with4700resident vehicles; retained as a smoke, not a full episode |
| Native numerical and physical regression | RANR-AW fixed and mobile matched prior output files exactly |
| Source isolation | Private GUI/headless explicitly bind their registered kernel and exclude global dropins reconciliation |
| Scientific acceptance | Unresolved; no official training or held-out |

Calibration acceptance, predictive validity and MODEL acceptance remain unresolved. No official training or held-out evaluation is claimed by this integration. Historical frozen experiments retain their own source identities and receipts.

[Usage guide](HUONG_DAN_GAMA.txt) · [Machine-readable snapshot](docs/work_status/snapshot.json).
