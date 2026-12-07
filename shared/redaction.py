"""Redact source content without changing evidence identity, timing or scope."""

from ipaddress import ip_address
import re


REDACTED = "[REDACTED]"
_SECRET_NAME = r"(?:password|passwd|pwd|secret|token|api[-_]?key|authorization|cookie|credential|private[-_]?key)"
_SECRET_KEY = re.compile(_SECRET_NAME, re.IGNORECASE)
_ASSIGNMENT = re.compile(
    rf'''(?P<label>["']?\b[\w.-]*{_SECRET_NAME}[\w.-]*["']?\s*[:=]\s*)'''
    r'''(?:"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|(?:Bearer\s+|Basic\s+)?[^\s,;}&"']+)''',
    re.IGNORECASE,
)
_AUTH = re.compile(r"\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]+", re.IGNORECASE)
_COOKIE = re.compile(r"\b((?:set-)?cookie\s*:\s*)[^\r\n]+", re.IGNORECASE)
_URL_AUTH = re.compile(r"(\b[a-z][a-z0-9+.-]*://)[^\s/@]+:[^\s/@]+@", re.IGNORECASE)
_EMAIL = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
_PRIVATE_KEY = re.compile(r"-----BEGIN ([A-Z ]*PRIVATE KEY)-----.*?-----END \1-----", re.DOTALL)
_IP = re.compile(r"(?<![\w.:])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])|"
                 r"(?<![\w:])[0-9a-fA-F.:]*:[0-9a-fA-F.:]+(?:%[\w.-]+)?(?![\w:])")


def _redact_ip(match):
    text = match[0].rstrip(".")
    try:
        address = ip_address(text)
    except ValueError:
        return match[0]
    if address.is_private or address.is_link_local or address.is_loopback:
        return REDACTED + match[0][len(text):]
    return match[0]


def redact_content(value):
    # shortcut: known credential/email patterns only; extend for new source-specific sensitive formats.
    if isinstance(value, str):
        value = _PRIVATE_KEY.sub(REDACTED, value)
        value = _URL_AUTH.sub(lambda match: match[1] + REDACTED + "@", value)
        value = _AUTH.sub(lambda match: match[1] + " " + REDACTED, value)
        value = _COOKIE.sub(lambda match: match[1] + REDACTED, value)
        value = _ASSIGNMENT.sub(lambda match: match["label"] + REDACTED, value)
        return _IP.sub(_redact_ip, _EMAIL.sub(REDACTED, value))
    if isinstance(value, list):
        return [redact_content(item) for item in value]
    if isinstance(value, dict):
        sensitive_tag = isinstance(value.get("key"), str) and _SECRET_KEY.search(value["key"])
        return {key: REDACTED if (isinstance(key, str) and _SECRET_KEY.search(key)) or (key == "value" and sensitive_tag)
                else redact_content(item) for key, item in value.items()}
    return value


def redact_evidence(record):
    return {key: redact_content(value) if key in {
        "body", "operation_name", "tags", "process_tags", "exception_type", "reason"
    } else value for key, value in record.items()}
