"""Ranking and citation metrics for experiment A (AC@k as in RCAEval)."""


def hit_rank(ranking: list[str], truth: str) -> int | None:
    return ranking.index(truth) + 1 if truth in ranking else None


def ac_at_k(rankings: list[list[str]], truths: list[str], k: int) -> float:
    if not truths:
        return 0.0
    return sum(truth in ranking[:k] for ranking, truth in zip(rankings, truths)) / len(truths)


def avg_at_k(rankings: list[list[str]], truths: list[str], k: int = 5) -> float:
    return sum(ac_at_k(rankings, truths, j) for j in range(1, k + 1)) / k


def _cited(report: dict) -> list[str]:
    claims = [report.get("summary"), report.get("root_cause"), *(report.get("propagation") or []),
              *(report.get("alternatives") or [])]
    return [eid for claim in claims if isinstance(claim, dict) for eid in claim.get("evidence_ids") or []]


def citation_validity(report: dict, registry: dict) -> float | None:
    """Share of cited IDs that exist in the snapshot registry and lie in W or B (templates count)."""
    ids = _cited(report)
    if not ids:
        return None
    def valid(eid):
        record = registry.get(eid)
        return record is not None and (record.get("scope") in {"W", "B"} or record.get("source") == "drain3_template")
    return sum(valid(eid) for eid in ids) / len(ids)


def rank_full(report: dict, b1_ranking: list[dict]) -> tuple[list[str], bool]:
    """Full ranks its root cause first, then B1's order; without a root cause it falls back to B1."""
    base = [item["service"] for item in b1_ranking]
    root = (report.get("root_cause") or {}).get("service")
    if not root:
        return base, True
    return list(dict.fromkeys([root, *base])), False


# Report-quality metrics (Ý 3). Defined before the test split is run; see docs/experiment-runbook.md.
_CLAIM_SECTIONS = ("propagation", "alternatives")


def _claim_count(report: dict) -> int:
    return int(bool(report.get("root_cause"))) + sum(len(report.get(section) or []) for section in _CLAIM_SECTIONS)


def claims_removed_rate(draft: dict | None, registry: dict, services: set, edges: list) -> float | None:
    """Share of the first draft's root-cause, propagation and alternative claims that validate_report removes
    (citations, W evidence, propagation path). None without a draft or without claims."""
    from pydantic import ValidationError

    from backend.agents import validate_report
    if not isinstance(draft, dict):
        return None
    draft = {key: value for key, value in draft.items() if key != "ranked_services"}
    try:
        checked, _ = validate_report(draft, registry, services, edges)
    except (ValidationError, TypeError, KeyError):
        return None
    total = _claim_count(draft)
    return None if total == 0 else (total - _claim_count(checked)) / total


def root_source_types(report: dict | None, registry: dict) -> int:
    """Telemetry source types cited by the final root cause (template lineage counted); 0 without one."""
    from backend.agents import _source_types
    root = (report or {}).get("root_cause")
    if not root:
        return 0
    types = set()
    for eid in root.get("evidence_ids") or []:
        if eid in registry:
            types |= _source_types(eid, registry)
    return len(types)


def propagation_validity(draft: dict | None, registry: dict, edges: list) -> float | None:
    """Share of the first draft's propagation claims that follow an observed call link and cite a W error span."""
    from backend.agents import _propagation_problem
    claims = [claim for claim in (draft or {}).get("propagation") or []
              if isinstance(claim, dict) and isinstance(claim.get("evidence_ids"), list)]
    if not claims:
        return None
    return sum(_propagation_problem(claim, registry, edges) is None for claim in claims) / len(claims)


def accuracy_per_1k_tokens(ac1: float, mean_tokens: float) -> float | None:
    """AC@1 per 1,000 LLM tokens; None for methods without LLM tokens (B0, B1)."""
    return None if not mean_tokens else ac1 / (mean_tokens / 1000)
