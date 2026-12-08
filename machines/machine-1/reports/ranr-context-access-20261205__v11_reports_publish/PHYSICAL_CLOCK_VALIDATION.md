# KIỂM ĐỊNH ĐỒNG HỒ VẬT LÝ (`PHYSICAL_CLOCK_VALIDATION.md`)

## 1. Cấu hình Canonical bảo toàn
- **World timestep**: `step_seconds = 60.0 s` (`decision_clock = world_tick`).
- **Coupled physical clock**: `coupled_physics = true`, `physical_substep_seconds = 1.0 s`, `event_clock = physical_boundary`.
- **Prediction physical clock**: `prediction_physical_clock = true`.
- **P2P clock**: `p2p_clock = world_tick_epoch`.

## 2. Cơ chế tích phân sự kiện dưới 1 phút (Fractional Event Timing)
- Trong `NativeRoadDriving.java` và `NativeMobil.java`: di chuyển xe và phát hiện chạm ngưỡng SOC (`ranr_capture_physical_soc_need`) được tích phân tại bước phụ `1,0 s`, giữ đúng thứ tự thời gian đến trạm và rời trạm không bị làm tròn thô theo phút.
- Trong `VinfastInfrastructure.java`: máy trạng thái robot chạy theo **đồng hồ sự kiện liên tục (`event-driven exact boundary`, `Math.nextUp` chống kẹt dấu phẩy động)** cho mọi pha `MOVING_TO_EV`, `CONNECTING (30 s)`, `CHARGING_EV`, `DISCONNECTING (30 s)`, `MOVING_TO_DOCK`, `WAITING_FOR_DOCK`, `RECHARGING`, xuất kèm `at_seconds_hex` (`binary64`).
- Trong `RanrKernel.java`: bộ lập lịch `scheduleRaw(..., physicalClearance=true)` tính đúng ranh giới giải phóng cổng và hoàn tất sạc liên tục.

## 3. Bằng chứng kiểm thử Native
- Các fixture đồng hồ vật lý (`RanrPhysicalClockFollowingTests`, `RanrPhysicalClockIntersectionTests`, `RanrPhysicalClockNewActivityTests`, `RanrPhysicalClockStationaryTests`, `RanrMobilClockElapsedTests`, `RanrEndpointFifoOutageTests`, `VinfastServiceNative`, `VinfastRechargeNative`) đều `PASS` trên GAMA 1.9.3 Linux.
