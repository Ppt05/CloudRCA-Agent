"""Vẽ các hình của báo cáo vào docs/bao-cao/hinh/ (số liệu đọc từ datasets/results/results.json)."""

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).with_name("hinh")
OUT.mkdir(exist_ok=True)
plt.rcParams.update({"font.family": "Times New Roman", "font.size": 11})


def box(ax, x, y, w, h, text, color="#e8eef7", edge="#3b5b8c", size=10):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                facecolor=color, edgecolor=edge, linewidth=1.2))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=size, wrap=True)


def arrow(ax, x1, y1, x2, y2, text="", dx=0.0, dy=0.0):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="->", color="#333", lw=1.1))
    if text:
        ax.text((x1 + x2) / 2 + dx, (y1 + y2) / 2 + dy, text, ha="center", va="center", fontsize=8, color="#444",
                bbox=dict(facecolor="white", edgecolor="none", pad=1))


def architecture():
    fig, ax = plt.subplots(figsize=(10, 5.6))
    ax.set_xlim(0, 10); ax.set_ylim(0, 6); ax.axis("off")
    box(ax, 0.2, 4.3, 2.2, 1.2, "OpenTelemetry Demo\n(namespace depgraph-lab)\n+ tiêm lỗi flagd / kubectl", "#fdf1e3", "#b9772f")
    box(ax, 0.2, 2.4, 2.2, 1.4, "Kho telemetry\nJaeger (trace)\nOpenSearch (log)\nPrometheus (metric)\nk8s events", "#fdf1e3", "#b9772f", 9)
    box(ax, 3.0, 2.4, 2.0, 1.4, "Bộ thu (capture)\nchuẩn hoá, che nhãn,\nche secret →\nsnapshot + SHA-256")
    box(ax, 5.6, 4.3, 2.0, 1.2, "Phân tích tất định\nđồ thị gọi, B0, B1,\nmanh mối, ứng viên")
    box(ax, 5.6, 2.4, 2.0, 1.4, "Tác tử LLM chỉ đọc\ncoordinator → router\n→ trace / context\n→ synthesizer")
    box(ax, 8.1, 2.4, 1.7, 1.4, "Validator\ntất định\n(gỡ phát biểu\nthiếu căn cứ)")
    box(ax, 8.1, 0.4, 1.7, 1.3, "Báo cáo RCA\n+ evidence ID\n(Postgres, web)", "#e6f4ea", "#3c8a4f")
    box(ax, 3.0, 0.4, 4.6, 1.2, "Ứng dụng CloudRCA trên GKE (namespace cloudrca-app):\nweb Next.js · API FastAPI · worker · PostgreSQL (PVC) · RBAC chỉ đọc · NetworkPolicy",
        "#eeeeee", "#777777", 9)
    arrow(ax, 1.3, 4.3, 1.3, 3.8, "telemetry", dx=0.45)
    arrow(ax, 2.4, 3.1, 3.0, 3.1, "đọc", dy=0.15)
    arrow(ax, 5.0, 3.4, 5.6, 4.6)
    arrow(ax, 5.0, 3.1, 5.6, 3.1)
    arrow(ax, 6.6, 4.3, 6.6, 3.8, "Top-5, gợi ý", dx=0.6)
    arrow(ax, 7.6, 3.1, 8.1, 3.1)
    arrow(ax, 8.95, 2.4, 8.95, 1.7)
    fig.tight_layout(); fig.savefig(OUT / "kien-truc.png", dpi=200); plt.close(fig)


def agent_flow():
    fig, ax = plt.subplots(figsize=(10, 4.4))
    ax.set_xlim(0, 10); ax.set_ylim(0, 4.6); ax.axis("off")
    box(ax, 0.1, 1.8, 1.7, 1.1, "Tổng quan\nTop-5 B1, manh mối\n(v3: + ứng viên)", size=9)
    box(ax, 2.2, 1.8, 1.5, 1.1, "Coordinator\n≤ 3 giả thuyết")
    box(ax, 4.1, 1.8, 1.5, 1.1, "Router\n≤ 6 quyết định")
    box(ax, 4.0, 3.4, 1.7, 0.9, "Tác tử trace\n(4 công cụ)", "#fdf1e3", "#b9772f", 9)
    box(ax, 4.0, 0.2, 1.7, 0.9, "Tác tử logs/context\n(5 công cụ)", "#fdf1e3", "#b9772f", 9)
    box(ax, 6.1, 1.8, 1.6, 1.1, "Luật dừng:\n≥2 bằng chứng,\n≥2 loại nguồn", "#fff7d6", "#b59a2a", 9)
    box(ax, 8.1, 1.8, 1.8, 1.1, "Synthesizer\n→ Validator\n(sửa tối đa 1 lần)")
    arrow(ax, 1.8, 2.35, 2.2, 2.35)
    arrow(ax, 3.7, 2.35, 4.1, 2.35)
    arrow(ax, 4.85, 2.9, 4.85, 3.4, "trace", dx=0.3)
    arrow(ax, 4.85, 1.8, 4.85, 1.1, "context", dx=-0.4)
    arrow(ax, 5.7, 3.85, 6.5, 2.9, "verdict", dx=0.35)
    arrow(ax, 5.7, 0.65, 6.5, 1.8, "verdict", dx=0.4)
    arrow(ax, 7.7, 2.35, 8.1, 2.35, "xác nhận /\nhết bước", dy=0.45)
    ax.annotate("", xy=(4.85, 1.8), xytext=(6.1, 2.0),
                arrowprops=dict(arrowstyle="->", color="#999", lw=1, connectionstyle="arc3,rad=0.4"))
    ax.text(5.75, 1.62, "bước tiếp", fontsize=8, color="#666")
    fig.tight_layout(); fig.savefig(OUT / "luong-tac-tu.png", dpi=200); plt.close(fig)


def windows():
    fig, ax = plt.subplots(figsize=(9, 1.9))
    ax.set_xlim(-22, 13); ax.set_ylim(0, 2); ax.set_yticks([])
    ax.axvspan(-20, -10, color="#cfe0f3"); ax.text(-15, 1.2, "Baseline B\n[T−20, T−10)", ha="center", fontsize=10)
    ax.axvspan(0, 10, color="#f6d2cf"); ax.text(5, 1.2, "Cửa sổ sự cố W\n[T, T+10)", ha="center", fontsize=10)
    ax.axvspan(0, 11, ymax=0.2, color="#b9772f", alpha=0.5); ax.text(5.5, 0.12, "lỗi bật 11 phút", ha="center", fontsize=8)
    ax.axvline(0, color="k", lw=1); ax.text(0.2, 1.75, "T (bật lỗi)", fontsize=9)
    ax.set_xlabel("phút so với T")
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    fig.tight_layout(); fig.savefig(OUT / "cua-so.png", dpi=200); plt.close(fig)


def accuracy():
    rows = json.loads((ROOT / "datasets/results/results.json").read_text(encoding="utf-8"))["rows"]
    splits = ["test", "test2", "test3"]
    configs = ["B0", "B1", "B2", "Full-Routed", "Full-Routed-v3"]
    fig, ax = plt.subplots(figsize=(9, 3.8))
    width = 0.16
    colors = ["#bbbbbb", "#6a8fc7", "#e0a050", "#7aa874", "#b05a7a"]
    for i, config in enumerate(configs):
        values = []
        for split in splits:
            hits = [r["hit_rank"] == 1 for r in rows if r["split"] == split and r["config"] == config
                    and not r.get("stale")]
            values.append(sum(hits) / len(hits) if hits else float("nan"))
        xs = [j + (i - 2) * width for j in range(len(splits))]
        ax.bar(xs, values, width, label=config, color=colors[i])
    ax.set_xticks(range(len(splits)))
    ax.set_xticklabels(["test (n=2)", "test2 (n=4)", "test3 (n=3)"])
    ax.set_ylabel("AC@1"); ax.set_ylim(0, 1.05); ax.legend(ncol=5, fontsize=8, loc="upper center",
                                                             bbox_to_anchor=(0.5, 1.18))
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout(); fig.savefig(OUT / "ac1.png", dpi=200); plt.close(fig)


if __name__ == "__main__":
    architecture(); agent_flow(); windows(); accuracy()
    print("ok", sorted(p.name for p in OUT.glob("*.png")))
