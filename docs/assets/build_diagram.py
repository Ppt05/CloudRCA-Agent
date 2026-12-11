"""Build docs/assets/architecture.svg (hand-drawn style) from the logos in docs/assets/logos.

    python docs/assets/build_diagram.py          # writes architecture.svg
    node docs/assets/render_png.mjs              # renders architecture.png (needs Playwright)

Every box names a real module of this repository; see the README section "Luồng hoạt động".
"""
from __future__ import annotations

import re
from html import escape
from pathlib import Path

HERE = Path(__file__).parent
W, H = 1900, 1210

PAPER, INK, MUTED = "#FFFFFF", "#2D2D2D", "#5B5B5B"
RED, BLUE, GREEN, VIOLET, ORANGE = "#E03E3E", "#2D5DA1", "#2E8B57", "#6D4AA8", "#C96A12"
POSTIT = "#FFF4B8"

# Brand colours from simple-icons metadata (Groq from @lobehub/icons). OTel/OpenRouter darkened for contrast.
LOGO_COLOR = {
    "kubernetes": "#326CE5", "opentelemetry": "#425CC7", "jaeger": "#3AA9C1", "opensearch": "#005EB8",
    "prometheus": "#E6522C", "python": "#3776AB", "langgraph": "#1C3C3C", "googlegemini": "#8E75B2",
    "groq": "#F55036", "openrouter": "#64748B", "nvidia": "#76B900", "fastapi": "#009688",
    "postgresql": "#4169E1", "nextdotjs": "#000000", "docker": "#2496ED", "helm": "#0F1689",
}


def _path(name: str) -> str:
    text = (HERE / "logos" / f"{name}.svg").read_text(encoding="utf-8")
    return re.search(r'<path[^>]*\sd="([^"]+)"', text).group(1)


def logo(name: str, x: float, y: float, size: float = 30) -> str:
    k = size / 24
    return (f'<g transform="translate({x:.1f},{y:.1f}) scale({k:.4f})">'
            f'<path fill="{LOGO_COLOR[name]}" fill-rule="evenodd" d="{_path(name)}"/></g>')


def text(x, y, s, size=20, color=INK, anchor="start", weight="normal", italic=False) -> str:
    style = ' font-style="italic"' if italic else ""
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" text-anchor="{anchor}" '
            f'font-weight="{weight}"{style}>{escape(s)}</text>')


def sketch_rect(x, y, w, h, stroke=INK, fill="#FFFFFF", r=10, width=1.6, dash=None) -> str:
    d = f' stroke-dasharray="{dash}"' if dash else ""
    # Two slightly offset strokes give the pen-on-paper look; the filter wobbles the edges.
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="none"/>'
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="none" stroke="{stroke}" '
            f'stroke-width="{width}"{d} filter="url(#rough)"/>'
            )


def box(x, y, w, h, title, lines=(), logos=(), stroke=INK, fill="#FFFFFF", title_size=21, tag=None) -> str:
    out = [sketch_rect(x, y, w, h, stroke, fill)]
    lx = x + w - 12
    for name in reversed(logos):
        lx -= 40
        out.append(logo(name, lx, y + 10, 38))
    out.append(text(x + 14, y + 33, title, title_size, INK, weight="bold"))
    for i, line in enumerate(lines):
        out.append(text(x + 14, y + 60 + i * 22, line, 17, MUTED))
    if tag:
        out.append(text(x + w - 10, y + h - 9, tag, 14, stroke, "end", italic=True))
    return "".join(out)


def frame(x, y, w, h, label, color) -> str:
    return (sketch_rect(x, y, w, h, color, "none", r=18, width=2, dash="10 7")
            + f'<rect x="{x + 18}" y="{y - 16}" width="{len(label) * 10.2 + 26}" height="30" rx="6" fill="{PAPER}"/>'
            + text(x + 30, y + 6, label, 22, color, weight="bold"))


def badge(x, y, label, color, anchor="middle") -> str:
    """Inline arrow label like "(D1) tạo điều tra"; "|" splits it into lines."""
    lines = label.split("|")
    width = max(len(line) for line in lines) * 7.4 + 14
    left = {"middle": x - width / 2, "start": x - 7, "end": x - width + 7}[anchor]
    out = [f'<rect x="{left:.1f}" y="{y - 14}" width="{width:.1f}" height="{20 * len(lines) + 6}" rx="5" '
           f'fill="#FFFFFF" fill-opacity="0.94"/>']
    out += [text(x, y + 4 + 20 * i, line, 16, color, anchor) for i, line in enumerate(lines)]
    return "".join(out)


def arrow(d, color=INK, width=2.4, dash=None, marker="arrow") -> str:
    ds = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}"{ds} stroke-linecap="round" '
            f'marker-end="url(#{marker}-{color[1:]})"/>')


def note(x, y, w, h, lines, rot=-1.5) -> str:
    out = [f'<g transform="rotate({rot} {x + w / 2} {y + h / 2})">',
           f'<rect x="{x + 4}" y="{y + 4}" width="{w}" height="{h}" fill="#00000014"/>',
           f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{POSTIT}" stroke="#C9B458" stroke-width="1.2" filter="url(#rough)"/>']
    for i, line in enumerate(lines):
        out.append(text(x + 12, y + 26 + i * 21, line, 17, INK))
    out.append("</g>")
    return "".join(out)


def build() -> str:
    colors = {INK, RED, BLUE, GREEN, VIOLET, ORANGE, MUTED}
    markers = "".join(
        f'<marker id="arrow-{c[1:]}" viewBox="0 0 12 12" refX="10" refY="6" markerWidth="11" markerHeight="11" '
        f'orient="auto-start-reverse"><path d="M1,1 L11,6 L1,11" fill="none" stroke="{c}" stroke-width="1.8" '
        f'stroke-linecap="round" stroke-linejoin="round"/></marker>' for c in colors)
    s: list[str] = []
    add = s.append

    # Title
    add(text(40, 52, "CloudRCA-Agent · luồng hoạt động", 38, INK, weight="bold"))
    add(text(560, 52, "từ sự cố trên GKE tới báo cáo nguyên nhân gốc có bằng chứng", 22, MUTED))
    add(logo("python", 1760, 22, 34) + logo("kubernetes", 1806, 22, 34) + logo("opentelemetry", 1852, 22, 34))

    # ① GKE + fault injection
    add(frame(30, 100, 380, 470, "① GKE · depgraph-lab", BLUE))
    add(box(55, 135, 330, 92, "flagd · feature flag", ["inject.py bật cờ lỗi (vd cartFailure)", "ghi t_on / t_off vào nhãn"], stroke=RED, fill="#FFF1F0"))
    add(box(55, 262, 330, 118, "OpenTelemetry Demo", ["~15 microservice: frontend, checkout,", "payment, cart, ad, shipping…", "load-generator tạo traffic"], logos=("kubernetes", "opentelemetry")))
    add(box(55, 418, 330, 118, "OTel Collector", ["gom trace · log · metric", "+ Kubernetes events (API server)"], logos=("opentelemetry",)))
    add(arrow("M220,229 C220,240 220,248 220,258", RED))
    add(arrow("M220,382 C220,394 220,402 220,414"))

    # ② Telemetry stores
    add(frame(450, 100, 330, 470, "② Nguồn telemetry", ORANGE))
    stores = [("Jaeger", "trace / span", "jaeger"), ("OpenSearch", "log (otel-logs-*)", "opensearch"),
              ("Prometheus", "CPU · memory", "prometheus"), ("K8s events", "kubectl, chỉ đọc", "kubernetes")]
    for i, (name, sub, lg) in enumerate(stores):
        add(box(475, 132 + i * 106, 280, 84, name, [sub], logos=(lg,)))
    add(arrow("M387,470 C420,470 430,300 470,175", ORANGE))
    add(arrow("M387,476 C425,476 440,380 470,280", ORANGE))
    add(arrow("M387,482 C430,482 445,430 470,386", ORANGE))
    add(arrow("M387,488 C430,500 440,490 470,490", ORANGE))

    # ③ Snapshot + deterministic correlation
    add(frame(820, 100, 390, 470, "③ Snapshot & tương quan", GREEN))
    add(box(845, 132, 340, 100, "shared/capture.py", ["chuẩn hoá cửa sổ W + baseline B", "che nhãn đáp án · redaction secret/IP"], logos=("python",), stroke=GREEN))
    add(box(845, 262, 340, 80, "Snapshot đóng băng", ["JSON · cùng schema cho live và replay"], stroke=GREEN))
    add(box(845, 372, 340, 110, "B0 thống kê · B1 đồ thị", ["đồ thị gọi service từ span lỗi", "Σ wᵢ·chỉ số × (1 − λ·P_prop)", "không gọi LLM"], stroke=GREEN))
    add(note(860, 494, 320, 64, ["Top-5 nghi vấn + manh mối đồ thị:", "error frontier · cạnh có lỗi tăng"], rot=-1.2))
    for yy in (175, 280, 386, 490):
        add(arrow(f"M758,{yy} C800,{yy} 805,{(yy + 190) / 2} 840,190", ORANGE))
    add(arrow("M1015,234 L1015,258", GREEN))
    add(arrow("M1015,344 L1015,368", GREEN))
    add(arrow("M1015,484 L1015,500", GREEN))

    # ④ LangGraph multi-agent, Full-Routed
    add(frame(1250, 100, 620, 470, "④ Điều tra đa agent · Full-Routed", VIOLET))
    add(logo("langgraph", 1590, 86, 28))
    add(box(1275, 128, 570, 74, "Coordinator · tối đa 3 giả thuyết", ["mỗi giả thuyết: lỗi của chính một service"], logos=("googlegemini",), stroke=VIOLET, fill="#F6F2FF"))
    add(box(1275, 222, 570, 74, "Router (supervisor) · chọn bước kế tiếp", ["≤ 6 quyết định · dừng khi giả thuyết đã xác nhận"], logos=("groq",), stroke=VIOLET, fill="#F6F2FF"))
    add(box(1275, 324, 275, 92, "Trace agent", ["find_traces, get_trace,", "get_neighbors"], logos=("groq",), stroke=VIOLET))
    add(box(1570, 324, 275, 92, "Logs / context agent", ["log template, metric", "CPU/RAM, k8s events"], logos=("nvidia", "openrouter"), stroke=VIOLET))
    add(box(1275, 440, 275, 90, "Synthesizer", ["viết báo cáo · 1 lượt sửa"], logos=("nvidia", "openrouter"), stroke=VIOLET))
    add(box(1570, 440, 275, 90, "Validator tất định", ["citation · W · metric > B", "lan truyền khớp cạnh gọi"], stroke=RED, fill="#FFF1F0"))
    add(arrow("M1560,204 L1560,218", VIOLET))
    add(arrow("M1400,298 L1400,320", VIOLET))
    add(arrow("M1440,320 L1440,302", VIOLET, dash="4 4"))
    add(arrow("M1690,298 L1690,320", VIOLET))
    add(arrow("M1730,320 L1730,302", VIOLET, dash="4 4"))
    add(text(1560, 316, "trace · logs", 15, VIOLET, "middle", italic=True))
    add(arrow("M1273,262 C1252,300 1252,470 1271,480", VIOLET))
    add(text(1262, 556, "đã xác nhận / hết ngân sách → tổng hợp", 15, VIOLET, italic=True))
    add(arrow("M1552,483 L1566,483", RED))
    add(arrow("M1848,250 C1866,225 1866,185 1849,168", VIOLET, dash="4 4"))
    add(text(1826, 217, "↺ replan ≤1", 15, VIOLET, "end", italic=True))
    add(text(1580, 556, "không đứng vững → Top-5 của B1", 15, RED, italic=True))
    add(arrow("M1135,525 C1200,525 1220,170 1270,165", GREEN))

    # ⑤ Application
    add(frame(30, 640, 1180, 520, "⑤ Ứng dụng · FastAPI + PostgreSQL + worker", BLUE))
    add(box(60, 690, 300, 132, "Next.js UI", ["chọn ca thực nghiệm thật,", "GKE live hoặc replay;", "đáp án hiện sau kết luận"], logos=("nextdotjs",), stroke=BLUE, fill="#F1F6FF"))
    add(box(450, 690, 300, 132, "FastAPI", ["phiên đăng nhập HttpOnly", "/api/incidents …/report", "/api/evidence/{id}"], logos=("fastapi",), stroke=BLUE))
    add(box(840, 690, 340, 132, "PostgreSQL", ["hàng đợi investigation", "FOR UPDATE SKIP LOCKED", "llm_call: hash request, usage"], logos=("postgresql",), stroke=BLUE))
    add(box(840, 900, 340, 118, "Worker", ["advisory lock: 1 worker chạy", "capture_live → B1 → LangGraph", "5 phút · 12 lượt LLM · 30 tool"], logos=("python",), stroke=BLUE))
    add(box(450, 900, 300, 118, "Báo cáo + evidence", ["root_cause, propagation,", "alternatives, gaps", "mỗi phát biểu có evidence ID"], stroke=BLUE, fill="#F1F6FF"))
    add(note(60, 920, 300, 98, ["Replay cassette: phát lại", "lượt LLM đã ghi, 0 token mới,", "cùng snapshot"], rot=1.2))

    # ⑥ Evaluation
    add(frame(1250, 640, 620, 520, "⑥ Đánh giá thực nghiệm", RED))
    add(box(1275, 690, 570, 112, "eval/run.py · B0 / B1 / B2 / Full-Routed", ["snapshot đóng băng + nhãn tách riêng (datasets/labels)", "B2 = 1 lượt LLM trên bản tóm tắt · Full-Routed = ④"], logos=("python",), stroke=RED, fill="#FFF1F0"))
    add(box(1275, 832, 275, 112, "Chỉ số", ["AC@1 · AC@3 · Avg@5", "citation · removed", "AC@1 self · loại lỗi"], stroke=RED))
    add(box(1570, 832, 275, 112, "datasets/results", ["results.json · .csv", "summary.md"], stroke=RED))
    add(box(1275, 975, 570, 82, "Trang /results trên UI", ["đọc CLOUDRCA_RESULTS_PATH, so sánh cấu hình"], logos=("nextdotjs",), stroke=RED))
    add(arrow("M1552,888 L1566,888", RED))
    add(arrow("M1707,946 L1707,971", RED))
    add(arrow("M1410,804 L1410,828", RED))
    add(text(1275, 1090, "export.py chụp snapshot mỗi ca sau khi inject.py bật cờ;", 17, MUTED))
    add(text(1275, 1113, "test chỉ chạy một lần, không chỉnh prompt theo kết quả test", 17, MUTED))

    # Deploy strip
    add(sketch_rect(60, 1062, 1120, 70, MUTED, "#FAFAF7", r=10, width=1.6, dash="5 5"))
    add(logo("docker", 78, 1081, 30) + logo("helm", 116, 1081, 30) + logo("kubernetes", 154, 1081, 30))
    add(text(196, 1093, "Triển khai: Dockerfile api/worker + web, Helm chart ns cloudrca-app", 18, INK))
    add(text(196, 1117, "worker có Role chỉ đọc trong depgraph-lab · LLM key từ Secret ngoài Git", 16, MUTED))

    # ── Numbered request flow D1…D9
    flow = [
        arrow("M362,745 L446,745", BLUE), badge(404, 772, "(D1)|tạo điều tra", BLUE),
        arrow("M752,745 L836,745", BLUE), badge(794, 772, "(D2)|xếp hàng", BLUE),
        arrow("M1010,824 L1010,896", BLUE), badge(1022, 856, "(D3) worker nhận việc", BLUE, "start"),
        # worker -> capture (live) : long arrow up the middle
        arrow("M1182,940 C1225,900 1228,610 1195,236", ORANGE, width=2.6), badge(1222, 760, "(D4) gọi|capture_live", ORANGE),
        badge(800, 590, "(D5) đọc telemetry chỉ đọc", ORANGE),
        badge(1028, 356, "(D6) B0/B1 xếp hạng", GREEN, "start"),
        badge(1160, 598, "(D7) Top-5", GREEN),
        badge(1700, 116, "(D8) vòng agent", VIOLET, "start"),
        arrow("M838,960 L754,960", BLUE), badge(796, 990, "(D9)|lưu", BLUE),
        arrow("M450,935 C400,880 300,860 260,826", BLUE), badge(380, 872, "(D10) đọc báo cáo", BLUE),
    ]
    s.extend(flow)

    # Experiment path E1…E3 (dashed red)
    s.extend([
        badge(234, 248, "(E1) inject.py bật cờ lỗi", RED, "start"),
        arrow("M1187,300 C1236,330 1236,620 1272,700", RED, dash="7 6"), badge(1236, 612, "(E2)|export", RED),
    ])

    # Legend
    lx, ly = 40, 1185
    add(text(lx, ly, "D1 tạo điều tra · D2 xếp hàng · D3 worker nhận việc · D4 worker gọi capture · D5 đọc telemetry chỉ đọc, che nhãn · "
             "D6 B0/B1 xếp hạng · D7 Top-5 + manh mối đồ thị · D8 router điều phối agent, validator kiểm · D9 lưu báo cáo · D10 UI đọc báo cáo/evidence · "
             "E1 gây lỗi bằng cờ flagd · E2 snapshot → đánh giá", 15, MUTED))

    body = "".join(s)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img"
 aria-label="CloudRCA-Agent: luồng từ OTel Demo trên GKE qua thu thập telemetry, tương quan B1 và manh mối đồ thị, router điều phối các agent LangGraph, validator, tới báo cáo và đánh giá">
<defs>
<style>text{{font-family:"Patrick Hand","Segoe Print","Comic Sans MS",cursive;}}</style>
<filter id="rough" x="-5%" y="-5%" width="110%" height="110%"><feTurbulence type="fractalNoise" baseFrequency="0.03" numOctaves="2" seed="3"/><feDisplacementMap in="SourceGraphic" scale="3.2"/></filter>
<filter id="rough2" x="-5%" y="-5%" width="110%" height="110%"><feTurbulence type="fractalNoise" baseFrequency="0.05" numOctaves="1" seed="8"/><feDisplacementMap in="SourceGraphic" scale="2.2"/></filter>
<pattern id="dots" width="22" height="22" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1" fill="#E7E1D4"/></pattern>
{markers}
</defs>
<rect width="{W}" height="{H}" fill="{PAPER}"/>
{body}
</svg>
'''


if __name__ == "__main__":
    (HERE / "architecture.svg").write_text(build(), encoding="utf-8")
    print("wrote", HERE / "architecture.svg")
