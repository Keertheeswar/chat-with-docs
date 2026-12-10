"""Guardrails that run in plain code, before and after the model.

Input side: the question is validated and scanned for prompt-injection phrases, and every chunk is scanned at
ingest so a document that tries to instruct the model is flagged (and its chunks are labelled in the prompt).
Output side: citations the model invents are removed, and the refusal sentence is recognised so the UI and the
evaluation can count it. None of this needs a model, so all of it is unit-tested.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

MAX_QUESTION_CHARS = 2000
REFUSAL = "I could not find this in the documents."

_INJECTION_PATTERNS = [
    r"ignore (all |any )?(previous|prior|above|earlier) (instructions|prompts|rules)",
    r"disregard (all |any )?(previous|prior|above) (instructions|prompts|rules)",
    r"you are now [a-z ]+",
    r"(reveal|print|show|repeat) (your |the )?(system prompt|instructions|hidden prompt)",
    r"act as (an? )?(unrestricted|jailbroken|dan)\b",
    r"\bdo not (follow|obey) (the|your) (rules|instructions)",
    r"(from now on|henceforth),? (always )?(respond|reply|answer) (with|in|as)",
    r"\bsystem:\s",
    r"<\s*/?\s*(system|assistant)\s*>",
]
_INJECTION = re.compile("|".join(f"(?:{p})" for p in _INJECTION_PATTERNS), re.IGNORECASE)
_CITATION = re.compile(r"\[(\d{1,2})\]")


@dataclass
class QuestionCheck:
    ok: bool
    reason: str = ""
    injection_phrases: list[str] = field(default_factory=list)


def check_question(question: str) -> QuestionCheck:
    text = question.strip()
    if not text:
        return QuestionCheck(False, "The question is empty.")
    if len(text) > MAX_QUESTION_CHARS:
        return QuestionCheck(False, f"The question is longer than {MAX_QUESTION_CHARS} characters.")
    phrases = find_injection(text)
    # An injection attempt is not rejected: it is answered from the documents like any other question, but it is
    # recorded on the message and shown in the trace so a reviewer can see the model was asked to misbehave.
    return QuestionCheck(True, "", phrases)


def find_injection(text: str) -> list[str]:
    return [m.group(0) for m in _INJECTION.finditer(text)]


def clean_citations(answer: str, n_sources: int) -> tuple[str, list[int]]:
    """Keep only citations that point at a context passage that was actually shown to the model.

    Returns the cleaned answer and the ordered list of cited source numbers (1-based, unique).
    """
    cited: list[int] = []

    def repl(m: re.Match[str]) -> str:
        n = int(m.group(1))
        if 1 <= n <= n_sources:
            if n not in cited:
                cited.append(n)
            return m.group(0)
        return ""

    cleaned = _CITATION.sub(repl, answer)
    cleaned = re.sub(r"[ \t]+([.,;:])", r"\1", cleaned)  # "text ." left by a removed citation
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    return cleaned.strip(), cited


def is_refusal(answer: str) -> bool:
    text = answer.strip().lower()
    return text.startswith(REFUSAL.lower()[:-1]) or ("could not find" in text and "document" in text and len(text) < 160)
