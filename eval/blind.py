"""Blind hand-scoring of B2 and Full-Routed reports (rubric: docs/experiment-runbook.md, section 3).

    .\\.venv\\Scripts\\python.exe -B -m eval.blind export   # writes the sheet and the separate key
    .\\.venv\\Scripts\\python.exe -B -m eval.blind import   # reads the filled score CSV into manual_scores.json

The sheet (docs/cham-tay/) shows each report under a random code (R01, R02, ...) in random order, with only the
fields both configurations share, so the rater cannot tell which configuration wrote it. The code -> (case,
config) key is written to .local/blind-key.json, which Git ignores; open it only after scoring.
"""

import argparse
import csv
import json
import random
from pathlib import Path

from eval.cases import CASES
from eval.run import ROOT

REPO = ROOT.parent
SHEET_DIR = REPO / "docs" / "cham-tay"
SHEET, SCORES = SHEET_DIR / "phieu-cham-mu.md", SHEET_DIR / "diem.csv"
KEY = REPO / ".local" / "blind-key.json"
CONFIGS = ("B2", "Full-Routed")


def system_gap(text: str) -> bool:
    """Gap lines written by the pipeline (machine codes, validator and stop notes) rather than by the model; they
    differ between configurations, so the sheet leaves them out."""
    value = str(text).strip()
    lowered = value.lower()
    return (" " not in value or "removed" in lowered or "fewer than two telemetry source types" in lowered
            or lowered.startswith("router_"))


def _claim(item) -> str:
    if not isinstance(item, dict):
        return str(item)
    ids = ", ".join(f"`{eid}`" for eid in item.get("evidence_ids") or [])
    return f"{item.get('text') or ''}" + (f" (bằng chứng: {ids})" if ids else "")


def render(code: str, case: str, report: dict) -> str:
    spec, root = CASES[case], report.get("root_cause") or {}
    lines = [f"## {code}", "",
             f"**Ca:** {case}. **Triệu chứng người dùng báo:** {spec.description}",
             f"**Đáp án (chỉ phía chấm):** service gốc `{spec.root_service}`; cơ chế: {spec.mechanism}.", "",
             "**Báo cáo:**", "",
             f"- Tóm tắt: {_claim(report.get('summary'))}"]
    if root:
        lines += [f"- Nguyên nhân gốc: service `{root.get('service')}`; cơ chế: {root.get('mechanism') or '-'}; "
                  f"độ tin cậy: {root.get('confidence') or '-'}",
                  f"  - Mô tả: {_claim(root)}"]
    else:
        lines.append("- Nguyên nhân gốc: *(không kết luận)*")
    for title, key in (("Lan truyền", "propagation"), ("Giả thuyết thay thế", "alternatives")):
        items = report.get(key) or []
        lines.append(f"- {title}: " + ("không có" if not items else ""))
        lines += [f"  - {_claim(item)}" for item in items]
    for title, key in (("Khoảng trống dữ liệu", "gaps"), ("Bước tiếp theo", "next_steps")):
        items = [item for item in report.get(key) or [] if key != "gaps" or not system_gap(item)]
        lines.append(f"- {title}: " + ("không có" if not items else ""))
        lines += [f"  - {item}" for item in items]
    lines += ["", f"**Điểm {code}:** ___ (0 / 1 / 2)   **Lý do:** ________________________", ""]
    return "\n".join(lines)


def export(seed: int | None = None) -> list[str]:
    items = [(case, config) for case in CASES for config in CONFIGS
             if (ROOT / "runs" / case / f"{config}-report.json").exists()]
    rng = random.Random(seed if seed is not None else random.SystemRandom().randrange(2**32))
    rng.shuffle(items)
    key = {f"R{i:02d}": {"case": case, "config": config} for i, (case, config) in enumerate(items, 1)}
    SHEET_DIR.mkdir(parents=True, exist_ok=True)
    KEY.parent.mkdir(parents=True, exist_ok=True)
    header = ["# Phiếu chấm tay mù: cơ chế nguyên nhân gốc", "",
              f"{len(key)} báo cáo, mã ngẫu nhiên, đã che tên cấu hình. Chấm theo thang ở "
              "`docs/experiment-runbook.md` mục 3:", "",
              "- **2 — đúng:** đúng service gốc **và** nêu đúng loại cơ chế **và** ít nhất một bằng chứng thể hiện "
              "cơ chế đó;",
              "- **1 — đúng một phần:** đúng service nhưng cơ chế mơ hồ/sai một nửa; hoặc sai service nhưng cơ chế "
              "đúng có nêu ở tóm tắt/giả thuyết thay thế kèm bằng chứng;",
              "- **0 — sai:** sai hoặc không có service gốc, và cơ chế đúng không xuất hiện.", "",
              "Ghi điểm vào `docs/cham-tay/diem.csv` (cột `diem` = 0/1/2, cột `ly_do` = một dòng). "
              "**Đừng mở `.local/blind-key.json` trước khi chấm xong.**", ""]
    body = [render(code, item["case"], json.loads((ROOT / "runs" / item["case"] / f"{item['config']}-report.json")
                                                  .read_text(encoding="utf-8")))
            for code, item in key.items()]
    SHEET.write_text("\n".join(header + body), encoding="utf-8")
    with SCORES.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["ma", "diem", "ly_do"])
        writer.writerows([code, "", ""] for code in key)
    KEY.write_text(json.dumps(key, indent=2) + "\n", encoding="utf-8")
    return list(key)


def import_scores() -> dict:
    key = json.loads(KEY.read_text(encoding="utf-8"))
    path = ROOT / "results" / "manual_scores.json"
    scores = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    with SCORES.open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            value = (row.get("diem") or "").strip()
            if value not in {"0", "1", "2"}:
                raise SystemExit(f"{row.get('ma')}: điểm phải là 0, 1 hoặc 2 (đang là {value!r})")
            item = key[row["ma"]]
            entry = scores.setdefault(item["case"], {})
            entry.pop("Full", None)  # older key name, replaced by the blind score
            entry[item["config"]] = int(value)
    path.write_text(json.dumps(scores, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return scores


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=("export", "import"))
    args = parser.parse_args()
    if args.action == "export":
        codes = export()
        print(f"{len(codes)} báo cáo -> {SHEET}; điền {SCORES}; khoá: {KEY}")
    else:
        print(json.dumps(import_scores(), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
