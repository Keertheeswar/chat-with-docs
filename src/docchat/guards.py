"""Guardrails that run in plain code, before and after the model.

Input side: the question is validated and scanned for prompt-injection phrases, and every chunk is scanned at
ingest so a document that tries to instruct the model is flagged (and its chunks are labelled in the prompt).
Output side: citations the model invents are removed, a sentence the model left uncited is attributed to the
passage that contains its words (and a citation pointing at a passage that does not is moved), and the refusal
sentence is recognised so the UI and the evaluation can count it. None of this needs a model, so all of it is
unit-tested.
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
_SENTENCE_BREAK = re.compile(r"((?<=[.!?])\s+(?=[A-Z0-9\"“(*]))")  # capturing, so the whitespace survives the split
_WORD = re.compile(r"[a-z0-9]+(?:[.\-':,/][a-z0-9]+)*")  # 11:00, 2,000, multi-factor, 1.5, net-45 stay one word
_SMALL_WORDS = frozenset(
    "a an and are as at be by for from has have if in is it its of on or that the this to was were will with not can per "
    "each every any all also than then there their they who what which when where how must may need needs needed".split()
)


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


def content_words(text: str) -> set[str]:
    """The words that carry a sentence's meaning: three letters or more, or a number, and not a function word."""
    return {w for w in _WORD.findall(text.lower()) if (len(w) >= 3 or w.isdigit()) and w not in _SMALL_WORDS}


@dataclass
class CitationCheck:
    added: int = 0  # sentences that had no citation and were given one
    corrected: int = 0  # sentences whose citation pointed at a passage without their words, moved to one with them

    def to_dict(self) -> dict:
        return {"added": self.added, "corrected": self.corrected}


def _with_citation(sentence: str, n: int) -> str:
    """'Leave is 20 days.' -> 'Leave is 20 days [2].'; trailing quotes and brackets stay after the mark."""
    m = re.search(r"([.!?;:]+)([\"”')*_]*)\s*$", sentence)
    if m:
        return f"{sentence[: m.start()].rstrip()} [{n}]{m.group(1)}{m.group(2)}"
    return f"{sentence.rstrip()} [{n}]"


def attribute_citations(answer: str, passages: list[str], min_overlap: float = 0.6, max_cited_overlap: float = 0.25) -> tuple[str, CitationCheck]:
    """Give an uncited sentence the passage it was taken from, and move a citation that points at the wrong passage.

    The prompt asks for a citation at the end of every sentence, and small models forget, or write [3] for a fact
    that stands in passage [5]. This is the deterministic repair: a sentence is attributed to the passage that
    contains the most of its content words, when that is at least ``min_overlap`` of them and at least three words;
    a sentence whose own citations point at passages holding at most ``max_cited_overlap`` of its words, while
    another passage holds ``min_overlap`` or more, is re-pointed at that one. Everything else is left as written.
    The check can only attach a passage that visibly contains the sentence's words; it never invents support, and
    the counts go in the trace so a reader knows what the model wrote and what was repaired.
    Table rows, headings and the refusal sentence are skipped.
    """
    check = CitationCheck()
    if not passages or is_refusal(answer):
        return answer, check
    words_of = [content_words(p) for p in passages]
    lines = []
    for line in answer.split("\n"):
        stripped = line.strip()
        if not stripped or stripped.startswith(("|", "#")):
            lines.append(line)
            continue
        parts = _SENTENCE_BREAK.split(line)
        for i in range(0, len(parts), 2):  # odd indices are the separators the split kept
            sentence = parts[i]
            words = content_words(_CITATION.sub("", sentence))
            if len(words) < 3:
                continue
            overlaps = [(len(words & pw) / len(words), n) for n, pw in enumerate(words_of, start=1)]
            best, best_n = max(overlaps)
            cited = {int(n) for n in _CITATION.findall(sentence)}
            if best < min_overlap or best_n in cited:
                continue
            if not cited:
                parts[i] = _with_citation(sentence, best_n)
                check.added += 1
            elif max((ov for ov, n in overlaps if n in cited), default=0.0) <= max_cited_overlap:
                parts[i] = _with_citation(re.sub(r"[ \t]*" + _CITATION.pattern, "", sentence), best_n)
                check.corrected += 1
        lines.append("".join(parts))
    return "\n".join(lines), check


def is_refusal(answer: str) -> bool:
    text = answer.strip().lower()
    return text.startswith(REFUSAL.lower()[:-1]) or ("could not find" in text and "document" in text and len(text) < 160)
