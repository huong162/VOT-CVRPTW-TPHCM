# -*- coding: utf-8 -*-
"""Vẽ lại Hình 5 và Hình 7 từ outputs_v3/tables/ket_qua_chi_tiet.csv.
Đường: trung bình 5 bài toán mẫu; dải tô: min–max (không còn giá trị âm như dải ±SD cũ).
Kích thước, màu, nhãn giữ như bản v10 (10 x 3,8 inch, 300 dpi)."""
import sys
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
SC_VI = {"offpeak": "Ngoài cao điểm", "peak": "Cao điểm"}
VUNG = (43, 67)  # vùng VOT thực tế, nghìn đồng/giờ

df = pd.read_csv(sys.argv[1])
out = sys.argv[2] if len(sys.argv) > 2 else "."
assert (df[["rci", "gap_distopt", "gap_repath"]] >= 0).all().all(), "Dữ liệu có giá trị âm"


def ve(ax, cot, he_so=1.0, net_dut=None):
    for (sc, n), g in df.groupby(["scenario", "n"]):       # thứ tự: offpeak50, offpeak100, peak50, peak100
        a = g.groupby("vot")[cot].agg(["mean", "min", "max"]) * he_so
        x = a.index / 1000
        line, = ax.plot(x, a["mean"], marker="o", ms=3, label=f"{SC_VI[sc]}, n={n}")
        ax.fill_between(x, a["min"], a["max"], color=line.get_color(), alpha=0.15, lw=0)
        if net_dut:
            b = g.groupby("vot")[net_dut].mean() * he_so
            ax.plot(b.index / 1000, b.values, ls="--", lw=1, color=line.get_color())
    ax.axvspan(*VUNG, color="gold", alpha=0.2, lw=0)
    ax.set_xlabel("VOT (nghìn đồng/giờ)")


# Hình 5: chỉ số thay đổi lộ trình và số xe
fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))
ve(axes[0], "rci"); axes[0].set_ylabel("Chỉ số thay đổi lộ trình (Jaccard)"); axes[0].set_ylim(bottom=0)
ve(axes[1], "veh"); axes[1].set_ylabel("Số xe sử dụng")
axes[0].legend(fontsize=7)
plt.tight_layout(); plt.savefig(f"{out}/Hinh5_Thay_doi_lo_trinh_va_so_xe.png", dpi=300); plt.close("all")

# Hình 7: chi phí vượt của phương án tối ưu theo quãng đường (nét đứt: phần chỉ do chọn lại đường đi)
fig, ax = plt.subplots(figsize=(6, 3.6))
ve(ax, "gap_distopt", 100, net_dut="gap_repath")
ax.set_ylabel("Chi phí vượt (%)"); ax.set_ylim(bottom=0); ax.legend(fontsize=7)
plt.tight_layout(); plt.savefig(f"{out}/Hinh7_Chi_phi_vuot_toi_uu_quang_duong.png", dpi=300); plt.close("all")
print("Đã lưu Hình 5 và Hình 7 vào", out)
