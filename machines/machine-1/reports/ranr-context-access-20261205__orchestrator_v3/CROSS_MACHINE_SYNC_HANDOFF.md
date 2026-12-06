# Cross-Machine Synchronization Handoff (Linux → GitHub `linux` → Windows)

- **Generated at**: `2026-12-06T23:59:00+07:00`
- **Repository**: `https://github.com/tinnt-310/Gama`
- **Linux Push Branch**: `linux` (strictly `refs/heads/linux`; `main` and `windows` are NEVER modified by Linux)
- **Canonical Scientific Source Commit**: `a6b0d9ef71b969bc355b6586397c6ad5bf72194d` (`research/canonical-collect-freeze-20261206`)
- **Source Provenance SHA256**: `81095ad28f47c9b4cbf12f029d41ebeec4e522982f0ea105bace8f49674042ec`

---

## 1. Exact Identity Hashes for Cross-Machine Verification

| Artifact | Path (relative to `canonical-20261206`) | SHA256 |
|---|---|---|
| Native Kernel JAR | `extensions/ranrkernel/evstation.ranrkernel_1.0.0.jar` | `d3a5b40811b8ff7fa3de79af1a1ea95833922dabe579d66fc8747bcdd1513a40` |
| Native Build Descriptor | `extensions/ranrkernel/build.json` | `41f937c8d50b8af5f4cf23fb0567042aae2bbb5e38c1a2fe34d3064ce2ea2178` |
| Production Road Shapefile | `includes/roads_motorcar_20261205.shp` | `e94bd1ff96dddff280a47b27cd3a8f6b63b877faf3c3f884cec9daf7c258618b` |
| Production Road DBF | `includes/roads_motorcar_20261205.dbf` | `3fd91ece62d3c22ec417c9fe53dfebf29e1c4716134df7b1b15ba01734a2a3b2` |
| OSM Snapshot | `includes/osm_snapshot_20261205.json.gz` | `a351aafa5dc3e0722744def805dc7ab9db07239098707a19c308b553e3c19a84` |
| OSM Barriers | `includes/osm_barriers_20261205.json.gz` | `d1118e038a964af4688241f45264f833f87c1e62bd9fb1ed2963beb57594934f` |
| Motorcar Network Config | `configs/gama/motorcar_network.json` | `a0671326eff6d7d8d674bf1f0bd77a60501f4240e28f63660087b851100a66b2` |
| Station Access Review | `configs/gama/station_access_review.json` | `8329feac721ee099a77994d713c7c2c0bb1db1c0b4e144a086882bf0b35c6618` |
| Calibration 7-Day Config | `configs/gama/calibration_7day.json` | `bdc2cb0f23d8431617f461ac1b7dcb463d677a404890ac23dddfe9652561b5ec` |
| Mobile Robots Config | `configs/gama/mobile_robots.json` | `2f1304b4ddd7d10f1e6acf6a4745d15ee9ae8cfc13c5793d67bcabf7a816a68d` |
| VinFast Fleet Config | `configs/gama/vinfast_fleet.json` | `00f671bccc0d3819db7f6aed41f5781175954707bb1638c4abdaea419f46f091` |
| `models/main.gaml` | `models/main.gaml` | `39eb0d1aa468b74d532918f6060788380c26ead711c0218e634be7dba5f90db4` |
| `models/ranr/Runtime.gaml` | `models/ranr/Runtime.gaml` | `b20b434ff23c6ee6e0a10030a6af54b4d01a6b5bdc954426554ae5d1cc441f10` |
| `scripts/java/RanrKernel.java` | `scripts/java/RanrKernel.java` | `de932b503517eec0598e867bf613cefb6f3fb04ed6c4c970cf8e20e493760c14` |

Full 35-file checksum table: [`INPUT_SHA256SUMS.txt`](file:///home/tinnt/Vinuni/research/ranr-context-access-20261205/orchestrator_v3/INPUT_SHA256SUMS.txt).

---

## 2. How Linux Publishes to `origin/linux` Safely

- Uses `/home/tinnt/Vinuni/scripts/gama_sync.py` with isolated staging publisher `/home/tinnt/Vinuni/outputs/gama_sync/production/publisher`.
- `source-canonical` is read **strictly read-only** (`assert_sources_unchanged` verifies every file hash before and after staging); active Collect Run 01 is never disturbed.
- Published snapshot location on `origin/linux`:
  - Canonical source snapshot: `machines/machine-1/sources/canonical-20261206/`
  - Gate 1–3 & orchestrator V3 reports/JSONs: `machines/machine-1/reports/ranr-context-access-20261205__orchestrator_v3/`
- Raw datasets (`canonical_collect_v9/runs/**`) are **excluded** from Git commits (large raw datasets are only eligible for GitHub Releases after full completion, sealing, and explicit authorization).

---

## 3. Recommended Windows Adoption Steps

1. Fetch `origin/linux` without touching `main` or `windows` active runs:
   `git fetch origin linux`
2. Inspect `machines/machine-1/reports/ranr-context-access-20261205__orchestrator_v3/GITHUB_SYNC_REPORT.json` and `SOURCE_RECONCILIATION.json`.
3. Create an isolated Windows verification checkout from `machines/machine-1/sources/canonical-20261206/` and run the checksum + GAMA 1.9.3 GUI checklist in `GUI_CROSS_PLATFORM_CHECKLIST.md`.
4. Do **NOT** execute BUILD calibration, RANR-AW training, or held-out evaluation until all 6 canonical 7-day Linux Collect episodes reach `VERIFIED_SEALED` and explicit authorization is granted.
