"""Vẽ các hình của báo cáo vào docs/bao-cao/hinh/ (PNG 300 dpi).

Sơ đồ vẽ tay bằng matplotlib trên một khung toạ độ (đơn vị = 1/12 inch). Số liệu của biểu đồ kết quả
đọc từ datasets/results/results.json; cạnh gọi của OpenTelemetry Demo là số span cha–con giữa hai service
đếm trên 11 snapshot hợp lệ (xem OTEL_EDGES).
"""

import json
import math
import statistics
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Polygon

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).with_name("hinh")
OUT.mkdir(exist_ok=True)
plt.rcParams.update({"font.family": ["Segoe UI", "Segoe UI Symbol"], "font.size": 10})

NAVY, ORANGE, LIGHT = "#14213D", "#A04A12", "#E3EAF2"
INK, MUTED, RED, GREEN = "#1F2633", "#5B6474", "#B3362C", "#2E7A4B"
KIND = {  # fill, edge, text
    "navy": (LIGHT, NAVY, NAVY),
    "dark": (NAVY, NAVY, "#FFFFFF"),
    "orange": ("#F7E9DF", ORANGE, "#6E3008"),
    "gray": ("#F1F2F4", "#8A919C", INK),
    "white": ("#FFFFFF", NAVY, NAVY),
    "green": ("#E4F1E8", GREEN, "#1D5534"),
    "red": ("#F9E3E0", RED, "#7E211A"),
    "yellow": ("#FFF4D6", "#A07A12", "#5C4507"),
}
UNIT = 1 / 12  # inch per canvas unit


def canvas(w, h):
    fig = plt.figure(figsize=(w * UNIT, h * UNIT))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w); ax.set_ylim(0, h); ax.axis("off")
    return fig, ax


def save(fig, name):
    fig.savefig(OUT / name, dpi=300, facecolor="white")
    plt.close(fig)


def line_h(size):
    return size * 1.25 / 72 / UNIT


def node(ax, x, y, w, h, title, body=None, kind="navy", fs=10.5, bfs=None, lw=1.3, dashed=False, z=3):
    fill, edge, text = KIND[kind]
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=1.1", fc=fill, ec=edge,
                                lw=lw, ls=(0, (4, 2)) if dashed else "-", zorder=z))
    bfs = bfs or fs - 1.6
    cx, cy = x + w / 2, y + h / 2
    tl = line_h(fs) * (title.count("\n") + 1)
    bl = line_h(bfs) * (body.count("\n") + 1) if body else 0
    gap = 0.5 if body else 0
    top = cy + (tl + bl + gap) / 2
    ax.text(cx, top - tl / 2, title, ha="center", va="center", fontsize=fs, fontweight="bold", color=text,
            zorder=z + 1, linespacing=1.15)
    if body:
        ax.text(cx, top - tl - gap - bl / 2, body, ha="center", va="center", fontsize=bfs, color=text if kind == "dark" else INK,
                zorder=z + 1, linespacing=1.2)


def group(ax, x, y, w, h, label, kind="navy", fs=9.5, fill=None):
    _, edge, text = KIND[kind]
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=1.6",
                                fc=fill or "#FBFCFD", ec=edge, lw=1.1, ls=(0, (5, 3)), zorder=1))
    ax.text(x + 1.4, y + h - 1.4, label, ha="left", va="top", fontsize=fs, fontweight="bold", color=text, zorder=2)


def diamond(ax, cx, cy, w, h, text, fs=9.5, kind="yellow"):
    fill, edge, color = KIND[kind]
    ax.add_patch(Polygon([(cx - w / 2, cy), (cx, cy + h / 2), (cx + w / 2, cy), (cx, cy - h / 2)], closed=True,
                         fc=fill, ec=edge, lw=1.3, zorder=3))
    ax.text(cx, cy, text, ha="center", va="center", fontsize=fs, fontweight="bold", color=color, zorder=4,
            linespacing=1.15)


def arrow(ax, p1, p2, label=None, color=INK, lw=1.3, rad=0.0, dashed=False, fs=8.5, lpos=0.5, loff=(0, 0),
          lcolor=None, head=True, z=2):
    style = "-|>" if head else "-"
    ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle=style, mutation_scale=11, color=color, lw=lw,
                                 connectionstyle=f"arc3,rad={rad}", ls=(0, (4, 2.5)) if dashed else "-",
                                 shrinkA=0, shrinkB=0, zorder=z))
    if label:
        x = p1[0] + (p2[0] - p1[0]) * lpos + loff[0]
        y = p1[1] + (p2[1] - p1[1]) * lpos + loff[1]
        ax.text(x, y, label, ha="center", va="center", fontsize=fs, color=lcolor or MUTED, zorder=5,
                linespacing=1.15, bbox=dict(fc="white", ec="none", pad=1.2))


def polyline(ax, points, color=INK, lw=1.3, dashed=False, head=True):
    xs, ys = zip(*points)
    ax.plot(xs[:-1], ys[:-1], color=color, lw=lw, ls=(0, (4, 2.5)) if dashed else "-", zorder=2,
            solid_capstyle="round")
    arrow(ax, points[-2], points[-1], color=color, lw=lw, dashed=dashed, head=head)


def badge(ax, x, y, text, kind="orange", fs=8.5):
    fill, edge, color = KIND[kind]
    ax.text(x, y, text, ha="center", va="center", fontsize=fs, fontweight="bold", color=color, zorder=6,
            bbox=dict(boxstyle="round,pad=0.3,rounding_size=0.6", fc=fill, ec=edge, lw=1))


def step_number(ax, x, y, n, color=ORANGE):
    ax.add_patch(plt.Circle((x, y), 1.9, fc=color, ec="white", lw=1.2, zorder=7))
    ax.text(x, y, str(n), ha="center", va="center", fontsize=9, fontweight="bold", color="white", zorder=8)


# ---------------------------------------------------------------- Hình 3.1: kiến trúc tổng thể

BLUE = "#2F6DB5"


def zone(ax, x, y, w, h, label, mine):
    edge = ORANGE if mine else "#8A919C"
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=1.6",
                                fc="#FFFBF8" if mine else "#F8F9FA", ec=edge, lw=1.6 if mine else 1.1,
                                ls="-" if mine else (0, (5, 3)), zorder=1))
    ax.text(x + 1.4, y + h - 1.3, label, ha="left", va="top", fontsize=10, fontweight="bold",
            color="#6E3008" if mine else MUTED, zorder=2)


def architecture():
    fig, ax = canvas(132, 102)
    # ① hệ bị quan sát
    zone(ax, 1.5, 59, 39, 36, "① Hệ bị quan sát (kế thừa)", False)
    node(ax, 3, 81, 17, 8, "Người thực nghiệm", kind="white", fs=9)
    node(ax, 23, 81, 15.5, 8, "flagd", "cờ tính năng", "gray", fs=9.5)
    node(ax, 3, 61.5, 22, 14, "OpenTelemetry Demo", "trên GKE\n13 dịch vụ ứng dụng", "gray", fs=9.5)
    node(ax, 27.5, 63, 11, 11, "load-\ngenerator", kind="gray", fs=8.8)
    arrow(ax, (20, 85), (23, 85))
    ax.text(21.5, 90.6, "bật cờ", ha="center", fontsize=8, color=MUTED)
    arrow(ax, (30.75, 81), (20, 75.5), "đọc cờ", lpos=0.5, loff=(3, 0.5))
    arrow(ax, (27.5, 68.5), (25, 68.5))
    # ② thu thập telemetry
    zone(ax, 1.5, 21, 39, 35, "② Thu thập telemetry (kế thừa)", False)
    node(ax, 3, 42, 36, 7, "OpenTelemetry Collector", kind="gray", fs=9.5)
    node(ax, 3, 31, 11.3, 8, "Jaeger", "trace", "gray", fs=9)
    node(ax, 15.35, 31, 11.3, 8, "OpenSearch", "log", "gray", fs=9)
    node(ax, 27.7, 31, 11.3, 8, "Prometheus", "metric", "gray", fs=9)
    node(ax, 3, 23, 36, 6, "Kubernetes API · sự kiện", kind="gray", fs=9)
    arrow(ax, (14, 61.5), (14, 49), "OTLP", lpos=0.2, loff=(3.6, 0))
    for x in (8.65, 21, 33.35):
        arrow(ax, (21, 42), (x, 39))
    # ③ worker
    zone(ax, 44, 40, 70, 55, "③ CloudRCA-Agent · worker (đề tài)", True)
    node(ax, 46.5, 73, 30, 16, "1. Thu và tóm tắt", "gán ID bằng chứng\ndựng đồ thị phụ thuộc\nso W với B")
    node(ax, 81, 77, 30, 12, "2. B1 + ứng viên v3", "xếp hạng tất định, 0 token")
    node(ax, 81, 60, 30, 12, "B2 (baseline, song song)", "đọc bản tóm tắt của bước 1\n1 lần gọi LLM → Validator", "gray", fs=9.8, bfs=8.4)
    node(ax, 46.5, 42.5, 30, 26, "3. Multi-agent", "Coordinator\n→ Router ⇄ Trace agent,\nLogs/Context agent\n→ Synthesizer\n"
         "ngân sách 12 LLM · 30 tool · 90 KB", "dark", bfs=8.6)
    node(ax, 81, 42.5, 30, 12, "4. Validator", "gỡ phát biểu thiếu căn cứ\nkhông còn gốc → dự phòng B1", "yellow", bfs=8.5)
    arrow(ax, (76.5, 83), (81, 83))
    arrow(ax, (85, 77), (70, 68.5), "Top-5, ứng viên", lpos=0.45, loff=(-1, 2))
    arrow(ax, (76.5, 50), (81, 50))
    arrow(ax, (96, 60), (96, 54.5))
    node(ax, 117, 58, 13.5, 13, "Groq API", "ngoài cụm\nHTTPS 443", "orange", fs=9.8)
    arrow(ax, (111, 66), (117, 65.5))
    polyline(ax, [(76.5, 57.2), (114, 57.2), (117, 61)])
    # mũi tên chỉ đọc
    for y in (35, 26):
        arrow(ax, (39, y), (46.5, 76 + (y - 26) * 0.3), color=BLUE, lw=1.4)
    ax.text(42.6, 58, "chỉ đọc", rotation=90, ha="center", va="center", fontsize=8.5, color=BLUE,
            bbox=dict(fc="white", ec="none", pad=1))
    # ④ lưu trữ và hiển thị
    zone(ax, 44, 21, 70, 16, "④ Lưu trữ và hiển thị", True)
    node(ax, 89, 23, 22, 9.5, "PostgreSQL", "sự cố, báo cáo, bằng chứng", "gray", fs=9.5, bfs=8)
    node(ax, 67.5, 23, 18, 9.5, "API + Web", "FastAPI · Next.js", "navy", fs=9.5, bfs=8)
    node(ax, 46.5, 23, 18, 9.5, "Kỹ sư vận hành", "(SRE)", "white", fs=9.5, bfs=8)
    arrow(ax, (100, 42.5), (100, 32.5))
    arrow(ax, (89, 27.75), (85.5, 27.75))
    arrow(ax, (67.5, 27.75), (64.5, 27.75))
    # ⑤ thực nghiệm offline
    zone(ax, 1.5, 1.5, 129, 16, "⑤ Thực nghiệm offline (đề tài)", True)
    chain = [("Snapshot", "W, B, SHA-256\n(do bước 1 tạo)"), ("Chạy cấu hình", "B0 · B1 · B2 · v1 · v2 · v3"),
             ("Lưu / phát lại", "lượt gọi LLM"), ("Tính chỉ số", "AC@k, citation, token"),
             ("Bảng kết quả", "dev · test · test2 · test3")]
    for i, (t, bdy) in enumerate(chain):
        x = 4 + i * 25.4
        node(ax, x, 3.5, 22, 9.5, t, bdy, "navy" if i else "gray", fs=9.5, bfs=8)
        if i:
            arrow(ax, (x - 3.4, 8.25), (x, 8.25))
    ax.text(66, 98.6, "Viền cam: phần đề tài xây dựng · viền xám nét đứt: phần kế thừa · mũi tên xanh: luồng chỉ đọc",
            ha="center", fontsize=9, color=MUTED, style="italic")
    save(fig, "tong-the.png")


def components():
    """Hình 3.2 cũ (kiến trúc thành phần) được thay bằng Hình 3.1 tổng thể và Hình 4.2 triển khai."""


# ---------------------------------------------------------------- Hình 3.2: luồng xử lý một ca

def case_flow():
    fig, ax = canvas(132, 72)
    steps = [
        ("Tạo sự cố", "web/API: chọn\nsnapshot hoặc\nthời điểm T"),
        ("Thu dữ liệu", "trace, log, metric,\nsự kiện K8s\ntrong W và B"),
        ("Đóng băng", "chuẩn hoá, che nhãn\nche bí mật\nsnapshot + SHA-256"),
        ("Phân tích\ntất định", "đồ thị phụ thuộc, B0, B1\nmanh mối\nứng viên v3"),
        ("Điều tra\nmulti-agent", "công cụ chỉ đọc\ntrên snapshot\nngân sách cố định"),
        ("Validator\nvà lưu", "gỡ phát biểu\nthiếu căn cứ\nlưu báo cáo"),
    ]
    xs = [2, 24, 46, 68, 90, 112]
    for i, ((title, body), x) in enumerate(zip(steps, xs)):
        kind = "dark" if i == 4 else ("yellow" if i == 5 else "navy")
        node(ax, x, 44, 19, 17, title, body, kind, fs=10, bfs=8.3)
        step_number(ax, x + 2.2, 61, i + 1)
        if i:
            arrow(ax, (x - 3, 52.5), (x, 52.5))
    ax.text(66, 69, "Mỗi bước do worker thực hiện; nhãn đáp án không bao giờ đi vào đầu vào của agent",
            ha="center", fontsize=9, color=MUTED, style="italic")

    # trục thời gian
    def tx(m):
        return 8 + (m + 25) * (116 / 40)
    y0 = 16
    ax.add_patch(plt.Rectangle((tx(-20), y0), tx(-10) - tx(-20), 12, fc=LIGHT, ec=NAVY, lw=1.1, zorder=2))
    ax.text((tx(-20) + tx(-10)) / 2, y0 + 7.6, "Baseline B", ha="center", fontsize=10.5, fontweight="bold", color=NAVY)
    ax.text((tx(-20) + tx(-10)) / 2, y0 + 3.6, "[T − 20, T − 10) phút", ha="center", fontsize=9, color=INK)
    ax.add_patch(plt.Rectangle((tx(0), y0), tx(10) - tx(0), 12, fc="#F7E9DF", ec=ORANGE, lw=1.1, zorder=2))
    ax.text((tx(0) + tx(10)) / 2, y0 + 7.6, "Cửa sổ sự cố W", ha="center", fontsize=10.5, fontweight="bold", color=ORANGE)
    ax.text((tx(0) + tx(10)) / 2, y0 + 3.6, "[T, T + 10) phút", ha="center", fontsize=9, color=INK)
    ax.add_patch(plt.Rectangle((tx(0), y0 - 4.2), tx(11) - tx(0), 2.4, fc=RED, ec="none", alpha=0.8, zorder=2))
    ax.text(tx(11) + 1, y0 - 3, "lỗi bật 11 phút", ha="left", va="center", fontsize=8.5, color=RED)
    arrow(ax, (tx(-25), 10), (tx(15), 10), color=INK, lw=1.2)
    for m in (-20, -10, 0, 10, 11):
        ax.plot([tx(m), tx(m)], [9.2, 10.8], color=INK, lw=1)
        ax.text(tx(m) + (0.9 if m == 11 else 0) - (0.9 if m == 10 else 0), 6.6,
                "T" if m == 0 else f"{m:+d}", ha="center", fontsize=8.5, color=INK)
    ax.text(tx(-15), y0 - 4.5, "hành vi bình thường để so sánh", ha="center", fontsize=8.5, color=NAVY)
    ax.text(tx(-1.5), y0 - 4.5, "đệm 10 phút", ha="center", fontsize=8.5, color=MUTED) if False else None
    ax.text((tx(-10) + tx(0)) / 2, y0 + 5.6, "đệm 10 phút\n(tránh lẫn\ndư âm)", ha="center", fontsize=8.3,
            color=MUTED, linespacing=1.15)
    ax.text(tx(15), 6.6, "phút", fontsize=8.5, color=MUTED, ha="right")
    polyline(ax, [(33.5, 44), (33.5, 34), (tx(-15), 34), (tx(-15), 28)], color=NAVY, lw=1.1, dashed=True)
    polyline(ax, [(33.5, 34), (tx(5), 34), (tx(5), 28)], color=ORANGE, lw=1.1, dashed=True)
    ax.text(60, 35.6, "bước 2 đọc đúng hai cửa sổ này", fontsize=8.5, color=MUTED, ha="center")
    save(fig, "luong-ca.png")


# ---------------------------------------------------------------- Hình 3.3: B1 trên đồ thị phụ thuộc (minh hoạ)

def b1_graph():
    fig, ax = canvas(132, 74)
    ax.text(66, 71.5, "Minh hoạ cách B1 trừ điểm lỗi lan truyền (gốc giả định: product-catalog)", ha="center",
            fontsize=10, fontweight="bold", color=NAVY)
    cards = {
        "frontend": (8, 38, "red", "40 span lỗi · nhiều nhất", "con lỗi ở product-catalog\nP_prop ≈ 1 → × 0,5"),
        "checkout": (48, 50, "red", "12 span lỗi", "con lỗi ở product-catalog\nP_prop ≈ 1 → × 0,5"),
        "recommendation": (48, 22, "red", "10 span lỗi", "con lỗi ở product-catalog\nP_prop ≈ 1 → × 0,5"),
        "product-catalog": (92, 36, "orange", "span lỗi tự sinh", "E_own cao, không có con lỗi\nP_prop = 0 → × 1"),
    }
    for name, (x, y, kind, head, body) in cards.items():
        node(ax, x, y, 32, 16, name, head + "\n" + body, kind, fs=11, bfs=8.8, lw=1.6 if name == "product-catalog" else 1.3)
    badge(ax, 24, 56.5, "B0 chọn: nhiều span lỗi nhất", "red")
    badge(ax, 108, 54.5, "B1 chọn: điểm cao nhất", "orange")
    # cạnh gọi (caller → callee)
    arrow(ax, (40, 49), (48, 56), "gọi", lw=1.6)
    arrow(ax, (40, 42), (48, 32), "gọi", lw=1.6)
    arrow(ax, (80, 56), (92, 48), "gọi", lw=1.6)
    arrow(ax, (80, 31), (92, 40), "gọi", lw=1.6)
    arrow(ax, (40, 45.5), (92, 44), "gọi", lw=1.6, lpos=0.55)
    # lỗi lan ngược
    arrow(ax, (108, 52.5), (64, 67.5), "lỗi lan ngược lên bên gọi", color=RED, lw=1.4, rad=0.25, dashed=True,
          lcolor=RED, lpos=0.5, loff=(0, 2.5))
    # công thức
    ax.add_patch(FancyBboxPatch((4, 2), 124, 15, boxstyle="round,pad=0,rounding_size=1.2", fc="#FBFCFD", ec=NAVY,
                                lw=1.1, zorder=1))
    ax.text(66, 13.3, "score(s) = 0,2 × (E_own + L_self + G_log + K_k8s + M_res) × (1 − 0,5 × P_prop)",
            ha="center", fontsize=10.5, fontweight="bold", color=NAVY)
    ax.text(66, 6.8, "P_prop = tỉ lệ span lỗi trong W có span con lỗi ở service khác. Bên gọi chỉ nhận lỗi lan truyền có P_prop gần 1,\n"
            "nên điểm còn khoảng một nửa; service tự sinh lỗi có P_prop = 0 và giữ nguyên điểm. Số span lỗi ở đây chỉ để minh hoạ.",
            ha="center", va="center", fontsize=8.6, color=INK, linespacing=1.3)
    save(fig, "b1-do-thi.png")


# ---------------------------------------------------------------- Hình 3.4: luồng multi-agent (Full-Routed và v3)

def agent_flow():
    fig, ax = canvas(132, 88)
    node(ax, 2, 58, 22, 22, "Đầu vào", "snapshot đóng băng\nTop-5 B1 + thành phần\nbiên lỗi, cạnh tăng lỗi\nứng viên bất thường (v3)",
         "gray", bfs=8.5)
    node(ax, 29, 61, 20, 16, "Coordinator", "lập ≤ 3 giả thuyết\nv3: hạng 1 B1\n+ ≤ 2 ứng viên", "navy", bfs=8.5)
    node(ax, 55, 61, 20, 16, "Router", "≤ 6 quyết định\ntrace · context\nreplan · synthesize", "navy", bfs=8.5)
    node(ax, 44, 30, 20, 14, "Trace agent", "4 công cụ trace", "dark", bfs=8.5)
    node(ax, 68, 30, 22, 14, "Logs/Context agent", "5 công cụ: log, mẫu log,\nmetric, pod, sự kiện", "dark", bfs=8.3)
    diamond(ax, 92, 69, 22, 15, "Đủ bằng\nchứng?")
    node(ax, 108, 61, 22, 16, "Synthesizer", "viết báo cáo JSON\n(lược đồ Pydantic)", "navy", bfs=8.5)
    node(ax, 108, 33, 22, 14, "Validator", "tất định, không LLM\ngỡ phát biểu sai", "yellow", bfs=8.5)
    node(ax, 108, 9, 22, 13, "Báo cáo RCA", "có evidence ID\nxếp hạng cuối", "green", bfs=8.5)
    node(ax, 70, 9, 28, 13, "Dự phòng B1", "báo cáo partial\nthứ hạng = Top-5 B1\n(đếm riêng: Fallback B1)", "red", bfs=8.3)

    arrow(ax, (24, 69), (29, 69))
    arrow(ax, (49, 69), (55, 69))
    arrow(ax, (58, 61), (52, 44), "trace", loff=(-3.2, 0))
    arrow(ax, (56, 44), (62, 61), rad=0.0, color=MUTED)
    arrow(ax, (72, 61), (78, 44), "context", loff=(3.8, 0))
    arrow(ax, (82, 44), (75, 61), color=MUTED)
    ax.text(67, 50.5, "verdict\n+ evidence ID", ha="center", fontsize=8.2, color=MUTED, linespacing=1.15)
    arrow(ax, (75, 69), (81, 69))
    arrow(ax, (103, 69), (108, 69), "đủ", loff=(0, 2.2))
    arrow(ax, (92, 76.5), (67, 77), "chưa đủ: điều tra tiếp", rad=0.35, lpos=0.5, loff=(0, 3.5))
    arrow(ax, (119, 61), (119, 47), "bản nháp", loff=(4.3, 0))
    arrow(ax, (119, 33), (119, 22), "còn gốc hợp lệ", loff=(5.8, 0))
    arrow(ax, (108, 38), (98, 19), "không còn gốc\n(sau 1 lần sửa)", lpos=0.45, loff=(-5.5, 1))
    ax.text(97, 54, "đủ = ≥ 2 bằng chứng, ≥ 2 loại nguồn,\ntrong W, không bị bác bỏ\nv3: mọi giả thuyết kiểm ≥ 1 lần",
            ha="center", fontsize=8.2, color=MUTED, linespacing=1.2)
    # ngân sách
    ax.add_patch(FancyBboxPatch((2, 26.5), 36, 26, boxstyle="round,pad=0,rounding_size=1.2", fc="#FBFCFD", ec=ORANGE,
                                lw=1.1, ls=(0, (5, 3)), zorder=1))
    ax.text(20, 49.5, "Ngân sách mỗi phiên", ha="center", fontsize=9.5, fontweight="bold", color=ORANGE)
    ax.text(20, 39, "12 lượt gọi LLM\n30 lượt gọi công cụ\n90 KB đầu vào\n300 giây", ha="center", va="center",
            fontsize=9.3, color=INK, linespacing=1.35)
    ax.text(20, 29.5, "hết ngân sách → chuyển thẳng\nsang Synthesizer", ha="center", fontsize=8.3, color=MUTED,
            linespacing=1.15)
    arrow(ax, (98, 15.5), (108, 15.5), "xếp hạng", loff=(0, 2.3))
    ax.text(66, 84.5, "Agent chỉ đọc snapshot qua 10 công cụ; không có công cụ ghi, không đọc được nhãn đáp án",
            ha="center", fontsize=9, color=MUTED, style="italic")
    ax.text(66, 3.5, "v3 thêm ứng viên bất thường và luật v3_rank: ứng viên nằm phía dưới hạng 1 của B1 trên đồ thị phụ thuộc,\n"
            "không bị bác bỏ, được supports hoặc có tín hiệu mạnh, sẽ thay hạng 1.",
            ha="center", va="center", fontsize=8.5, color=ORANGE, linespacing=1.25)
    save(fig, "luong-agent.png")


# ---------------------------------------------------------------- Hình 3.5: Validator

def validator_flow():
    fig, ax = canvas(132, 80)
    node(ax, 4, 64, 30, 12, "Bản nháp báo cáo", "từ Synthesizer", "navy")
    node(ax, 42, 64, 34, 12, "Tách khẳng định", "summary, root_cause, propagation,\nalternatives, claims", "navy", bfs=8.4)
    arrow(ax, (34, 70), (42, 70))
    checks = [
        ("Có trích dẫn?", "khẳng định bắt buộc phải có ≥ 1 evidence ID"),
        ("ID có thật?", "ID nằm trong sổ bằng chứng, thuộc W hoặc B"),
        ("Đúng đối tượng?", "service tồn tại; nguyên nhân gốc có bằng chứng trong W;\nmetric thực sự cao hơn baseline; bước lan truyền có span lỗi\ntrong W và cạnh gọi quan sát được"),
    ]
    ys = [53, 39, 23]
    for (q, note), y in zip(checks, ys):
        diamond(ax, 59, y, 30, 11, q, fs=10)
        ax.text(77, y, note, ha="left", va="center", fontsize=8.5, color=MUTED, linespacing=1.25)
    arrow(ax, (59, 64), (59, 58.5))
    arrow(ax, (59, 47.5), (59, 44.5), "có", loff=(2.5, 0))
    arrow(ax, (59, 33.5), (59, 28.5), "có", loff=(2.5, 0))
    node(ax, 47, 3, 24, 9, "Giữ", "khẳng định có căn cứ", "green")
    arrow(ax, (59, 17.5), (59, 12), "có", loff=(2.5, 0))
    node(ax, 4, 30, 30, 18, "Xoá khẳng định", "ghi lý do vào problems/gaps\nvd. metric citation removed,\npropagation claim removed", "red", bfs=8.3)
    for y in ys:
        polyline(ax, [(44, y), (34 if y != 23 else 30, y if y != 23 else 23), (34 if y != 23 else 30, y)], color=RED, lw=1.1,
                 head=False) if False else None
    arrow(ax, (44, 53), (34, 45), "không", color=RED, lcolor=RED, lpos=0.45)
    arrow(ax, (44, 39), (34, 39), "không", color=RED, lcolor=RED)
    arrow(ax, (44, 23), (34, 33), "không", color=RED, lcolor=RED, lpos=0.45)
    arrow(ax, (47, 7.5), (40, 9), color=MUTED)
    arrow(ax, (19, 30), (19, 21), color=MUTED)
    node(ax, 4, 3, 36, 18, "Sau khi kiểm", "còn nguyên nhân gốc → báo cáo cuối\nmất nguyên nhân gốc → Synthesizer\nsửa 1 lần; vẫn không → dự phòng B1",
         "yellow", bfs=8.4)
    ax.text(100, 7.5, "Validator không gọi LLM nên không bị thuyết phục\nbởi lời lẽ; nó bảo đảm khẳng định có bằng chứng\n"
            "và không mâu thuẫn với dữ liệu, không chứng minh\nquan hệ nhân quả.", ha="center", va="center",
            fontsize=8.5, color=NAVY, style="italic", linespacing=1.3)
    save(fig, "validator.png")


# ---------------------------------------------------------------- Hình 4.1: OpenTelemetry Demo trên GKE

OTEL_EDGES = {  # caller → callee : số span cha–con trên 11 snapshot hợp lệ
    ("load-generator", "frontend-proxy"): 3599, ("frontend-proxy", "frontend"): 3744,
    ("frontend", "product-catalog"): 2881, ("frontend", "cart"): 1414, ("frontend", "ad"): 313,
    ("frontend", "recommendation"): 262, ("frontend", "checkout"): 190,
    ("checkout", "currency"): 515, ("checkout", "cart"): 355, ("checkout", "shipping"): 355,
    ("checkout", "product-catalog"): 328, ("checkout", "payment"): 177, ("checkout", "email"): 165,
    ("shipping", "quote"): 187, ("recommendation", "product-catalog"): 262,
}


def otel_demo():
    W, H = 132, 104
    fig, ax = canvas(W, H)
    cols = [3, 23, 43, 63, 83, 103]
    rows = [86, 78, 70, 62, 54, 46, 38]
    nw, nh = 17, 6
    pos = {
        "flagd": (0, 0), "flagd-ui": (0, 1), "load-generator": (0, 3),
        "kafka": (1, 0), "image-provider": (1, 1), "frontend-proxy": (1, 3),
        "frontend": (2, 3), "valkey-cart": (2, 5), "quote": (2, 6),
        "ad": (3, 0), "recommendation": (3, 1), "cart": (3, 4), "checkout": (3, 5), "shipping": (3, 6),
        "product-catalog": (4, 3), "currency": (4, 4), "payment": (4, 5), "email": (4, 6),
        "astronomy-db": (5, 3),
    }
    box = {k: (cols[c], rows[r]) for k, (c, r) in pos.items()}

    group(ax, 1, 13, 130, 90, "Cụm GKE depgraph-pilot · namespace depgraph-lab", "orange", fs=10)
    group(ax, 2, 36, 121, 63.5, "Ứng dụng OpenTelemetry Demo", "navy", fs=9.5, fill="#FDFDFE")
    special = {"flagd": "orange", "flagd-ui": "orange", "load-generator": "gray", "kafka": "gray",
               "image-provider": "gray", "valkey-cart": "gray", "astronomy-db": "gray"}
    for name, (x, y) in box.items():
        label = {"frontend-proxy": "frontend-proxy\n(Envoy)", "astronomy-db": "astronomy-db\n(PostgreSQL)",
                 "valkey-cart": "valkey-cart"}.get(name, name)
        node(ax, x, y, nw, nh, label, kind=special.get(name, "navy"), fs=9.6 if "\n" not in label else 8.8,
             dashed=name in ("valkey-cart", "astronomy-db"))

    def width(n):
        return 0.7 + 0.9 * math.log10(n / 100)

    def right(name, dy=0.0):
        x, y = box[name]; return (x + nw, y + nh / 2 + dy)

    def left(name, dy=0.0):
        x, y = box[name]; return (x, y + nh / 2 + dy)

    def top(name, dx=0.0):
        x, y = box[name]; return (x + nw / 2 + dx, y + nh)

    def bottom(name, dx=0.0):
        x, y = box[name]; return (x + nw / 2 + dx, y)

    E = OTEL_EDGES
    arrow(ax, right("load-generator"), left("frontend-proxy"), lw=width(E[("load-generator", "frontend-proxy")]), color=NAVY)
    arrow(ax, right("frontend-proxy"), left("frontend"), lw=width(E[("frontend-proxy", "frontend")]), color=NAVY)
    arrow(ax, right("frontend", 2), left("ad"), lw=width(E[("frontend", "ad")]), color=NAVY)
    arrow(ax, right("frontend", 1.2), left("recommendation"), lw=width(E[("frontend", "recommendation")]), color=NAVY)
    arrow(ax, right("frontend", 0.3), left("product-catalog", 0.3), lw=width(E[("frontend", "product-catalog")]), color=NAVY)
    arrow(ax, right("frontend", -1.2), left("cart"), lw=width(E[("frontend", "cart")]), color=NAVY)
    arrow(ax, right("frontend", -2.2), left("checkout", 0.8), lw=width(E[("frontend", "checkout")]), color=NAVY)
    arrow(ax, right("recommendation", -1.5), top("product-catalog", -4), lw=width(E[("recommendation", "product-catalog")]), color=NAVY)
    arrow(ax, top("checkout"), bottom("cart"), lw=width(E[("checkout", "cart")]), color=NAVY)
    arrow(ax, right("checkout", 2.2), left("product-catalog", -2.2), lw=width(E[("checkout", "product-catalog")]), color=NAVY)
    arrow(ax, right("checkout", 1.2), left("currency"), lw=width(E[("checkout", "currency")]), color=NAVY)
    arrow(ax, right("checkout"), left("payment"), lw=width(E[("checkout", "payment")]), color=NAVY)
    arrow(ax, right("checkout", -1.2), left("email"), lw=width(E[("checkout", "email")]), color=NAVY)
    arrow(ax, bottom("checkout"), top("shipping"), lw=width(E[("checkout", "shipping")]), color=NAVY)
    arrow(ax, left("shipping"), right("quote"), lw=width(E[("shipping", "quote")]), color=NAVY)
    arrow(ax, left("cart", -1.5), right("valkey-cart", 1.2), color=MUTED, dashed=True, lw=1)
    arrow(ax, right("product-catalog"), left("astronomy-db"), color=MUTED, dashed=True, lw=1)

    # chú thích
    lx, ly = 4, 39
    ax.add_patch(FancyBboxPatch((lx, ly), 36, 20, boxstyle="round,pad=0,rounding_size=1", fc="white", ec="#C9CED6",
                                lw=0.9, zorder=2))
    ax.text(lx + 1.5, ly + 17.6, "Chú thích", fontsize=9, fontweight="bold", color=NAVY, zorder=3)
    for i, (n, label) in enumerate(((3700, "≈ 3.700 span"), (1400, "≈ 1.400 span"), (180, "≈ 180 span"))):
        y = ly + 14.2 - i * 3.1
        ax.plot([lx + 2, lx + 10], [y, y], color=NAVY, lw=width(n), zorder=3)
        ax.text(lx + 11.5, y, label, va="center", fontsize=8.3, color=INK, zorder=3)
    ax.plot([lx + 2, lx + 10], [ly + 4.6, ly + 4.6], color=MUTED, lw=1, ls=(0, (4, 2.5)), zorder=3)
    ax.text(lx + 11.5, ly + 4.6, "kho dữ liệu (không phải\nservice trong Jaeger)", va="center", fontsize=8.0, color=INK,
            zorder=3, linespacing=1.1)
    ax.text(lx + 1.5, ly + 1.2, "cạnh = lời gọi cha–con quan sát trong Jaeger", fontsize=7.6, color=MUTED, zorder=3)
    ax.text(103 + nw / 2, 46 + 3, "flagd được đọc bởi cart,\nload-generator, payment,\nad, recommendation\n\n"
            "kafka chỉ thấy trong\nlog và metric", ha="center", va="center", fontsize=8.2, color=MUTED, linespacing=1.2)

    # telemetry
    node(ax, 3, 18, 30, 11, "OpenTelemetry Collector", "nhận OTLP từ mọi dịch vụ", "gray", fs=10)
    arrow(ax, (18, 36), (18, 29), "trace · log · metric (OTLP)", loff=(14, 0))
    stores = [("Jaeger", "trace", 43), ("OpenSearch", "log · otel-logs-*", 63), ("Prometheus", "metric", 83)]
    for name, body, x in stores:
        node(ax, x, 18, 17, 11, name, body, "gray", fs=10)
    node(ax, 103, 18, 17, 11, "Grafana", "dashboard", "gray", fs=10)
    arrow(ax, (33, 23.5), (43, 23.5))
    arrow(ax, (33, 26.5), (71.5, 29), rad=-0.12)
    arrow(ax, (33, 27.5), (91.5, 29), rad=-0.14)
    arrow(ax, (100, 23.5), (103, 23.5))

    # CloudRCA đọc (ngoài namespace)
    node(ax, 62, 1.5, 40, 9, "CloudRCA worker · namespace cloudrca-app", "chỉ đọc: HTTP API của các kho + sự kiện Kubernetes",
         "dark", fs=9.8, bfs=8.4)
    node(ax, 3, 1.5, 30, 9, "Kubernetes API", "sự kiện, pod (RBAC get/list/watch)", "gray", fs=9.8, bfs=8.2)
    for x in (51.5, 71.5, 91.5):
        arrow(ax, (x, 18), ((x - 51.5) * 0.6 + 70, 10.5), color=NAVY, lw=1.1)
    arrow(ax, (33, 6), (62, 6), color=NAVY, lw=1.1)
    save(fig, "otel-demo.png")


# ---------------------------------------------------------------- Hình 4.2: CloudRCA trên GKE

def deployment():
    fig, ax = canvas(132, 84)
    node(ax, 2, 62, 18, 10, "Người dùng", "trình duyệt", "white")
    node(ax, 2, 34, 18, 12, "Artifact\nRegistry", "3 image: api,\nworker, web", "gray", fs=9.5)
    node(ax, 112, 62, 18, 10, "Groq API", "gpt-oss-120b", "orange")
    group(ax, 24, 2, 84, 80, "Cụm GKE Standard depgraph-pilot · us-central1-a · Dataplane V2", "navy", fs=9.5)
    group(ax, 26, 30, 80, 46, "namespace cloudrca-app · NetworkPolicy chặn mặc định", "orange", fs=9, fill="#FFFDFB")
    node(ax, 28, 60, 20, 10, "GKE Ingress", "IP tĩnh, TLS Google\n(tuỳ chọn web.public)", "gray", fs=9.5, bfs=8, dashed=True)
    node(ax, 28, 44, 20, 11, "web", "Next.js · cổng 3000", "navy")
    node(ax, 52, 44, 20, 11, "API", "FastAPI · cổng 8000", "navy")
    node(ax, 82, 44, 22, 11, "worker", "ServiceAccount\ncloudrca-worker", "dark", bfs=8.4)
    node(ax, 52, 32, 20, 9.5, "PostgreSQL 17", "StatefulSet · PVC 5 GiB", "gray", bfs=8.3)
    node(ax, 82, 60, 22, 10, "Secret cloudrca-llm", "chỉ worker mount", "yellow", fs=9.5, bfs=8.3)
    group(ax, 26, 4, 50, 21, "namespace depgraph-lab", "gray", fs=9)
    node(ax, 28, 7, 14.5, 11, "Jaeger", "cổng 16686", "gray", fs=9.5, bfs=8.3)
    node(ax, 44.5, 7, 14.5, 11, "OpenSearch", "cổng 9200", "gray", fs=9.5, bfs=8.3)
    node(ax, 61, 7, 13.5, 11, "Prometheus", "cổng 9090", "gray", fs=9.5, bfs=8.3)
    node(ax, 82, 7, 22, 15, "Kubernetes\nAPI server", "Role chỉ đọc:\nget/list/watch, không\nSecret, không exec", "gray",
         fs=9.5, bfs=8)

    arrow(ax, (20, 67), (28, 65), "HTTPS (khi demo)", dashed=True, lpos=0.4, loff=(0, 2.2))
    arrow(ax, (11, 62), (32, 55), "port-forward :3000", rad=0.15, lpos=0.4, loff=(-2, -2.5))
    arrow(ax, (38, 60), (38, 55))
    arrow(ax, (48, 49.5), (52, 49.5), ":8000", loff=(0, 2))
    arrow(ax, (62, 44), (62, 41.5), ":5432", loff=(3.6, 0))
    arrow(ax, (82, 47), (72, 38), ":5432", lpos=0.5, loff=(1.5, 1.8))
    arrow(ax, (93, 60), (93, 55), "mount", dashed=True, loff=(3.6, 0))
    arrow(ax, (104, 52), (112, 64), "HTTPS 443\n(trừ dải IP nội bộ)", lpos=0.5, loff=(-1, 3))
    arrow(ax, (93, 44), (93, 22), ":443", loff=(2.8, 0))
    arrow(ax, (84, 44), (68, 18), "đọc telemetry\n(chỉ đọc)", lpos=0.72, loff=(6.5, 0))
    arrow(ax, (20, 40), (28, 46), "kéo image", lpos=0.35, loff=(-1, 2.5))
    save(fig, "trien-khai.png")


# ---------------------------------------------------------------- Hình 5.1: dòng thời gian thực nghiệm

def timeline():
    fig, ax = canvas(132, 44)
    milestones = [
        ("1", "dev (2 ca)", "hiệu chỉnh Full-Routed\n(v1): prompt, luật", "navy"),
        ("2", "experiment-a-freeze", "đóng băng v1", "orange"),
        ("3", "test (2 ca)", "B0, B1, B2, v1\nchạy 1 lần", "green"),
        ("4", "v2 + b-freeze", "luật neo B1, 0 token\nđóng băng", "orange"),
        ("5", "test2 (4 ca)", "B0, B1, B2, v1, v2\nchạy 1 lần", "green"),
        ("6", "phân tích lỗi → v3", "ứng viên bất thường\nphát triển trên 8 ca cũ", "navy"),
        ("7", "experiment-c-freeze", "đóng băng v3\n+ tiêu chí test3", "orange"),
        ("8", "test3 (3 ca)", "B0, B1, B2 × 1\nv3 × 2 lần", "green"),
    ]
    n = len(milestones)
    w = 26
    xs = [15 + i * 14.6 - w / 2 for i in range(n)]
    ax.plot([2, 130], [21, 21], color=NAVY, lw=2.2, zorder=1)
    arrow(ax, (126, 21), (130.5, 21), color=NAVY, lw=2.2)
    for (num, title, body, kind), x in zip(milestones, xs):
        cx = x + w / 2
        ax.add_patch(plt.Circle((cx, 21), 2.4, fc=KIND[kind][1], ec="white", lw=1.5, zorder=4))
        ax.text(cx, 21, num, ha="center", va="center", fontsize=9.5, fontweight="bold", color="white", zorder=5)
        up = int(num) % 2 == 1
        y = 27 if up else 4
        node(ax, x, y, w, 11, title, body, kind, fs=9.6, bfs=8.4)
        ax.plot([cx, cx], [23.4, 27] if up else [15, 18.6], color=KIND[kind][1], lw=1, zorder=2)
    ax.text(66, 41.6, "Nhánh đóng băng (cam) luôn đứng trước tập kiểm thử (xanh lá); không chỉnh gì sau khi thấy kết quả test",
            ha="center", fontsize=9, color=MUTED, style="italic")
    save(fig, "dong-thoi-gian.png")


# ---------------------------------------------------------------- Hình 5.2: biểu đồ kết quả

COLORS = {"B0": "#B7BCC6", "B1": "#7F97C2", "B2": "#E2A15A", "Full-Routed": NAVY, "Full-Routed-v3": ORANGE}
LABEL = {"B0": "B0", "B1": "B1", "B2": "B2", "Full-Routed": "Full-Routed (v1)", "Full-Routed-v3": "Full-Routed-v3"}


def _scores(rows, config, splits, k):
    picked = [r for r in rows if r["config"] == config and r["split"] in splits and not r.get("stale")]
    if not picked:
        return None, None
    runs = sorted({r.get("run", 1) for r in picked})
    per_run = []
    for run in runs:
        rs = [r for r in picked if r.get("run", 1) == run]
        per_run.append(sum(1 for r in rs if r["hit_rank"] is not None and r["hit_rank"] <= k) / len(rs))
    return statistics.mean(per_run), (statistics.stdev(per_run) if len(per_run) > 1 else None)


def results_chart():
    rows = json.loads((ROOT / "datasets/results/results.json").read_text(encoding="utf-8"))["rows"]
    groups = [("Gộp test + test2\n(6 ca)", {"test", "test2"}), ("test3\n(3 ca, sau đóng băng v3)", {"test3"})]
    configs = ["B0", "B1", "B2", "Full-Routed", "Full-Routed-v3"]
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.2), sharey=True)
    width = 0.16
    for ax, (k, title) in zip(axes, ((1, "AC@1"), (3, "AC@3"))):
        for i, config in enumerate(configs):
            for j, (_, splits) in enumerate(groups):
                mean, sd = _scores(rows, config, splits, k)
                x = j + (i - 2) * width
                if mean is None:
                    ax.text(x, 0.03, "không\nchạy", ha="center", va="bottom", fontsize=6.5, color=MUTED, rotation=90)
                    continue
                ax.bar(x, mean, width * 0.92, color=COLORS[config], label=LABEL[config] if j == 1 or config != "Full-Routed-v3" else None,
                       yerr=sd if sd is not None else None, capsize=3, ecolor=INK)
                ax.text(x, mean + 0.025, f"{mean:.2f}".replace(".", ","), ha="center", va="bottom", fontsize=7.5,
                        color=INK)
        ax.set_xticks(range(len(groups)))
        ax.set_xticklabels([g for g, _ in groups], fontsize=9)
        ax.set_title(title, fontsize=11, fontweight="bold", color=NAVY)
        ax.set_ylim(0, 1.15)
        ax.grid(axis="y", alpha=0.3)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    axes[0].set_ylabel("tỉ lệ ca (đáp án trong Top-k)")
    handles = [plt.Rectangle((0, 0), 1, 1, color=COLORS[c]) for c in configs]
    fig.legend(handles, [LABEL[c] for c in configs], ncol=5, loc="upper center", fontsize=9, frameon=False,
               bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout(rect=(0, 0, 1, 0.92))
    fig.savefig(OUT / "ket-qua.png", dpi=300, facecolor="white"); plt.close(fig)


def windows():
    """Giữ lại cho tương thích: trục thời gian W/B đã nằm trong Hình 3.2."""


if __name__ == "__main__":
    for f in (architecture, case_flow, b1_graph, agent_flow, validator_flow, otel_demo, deployment, timeline,
              results_chart):
        f()
    print("ok", sorted(p.name for p in OUT.glob("*.png")))
