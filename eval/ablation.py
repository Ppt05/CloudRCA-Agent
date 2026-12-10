"""Ablation "không validator": what Full-Routed would have shipped if the synthesizer's first draft went out
unchecked. Computed from the saved runs (datasets/runs/<case>/Full-Routed-calls.json and -report.json); no LLM
call, no token.

    .\\.venv\\Scripts\\python.exe -B -m eval.ablation

Per saved Full-Routed run it compares the draft (before validate_report) with the final report:
- root service and its hit rank (ranking = root first, then B1 order, as in eval.metrics.rank_full);
- citation validity (share of cited evidence IDs that exist and lie in W or B);
- share of draft claims the validator removes (these would ship unsupported without it);
- propagation validity (share of propagation steps on an observed call link with a W error span).
Writes datasets/results/ablation.json and ablation.md.
"""

import json
from pathlib import Path

from backend.analysis import analyze_input
from backend.schemas import SnapshotAnalysisInput
from eval.cases import CASES
from eval.metrics import citation_validity, hit_rank, propagation_validity, rank_full
from eval.run import ROOT, _first_draft, report_quality

CONFIG = "Full-Routed"


def _cited_ids(report: dict) -> int:
    claims = [report.get("summary"), report.get("root_cause"), *(report.get("propagation") or []),
              *(report.get("alternatives") or [])]
    return sum(len(c.get("evidence_ids") or []) for c in claims if isinstance(c, dict))


def case_row(case: str, root: Path = ROOT) -> dict | None:
    runs, folder = root / "runs" / case, root / "snapshots" / case
    calls_path, report_path = runs / f"{CONFIG}-calls.json", runs / f"{CONFIG}-report.json"
    if not (calls_path.exists() and report_path.exists() and (folder / "request.json").exists()):
        return None
    payload = SnapshotAnalysisInput.model_validate(json.loads((folder / "request.json").read_text(encoding="utf-8")))
    correlation = analyze_input(payload)
    registry, b1 = correlation["evidence"], correlation["b1"]["ranking"]
    edges = correlation.get("graph", {}).get("edges", [])
    draft = _first_draft(json.loads(calls_path.read_text(encoding="utf-8")), "synthesizer")
    final = json.loads(report_path.read_text(encoding="utf-8"))
    if not isinstance(draft, dict):
        return None
    truth = CASES[case].root_service
    draft_root = (draft.get("root_cause") or {}).get("service") if isinstance(draft.get("root_cause"), dict) else None
    final_root = (final.get("root_cause") or {}).get("service")
    draft_rank = hit_rank(rank_full({"root_cause": {"service": draft_root} if draft_root else None}, b1)[0][:5], truth)
    final_rank = hit_rank(rank_full(final, b1)[0][:5], truth)
    quality = report_quality(draft, final, correlation)
    return {"case": case, "split": CASES[case].split, "truth": truth,
            "draft_root": draft_root, "final_root": final_root,
            "draft_hit_rank": draft_rank, "final_hit_rank": final_rank,
            "draft_citation_validity": citation_validity(draft, registry),
            "final_citation_validity": citation_validity(final, registry),
            "draft_cited_ids": _cited_ids(draft), "final_cited_ids": _cited_ids(final),
            "claims_removed_rate": quality["claims_removed_rate"],
            "draft_propagation_validity": propagation_validity(draft, registry, edges),
            "final_propagation_validity": propagation_validity(final, registry, edges)}


def _mean(rows: list[dict], key: str) -> float | None:
    values = [r[key] for r in rows if r.get(key) is not None]
    return sum(values) / len(values) if values else None


def summarize(rows: list[dict]) -> dict:
    n = len(rows)
    return {"n": n,
            "AC@1_draft": sum(r["draft_hit_rank"] == 1 for r in rows) / n if n else None,
            "AC@1_final": sum(r["final_hit_rank"] == 1 for r in rows) / n if n else None,
            "root_changed": sum(r["draft_root"] != r["final_root"] for r in rows),
            "draft_no_root": sum(r["draft_root"] is None for r in rows),
            "citation_draft": _mean(rows, "draft_citation_validity"),
            "citation_final": _mean(rows, "final_citation_validity"),
            "claims_removed": _mean(rows, "claims_removed_rate"),
            "reports_with_removed_claims": sum((r["claims_removed_rate"] or 0) > 0 for r in rows),
            "propagation_draft": _mean(rows, "draft_propagation_validity"),
            "propagation_final": _mean(rows, "final_propagation_validity")}


def _cell(value) -> str:
    return "-" if value is None else f"{value:.2f}" if isinstance(value, float) else str(value)


def markdown(rows: list[dict], summary: dict) -> str:
    lines = ["# Ablation: Full-Routed không validator", "",
             "Tính từ bản nháp đầu tiên của synthesizer (trước `validate_report`) và báo cáo cuối đã lưu; "
             "không gọi LLM. \"Không validator\" = gửi thẳng bản nháp, bỏ cả bước kiểm tra lẫn bước sửa "
             "(`synthesizer_repair`) mà kiểm tra kích hoạt. Nháp không có gốc thì xếp hạng = B1, như `rank_full`. "
             "Lan truyền cuối \"-\" = validator đã gỡ hết bước lan truyền.", "",
             "| Ca | Tập | Đúng | Gốc nháp | Gốc cuối | Hạng nháp | Hạng cuối | Citation nháp | Citation cuối "
             "| Phát biểu bị gỡ | Lan truyền nháp | Lan truyền cuối |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append("| " + " | ".join(_cell(r[k]) for k in (
            "case", "split", "truth", "draft_root", "final_root", "draft_hit_rank", "final_hit_rank",
            "draft_citation_validity", "final_citation_validity", "claims_removed_rate",
            "draft_propagation_validity", "final_propagation_validity")) + " |")
    s = summary
    lines += ["", f"**Tổng ({s['n']} ca):** AC@1 nháp {_cell(s['AC@1_draft'])} / cuối {_cell(s['AC@1_final'])}; "
              f"gốc bị đổi {s['root_changed']} (nháp không có gốc: {s['draft_no_root']}, khi đó xếp hạng = B1); citation nháp {_cell(s['citation_draft'])} / cuối "
              f"{_cell(s['citation_final'])}; tỉ lệ phát biểu bị gỡ trung bình {_cell(s['claims_removed'])} "
              f"({s['reports_with_removed_claims']}/{s['n']} báo cáo có phát biểu bị gỡ); lan truyền hợp lệ nháp "
              f"{_cell(s['propagation_draft'])} / cuối {_cell(s['propagation_final'])}.", ""]
    return "\n".join(lines)


def main() -> None:
    rows = [row for case in CASES if (row := case_row(case))]
    summary = summarize(rows)
    out = ROOT / "results"
    (out / "ablation.json").write_text(json.dumps({"rows": rows, "summary": summary}, indent=2, ensure_ascii=False)
                                       + "\n", encoding="utf-8")
    (out / "ablation.md").write_text(markdown(rows, summary), encoding="utf-8")
    print(markdown(rows, summary))


if __name__ == "__main__":
    main()
