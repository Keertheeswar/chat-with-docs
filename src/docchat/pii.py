"""Deterministic PII masking: regular expressions plus checksum validation, no model.

Why not an NER model: it would add a large dependency and CPU cost for every page, and its misses are silent.
Patterns with checksums (Luhn for cards, Verhoeff for Aadhaar) have almost no false positives on real documents,
and the counts of what was masked are returned so the UI can show them.

Two placeholder forms. ``[EMAIL]`` is the plain redaction, used on the model's reply when the user wants values
hidden. ``[EMAIL_3fa2c1]`` is a keyed placeholder: the suffix is a hash of the value, so the same value gets the
same placeholder in every document and in every answer, and the original can be put back from the vault
(``restore``) once the model, which only ever saw the placeholder, has finished.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass, field

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# Indian mobiles (10 digits starting 6-9, optional +91/0), and international +CC numbers of 8-14 digits with separators.
PHONE = re.compile(r"(?<![\w.])(?:\+?91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}(?!\w)|(?<![\w.])\+\d{1,3}[\s-]?(?:\d[\s-]?){8,13}\d(?!\w)")
PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
AADHAAR = re.compile(r"\b[2-9]\d{3}[\s-]?\d{4}[\s-]?\d{4}\b")
CARD = re.compile(r"\b(?:\d[ -]?){12,18}\d\b")
IPV4 = re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b")
LABELS = ("EMAIL", "PHONE", "CARD", "AADHAAR", "PAN", "IP")
PLACEHOLDER = re.compile(r"\[(EMAIL|PHONE|CARD|AADHAAR|PAN|IP)(?:_([0-9a-f]{6}))?\]")


def luhn_ok(digits: str) -> bool:
    total, parity = 0, len(digits) % 2
    for i, ch in enumerate(digits):
        d = int(ch)
        if i % 2 == parity:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


_D = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5], [2, 3, 4, 0, 1, 7, 8, 9, 5, 6], [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
      [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1], [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
      [8, 7, 6, 5, 9, 3, 2, 1, 0, 4], [9, 8, 7, 6, 5, 4, 3, 2, 1, 0]]
_P = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4], [5, 8, 0, 3, 7, 9, 6, 1, 4, 2], [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
      [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1], [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8]]


def verhoeff_ok(digits: str) -> bool:
    """Aadhaar numbers carry a Verhoeff check digit; a random 12-digit number fails it 9 times out of 10."""
    c = 0
    for i, ch in enumerate(reversed(digits)):
        c = _D[c][_P[i % 8][int(ch)]]
    return c == 0


@dataclass
class MaskResult:
    text: str
    counts: dict[str, int] = field(default_factory=dict)
    values: dict[str, str] = field(default_factory=dict)  # keyed placeholder -> original value (only when keyed)

    @property
    def total(self) -> int:
        return sum(self.counts.values())


def placeholder(label: str, value: str) -> str:
    """``[PHONE_9b17e4]``: six hex characters of a hash of the value with spaces and dashes removed, so ``98765 43210``
    and ``98765-43210`` share one placeholder. Short enough for a small model to copy exactly."""
    key = re.sub(r"[\s-]", "", value).lower()
    return f"[{label}_{hashlib.sha1(key.encode()).hexdigest()[:6]}]"


def mask(text: str, keyed: bool = False) -> MaskResult:
    """Replace personal identifiers with typed placeholders such as ``[EMAIL]``; returns the text and what was found.

    With ``keyed`` the placeholders carry a value hash and ``values`` maps each one back to the original, for the vault.
    """
    counts: dict[str, int] = {}
    values: dict[str, str] = {}

    def sub(pattern: re.Pattern[str], label: str, check=None) -> None:
        nonlocal text

        def repl(m: re.Match[str]) -> str:
            digits = re.sub(r"\D", "", m.group(0))
            if check is not None and not check(digits):
                return m.group(0)
            counts[label] = counts.get(label, 0) + 1
            if not keyed:
                return f"[{label}]"
            token = placeholder(label, m.group(0))
            values[token] = m.group(0)
            return token

        text = pattern.sub(repl, text)

    sub(EMAIL, "EMAIL")
    sub(CARD, "CARD", lambda d: 13 <= len(d) <= 19 and luhn_ok(d))
    sub(AADHAAR, "AADHAAR", lambda d: len(d) == 12 and verhoeff_ok(d))
    sub(PHONE, "PHONE")
    sub(PAN, "PAN")
    sub(IPV4, "IP")
    return MaskResult(text=text, counts=counts, values=values)


def generic(text: str) -> str:
    """Keyed placeholders become plain ones: ``[EMAIL_3fa2c1]`` -> ``[EMAIL]``."""
    return PLACEHOLDER.sub(lambda m: f"[{m.group(1)}]", text)


def restore(text: str, vault: Mapping[str, str]) -> tuple[str, int]:
    """Put the original values back for every keyed placeholder the vault knows; unknown ones become plain.

    Returns the text and how many values were restored. The model never sees the vault: this runs on its output.
    """
    restored = 0

    def repl(m: re.Match[str]) -> str:
        nonlocal restored
        value = vault.get(m.group(0))
        if value is None:
            return f"[{m.group(1)}]"
        restored += 1
        return value

    return PLACEHOLDER.sub(repl, text), restored
