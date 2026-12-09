"""Automatic "đúng loại lỗi" check: map a report's root-cause text to one fault-type category with a fixed
keyword table and compare it with the case's category (eval/cases.py FAULT_TYPES).

Deterministic and coarse on purpose: it says whether the report names the right *kind* of fault, not whether
the explanation is right. The table was fixed before the new cases were captured (10/12/2026).
"""

import re

# Checked in this order: the first category with a matching keyword wins. Specific resource and availability
# terms come before connection and latency terms, and the generic "error/fail" category comes last.
KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("memory", ("memory", "oom*", "out of memory", "heap", "leak*", "ram", "bộ nhớ", "working set")),
    ("cpu", ("cpu", "throttl*", "processor")),
    ("unavailable", ("scaled to zero", "zero replica*", "0 replica*", "no endpoint*", "no pod*", "not running",
                     "no instance*", "không chạy", "không có pod", "unavailable")),
    ("connection", ("connect*", "unreachable", "dns", "resolv*", "refused", "address*", "kết nối", "socket*")),
    ("latency", ("latency", "slow*", "lock*", "contention", "delay*", "chậm", "độ trễ", "timeout*", "time out*")),
    ("error_return", ("error*", "fail*", "exception*", "invalid", "lỗi", "reject*", "status")),
)
# A keyword ending in "*" matches as a word prefix ("connect" in "connection"); the others match whole words.


def classify(text: str | None) -> str | None:
    value = (text or "").lower()
    for category, words in KEYWORDS:
        if any(re.search(r"(?<!\w)" + re.escape(word.rstrip("*")) + ("" if word.endswith("*") else r"(?!\w)"), value)
               for word in words):
            return category
    return None


def root_text(report: dict | None) -> str:
    root = (report or {}).get("root_cause") or {}
    return " ".join(part for part in (root.get("mechanism"), root.get("text")) if isinstance(part, str))


def fault_type_match(report: dict | None, truth: str | None) -> bool | None:
    """None when the case has no category; a report with no root cause text counts as not matching."""
    if not truth:
        return None
    return classify(root_text(report)) == truth


def v2_root_report(report: dict | None, final_root: str | None) -> dict | None:
    """The text v2 stands behind: the agent's root cause when v2 kept it, otherwise the agent's own hypothesis
    about the service v2 put first (None if the agent made none)."""
    root = (report or {}).get("root_cause") or {}
    if root.get("service") == final_root:
        return report
    hypothesis = next((item for item in ((report or {}).get("investigation") or {}).get("hypotheses") or []
                       if item.get("service") == final_root), None)
    return {"root_cause": {"service": final_root, "mechanism": hypothesis.get("mechanism")}} if hypothesis else None
