"""Run the baselines, Full-Routed (main method) and its ablations on frozen case snapshots; write datasets/results/.

    .\\.venv\\Scripts\\python.exe -B -m eval.run --split dev                 # all 8 configs, 1 run each
    .\\.venv\\Scripts\\python.exe -B -m eval.run --split dev --runs 3        # LLM configs 3 times: mean ± SD
    .\\.venv\\Scripts\\python.exe -B -m eval.run --summarize-only
    .\\.venv\\Scripts\\python.exe -B -m eval.run --rescore    # report-quality columns from saved runs, no LLM

No PostgreSQL. LLM calls of every LLM config are saved under datasets/runs/<case>/.
The truth (root service) comes from eval.cases and is only used for scoring.
"""

import argparse
import csv
import json
import os
import time
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, stdev

from backend.analysis import analyze_input
from backend.schemas import SnapshotAnalysisInput
from eval.cases import CASES
from eval.metrics import (ac_at_k, accuracy_per_1k_tokens, avg_at_k, citation_validity, claims_removed_rate,
                          hit_rank, propagation_validity, rank_full, root_source_types)

ROOT = Path(__file__).parents[1] / "datasets"
CONFIGS = ("B0", "B1", "B2", "Single-Agent", "Full", "Full-Routed-NoGraph", "Full-Routed-NoValidator", "Full-Routed")
# Full-Routed is the main method: an LLM router picks each step, with call-graph leads and the validator.
# Ablations, same snapshot, model, tools and budget (backend.agents.investigate):
#   Full                     the same agents in a fixed order: what the router adds
#   Full-Routed-NoGraph      no error_frontier / growing_links / get_neighbors for the agents: what graph leads add
#   Full-Routed-NoValidator  draft kept after a schema check only (RQ4): what the citation check in code removes
#   Single-Agent             one LLM role plans, checks and reports (RQ3): several roles vs one
AGENT_CONFIGS = {"Full": {"routed": False}, "Full-Routed": {"routed": True},
                 "Full-Routed-NoGraph": {"routed": True, "graph_leads": False},
                 "Full-Routed-NoValidator": {"routed": True, "validate": False},
                 "Single-Agent": {"single": True}}
EVAL_SESSION_SECONDS = 900


def _usage_tokens(calls: list[dict]) -> int:
    return sum((call.get("usage") or {}).get("total_tokens", 0) for call in calls)


def _first_draft(calls: list[dict], role: str) -> dict | None:
    for call in calls:
        if call["role"] == role and call.get("message"):
            try:
                value = json.loads(call["message"].get("content") or "")
            except (TypeError, ValueError):
                if role == "single":
                    continue
                return None
            if role == "single":  # the single agent's first {"action":"report"} turn carries its draft
                if isinstance(value, dict) and value.get("action") == "report" and isinstance(value.get("report"), dict):
                    return value["report"]
                continue
            return value if isinstance(value, dict) else None
    return None


def _draft_role(config: str) -> str:
    return "b2" if config == "B2" else "single" if config == "Single-Agent" else "synthesizer"


def _llm(settings, calls_log: list[dict]):
    from backend.llm import Budget, ModelCalls

    def save(role, digest, message, usage, error, provider, model):
        calls_log.append({"role": role, "request_hash": digest, "message": message, "usage": usage,
                          "error_code": error, "provider": provider, "model": model})
    # Experiments run offline on frozen snapshots and wait out Groq's per-minute token window, so they
    # get 900 s per session instead of the app's 300 s (CLOUDRCA_SESSION_SECONDS still overrides).
    budget = Budget(limit_s=float(os.environ.get("CLOUDRCA_SESSION_SECONDS") or EVAL_SESSION_SECONDS))
    return budget, ModelCalls(settings, budget, nullcontext, save)


def _run_suffix(run: int) -> str:
    """Saved-run file names: run 1 keeps the old name (<config>-calls.json), later runs add -run<N>."""
    return "" if run == 1 else f"-run{run}"


def run_case(case: str, configs: list[str], *, settings, root: Path = ROOT, runs: int = 1) -> dict:
    """B0/B1 are deterministic and run once; every LLM config runs `runs` times on the same frozen snapshot
    (rows carry run=1..N) to measure how much the LLM's answer varies between calls."""
    spec = CASES[case]
    folder = root / "snapshots" / case
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if not manifest.get("valid"):
        return {"rows": [], "warnings": [f"{case}: skipped, invalid capture {manifest.get('invalid_reasons')}"]}
    payload = SnapshotAnalysisInput.model_validate(json.loads((folder / "request.json").read_text(encoding="utf-8")))
    started = time.monotonic()
    correlation = analyze_input(payload)
    b1_seconds = time.monotonic() - started
    registry = correlation["evidence"]
    rows = []

    run = 1

    def row(config, ranking, *, seconds, calls=(), validity=None, partial=False, fallback=False, quality=None):
        rows.append({"case": case, "split": spec.split, "difficulty": spec.difficulty, "config": config, "run": run,
                     "truth": spec.root_service, "ranking": ranking[:5], "hit_rank": hit_rank(ranking[:5], spec.root_service),
                     "citation_validity": validity, "llm_calls": len(calls), "total_tokens": _usage_tokens(list(calls)),
                     "seconds": round(seconds, 3), "partial": bool(partial), "full_fallback": fallback,
                     # demo_mixed only: role calls answered by Groq after their provider failed (D-03, 08/12).
                     "llm_fallbacks": sum(1 for call in calls if (call.get("usage") or {}).get("fallback_from")
                                          and not call.get("error_code")),
                     # Provider:model of every answered call, so each row states which model produced it.
                     "models": sorted({f"{call.get('provider')}:{call.get('model')}" for call in calls
                                       if call.get("message") and not call.get("error_code")}),
                     **(quality or {})})

    plan = [(config, 1) for config in configs if config in {"B0", "B1"}]
    plan += [(config, i) for config in configs if config not in {"B0", "B1"} for i in range(1, runs + 1)]
    for config, run in plan:
        if config == "B0":
            row("B0", [item["service"] for item in correlation["statistics"]["b0"]["ranking"]], seconds=b1_seconds)
        elif config == "B1":
            row("B1", [item["service"] for item in correlation["b1"]["ranking"]], seconds=b1_seconds,
                partial=correlation["b1"]["status"] != "complete")
        elif config == "B2":
            from eval.b2 import run_b2
            log: list[dict] = []
            _, calls = _llm(settings, log)
            started = time.monotonic()
            report, ranked, draft = run_b2(payload, correlation, calls)
            row("B2", ranked, seconds=b1_seconds + time.monotonic() - started, calls=log,
                validity=citation_validity(draft, registry) if draft else None,
                partial=report is None or report["root_cause"] is None or report.get("claims_removed"),
                quality=report_quality(draft, report, correlation))
            _save_calls(root, case, "B2", log, report, run)
        elif config in AGENT_CONFIGS:
            from backend.agents import SnapshotTools, investigate
            log = []
            budget, calls = _llm(settings, log)
            tools = SnapshotTools(correlation, payload, budget, nullcontext, lambda *args: None)
            started = time.monotonic()
            report = investigate(payload, correlation, calls, tools, lambda *args: None, **AGENT_CONFIGS[config])
            ranking, fallback = rank_full(report, correlation["b1"]["ranking"])
            draft = _first_draft(log, _draft_role(config))
            row(config, ranking, seconds=b1_seconds + time.monotonic() - started, calls=log,
                validity=citation_validity(draft, registry) if draft else None,
                partial=report["root_cause"] is None or report.get("incomplete_reason")
                or report["validation"].get("claims_removed"), fallback=fallback,
                quality=report_quality(draft, report, correlation))
            _save_calls(root, case, config, log, report, run)
        else:
            raise ValueError(f"Unknown config {config}")
    return {"rows": rows, "warnings": []}


def report_quality(draft, report, correlation) -> dict:
    """Report-quality columns (Ý 3) from the first draft and the final report; no LLM call."""
    registry = correlation["evidence"]
    services = {row["service"] for row in correlation["b1"]["services"]}
    edges = correlation.get("graph", {}).get("edges", [])
    return {"claims_removed_rate": claims_removed_rate(draft, registry, services, edges),
            # RQ4: share of the final report's claims the validator would still remove (0 when it ran; the
            # NoValidator ablation shows how many unsupported claims would reach the reader).
            "unsupported_final_rate": claims_removed_rate(_report_fields(report), registry, services, edges),
            "root_source_types": root_source_types(report, registry) if report is not None else None,
            "propagation_validity": propagation_validity(draft, registry, edges)}


def _report_fields(report) -> dict | None:
    """The schema part of a saved report (drops validation/budget/investigation added after validation)."""
    keys = ("summary", "root_cause", "propagation", "alternatives", "gaps", "next_steps")
    return {key: report[key] for key in keys if key in report} if isinstance(report, dict) else None


def rescore(rows: list[dict], root: Path = ROOT) -> list[dict]:
    """Recompute citation and report-quality columns for saved B2/Full runs (datasets/runs/<case>/) without
    calling the LLM. Rows whose case has no snapshot or no saved run are kept as they are."""
    cache, out = {}, []
    for r in rows:
        folder, runs = root / "snapshots" / r["case"], root / "runs" / r["case"]
        suffix = _run_suffix(r.get("run", 1))
        calls_path, report_path = runs / f"{r['config']}{suffix}-calls.json", runs / f"{r['config']}{suffix}-report.json"
        if r["config"] not in {"B2", *AGENT_CONFIGS} or not (folder / "request.json").exists() or not calls_path.exists():
            out.append(r)
            continue
        if r["case"] not in cache:
            payload = SnapshotAnalysisInput.model_validate(json.loads((folder / "request.json").read_text(encoding="utf-8")))
            cache[r["case"]] = analyze_input(payload)
        correlation = cache[r["case"]]
        log = json.loads(calls_path.read_text(encoding="utf-8"))
        report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else None
        draft = _first_draft(log, _draft_role(r["config"]))
        out.append({**r, "citation_validity": citation_validity(draft, correlation["evidence"]) if draft else None,
                    **report_quality(draft, report, correlation)})
    return out


def _save_calls(root: Path, case: str, config: str, log: list[dict], report, run: int = 1) -> None:
    out = root / "runs" / case
    out.mkdir(parents=True, exist_ok=True)
    suffix = _run_suffix(run)
    (out / f"{config}{suffix}-calls.json").write_text(json.dumps(log, indent=1, ensure_ascii=False), encoding="utf-8")
    (out / f"{config}{suffix}-report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")


def _aggregate(rows: list[dict], manual_scores: dict) -> dict:
    rankings, truths = [r["ranking"] for r in rows], [r["truth"] for r in rows]
    validity = [r["citation_validity"] for r in rows if r["citation_validity"] is not None]
    # Manual mechanism scores (0 wrong, 1 partly, 2 right; rubric in docs/experiment-runbook.md):
    # {"case": {"B2": 2, "Full": 1}}, or a bare number for Full only (older files).
    def score(r):
        value = manual_scores.get(r["case"])
        return value.get(r["config"]) if isinstance(value, dict) else value if r["config"] == "Full" else None
    mechanism = [score(r) for r in rows if score(r) is not None]

    def average(key):
        values = [r[key] for r in rows if r.get(key) is not None]
        return round(mean(values), 4) if values else None
    ac1, tokens = ac_at_k(rankings, truths, 1), mean(r["total_tokens"] for r in rows)
    per_1k = accuracy_per_1k_tokens(ac1, tokens)
    return {"n": len(rows), "AC@1": ac_at_k(rankings, truths, 1), "AC@3": ac_at_k(rankings, truths, 3),
            "Avg@5": round(avg_at_k(rankings, truths, 5), 4),
            "citation_validity": round(mean(validity), 4) if validity else None,
            "mean_tokens": round(mean(r["total_tokens"] for r in rows), 1),
            "mean_seconds": round(mean(r["seconds"] for r in rows), 2),
            "partial_rate": sum(bool(r["partial"]) for r in rows) / len(rows),
            "mechanism_score": round(mean(mechanism), 2) if mechanism else None,
            "claims_removed_rate": average("claims_removed_rate"), "unsupported_final_rate": average("unsupported_final_rate"),
            "root_source_types": average("root_source_types"),
            "propagation_validity": average("propagation_validity"),
            "AC@1_per_1k_tokens": None if per_1k is None else round(per_1k, 4),
            # Agent configs: rows whose ranking came from their own root cause vs. B1's order (root null).
            **_self_vs_fallback(rows), **_run_spread(rows)}


def _run_spread(rows: list[dict]) -> dict:
    """Repeated runs: AC@1/AC@3/Avg@5 computed per run (over the cases), then their mean ± sample SD across runs.
    Rows without a run field (older results) count as run 1."""
    by_run: dict[int, list] = {}
    for r in rows:
        by_run.setdefault(r.get("run", 1), []).append(r)
    out = {"runs": len(by_run), "n_cases": len({r["case"] for r in rows})}
    for key, metric in (("AC@1", lambda rk, t: ac_at_k(rk, t, 1)), ("AC@3", lambda rk, t: ac_at_k(rk, t, 3)),
                        ("Avg@5", lambda rk, t: avg_at_k(rk, t, 5))):
        values = [metric([r["ranking"] for r in g], [r["truth"] for r in g]) for g in by_run.values()]
        out[f"{key}_sd"] = round(stdev(values), 4) if len(values) > 1 else None
    return out


def _self_vs_fallback(rows: list[dict]) -> dict:
    if not rows or not all(r["config"] in AGENT_CONFIGS for r in rows):
        return {"fallback_rate": None, "AC@1_self": None, "n_self": None}
    own = [r for r in rows if not r.get("full_fallback")]
    return {"fallback_rate": round(sum(bool(r.get("full_fallback")) for r in rows) / len(rows), 4),
            "AC@1_self": ac_at_k([r["ranking"] for r in own], [r["truth"] for r in own], 1) if own else None,
            "n_self": len(own)}


def summarize(rows: list[dict], manual_scores: dict) -> dict:
    """Aggregates use only current rows; rows marked stale (run by an older pipeline) are listed, not counted."""
    stale = [{key: r.get(key) for key in ("case", "config", "split", "stale")} for r in rows if r.get("stale")]
    rows = [r for r in rows if not r.get("stale")]
    order = {name: index for index, name in enumerate(CONFIGS)}
    groups: dict[tuple, list] = {}
    for r in rows:
        groups.setdefault((r["config"], r["split"]), []).append(r)
    by_split = [{"config": c, "split": s, **_aggregate(g, manual_scores)}
                for (c, s), g in sorted(groups.items(), key=lambda kv: (kv[0][1], order.get(kv[0][0], 9)))]
    groups = {}
    for r in rows:
        if r["split"] == "test":
            groups.setdefault((r["config"], r["difficulty"]), []).append(r)
    by_difficulty = [{"config": c, "difficulty": d, **_aggregate(g, manual_scores)}
                     for (c, d), g in sorted(groups.items(), key=lambda kv: (kv[0][1], order.get(kv[0][0], 9)))]
    cases = {r["case"] for r in rows}
    dev, test = (len({r["case"] for r in rows if r["split"] == split}) for split in ("dev", "test"))
    most = max((r.get("run", 1) for r in rows), default=1)
    repeat = ("mỗi ca chạy 1 lần" if most == 1 else
              f"cấu hình có LLM chạy tới {most} lần trên cùng snapshot, AC@k ghi trung bình ± độ lệch chuẩn giữa các lần chạy; "
              "B0/B1 tất định nên chạy 1 lần")
    return {"by_config_split": by_split, "by_config_difficulty": by_difficulty, "stale": stale,
            "note": f"{len(cases)} ca có kết quả hiện hành ({dev} dev, {test} test; danh mục có {len(CASES)} ca), "
                    f"{repeat}; kết quả chỉ mang tính chỉ báo, không kiểm định thống kê."}


def _markdown(summary: dict) -> str:
    lines = ["# Kết quả thực nghiệm A", "", summary["note"], "",
             "Cột: AC@k = tỉ lệ ca có đáp án trong Top-k; Avg@5 = trung bình AC@1..5; Citation = tỉ lệ evidence ID hợp lệ "
             "trong bản nháp; Partial = tỉ lệ báo cáo chưa đủ bằng chứng để kết luận; Removed = tỉ lệ phát biểu của bản nháp bị validator gỡ; Unsupported = tỉ lệ phát biểu trong báo cáo cuối mà validator sẽ gỡ (≈ 0 khi validator bật; NoValidator cho thấy bao nhiêu phát biểu không có căn cứ tới tay người đọc); "
             "Root types = số loại dữ liệu dẫn cho nguyên nhân gốc; Propagation = tỉ lệ bước lan truyền khớp cạnh gọi; "
             "Fallback B1 = tỉ lệ ca agent không tự kết luận nên dùng Top-5 của B1; AC@1 self (n) = AC@1 trên các ca agent tự kết luận.", "",
             "n = số dòng (ca × lần chạy); Lần = số lần chạy.", "",
             "| Cấu hình | Tập | n | Lần | AC@1 | AC@3 | Avg@5 | Citation | Token | Giây | Partial | Cơ chế "
             "| Removed | Unsupported | Root types | Propagation | AC@1/1K tok | Fallback B1 | AC@1 self (n) |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]

    def cell(value):
        return "-" if value is None else f"{value:.2f}" if isinstance(value, float) else str(value)

    def spread(item, key):
        sd = item.get(f"{key}_sd")
        return f"{item[key]:.2f}" if sd is None else f"{item[key]:.2f} ± {sd:.2f}"
    for item in summary["by_config_split"]:
        lines.append("| {config} | {split} | {n} | {nruns} | {a1} | {a3} | {a5} | {cv} | {mean_tokens} | "
                     "{mean_seconds} | {partial_rate:.2f} | {ms} | {rm} | {uf} | {rt} | {pv} | {apt} | {fb} | {own} |".format(
                         **item, nruns=item.get("runs", 1), a1=spread(item, "AC@1"), a3=spread(item, "AC@3"),
                         a5=spread(item, "Avg@5"), cv="-" if item["citation_validity"] is None else f"{item['citation_validity']:.2f}",
                         ms="-" if item["mechanism_score"] is None else item["mechanism_score"],
                         rm=cell(item.get("claims_removed_rate")), uf=cell(item.get("unsupported_final_rate")), rt=cell(item.get("root_source_types")),
                         pv=cell(item.get("propagation_validity")), apt=cell(item.get("AC@1_per_1k_tokens")),
                         fb=cell(item.get("fallback_rate")),
                         own="-" if item.get("n_self") is None else f"{cell(item.get('AC@1_self'))} ({item['n_self']})"))
    if not summary["by_config_split"]:
        lines.append("| _chưa có kết quả hiện hành_ |||||||||||||||||||")
    if summary.get("stale"):
        lines += ["", "## Kết quả cũ, không tính vào bảng trên", "",
                  "Các dòng dưới đây chạy bằng pipeline trước khi sửa (token không được ghi, báo cáo luôn partial), "
                  "nên không dùng được để so sánh. Cần chạy lại:", ""]
        for item in summary["stale"]:
            lines.append(f"- {item['case']} ({item['split']}) · {item['config']}: {item['stale']}")
    for warning in summary.get("warnings", []):
        lines.append(f"\n> {warning}")
    return "\n".join(lines) + "\n"


def write_results(rows: list[dict], warnings: list[str], root: Path = ROOT, commit: str = "unknown") -> dict:
    manual_path = root / "results" / "manual_scores.json"
    manual = json.loads(manual_path.read_text(encoding="utf-8")) if manual_path.exists() else {}
    summary = {**summarize(rows, manual), "warnings": warnings}
    out = root / "results"
    out.mkdir(parents=True, exist_ok=True)
    results = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "git_commit": commit,
               "rows": rows, "summary": summary}
    (out / "results.json").write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
    with (out / "results.csv").open("w", newline="", encoding="utf-8") as handle:
        # Older rows may lack columns added later (e.g. llm_fallbacks): use every key, first-seen order.
        writer = csv.DictWriter(handle, fieldnames=list(dict.fromkeys(key for r in rows for key in r)) or ["case"], restval="")
        writer.writeheader()
        for r in rows:
            writer.writerow({**r, "ranking": " > ".join(r["ranking"]),
                             **({"models": " ".join(r["models"])} if isinstance(r.get("models"), list) else {})})
    (out / "summary.md").write_text(_markdown(summary), encoding="utf-8")
    return results


def merge_rows(old: list[dict], new: list[dict], *, ran: set[str], skipped: set[str]) -> list[dict]:
    """Replace re-run (case, config) rows; drop every row of a case that is now skipped or invalid."""
    done = {(r["case"], r["config"]) for r in new}
    kept = [r for r in old if r["case"] not in skipped and (r["case"], r["config"]) not in done]
    return kept + new


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--split", choices=("dev", "test", "all"), default="all")
    # Default = every config: Full-Routed is the main method; Full, NoGraph, NoValidator and Single-Agent are ablations.
    parser.add_argument("--configs", default=",".join(CONFIGS))
    parser.add_argument("--runs", type=int, default=1, choices=range(1, 6), metavar="1-5",
                        help="repeat every LLM config this many times on the same snapshot (B0/B1 run once)")
    parser.add_argument("--summarize-only", action="store_true", help="recompute summary (e.g. after manual scores)")
    parser.add_argument("--mark-stale", metavar="CONFIGS", default="",
                        help="mark saved rows of these configs as stale (listed, not aggregated) until they are re-run")
    parser.add_argument("--rescore", action="store_true",
                        help="recompute citation and report-quality columns from saved runs, no LLM calls")
    args = parser.parse_args()
    from scripts.experiment.export import git_commit
    path = ROOT / "results" / "results.json"
    previous = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"rows": [], "summary": {}}
    rows, warnings = previous["rows"], []
    if args.mark_stale:
        marked = {c.strip() for c in args.mark_stale.split(",") if c.strip()}
        rows = [{**r, "stale": "chạy bằng pipeline cũ, cần chạy lại"} if r["config"] in marked else r for r in rows]
    elif args.rescore:
        rows = rescore(rows)
    elif not args.summarize_only:
        from backend.config import load_settings
        configs = [c.strip() for c in args.configs.split(",") if c.strip()]
        settings = load_settings() if {"B2", *AGENT_CONFIGS} & set(configs) else None
        for case, spec in CASES.items():
            if args.split != "all" and spec.split != args.split:
                continue
            if not (ROOT / "snapshots" / case / "manifest.json").exists():
                warnings.append(f"{case}: no snapshot exported")
                rows = merge_rows(rows, [], ran=set(), skipped={case})
                continue
            result = run_case(case, configs, settings=settings, runs=args.runs)
            warnings += result["warnings"]
            rows = merge_rows(rows, result["rows"], ran={case} if result["rows"] else set(),
                              skipped=set() if result["rows"] else {case})
            for r in result["rows"]:
                print(f"{case:24} {r['config']:11} run={r['run']} hit_rank={r['hit_rank']} top={r['ranking'][:3]}")
    results = write_results(rows, warnings, commit=git_commit())
    for warning in warnings:
        print("WARNING:", warning)
    print(_markdown(results["summary"]))


if __name__ == "__main__":
    main()
