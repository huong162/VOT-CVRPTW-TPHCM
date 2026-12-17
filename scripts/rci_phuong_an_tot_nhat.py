# -*- coding: utf-8 -*-
"""
Tính lại chỉ số thay đổi lộ trình (RCI) trên PHƯƠNG ÁN TỐT NHẤT tìm được ở mỗi mức VOT
(Mục 4.3 của bài báo), từ kết quả thô results/tables/ket_qua_chi_tiet.csv.

Quy tắc:
- Nếu lời giải theo VOT là tốt nhất (vot_plan_is_best = 1): RCI = rci của lời giải theo VOT.
- Nếu không: trong vùng VOT thực tế, phương án tốt nhất luôn là phương án giữ nguyên thứ tự
  phục vụ của θ = 0 và chọn lại đường đi (gap_distopt = gap_repath), nên tập cung trùng
  với A(0) và RCI = 0. Script kiểm tra điều kiện này và báo nếu có ngoại lệ.

Cách chạy:  python scripts/rci_phuong_an_tot_nhat.py results/tables/ket_qua_chi_tiet.csv
"""
import sys
import numpy as np
import pandas as pd

path = sys.argv[1] if len(sys.argv) > 1 else "results/tables/ket_qua_chi_tiet.csv"
df = pd.read_csv(path)
pos = df[df.vot > 0].copy()

# Kiểm tra: lời giải theo VOT bị phương án θ = 0 trội cả quãng đường lẫn thời gian
base = df[df.vot == 0].set_index(["scenario", "n", "seed"])[["dist_km", "time_h"]]
m = pos.join(base, on=["scenario", "n", "seed"], rsuffix="_0")
dom = (m.dist_km >= m.dist_km_0) & (m.time_h >= m.time_h_0)
print(f"Lời giải theo VOT bị phương án θ = 0 trội: {dom.sum()}/{len(m)}")
print(m[dom].groupby(["scenario", "n"]).size().to_string())
print(f"RCI trung bình của các lời giải này: {m[dom].rci.mean():.3f}\n")

# Phương án tốt nhất khi lời giải theo VOT không phải tốt nhất
nb = pos[pos.vot_plan_is_best == 0]
is_repath = (nb.gap_distopt - nb.gap_repath).abs() < 1e-9
if (~is_repath).any():
    print("Ngoại lệ (phương án tốt nhất không phải phương án chọn lại đường đi; RCI chưa xác định):")
    print(nb[~is_repath][["scenario", "n", "seed", "vot"]].to_string(index=False), "\n")

pos["rci_best"] = np.where(pos.vot_plan_is_best == 1, pos.rci, 0.0)
pos.loc[nb[~is_repath].index, "rci_best"] = np.nan

band = pos[pos.vot.isin([45000, 60000])]
t = band.groupby(["scenario", "n", "vot"])[["rci", "rci_best"]].mean().round(3)
print("Vùng VOT thực tế (45 và 60 nghìn đồng/giờ):")
print(t.to_string())
avg = band.groupby(["vot", "scenario", "n"]).rci_best.mean().groupby("vot").mean().round(3)
print("\nTrung bình bốn cấu hình:", avg.to_dict())
