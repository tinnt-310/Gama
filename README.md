**Windows / GAMA 1.9.3:** [Hướng dẫn chạy bản tải từ GitHub](HUONG_DAN_WINDOWS.txt) · chạy `CAI_DAT_WINDOWS.cmd` trước khi mở `models/main.gaml`.

# Nha Trang GAMA RANR-AW

Một mô hình GAMA: **4700 xe thường trực + nhu cầu sạc theo SOC và lịch hoạt động + inbound rush traffic + recommendation phi tập trung**. Bốn phương pháp RANR-AW, No-P2P, No-Prediction và Fixed-Weights dùng chung vật lý GAML. Python điều phối CMA-ES qua GAMA Headless và phân tích kết quả.

Mở `models/main.gaml` → **Run me** → Play để xem mô phỏng. Để thu calibration hoàn toàn từ giao diện, chọn **Collect training data**, chạy đủ seed800001/800002/800003 đến completion, sau đó **Validate and build calibration**. Hướng dẫn chi tiết: [GAMA run guide](docs/GAMA_RANR_RUN_GUIDE_VI.md).

- [Tất cả cài đặt](docs/GAMA_SETTINGS_REFERENCE_VI.md)
- [Kiến trúc và cây thư mục](docs/GAMA_RANR_ARCHITECTURE_VI.md)
- [Thay đổi khoa học, công thức và giới hạn](docs/GAMA_RANR_SCIENTIFIC_CHANGES_VI.md)
- [Trạng thái và bằng chứng đã chạy](docs/GAMA_RANR_STATUS_VI.md)
- [Báo cáo refactor](docs/GAMA_RANR_IMPLEMENTATION_REPORT_VI.md)

```bash
# 1. Create an independent Python environment
python3 -m venv .venv
.venv/bin/pip install -e ".[collect-audit]" pytest
# Optional benchmark dependencies (preserving pinned core versions)
.venv/bin/pip install networkx pyyaml pandas scikit-learn cvxpy
.venv/bin/pip install --index-url https://download.pytorch.org/whl/cpu torch

# 2. Fetch pinned third-party benchmark sources (see external/MANIFEST.json)
.venv/bin/python external/fetch_external.py

# 3. Rebuild and verify the native Java/GAMA 1.9.3 kernel
.venv/bin/python scripts/package_native_kernel.py

# 4. Run regression tests (works from any working directory; set PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 on ROS hosts)
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest tests scripts/test_gama_sync.py --ignore=tests/recovery_integration -q

# 5. Compile all GAML models & verify pilot equivalence
.venv/bin/python -m ranr validate --compile
.venv/bin/python experiments/pilot_equivalence.py --out outputs/pilot_equivalence
```

## Independent Research Workspace & Benchmark Architecture

- **Repository**: `https://github.com/tinnt-310/Gama.git` (separated from robotics repo `Vinuni`).
- **Local Raw Data**: Large historical raw datasets, V11/V12 sealed calibration artifacts, and simulation runs live locally in `results/raw/` (excluded from Git via `.gitignore`; provenance tracked in `ai.md`). Override location with `RANR_DATA_ROOT`.
- **Benchmarks**: Verified upstream third-party code lives strictly separated in `external/` (pinned by commit hash in `external/MANIFEST.json`); standardized decision adapters live in `algorithms/adapters/`; unified experiment runner in `experiments/run_benchmarks.py`; IEEE-style plotting pipeline in `visualization/plot_benchmarks.py`.

Nguồn trước nâng cấp được bảo toàn tại Git checkpoint `5800181`. GIS gốc và outputs lịch sử được giữ nguyên; artifacts lịch sử không phải kết quả môi trường hiện tại. Không còn đường thực thi simulator Python/central assignment trong nguồn nghiên cứu.

Các kiểm tra nhỏ không thay thế calibration dài, accuracy/performance benchmark, design validation, training hoặc720 run test. Những bước dài phải chạy riêng sau kiểm chứng.

Pipeline có lưu trạng thái đến training/evaluation: [README_LENH.md](README_LENH.md). Ngân sách training là 72 giờ riêng, không gồm design/benchmark/evaluation.
