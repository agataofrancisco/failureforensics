"""Padrões de segredos e PII com validadores. Usado antes de qualquer escrita.

Limitação documentada: regex + validadores apanham formatos conhecidos; não substituem
uma revisão humana nem detectam segredos sem formato reconhecível.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass


def luhn_valid(digits: str) -> bool:
    if not digits.isdigit() or not 13 <= len(digits) <= 19:
        return False
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = int(char)
        if index % 2 == 1:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return total % 10 == 0


def iban_valid(candidate: str) -> bool:
    compact = candidate.replace(" ", "").upper()
    if not 15 <= len(compact) <= 34 or not compact[:2].isalpha() or not compact[2:4].isdigit():
        return False
    rearranged = compact[4:] + compact[:4]
    numeric = "".join(str(int(ch, 36)) for ch in rearranged)
    return int(numeric) % 97 == 1


def nif_valid(digits: str) -> bool:
    """NIF português: 9 dígitos, primeiro dígito válido e dígito de controlo mod 11."""
    if len(digits) != 9 or not digits.isdigit() or digits[0] not in "125689":
        return False
    total = sum(int(digits[i]) * (9 - i) for i in range(8))
    check = 11 - (total % 11)
    if check >= 10:
        check = 0
    return check == int(digits[8])


@dataclass(frozen=True)
class Rule:
    label: str
    pattern: re.Pattern[str]
    validator: Callable[[str], bool] | None = None


REDACTION_RULES: tuple[Rule, ...] = (
    Rule("secret", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9\-._~+/]{8,}=*")),
    Rule("secret", re.compile(r"\bsk-[A-Za-z0-9_\-]{12,}")),
    Rule("secret", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    Rule("secret", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    Rule("secret", re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{10,}")),
    Rule(
        "secret",
        re.compile(r"(?i)\b(?:password|passwd|pwd|secret|token|api[_-]?key)\s*[:=]\s*[^\s,;&\"']+"),
    ),
    Rule("email", re.compile(r"(?<![\w.+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    Rule(
        "iban",
        re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,8}(?: ?[A-Z0-9]{1,4})?\b"),
        iban_valid,
    ),
    Rule(
        "card",
        re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)"),
        lambda raw: luhn_valid(re.sub(r"[ -]", "", raw)),
    ),
    Rule(
        "phone",
        re.compile(
            r"(?<![\w+])"
            r"(?:\+\d{1,3}[ -]?\d{2,4}[ -]?\d{3}[ -]?\d{3,4}|9[1-36]\d[ -]?\d{3}[ -]?\d{3})"
            r"(?!\d)"
        ),
    ),
    Rule("nif", re.compile(r"(?<!\d)\d{9}(?!\d)"), nif_valid),
)


def scrub_text(text: str) -> tuple[str, int]:
    """Substitui segredos e PII por `[REDACTED:<tipo>]`. Devolve (texto, n_substituicoes)."""
    total = 0
    result = text
    for rule in REDACTION_RULES:
        result, count = _apply_rule(rule, result)
        total += count
    return result, total


def _apply_rule(rule: Rule, text: str) -> tuple[str, int]:
    counter = [0]
    tag = f"[REDACTED:{rule.label}]"

    def replace(match: re.Match[str]) -> str:
        candidate = match.group(0)
        if rule.validator is not None and not rule.validator(candidate):
            return candidate
        counter[0] += 1
        return tag

    new_text = rule.pattern.sub(replace, text)
    return new_text, counter[0]
