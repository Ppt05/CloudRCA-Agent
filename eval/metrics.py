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
