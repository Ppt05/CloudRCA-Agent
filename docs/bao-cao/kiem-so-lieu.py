"""Đối chiếu số liệu trong các bảng kết quả của Chương 5 với file kết quả.

Nguồn đúng: datasets/results/summary.md (theo cấu hình × tập) và datasets/results/results.json (để tính tập gộp
test + test2). Chạy: python -B docs/bao-cao/kiem-so-lieu.py ; in ra mọi ô lệch, thoát mã 1 nếu có lệch.
"""

import json
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHAPTER = Path(__file__).with_name("05-thuc-nghiem.md")
TABLE_SPLIT = {"5.4": "dev", "5.5": "test", "5.6": "test2", "5.8": "pooled", "5.9": "test3"}
COLUMN = {"AC@1": "AC@1", "AC@3": "AC@3", "Avg@5": "Avg@5", "Token TB/ca": "Token", "Giây TB/ca": "Giây",
          "Citation": "Citation", "Đúng loại lỗi": "Loại lỗi"}


def num(text):
    text = text.replace("*", "").strip()
    m = re.match(r"^(-?[\d.]+(?:,\d+)?)", text.replace(" ", ""))
    if not m or text in {"–", "-"}:
        return None
    raw = m.group(1)
    if "," in raw:
        return float(raw.replace(".", "").replace(",", "."))
    return float(raw.replace(".", "")) if re.fullmatch(r"\d{1,3}(\.\d{3})+", raw) else float(raw)


def truth():
    rows = {}
    lines = (ROOT / "datasets/results/summary.md").read_text(encoding="utf-8").splitlines()
    header = None
    for line in lines:
        if line.startswith("| Cấu hình"):
            header = [c.strip() for c in line.strip("|").split("|")]
            continue
        if header and line.startswith("| ") and not line.startswith("|---"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            rec = dict(zip(header, cells))
            def f(v):
                v = v.split("±")[0].strip()
                return None if v in {"-", ""} else float(v)
            rows[(rec["Cấu hình"], rec["Tập"])] = {k: f(rec[k]) for k in COLUMN.values()}
    data = json.loads((ROOT / "datasets/results/results.json").read_text(encoding="utf-8"))["rows"]
    for config in ("B0", "B1", "B2", "Full-Routed"):
        rs = [r for r in data if r["config"] == config and r["split"] in {"test", "test2"} and not r.get("stale")]
        if not rs:
            continue
        ac = lambda k: sum(1 for r in rs if r["hit_rank"] is not None and r["hit_rank"] <= k) / len(rs)
        tok = statistics.mean(r["total_tokens"] or 0 for r in rs)
        ft = [rows[(config, s)]["Loại lỗi"] for s in ("test", "test2")]
        ft = None if None in ft else (ft[0] * 2 + ft[1] * 4) / 6
        cits = [r["citation_validity"] for r in rs if r.get("citation_validity") is not None]
        rows[(config, "pooled")] = {"AC@1": ac(1), "AC@3": ac(3), "Avg@5": statistics.mean(ac(k) for k in range(1, 6)),
                                    "Token": tok, "Giây": None, "Citation": statistics.mean(cits) if cits else None,
                                    "Loại lỗi": ft}
    return rows


def tables():
    lines = CHAPTER.read_text(encoding="utf-8").splitlines()
    out = []
    for i, line in enumerate(lines):
        m = re.match(r"^: Bảng (5\.\d+):", line)
        if not m or m.group(1) not in TABLE_SPLIT:
            continue
        j = i - 1
        while j >= 0 and not lines[j].startswith("|"):
            j -= 1
        block = []
        while j >= 0 and lines[j].startswith("|"):
            block.insert(0, lines[j]); j -= 1
        header = [c.strip() for c in block[0].strip("|").split("|")]
        for row in block[2:]:
            cells = [c.strip() for c in row.strip("|").split("|")]
            out.append((m.group(1), TABLE_SPLIT[m.group(1)], dict(zip(header, cells))))
    return out


def main():
    ref = truth()
    problems = checked = 0
    for table, split, rec in tables():
        config = rec["Cấu hình"].split(" (")[0].replace("*", "")
        key = (config, split)
        if key not in ref:
            print(f"Bảng {table}: không có số liệu nguồn cho {key}"); problems += 1; continue
        for col, name in COLUMN.items():
            if col not in rec:
                continue
            got, want = num(rec[col]), ref[key][name]
            if got is None and want is None:
                continue
            checked += 1
            tol = 0.5 if name == "Token" else (1.0 if name == "Giây" else 0.006)
            if got is None or want is None or abs(got - want) > tol:
                problems += 1
                print(f"LỆCH Bảng {table} [{split}] {config} {col}: báo cáo={rec[col]!r} nguồn={want}")
    print(f"Đã kiểm {checked} ô, {problems} chỗ lệch")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
