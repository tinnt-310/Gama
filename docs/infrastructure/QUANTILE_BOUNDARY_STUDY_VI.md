# Thí nghiệm tham chiếu P95 ở biên xác suất

Đây là nghiên cứu tổng hợp riêng trên nhánh `research/quantile-boundary-20261201`. Không thay predictor đang dùng, calibration, ngưỡng nghiệm thu hoặc định nghĩa P95 trong RANR. Không dùng held-out.

## Mô hình có nghiệm chính xác

Một trạm có một server FIFO. Xe được xét đến lúc phút 1. Một xe phía trước có thể đến lúc phút 0 và chiếm server 121 phút; nếu không có xe đó thì server trống. Bởi vậy thời gian chờ của xe được xét là 0 hoặc 120 phút. Xác suất chờ 0 được đăng ký là 0,949; 0,950; 0,951. Các giá trị này là giả định thử nghiệm, không phải ước lượng từ trạm 7.

CDF và quantile tổng thể có nghiệm trực tiếp: `P(W=0)=p`; `q95=0` khi `p>=0.95`, còn lại `q95=120`. Oracle đảo CDF có trọng số bằng số hữu tỉ biểu diễn đúng các đầu vào binary float; không dùng epsilon để dịch biên. Không lấy trung bình quantile của hai nhóm.

RANR hiện dùng statistic nội suy với vị trí `0.95*(N-1)`, tương ứng lựa chọn `linear`/type 7. Quantile thực nghiệm theo nghịch đảo CDF là một statistic hữu hạn mẫu khác. Thư viện cũng phân biệt hai lựa chọn này; nghiên cứu giữ và ghi cả hai, không tự đổi production sang lựa chọn thuận lợi hơn. [Tài liệu NumPy](https://numpy.org/doc/stable/reference/generated/numpy.quantile.html).

Với IID, số mẫu chờ 0 có phân phối Binomial(N,p). Từ số đếm này có thể tính chính xác luật của statistic nội suy. Mã đã được đối chiếu với liệt kê đầy đủ mọi chuỗi Bernoulli ở các N nhỏ, thay vì tự dùng cùng công thức làm oracle. [Phân phối binomial trong SciPy](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.binom.html).

## Thực thi

`screen_quantile_boundary.py` đã chạy 81 ô thiết kế: ba xác suất, chín N từ 256 đến 65.536 và ba thiết kế lấy mẫu. Mỗi ô có 128 lần lặp độc lập, tổng 10.368 record. Mỗi record giữ số đếm đủ để tái tạo toàn bộ CDF hai điểm, mean và hai statistic quantile.

Ba thiết kế gồm IID MC, Sobol được scramble độc lập và chia đều [0,1) thành N strata có xác suất bằng nhau. Sobol dùng `random_base2` với N là lũy thừa của 2; không bỏ điểm đầu, không thinning. Đây là cách duy trì tính cân bằng của sequence theo API. Không áp dụng luật binomial IID cho Sobol hoặc stratification. [Tài liệu SciPy Sobol](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.qmc.Sobol.html).

Seed của mỗi record phụ thuộc master seed, thiết kế, xác suất, N và lần lặp. Các prefix khác N không bị diễn giải thành các lần lặp độc lập của cùng một stream. Thời gian chạy có giao thoa với workload khác trên host, nên chỉ là số đo mô tả.

## Kết quả và giới hạn

Ở `p=0.95`, xác suất statistic nội suy IID khác 0 vẫn xấp xỉ 0,4990 tại N=8.192 và 0,5011 tại N=65.536, theo luật binomial của chính bài toán này. Tăng N không loại bỏ việc chọn hai phía của khoảng trống ở đúng biên xác suất. Đây là kết quả của mô hình tổng hợp, chưa phải chẩn đoán nguyên nhân các probe native.

Trong 128 lần lặp đã chạy, ở N=65.536, RMSE của CDF tại 0 khoảng 0,000803 cho IID và 0,0000062 cho Sobol; RMSE P95 tương ứng vẫn khoảng 90 và 26,65 phút. CDF ổn định hơn không tự bảo đảm quantile ổn định khi nghịch đảo CDF có khoảng nhảy. Ở p=0,949 và 0,951, Sobol/stratification có P95 RMSE bằng 0 trong các record N=8.192 của thí nghiệm đơn giản này. Không suy rộng hiệu quả đó sang scenario generator nhiều chiều, số arrival biến thiên hoặc H/U của RANR.

Các probe cũ có summary và sáu seed tham chiếu độc lập trong `workers/W06/reference_variance_20261129/VARIANCE_ANALYSIS_RECOVERY.json`. Chúng cho thấy biến thiên P95 nhưng thiếu các mẫu đợi riêng để xác định CDF gần 0,95. Không cần chạy lại các summary đó chỉ để bổ sung báo cáo này. Bước phân biệt cần thiết là xuất order statistics/CDF của một probe đã đăng ký, giữ nguyên input, RNG và cache, rồi kiểm tra liệu cấu trúc khoảng trống thật sự có mặt hay không.

Kết quả hiện chỉ hỗ trợ tiếp tục nghiên cứu CDF có điều kiện và lấy mẫu phân tầng/RQMC trong phạm vi phù hợp. Không backend nào được chọn làm canonical. Không chứng nhận H, U, predictive validity, calibration acceptance hoặc official training.

Chạy lại từ checkout của nhánh nghiên cứu:

```bash
PYTHONPATH=src python -m pytest tests/test_quantile_reference.py -q
PYTHONPATH=src python scripts/screen_quantile_boundary.py --output /thu/muc/chung/cu/moi
```

Chứng cứ đã thực thi đặt ở `../evidence/boundary_screen_v1/`, gồm registration, luật IID chính xác, từng lần lặp, summary và hình PNG/PDF. Giữ nguyên thư mục này; dùng thư mục mới cho lần chạy khác.
