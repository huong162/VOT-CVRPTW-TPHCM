# -*- coding: utf-8 -*-
"""Vẽ lại Hình 1 (khung nghiên cứu) với font Times New Roman, đồng nhất với bài báo.
Kích thước hình bằng kích thước hiển thị trong bài (5,42 x 2,75 inch) nên cỡ chữ 9 pt là cỡ thật khi in."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

plt.rcParams.update({"font.family": ["Times New Roman", "Liberation Serif"], "font.size": 8.5,
                     "svg.fonttype": "none"})   # SVG giữ chữ dạng văn bản -> Word dùng Times New Roman thật
W, H = 5.42, 2.75
fig = plt.figure(figsize=(W, H))
ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis("off")

COL = {"in": "#DCEAF7", "mid": "#FCEFD6", "solve": "#DDF3E4", "out1": "#F6C9C5", "out2": "#E8E0F2"}
EDGE = "#333333"


def box(x, y, w, h, color, lines):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.05",
                                fc=color, ec=EDGE, lw=0.8))
    n = len(lines); lh = 0.148
    y0 = y + h / 2 + (n - 1) * lh / 2
    for i, ln in enumerate(lines):
        yy = y0 - i * lh
        if isinstance(ln, tuple):           # dòng có chỉ số dưới: (trước, chỉ số, sau)
            pre, sub, post = ln
            fig.canvas.draw()
            r = fig.canvas.get_renderer()
            parts = [(pre, 8.5, 0), (sub, 6, -0.033), (post, 8.5, 0)]
            widths = []
            for s, fs, _ in parts:
                t = ax.text(0, 0, s, fontsize=fs); bb = t.get_window_extent(r); t.remove()
                widths.append(bb.width / fig.dpi)
            xx = x + w / 2 - sum(widths) / 2
            for (s, fs, dy), wd in zip(parts, widths):
                ax.text(xx, yy + dy, s, fontsize=fs, ha="left", va="center"); xx += wd
        else:
            ax.text(x + w / 2, yy, ln, ha="center", va="center")
    return (x, y, w, h)


def arrow(p, q):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle="-|>", mutation_scale=9, lw=0.9, color="#111111",
                                 shrinkA=0, shrinkB=0))


L1 = box(0.05, 1.96, 1.50, 0.68, COL["in"], ["Mạng đường có hướng", "OpenStreetMap (OSMnx):", "thành phần liên thông", "mạnh lớn nhất"])
L2 = box(0.05, 1.08, 1.50, 0.62, COL["in"], ["Tốc độ theo cấp đường,", "2 kịch bản: ngoài cao điểm", "và cao điểm"])
L3 = box(0.05, 0.12, 1.50, 0.62, COL["in"], ["Sinh bài toán CVRPTW:", "kho, khách hàng, nhu cầu,", "cửa sổ thời gian (seed)"])
M1 = box(1.76, 1.50, 1.70, 1.14, COL["mid"], ["Với mỗi mức VOT θ:", ("chi phí cung g = c", "km", "·ℓ + θ·t"),
                                               "Dijkstra trên mạng có hướng", "→ ma trận chi phí,",
                                               "quãng đường, thời gian,", "đường đi O–D"])
M2 = box(1.76, 0.12, 1.70, 0.80, COL["solve"], ["Giải CVRPTW bằng OR-Tools", "(Guided Local Search),", "khởi tạo ấm hai chiều"])
R1 = box(3.70, 1.62, 1.67, 1.02, COL["out1"], ["Chỉ số đánh giá:", "quãng đường, thời gian,",
                                               "chi phí, số xe, tỷ lệ đổi", "đường đi, chỉ số thay đổi", "lộ trình"])
R2 = box(3.70, 0.12, 1.67, 1.18, COL["out2"], ["Tổn thất khi bỏ qua VOT", "(so với phương án tối ưu", "theo quãng đường), phần do",
                                               "chọn lại đường đi", "và độ co giãn"])

arrow((L1[0] + L1[2], L1[1] + L1[3] / 2), (M1[0], M1[1] + M1[3] * 0.80))
arrow((L2[0] + L2[2], L2[1] + L2[3] / 2), (M1[0], M1[1] + M1[3] * 0.20))
arrow((M1[0] + M1[2] / 2, M1[1]), (M2[0] + M2[2] / 2, M2[1] + M2[3]))
arrow((L3[0] + L3[2], L3[1] + L3[3] / 2), (M2[0], M2[1] + M2[3] / 2))
arrow((M2[0] + M2[2], M2[1] + M2[3] * 0.75), (R1[0], R1[1] + R1[3] * 0.35))
arrow((M2[0] + M2[2], M2[1] + M2[3] * 0.35), (R2[0], R2[1] + R2[3] * 0.55))

fig.savefig("figures/Hinh1.png", dpi=300)
fig.savefig("figures/Hinh1.svg")
print("ok")
