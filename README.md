# VOT–CVRPTW TP. Hồ Chí Minh

Mã nguồn, dữ liệu kết quả và hình vẽ của bài báo:

> Nguyễn Thị Lan Hương, "Phân tích độ nhạy của giá trị thời gian đối với hiệu quả định tuyến giao hàng có ràng buộc tải trọng và cửa sổ thời gian trên mạng đường có hướng tại TP. Hồ Chí Minh", *Tạp chí Khoa học Công nghệ Giao thông vận tải* (bản thảo gửi tạp chí, 2026).

*Sensitivity analysis of the value of time in capacitated vehicle routing with time windows on the directed road network of Ho Chi Minh City.*

## Cấu trúc

| Thư mục | Nội dung |
|---|---|
| `code/` | Notebook Colab v3 và `vrp_vot.py`: toàn bộ quy trình (tải mạng OSM, ma trận chi phí tổng quát theo VOT, giải CVRPTW bằng OR-Tools với khởi tạo ấm hai chiều, tính chỉ số) |
| `results/tables/ket_qua_chi_tiet.csv` | Kết quả thô: 200 lần chạy (2 kịch bản × 2 quy mô × 5 bài toán mẫu × 10 mức VOT) |
| `results/tables/do_lech_duong_di.csv` | Tỷ lệ cặp điểm đổi đường đi và mức đánh đổi quãng đường – thời gian |
| `results/tables/Bang*.csv`, `results/results.json` | Các bảng tổng hợp dùng trong bài |
| `scripts/ve_hinh_5_7.py` | Vẽ lại Hình 5 và Hình 7 từ `ket_qua_chi_tiet.csv` |
| `scripts/rci_phuong_an_tot_nhat.py` | Tính lại RCI trên phương án tốt nhất ở mỗi mức VOT (Mục 4.3) từ `ket_qua_chi_tiet.csv` |
| `scripts/ve_hinh1.py` | Vẽ Hình 1 (khung nghiên cứu), font Times New Roman, xuất PNG và SVG |
| `figures/` | Hình 1–7 của bài báo |

## Tái lập kết quả

```bash
pip install osmnx==2.2.0 ortools==9.15.6755 pandas matplotlib scipy
python code/vrp_vot.py --out outputs_offpeak --scenarios offpeak --sizes 50 100 --seeds 5 --time_limit 15
python code/vrp_vot.py --out outputs_peak --scenarios peak --sizes 50 100 --seeds 5 --time_limit 15
python code/vrp_vot.py --merge outputs_offpeak outputs_peak --out outputs_v3
python scripts/ve_hinh_5_7.py results/tables/ket_qua_chi_tiet.csv figures
```

Tham số chính: c_km = 400 đ/km, F = 190.000 đ/ca, tải trọng 30, 10 mức VOT từ 0 đến 200 nghìn đ/giờ, giới hạn 15 giây cho mỗi lần giải. Hạt giống ngẫu nhiên của bài toán mẫu: `2026 + 1000·n + s`.

Mạng đường dùng trong bài được tải từ OpenStreetMap ngày 03/12/2026 (5.511 nút, 12.401 cung có hướng sau khi giữ thành phần liên thông mạnh lớn nhất). Vì OpenStreetMap cập nhật liên tục, mạng tải lại ở thời điểm khác có thể khác đôi chút; kết quả thô trong `results/` là bản gốc dùng cho mọi bảng và hình của bài.

## Giấy phép

- Mã nguồn: MIT (xem `LICENSE`).
- Kết quả và hình vẽ: CC BY 4.0.
- Dữ liệu mạng đường: © các cộng tác viên OpenStreetMap, giấy phép ODbL 1.0 (https://www.openstreetmap.org/copyright).

## Trích dẫn

Xem `CITATION.cff`.

## Ghi chú về mã nguồn

- `code/VOT_CVRPTW_TPHCM_Colab_v3.ipynb` là notebook đã chạy ra toàn bộ kết quả của bài (chạy ngày 03/12/2026 trên Google Colab, kịch bản ngoài cao điểm và cao điểm chạy riêng rồi gộp bằng `--merge`). Kết quả in ra của các ô được giữ lại; metadata phiên Colab và đoạn mã tải file tự động đã được xóa.
- `code/vrp_vot.py` là nội dung ô "Bước 2" của notebook. So với bản đã chạy, chỉ sửa chú thích về `c_km` cho khớp nguồn trích dẫn trong bài; mọi giá trị và lệnh đều giữ nguyên.
- Phương án tham chiếu "đường đi nhanh nhất" (c_km = 0, VOT = 100.000 đ/giờ) chỉ được giải một lần, 15 giây, không có khởi tạo ấm, trong khi lời giải theo VOT được cải thiện qua hai lượt. Vì nỗ lực tìm kiếm không tương đương, bài báo chỉ dùng phương án này như một lời giải khả thi khi xác định Z*(θ), không dùng để so sánh với tối ưu theo quãng đường.
- Chạy lại toàn bộ (2 kịch bản × 2 quy mô × 5 bài toán mẫu × 10 mức VOT) mất khoảng 1 giờ 50 phút trên Colab.
