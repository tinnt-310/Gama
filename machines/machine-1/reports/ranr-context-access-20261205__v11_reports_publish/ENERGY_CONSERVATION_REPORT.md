# BÁO CÁO KIỂM ĐỊNH BẢO TOÀN NĂNG LƯỢNG (`ENERGY_CONSERVATION_REPORT.md`)

## 1. Giải thích hiện tượng tỷ lệ EV/Grid biểu kiến > 90% (Fixed) và > 81% (Robot) ở Baseline cũ

**Kết luận: KHÔNG có vi phạm bảo toàn năng lượng.** Chênh lệch biểu kiến xuất phát hoàn toàn từ **2 nguyên nhân ranh giới đo lường (boundary mismatch) và pin tích sẵn ban đầu**:

1. **Đối với Fixed Station (Baseline 03/12)**: `daily_statistics.csv` Ngày 7 ghi `Cumulative_Grid_KWh = 119702.27 kWh` tại mốc cắt hết Ngày 7 (chưa gồm điện nạp trong cửa sổ Drain sau đó), trong khi tổng điện giao EV toàn episode (`ev_all`) là `109447.87 kWh` ứng với tổng đầu ra nguồn (`src_all`) là **`121608.75 kWh`**. Khi so đúng cùng ranh giới toàn episode: `ev_all / src_all = 0.900000` — **đúng chính xác `0,900000` (90%)**.
2. **Đối với Mobile Robot (Baseline 04/12 & V9 `run_02`)**: Toàn đội 113 robot khởi đầu với `100% SOC` = **`22.600,00 kWh`** năng lượng tích sẵn trong pin. Trong 7 ngày, đội robot sử dụng thêm phần sụt giảm pin cuối kỳ ($\Delta E_{\text{pin}} = E_{\text{đầu}} - E_{\text{cuối}}$) để sạc EV mà không cần rút từ lưới trong kỳ:
   - Trên Baseline 04/12: `init = 22600.00`, `grid = 125015.62`, `ev = 107137.87`, `transfer_loss = 11904.21`, `dock_loss = 12501.56`, `movement = 5.8405`, `final = 16066.14` → $\Delta E_{\text{pin}} = 6533.86\text{ kWh}$, **sai số bảo toàn năng lượng = `-1.800e-07 kWh`**.
   - Trên V9 `run_02`: `init = 22600.00`, `grid = 73836.52`, `ev = 65586.03`, `transfer_loss = 7287.34`, `dock_loss = 7383.65`, `movement = 2.7278`, `final = 16176.77` → $\Delta E_{\text{pin}} = 6423.23\text{ kWh}$, **sai số bảo toàn năng lượng = `-9.000e-08 kWh`**.

## 2. Phương trình cân bằng năng lượng chuẩn

- **Fixed Station** (trên cùng ranh giới episode $[0, T_{\text{end}}]$):
  $$E_{\text{ev}} = \eta_{\text{ev}} \cdot E_{\text{grid}} \quad (\eta_{\text{ev}} = 0{,}90)$$
- **Mobile Robot** (trên từng robot $r$ và toàn đội 113 robot, lưu bằng `binary64-hex-v1` + cộng bù trừ Kahan trong `VinfastInfrastructure.java`):
  $$E_{\text{initial}} + E_{\text{grid}} = E_{\text{final}} + E_{\text{ev}} + E_{\text{transfer\_loss}} + E_{\text{dock\_loss}} + E_{\text{movement}}$$
  - Quy đổi tổng điện lưới tương đương khi hoàn nguyên đội robot về 100% SOC:
    $$E_{\text{grid,eq}} = E_{\text{grid}} + \frac{E_{\text{initial}} - E_{\text{final}}}{\eta_{\text{dock}}} = \frac{E_{\text{ev}}}{0{,}81} + \frac{E_{\text{movement}}}{0{,}90}$$
