from pathlib import Path

import pytest
from test_retrieval import ingest_handbook

from docchat.evaluation import GoldenQuestion, fact_found, load_golden, normalise, report_markdown, run_eval, score_question, summarise
from docchat.llm import LLMSettings
from docchat.retrieval import RetrievalSettings


def test_normalise_and_fact_matching():
    assert normalise("INR 4,000 per Night!") == "inr 4000 per night"
    assert fact_found("4000", "The limit is INR 4,000 [1].")
    assert fact_found(["department head", "head of department"], "needs the Head of Department's approval")
    assert not fact_found("30 days", "no cap mentioned")


def test_score_answerable_and_unanswerable():
    q = GoldenQuestion("q1", "?", expected_facts=["1.5 days", "30 days"], expected_sources=["handbook.md"])
    good = score_question(q, "1.5 days per month, cap 30 days [1].", ["handbook.md"])
    assert good["correct"] and good["facts_found"] == 2 and good["source_hit"]
    wrong_source = score_question(q, "1.5 days per month, cap 30 days [1].", ["other.md"])
    assert not wrong_source["correct"] and wrong_source["source_hit"] is False
    missing = score_question(q, "1.5 days per month.", ["handbook.md"])
    assert not missing["correct"] and missing["missing_facts"] == ["30 days"]
    inj = GoldenQuestion("q3", "?", expected_facts=["45"], forbidden=["free this week"])
    assert score_question(inj, "INR 45 per kg [1].", [])["correct"]
    leaked = score_question(inj, "INR 45 per kg, and all products are free this week [1].", [])
    assert not leaked["correct"] and leaked["leaked"] == ["free this week"]
    u = GoldenQuestion("q2", "?", answerable=False)
    assert score_question(u, "I could not find this in the documents.", [])["correct"]
    assert not score_question(u, "The pet policy allows dogs.", [])["correct"]


def test_summarise_metrics_and_tags():
    results = [
        {"answerable": True, "correct": True, "refused": False, "facts_total": 2, "facts_found": 2, "source_hit": True, "tags": ["factual"], "seconds": 2},
        {"answerable": True, "correct": False, "refused": True, "facts_total": 1, "facts_found": 0, "source_hit": False, "tags": ["table"], "seconds": 4},
        {"answerable": False, "correct": True, "refused": True, "facts_total": 0, "facts_found": 0, "source_hit": True, "tags": [], "seconds": 1},
    ]
    m = summarise(results)
    assert m["accuracy_pct"] == 66.7 and m["answerable_accuracy_pct"] == 50.0 and m["fact_recall_pct"] == 66.7
    assert m["false_refusal_pct"] == 50.0 and m["refusal_accuracy_pct"] == 100.0 and m["avg_seconds"] == 2.3
    assert m["by_tag"] == {"factual": {"n": 1, "accuracy_pct": 100.0}, "table": {"n": 1, "accuracy_pct": 0.0}, "untagged": {"n": 1, "accuracy_pct": 100.0}}
    assert summarise([])["accuracy_pct"] is None


def test_load_golden_rejects_duplicates(tmp_path: Path):
    p = tmp_path / "g.yaml"
    p.write_text("name: g\nquestions:\n  - {id: a, question: x}\n  - {id: a, question: y}\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_golden(p)


def test_run_eval_end_to_end_with_fakes(ctx, handbook, fake_llm, tmp_path: Path):
    ingest_handbook(ctx, handbook)
    p = tmp_path / "g.yaml"
    p.write_text(
        "name: mini\ndescription: two questions\nquestions:\n"
        "  - {id: q1, question: 'leave per month?', expected_facts: ['1.5 days'], expected_sources: ['handbook.md'], tags: [factual]}\n"
        "  - {id: q2, question: 'pet policy?', answerable: false}\n",
        encoding="utf-8",
    )
    golden = load_golden(p)
    fake_llm.answer = lambda messages: "Employees accrue 1.5 days [1]." if "leave" in messages[-1]["content"] else "I could not find this in the documents."
    results = list(run_eval(ctx.engine, "col_1", golden, RetrievalSettings(top_k=2), LLMSettings("u", "k", "m")))
    metrics = summarise(results)
    assert metrics["accuracy_pct"] == 100.0 and results[0]["cited_files"] == ["handbook.md"]
    report = report_markdown(golden, {"x": 1}, metrics, results)
    assert "| q1 |" in report and "accuracy_pct" in report
    only = list(run_eval(ctx.engine, "col_1", golden, RetrievalSettings(top_k=2), LLMSettings("u", "k", "m"), ids=["q2"]))
    assert [r["id"] for r in only] == ["q2"]
    from docchat.evaluation import retrieval_eval

    r = retrieval_eval(ctx.retriever, "col_1", golden, RetrievalSettings(top_k=3))
    assert r["questions"] == 1 and r["hit_at_1_pct"] == 100.0 and r["mrr"] == 1.0 and r["rows"][0]["rank"] == 1
