# GAMA — unified configurable project

Implementation source: `5809e4598f3d487edc769ecb1f6de10651db475d` on `feature/project-unified-20261202`.

Open `models/main.gaml` through `MO_GAMA_RANR.sh`. GUI and headless use the same model. Run me, Quick Preview, Collect training data and Scientific Evaluation are separate session presets.

| Verification | Observed result |
|---|---|
| GAML compiler | 89 roots passed; reported errors and 11 warnings resolved |
| Python | 577 tests passed |
| Native regression | 12 fixtures passed; one fixture-design failure preserved and corrected with a separate passing receipt |
| RANR-AW parity | Two charging modes: matched numerical/recommendation and physical files identical |
| Actual desktop GUI | Standard Gama Platform icon loads native kernel; Validation has no Errors or Warnings; Run me initialized at cycle 0 |
| Remaining platform issue | GAMA Documentation background ConcurrentModificationException remains disclosed; separate from resolved compiler errors |
| Scientific acceptance | Unresolved; no calibration/MODEL acceptance, official training or held-out |

Calibration acceptance, predictive validity and MODEL acceptance remain unresolved. No official training or held-out evaluation is claimed by this integration. Historical frozen experiments retain their own source identities and receipts.

[Usage guide](HUONG_DAN_GAMA.txt) · [Machine-readable snapshot](docs/work_status/snapshot.json).
