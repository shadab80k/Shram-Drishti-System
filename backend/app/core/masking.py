"""Sensitive-data masking utility (privacy by design).

Used to demonstrate redaction of PII-shaped fields in API responses and
tests. All demo data is synthetic anyway; this keeps the *product behavior*
of masking real and testable.
"""

from __future__ import annotations

import re

PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("aadhaar", re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b")),
    ("pan", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
    ("phone", re.compile(r"\b[6-9]\d{9}\b")),
    ("uan", re.compile(r"\b10\d{10}\b")),
    ("bank_account", re.compile(r"\b\d{9,18}\b")),
]


def mask_text(text: str) -> str:
    """Mask PII-shaped tokens: keep first and last char, mask the middle."""
    def _mask(match: re.Match) -> str:
        token = match.group(0)
        if len(token) <= 2:
            return "*" * len(token)
        return token[0] + "*" * (len(token) - 2) + token[-1]

    out = text
    for _name, pattern in PATTERNS:
        out = pattern.sub(_mask, out)
    return out


def mask_fields(payload: dict, keys: set[str] | None = None) -> dict:
    """Return a copy of payload with sensitive keys masked entirely."""
    sensitive = keys or {"aadhaar", "pan", "phone", "bank_account", "uan", "address"}
    out = {}
    for k, v in payload.items():
        if any(s in k.lower() for s in sensitive):
            out[k] = "***MASKED***" if v else v
        elif isinstance(v, str):
            out[k] = mask_text(v)
        else:
            out[k] = v
    return out
