"""Command line: serve the API, ingest files, ask a question, run an evaluation. Same library as the API."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from .api import AppContext, create_app
from .chunking import STRATEGIES, ChunkingConfig
from .config import PACKAGE_ROOT, Settings
from .evaluation import load_golden, report_markdown, retrieval_eval, run_eval, summarise
from .ids import new_id
from .ingest import IngestOptions
from .llm import LLMSettings
from .observability import configure_logging
from .retrieval import MODES, RetrievalSettings

FRONTEND_DIST = PACKAGE_ROOT / "frontend" / "dist"


def _collection(ctx: AppContext, name: str) -> dict:
    for c in ctx.db.list_collections():
        if c["name"] == name:
            return c
    return ctx.db.create_collection(new_id("col"), name, ctx.embedder.model)


def cmd_serve(args, settings: Settings) -> int:
    import uvicorn

    app = create_app(AppContext.build(settings), frontend_dist=FRONTEND_DIST)
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")
    return 0


def cmd_ingest(args, settings: Settings) -> int:
    ctx = AppContext.build(settings)
    coll = _collection(ctx, args.collection)
    options = IngestOptions(ChunkingConfig(args.strategy, args.chunk_size, args.overlap), mask_pii=not args.no_pii_mask, metadata=json.loads(args.metadata))
    for file in args.files:
        path = Path(file)
        result = ctx.ingestor.ingest(coll["id"], path, filename=path.name, content_type="application/octet-stream", options=options)
        ctx.retriever.invalidate(coll["id"])
        # keep a copy where the API looks for it, so "Open original" works for documents ingested from the CLI too
        stored = settings.uploads_path / coll["id"] / f"{result.document_id}{path.suffix.lower()}"
        stored.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, stored)
        print(f"{path.name}: {result.chunk_count} chunks, pii={result.pii_counts}, ocr_pages={result.ocr_pages}, {result.seconds}s")
    return 0


def cmd_ask(args, settings: Settings) -> int:
    from .answer import AskRequest

    ctx = AppContext.build(settings)
    coll = _collection(ctx, args.collection)
    request = AskRequest(coll["id"], args.question, [], RetrievalSettings(mode=args.mode, top_k=args.top_k), LLMSettings(settings.llm_base_url, settings.llm_api_key, args.model or settings.llm_model))
    streamed: list[str] = []
    for event in ctx.engine.ask(request):
        if event.type == "token":
            streamed.append(event.data["text"])
            print(event.data["text"], end="", flush=True)
        elif event.type == "done":
            if event.data["answer"] != "".join(streamed).strip():  # the citation check or PII pass changed the text
                print(f"\n\nFinal answer:\n{event.data['answer']}")
            print("\n\nSources:")
            for s in event.data["sources"]:
                print(f"  [{s['n']}]{'*' if s['cited'] else ' '} {s['filename']} p.{s['page']} {s['why']}")
            if args.verbose:
                print(json.dumps(event.data["trace"], indent=2))
        elif event.type == "error":
            print(f"error: {event.data['message']}", file=sys.stderr)
            return 1
    return 0


def cmd_eval(args, settings: Settings) -> int:
    ctx = AppContext.build(settings)
    coll = _collection(ctx, args.collection)
    golden = load_golden(Path(args.golden))
    retrieval = RetrievalSettings(mode=args.mode, top_k=args.top_k, follow_up=not args.no_follow_up)
    if args.retrieval_only:
        metrics = retrieval_eval(ctx.retriever, coll["id"], golden, retrieval)
        for row in metrics.pop("rows"):
            print(f"{row['id']:<6} rank={row['rank'] or '-':<3} top={row['top']}")
        print(json.dumps(metrics, indent=2))
        return 0
    llm = LLMSettings(settings.llm_base_url, settings.llm_api_key, args.model or settings.llm_model)
    results = []
    ids = [i.strip() for i in args.ids.split(",")] if args.ids else None
    for r in run_eval(ctx.engine, coll["id"], golden, retrieval, llm, ids=ids):
        results.append(r)
        print(f"{r['id']:<6} {'ok ' if r['correct'] else 'MISS'} {r['facts_found']}/{r['facts_total']} facts, cited={','.join(r['cited_files']) or '-'}, {r['seconds']}s", flush=True)
    metrics = summarise(results)
    run_settings = {"golden": golden.name, "retrieval": retrieval.public(), "llm": llm.public()}
    ctx.db.add_eval_run(new_id("eval"), coll["id"], golden.name, run_settings, metrics, results)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "REPORT.md").write_text(report_markdown(golden, run_settings, metrics, results), encoding="utf-8")
    (out / "report.json").write_text(json.dumps({"settings": run_settings, "metrics": metrics, "results": results}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(metrics, indent=2))
    print(f"report written to {out / 'REPORT.md'}")
    return 0 if metrics["accuracy_pct"] is not None else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="docchat", description="Chat with your documents")
    parser.add_argument("--env", default=None, help="path to a .env file")
    parser.add_argument("--plain-logs", action="store_true", help="human-readable logs instead of JSON")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("serve", help="run the API (and the built frontend, if present)")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("ingest", help="ingest files into a collection")
    p.add_argument("files", nargs="+")
    p.add_argument("--collection", "-c", default="default")
    p.add_argument("--strategy", choices=STRATEGIES, default="recursive")
    p.add_argument("--chunk-size", type=int, default=1000)
    p.add_argument("--overlap", type=int, default=150)
    p.add_argument("--no-pii-mask", action="store_true")
    p.add_argument("--metadata", default="{}", help='JSON, e.g. \'{"category": "HR", "tags": ["policy"]}\'')
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("ask", help="ask one question")
    p.add_argument("question")
    p.add_argument("--collection", "-c", default="default")
    p.add_argument("--mode", choices=MODES, default="hybrid")
    p.add_argument("--top-k", type=int, default=5)
    p.add_argument("--model", default=None)
    p.add_argument("-v", "--verbose", action="store_true")
    p.set_defaults(func=cmd_ask)

    p = sub.add_parser("eval", help="run a golden set and write a report")
    p.add_argument("--golden", default=str(PACKAGE_ROOT / "eval" / "company_handbook.yaml"))
    p.add_argument("--collection", "-c", default="default")
    p.add_argument("--mode", choices=MODES, default="hybrid")
    p.add_argument("--top-k", type=int, default=5)
    p.add_argument("--model", default=None)
    p.add_argument("--out", default=str(PACKAGE_ROOT / "eval" / "results"))
    p.add_argument("--ids", default="", help="comma-separated question ids to run (default: all)")
    p.add_argument("--retrieval-only", action="store_true", help="no generation: hit@1, hit@k and MRR of the expected sources")
    p.add_argument("--no-follow-up", action="store_true", help="no second search for a question that names something by description")
    p.set_defaults(func=cmd_eval)

    args = parser.parse_args(argv)
    settings = Settings.from_env(args.env)
    configure_logging(json_logs=settings.log_json and not args.plain_logs)
    return args.func(args, settings)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
