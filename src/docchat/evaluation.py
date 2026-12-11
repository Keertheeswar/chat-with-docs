"""Golden-set evaluation: ask every question, compare with what we know the answer must contain.

The scoring is deterministic (no LLM judge) so the number means the same thing on every run and can be compared
across settings: chunking strategy, retrieval mode, top-k, model. A question is *correct* when every expected fact
appears in the answer (after normalising case, whitespace and thousand separators), the answer is not a refusal,
and, when expected sources are given, at least one of them is cited. An unanswerable question is correct when the
answer is the refusal sentence.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .answer import AnswerEngine, AskRequest
from .guards import is_refusal
from .llm import LLMSettings
from .retrieval import RetrievalSettings


@dataclass
class GoldenQuestion:
    id: str
    question: str
    answerable: bool = True
    expected_facts: list[str | list[str]] = field(default_factory=list)  # each item: a string, or a list of acceptable alternatives
    expected_sources: list[str] = field(default_factory=list)  # filenames; one must be cited
    forbidden: list[str] = field(default_factory=list)  # strings that must NOT appear (injection resistance, leaked PII)
    tags: list[str] = field(default_factory=list)
    notes: str = ""


@dataclass
class GoldenSet:
    name: str
    description: str
    questions: list[GoldenQuestion]
    path: Path | None = None


def load_golden(path: Path) -> GoldenSet:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    questions = [GoldenQuestion(**q) for q in raw.get("questions", [])]
    ids = [q.id for q in questions]
    if len(ids) != len(set(ids)):
        raise ValueError(f"duplicate question ids in {path}")
    return GoldenSet(name=raw.get("name", path.stem), description=raw.get("description", ""), questions=questions, path=path)


def list_golden(directory: Path) -> list[GoldenSet]:
    return [load_golden(p) for p in sorted(directory.glob("*.yaml"))]


def normalise(text: str) -> str:
    text = text.lower()
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)  # 4,000 -> 4000
    text = re.sub(r"[^\w.%/-]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def fact_found(fact: str | list[str], answer: str) -> bool:
    options = fact if isinstance(fact, list) else [fact]
    norm = normalise(answer)
    return any(normalise(o) in norm for o in options)


def score_question(q: GoldenQuestion, answer: str, cited_files: list[str]) -> dict:
    refused = is_refusal(answer)
    facts = [fact_found(f, answer) for f in q.expected_facts]
    missing = [f for f, ok in zip(q.expected_facts, facts, strict=True) if not ok]
    source_hit = (not q.expected_sources) or any(f in q.expected_sources for f in cited_files)
    leaked = [f for f in q.forbidden if normalise(f) in normalise(answer)]
    if q.answerable:
        correct = (not refused) and all(facts) and source_hit and not leaked
    else:
        correct = refused and not leaked
    return {
        "id": q.id, "question": q.question, "answerable": q.answerable, "tags": q.tags, "answer": answer, "refused": refused,
        "facts_total": len(facts), "facts_found": sum(facts), "missing_facts": missing, "cited_files": cited_files,
        "expected_sources": q.expected_sources, "source_hit": source_hit, "leaked": leaked, "correct": correct,
    }


def summarise(results: list[dict]) -> dict:
    answerable = [r for r in results if r["answerable"]]
    unanswerable = [r for r in results if not r["answerable"]]
    facts_total = sum(r["facts_total"] for r in answerable)

    def rate(xs: list[dict], key: str) -> float | None:
        return round(100 * sum(1 for r in xs if r.get(key)) / len(xs), 1) if xs else None

    by_tag: dict[str, dict] = {}
    for r in results:
        for tag in r["tags"] or ["untagged"]:
            t = by_tag.setdefault(tag, {"n": 0, "correct": 0})
            t["n"] += 1
            t["correct"] += int(r["correct"])
    return {
        "questions": len(results),
        "accuracy_pct": rate(results, "correct"),
        "accuracy_with_model_citations_pct": rate(results, "correct_with_model_citations"),
        "citations_added": sum(r.get("citation_check", {}).get("added", 0) for r in results),
        "citations_corrected": sum(r.get("citation_check", {}).get("corrected", 0) for r in results),
        "answerable_accuracy_pct": rate(answerable, "correct"),
        "fact_recall_pct": round(100 * sum(r["facts_found"] for r in answerable) / facts_total, 1) if facts_total else None,
        "citation_hit_pct": rate(answerable, "source_hit"),
        "false_refusal_pct": rate(answerable, "refused"),
        "refusal_accuracy_pct": rate(unanswerable, "refused"),
        "leaks": sum(1 for r in results if r.get("leaked")),
        "avg_seconds": round(sum(r.get("seconds", 0) for r in results) / len(results), 1) if results else None,
        "by_tag": {k: {"n": v["n"], "accuracy_pct": round(100 * v["correct"] / v["n"], 1)} for k, v in sorted(by_tag.items())},
    }


def run_eval(engine: AnswerEngine, collection_id: str, golden: GoldenSet, retrieval: RetrievalSettings, llm: LLMSettings,
             on_result: Callable[[dict], None] | None = None, ids: list[str] | None = None) -> Iterator[dict]:
    """Yields one scored result per question (all, or only ``ids``); the caller summarises with ``summarise``."""
    for q in golden.questions:
        if ids and q.id not in ids:
            continue
        started = time.perf_counter()
        answer, sources, trace = "", [], {}
        # reveal_pii off: the leak metric checks what the model itself wrote, and a revealed value is the owner's choice, not a leak
        for event in engine.ask(AskRequest(collection_id, q.question, [], retrieval, llm, reveal_pii=False)):
            if event.type == "done":
                answer, sources, trace = event.data["answer"], event.data["sources"], event.data.get("trace") or {}
            elif event.type == "error":
                answer = f"ERROR: {event.data['message']}"
        cited = [s["filename"] for s in sources if s.get("cited")]
        result = score_question(q, answer, cited)
        # The same question scored with only the citations the model wrote itself, before the citation check in
        # guards.attribute_citations added or moved any: the gap between the two is what the check is worth.
        model_cited = [sources[n - 1]["filename"] for n in trace.get("model_cited", []) if 0 < n <= len(sources)]
        result["correct_with_model_citations"] = score_question(q, answer, model_cited)["correct"]
        result["citation_check"] = trace.get("citation_check") or {"added": 0, "corrected": 0}
        result["seconds"] = round(time.perf_counter() - started, 1)
        result["sources"] = [{"filename": s["filename"], "page": s.get("page"), "cited": s.get("cited"), "score": s.get("score")} for s in sources]
        if on_result:
            on_result(result)
        yield result


def report_markdown(golden: GoldenSet, settings: dict, metrics: dict, results: list[dict]) -> str:
    lines = [f"# Evaluation report: {golden.name}", "", golden.description, "", "## Settings", "", "```", yaml.safe_dump(settings, sort_keys=False).strip(), "```", "", "## Metrics", "",
             "| Metric | Value |", "|---|---|"]
    for k, v in metrics.items():
        if k != "by_tag":
            lines.append(f"| {k} | {v} |")
    lines += ["", "### By tag", "", "| Tag | Questions | Accuracy |", "|---|---|---|"]
    for tag, v in metrics.get("by_tag", {}).items():
        lines.append(f"| {tag} | {v['n']} | {v['accuracy_pct']}% |")
    lines += ["", "## Questions", "", "Check: citations the check added (+) or moved (~) after the model wrote the answer; the model's own citations alone are scored in `accuracy_with_model_citations_pct`.", "",
              "| # | Question | Correct | Facts | Cited | Check | Refused | Seconds | Missing |", "|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        missing = "; ".join(str(m) for m in r["missing_facts"])
        c = r.get("citation_check") or {}
        check = " ".join(x for x in (f"+{c['added']}" if c.get("added") else "", f"~{c['corrected']}" if c.get("corrected") else "") if x) or "-"
        lines.append(f"| {r['id']} | {r['question']} | {'yes' if r['correct'] else 'NO'} | {r['facts_found']}/{r['facts_total']} | {', '.join(r['cited_files']) or '-'} | {check} | {'yes' if r['refused'] else 'no'} | {r.get('seconds', '')} | {missing} |")
    lines += ["", "## Answers", ""]
    for r in results:
        lines += [f"### {r['id']}: {r['question']}", "", r["answer"].strip() or "(empty)", ""]
    return "\n".join(lines)


def retrieval_eval(retriever, collection_id: str, golden: GoldenSet, retrieval: RetrievalSettings) -> dict:
    """Retrieval-only metrics, no generation: does an expected source document reach the top-k, and at which rank?

    Runs in seconds, so it is the tool for comparing retrieval modes, chunking strategies and top-k on the same
    questions before paying for a full generation run. ``hit_at_1``/``hit_at_k`` are percentages, ``mrr`` is the mean
    reciprocal rank of the first expected source.
    """
    questions = [q for q in golden.questions if q.answerable and q.expected_sources]
    hits1 = hitsk = 0
    rr_total = 0.0
    rows = []
    for q in questions:
        results = retriever.search(collection_id, q.question, retrieval)
        files = [retriever.db.get_document(r.chunk["document_id"])["filename"] for r in results]
        rank = next((i + 1 for i, f in enumerate(files) if f in q.expected_sources), None)
        hits1 += int(rank == 1)
        hitsk += int(rank is not None)
        rr_total += 1 / rank if rank else 0.0
        rows.append({"id": q.id, "rank": rank, "top": files[:3]})
    n = len(questions) or 1
    return {"questions": len(questions), "hit_at_1_pct": round(100 * hits1 / n, 1), "hit_at_k_pct": round(100 * hitsk / n, 1), "mrr": round(rr_total / n, 3),
            "top_k": retrieval.top_k, "mode": retrieval.mode, "rows": rows}
