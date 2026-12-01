<!-- RANR_CURRENT_STATUS_START -->
**Current RANR–GAMA source and validation progress:** [GAMA_STATUS.md](GAMA_STATUS.md). Native validation and official training statuses are reported separately.
<!-- RANR_CURRENT_STATUS_END -->

# Nha Trang GAMA RANR-AW

Một mô hình GAMA: **4700 xe thường trực + nhu cầu sạc theo SOC và lịch hoạt động + inbound rush traffic + recommendation phi tập trung**. Bốn phương pháp RANR-AW, No-P2P, No-Prediction và Fixed-Weights dùng chung vật lý GAML. Python điều phối CMA-ES qua GAMA Headless và phân tích kết quả.

Canonical repair/runner ngày05/11/2026: [execution path và phạm vi bằng chứng](docs/CANONICAL_REFACTOR_VI.md).

Phương pháp và version hiện hành: [chỉ mục canonical](docs/CANONICAL_INDEX_VI.md).

Mở `models/main.gaml` → **Run me** → Play để xem mô phỏng. Để thu calibration hoàn toàn từ giao diện, chọn **Collect training data**, chạy đủ seed800001/800002/800003 đến completion, sau đó **Validate and build calibration**. Hướng dẫn chi tiết: [GAMA run guide](docs/GAMA_RANR_RUN_GUIDE_VI.md).

- [Tất cả cài đặt](docs/GAMA_SETTINGS_REFERENCE_VI.md)
- [Kiến trúc và cây thư mục](docs/GAMA_RANR_ARCHITECTURE_VI.md)
- [Thay đổi khoa học, công thức và giới hạn](docs/GAMA_RANR_SCIENTIFIC_CHANGES_VI.md)
- [Trạng thái và bằng chứng đã chạy](docs/GAMA_RANR_STATUS_VI.md)
- [Báo cáo refactor](docs/GAMA_RANR_IMPLEMENTATION_REPORT_VI.md)

```bash
.venv/bin/python -m unittest discover -s tests
.venv/bin/python -m ranr validate --compile
```

Nguồn trước nâng cấp được bảo toàn tại Git checkpoint `5800181`. GIS gốc và outputs lịch sử được giữ nguyên; artifacts lịch sử không phải kết quả môi trường hiện tại. Không còn đường thực thi simulator Python/central assignment trong nguồn nghiên cứu.

Các kiểm tra nhỏ không thay thế calibration dài, accuracy/performance benchmark, design validation, training hoặc720 run test. Những bước dài phải chạy riêng sau kiểm chứng.

Pipeline canonical: `scripts/ranr_checked.py pipeline`; hướng dẫn release cũ trong README_LENH.md là lịch sử. Ngân sách training là 72 giờ riêng, không gồm design/benchmark/evaluation.

Đội xe VinFast và lựa chọn hạ tầng: [hướng dẫn triển khai](docs/infrastructure/VINFAST_MOBILE_VI.md).
