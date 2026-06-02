"""Shared validation + resolution for the OCR language string.

The string is a Tesseract language code (or `+`-joined combination) such as
``eng``, ``rus``, ``chi_sim``, ``eng+rus``. The same format is used for both
the per-user default (``users.users.receipt_language``) and the per-request
override on ``POST /parse-receipt``.
"""
from __future__ import annotations

import re

# Letters, digits, underscore (e.g. ``chi_sim``) and ``+`` for combinations.
LANGUAGE_PATTERN = r"^[a-z0-9_+]{1,16}$"
_LANGUAGE_RE = re.compile(LANGUAGE_PATTERN)

DEFAULT_LANGUAGE = "eng"


def is_valid_language(value: str) -> bool:
    return bool(_LANGUAGE_RE.match(value))


def resolve_language(
    override: str | None,
    user_default: str | None,
    fallback: str,
) -> str:
    """First non-empty wins: per-request override → user default → fallback."""
    for candidate in (override, user_default, fallback):
        if candidate:
            return candidate
    return DEFAULT_LANGUAGE
