"""Full-Routed-v2: the same Full-Routed session, with its final ranking anchored to B1's top-1.

Designed after the first test run (paymentUnreachable: the agent's checks supported B1's top-1, checkout,
yet the synthesizer named payment). The rule is deterministic and reads only the saved report, so v2 adds
no LLM call and no token: B1 says where, the agent explains why, and the agent may move the root away from
B1's top-1 only with stronger evidence than B1's top-1 has.
"""


def _verdicts(report: dict) -> tuple[set, set]:
    supported, refuted = set(), set()
    for step in (report.get("budget") or {}).get("router_decisions") or []:
        service = step.get("service")
        for finding in step.get("findings") or []:
            if not isinstance(finding, dict) or not service:
                continue
            if finding.get("verdict") == "supports":
                supported.add(service)
            elif finding.get("verdict") == "refutes":
                refuted.add(service)
    return supported, refuted


def _confirmed_service(report: dict) -> str | None:
    """Service of the hypothesis the router stopped on as confirmed (>= 2 evidence items, >= 2 source types)."""
    steps = (report.get("budget") or {}).get("router_decisions") or []
    confirmed = next((step.get("confirmed") for step in steps if step.get("confirmed")), None)
    hypotheses = (report.get("investigation") or {}).get("hypotheses") or []
    return next((item.get("service") for item in hypotheses if item.get("hypothesis_id") == confirmed), None)


def anchor_to_b1(b1_ranking: list[str], report: dict | None, agent_ranking: list[str]) -> tuple[list[str], dict]:
    """Final top-1 = B1's top-1, unless B1's top-1 got no 'supports' finding and the agent's root is either a
    confirmed hypothesis or B1's top-1 was refuted. The agent's root, when overruled, stays at rank 2."""
    if not b1_ranking:
        return list(agent_ranking), {"anchored": False, "reason": "no_b1_ranking"}
    b1_top = b1_ranking[0]
    root = ((report or {}).get("root_cause") or {}).get("service")
    supported, refuted = _verdicts(report or {})
    confirmed = _confirmed_service(report or {})
    override = bool(root) and root != b1_top and b1_top not in supported and (root == confirmed or b1_top in refuted)
    top = root if override else b1_top
    head = [top] + ([root] if root and root != top else [])
    ranking = head + [service for service in b1_ranking if service not in head]
    if not root:
        reason = "agent_no_root"
    elif root == b1_top:
        reason = "agent_agrees"
    else:
        reason = "agent_override_allowed" if override else "agent_override_rejected"
    return ranking, {"anchored": True, "b1_top": b1_top, "agent_root": root, "final_root": top, "reason": reason}
