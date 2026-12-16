# Bảng giá trị để điền vào bản thảo (tự động sinh)

Bộ giải: OR-Tools GLS

| Mã | Nội dung | Giá trị |
|---|---|---|
| V1 | Số nút / số cung có hướng | 5,511 / 12,401 |
| V2 | Tổng chiều dài mạng; tỷ lệ cung một chiều | 1027.3 km; 22.9% |
| V3 | Tốc độ TB mạng ngoài / trong cao điểm | 23.1 / 14.6 km/h |
| V4 | % cặp O–D đổi đường khi VOT = 200k (theo kịch bản) | {'offpeak': 0.7314, 'peak': 0.6107} |
| V5 | % thay đổi quãng đường, thời gian từ VOT 0 → 200k | {'offpeak_n50': {'dist_km': 1.77, 'time_h': -2.24}, 'offpeak_n100': {'dist_km': 1.81, 'time_h': -1.76}, 'peak_n50': {'dist_km': 1.01, 'time_h': -0.39}, 'peak_n100': {'dist_km': 1.39, 'time_h': 0.53}} |
| V6 | Chỉ số thay đổi lộ trình tại VOT max | {'offpeak': 0.2576, 'peak': 0.2284} |
| V7 | Chi phí vượt (%) của phương án tối ưu quãng đường, theo VOT | {10000: 0.038, 20000: 0.085, 30000: 0.129, 45000: 0.193, 60000: 0.25, 80000: 0.32, 100000: 0.382, 150000: 0.507, 200000: 0.606} |
| V8 | Chi phí vượt lớn nhất của phương án tối ưu quãng đường | 0.61% |
| V9 | Chi phí vượt của phương án tối ưu quãng đường tại VOT max, theo kịch bản | {'offpeak': 0.872, 'peak': 0.34} |
| V10 | Chi phí vượt (%) của phương án tối ưu thời gian, theo VOT | {10000: 0.348, 20000: 0.494, 30000: 0.629, 45000: 0.812, 60000: 0.975, 80000: 1.167, 100000: 1.335, 150000: 1.671, 200000: 1.929} |
| V11 | Độ co giãn TB của quãng đường / thời gian theo VOT | {'offpeak': {'e_dist': 0.004, 'e_time': -0.0}, 'peak': {'e_dist': 0.0037, 'e_time': 0.0024}} |
| V12 | Số lần chạy có khách không được phục vụ | 0 |
| V13 | Tỷ lệ lần chạy mà lời giải theo VOT tốt nhất (kiểm tra chất lượng bộ giải) | 72.2% |
| V14 | Phần tiết kiệm chỉ do chọn lại đường đi (giữ nguyên thứ tự giao), theo VOT | {10000: 0.036, 20000: 0.08, 30000: 0.124, 45000: 0.185, 60000: 0.24, 80000: 0.306, 100000: 0.365, 150000: 0.486, 200000: 0.581} |
| V15 | Phần tiết kiệm chỉ do chọn lại đường đi tại VOT max, theo kịch bản | {'offpeak': 0.831, 'peak': 0.331} |
| V16 | Tỷ lệ mức VOT mà lượt ngược cho lời giải tốt hơn lượt xuôi | 65.6% |
| V17 | Vùng VOT thực tế [45000, 60000]: % cặp O–D đổi đường | {'offpeak': 70.67, 'peak': 59.58} |
| V18 | Vùng VOT thực tế: chi phí vượt (%) của phương án tối ưu quãng đường | {'offpeak': 0.3, 'peak': 0.142} |
| V19 | Vùng VOT thực tế: tiết kiệm (%) chỉ do chọn lại đường đi | {'offpeak': 0.286, 'peak': 0.139} |
| V20 | Vùng VOT thực tế: chi phí vượt (%) của phương án tối ưu thời gian | {'offpeak': 0.844, 'peak': 0.943} |
| V21 | % thay đổi quãng đường / thời gian từ VOT 0 → max (so sánh theo cặp) | {'offpeak_n50': {'dist_km': 1.76, 'time_h': -2.22}, 'offpeak_n100': {'dist_km': 1.81, 'time_h': -1.74}, 'peak_n50': {'dist_km': 1.01, 'time_h': -0.4}, 'peak_n100': {'dist_km': 1.39, 'time_h': 0.54}} |