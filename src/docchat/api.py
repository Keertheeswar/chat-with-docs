"""HTTP API (FastAPI). Routes are thin: validate, call the library, shape the response.

All state lives in ``AppContext`` so tests build the app with fakes (in-memory store, fake embedder, fake LLM)
and the production entry point builds it with Chroma and Ollama. Answers stream as server-sent events so the UI
can show the retrieval stage, the sources and the tokens as they arrive from a CPU model.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import shutil
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from . import __version__, observability, pii
from .answer import AnswerEngine, AskRequest
from .chunking import STRATEGIES, ChunkingConfig
from .config import Settings
from .db import Database
from .embeddings import Embedder, OpenAIEmbedder
from .evaluation import GoldenSet, list_golden, load_golden, run_eval, summarise
from .extract import ocr_available
from .ids import new_id
from .ingest import IngestOptions, Ingestor
from .llm import ChatLLM, LLMError, LLMSettings, RoutingLLM, list_ollama_models
from .metadata import documents_in_scope, folder_descendants, resolve_scope, with_folder_metadata
from .metadata import facets as metadata_facets
from .metadata import normalise as normalise_metadata
from .retrieval import MODES, RetrievalSettings, Retriever
from .store import ChromaStore, VectorStore

log = logging.getLogger(__name__)
_PDFIUM_LOCK = threading.Lock()
GOLDEN_DIR = Path(__file__).resolve().parents[2] / "eval"


@dataclass
class AppContext:
    settings: Settings
    db: Database
    store: VectorStore
    embedder: Embedder
    llm: ChatLLM
    retriever: Retriever
    ingestor: Ingestor
    engine: AnswerEngine
    golden_dir: Path = GOLDEN_DIR

    @classmethod
    def build(cls, settings: Settings) -> AppContext:
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        settings.uploads_path.mkdir(parents=True, exist_ok=True)
        db = Database(settings.sqlite_path)
        store = ChromaStore(settings.chroma_path)
        embedder = OpenAIEmbedder(settings.llm_base_url, settings.llm_api_key, settings.embedding_model, batch_size=settings.embedding_batch_size, timeout=settings.timeout_seconds)
        llm = RoutingLLM(timeout=settings.timeout_seconds)
        retriever = Retriever(db, store, embedder)
        return cls(settings, db, store, embedder, llm, retriever, Ingestor(db, store, embedder), AnswerEngine(retriever, llm, settings, db.pii_vault))


# ------------------------------------------------------------------------------------------- request models


class CollectionIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class ConversationIn(BaseModel):
    title: str = Field(default="", max_length=120)
    document_ids: list[str] | None = None  # the knowledge this chat may use: documents picked one by one ...
    folder_ids: list[str] | None = None  # ... and whole folders (sub-folders included); both empty = everything


class ConversationPatch(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    document_ids: list[str] | None = None
    folder_ids: list[str] | None = None


class FolderIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    parent_id: str | None = None
    metadata: dict = Field(default_factory=dict)


class FolderPatch(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    parent_id: str | None = None
    move_to_root: bool = False  # parent_id=None cannot express "move to root" on its own
    metadata: dict | None = None


class DocumentPatch(BaseModel):
    metadata: dict | None = None
    folder_id: str | None = None
    move_to_root: bool = False


class MetadataIn(BaseModel):
    metadata: dict


class RetrievalIn(BaseModel):
    mode: str = "hybrid"
    top_k: int = Field(default=5, ge=1, le=20)
    document_ids: list[str] | None = None  # explicit per-question scope; None = the chat's own selection
    folder_ids: list[str] | None = None
    filters: dict | None = None  # {"category": "HR", "tags": ["policy"]}
    follow_up: bool = True  # a second search when the question names something by description


class LLMIn(BaseModel):
    base_url: str | None = None  # None = server default (Ollama)
    model: str | None = None
    temperature: float = Field(default=0.0, ge=0, le=2)
    top_p: float = Field(default=0.9, gt=0, le=1)
    top_k: int | None = Field(default=None, ge=1, le=200)
    max_tokens: int = Field(default=400, ge=50, le=4000)


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    retrieval: RetrievalIn = RetrievalIn()
    llm: LLMIn = LLMIn()
    reveal_pii: bool = True  # placeholders in the answer and passages are swapped back for the uploaded values


class FeedbackIn(BaseModel):
    feedback: int | None = Field(default=None, ge=-1, le=1)


class ModelTestIn(BaseModel):
    base_url: str
    model: str


class EvalIn(BaseModel):
    golden: str
    retrieval: RetrievalIn = RetrievalIn()
    llm: LLMIn = LLMIn()


# ------------------------------------------------------------------------------------------------- helpers


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def failed_turn(ctx: AppContext, assistant_id: str, conversation_id: str, message: str) -> dict:
    """Record a failed answer as an assistant message so the question is not left without a reply.

    The chat shows the failure in place after a reload instead of a dangling question, and the message's trace marks
    it so without_failed_turns() keeps the pair out of the history sent to the model.
    """
    observability.ANSWERS.labels("error").inc()
    saved = ctx.db.add_message(assistant_id, conversation_id, "assistant", f"The model did not answer: {message}", trace={"error": message})
    return {"message": message, "assistant_message": saved}


def without_failed_turns(messages: list[dict]) -> list[dict]:
    """Drop failed assistant replies and the questions that led to them: neither is a turn the model should see."""
    kept: list[dict] = []
    for m in messages:
        if m["role"] == "assistant" and (m.get("trace") or {}).get("error"):
            if kept and kept[-1]["role"] == "user":
                kept.pop()
            continue
        kept.append(m)
    return kept


def check_base_url(base_url: str, s: Settings) -> str:
    """A client may point the model at another server, but not at this machine or its network.

    The server makes the HTTP call, so an unchecked URL would let any page that can reach the API probe local
    services and cloud metadata addresses through it. The configured default always passes; other hosts must be
    public, or listed in LLM_ALLOWED_HOSTS. A public name that resolves to a private address is not caught here.
    """
    if base_url == s.llm_base_url:
        return base_url
    parts = urlsplit(base_url)
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https") or not host:
        raise HTTPException(422, "base_url must be an http(s) URL with a host")
    if host in s.llm_allowed_hosts:
        return base_url
    try:
        local = not ipaddress.ip_address(host).is_global
    except ValueError:
        local = host == "localhost" or "." not in host or host.endswith((".localhost", ".local", ".internal", ".lan", ".home"))
    if local:
        raise HTTPException(422, f"base_url host '{host}' is on the server's own network; add it to LLM_ALLOWED_HOSTS to allow it")
    return base_url


def llm_settings(ctx: AppContext, body: LLMIn, api_key: str | None) -> LLMSettings:
    s = ctx.settings
    base_url = check_base_url((body.base_url or s.llm_base_url).strip(), s)
    using_default = base_url == s.llm_base_url
    return LLMSettings(
        base_url=base_url, api_key=(api_key or (s.llm_api_key if using_default else "")), model=(body.model or s.llm_model).strip(),
        temperature=body.temperature, top_p=body.top_p, top_k=body.top_k, max_tokens=body.max_tokens,
    )


def retrieval_settings(ctx: AppContext, collection_id: str, body: RetrievalIn) -> RetrievalSettings:
    if body.mode not in MODES:
        raise HTTPException(422, f"retrieval mode must be one of {MODES}")
    folders = ctx.db.list_folders(collection_id)
    documents = with_folder_metadata(ctx.db.list_documents(collection_id), folders)
    doc_scope = documents_in_scope(documents, folders, body.document_ids, body.folder_ids)
    scope = resolve_scope(documents, ctx.db.chunk_scope_rows(collection_id), body.filters, doc_scope)
    return RetrievalSettings(mode=body.mode, top_k=body.top_k, chunk_ids=scope, follow_up=body.follow_up)


def require_collection(ctx: AppContext, collection_id: str) -> dict:
    coll = ctx.db.get_collection(collection_id)
    if coll is None:
        raise HTTPException(404, "collection not found")
    return coll


def create_app(ctx: AppContext, frontend_dist: Path | None = None) -> FastAPI:
    app = FastAPI(title="Chat with your documents", version=__version__)
    app.add_middleware(CORSMiddleware, allow_origins=list(ctx.settings.cors_origins), allow_methods=["*"], allow_headers=["*"])

    def get_ctx() -> AppContext:
        return ctx

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = request.headers.get("x-request-id") or new_id("req")
        token = observability.request_id_var.set(request_id)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            observability.request_id_var.reset(token)
        route = request.scope.get("route")
        path = getattr(route, "path", request.url.path)
        observability.HTTP_REQUESTS.labels(path, request.method, response.status_code).inc()
        observability.HTTP_LATENCY.labels(path).observe(time.perf_counter() - started)
        response.headers["x-request-id"] = request_id
        return response

    # ------------------------------------------------------------------ health, models, metrics

    @app.get("/api/health")
    def health(ctx: AppContext = Depends(get_ctx)):
        s = ctx.settings
        models = list_ollama_models(s.llm_base_url)
        return {
            "status": "ok", "version": __version__, "llm_base_url": s.llm_base_url, "llm_model": s.llm_model, "embedding_model": s.embedding_model,
            "ollama_reachable": bool(models), "ocr_available": ocr_available(), "strategies": list(STRATEGIES), "retrieval_modes": list(MODES),
            "defaults": {"context_budget_chars": s.context_budget_chars, "min_relevance": s.min_relevance, "history_turns": s.history_turns, "max_upload_mb": s.max_upload_mb},
        }

    @app.get("/api/models")
    def models(ctx: AppContext = Depends(get_ctx)):
        return {"default": {"base_url": ctx.settings.llm_base_url, "model": ctx.settings.llm_model}, "ollama": list_ollama_models(ctx.settings.llm_base_url)}

    @app.post("/api/models/test")
    def test_model(body: ModelTestIn, ctx: AppContext = Depends(get_ctx), x_llm_api_key: str | None = Header(default=None)):
        settings = llm_settings(ctx, LLMIn(base_url=body.base_url, model=body.model, max_tokens=50), x_llm_api_key)
        started = time.perf_counter()
        try:
            text = ctx.llm.complete([{"role": "user", "content": "Reply with the single word OK."}], settings)
        except LLMError as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True, "reply": text.strip()[:80], "seconds": round(time.perf_counter() - started, 1)}

    @app.get("/metrics")
    def metrics():
        payload, content_type = observability.metrics_payload()
        return Response(payload, media_type=content_type)

    # ------------------------------------------------------------------ collections

    @app.get("/api/collections")
    def list_collections(ctx: AppContext = Depends(get_ctx)):
        return ctx.db.list_collections()

    @app.post("/api/collections", status_code=201)
    def create_collection(body: CollectionIn, ctx: AppContext = Depends(get_ctx)):
        if any(c["name"].lower() == body.name.strip().lower() for c in ctx.db.list_collections()):
            raise HTTPException(409, "a collection with that name exists")
        return ctx.db.create_collection(new_id("col"), body.name.strip(), ctx.embedder.model)

    @app.delete("/api/collections/{collection_id}", status_code=204)
    def delete_collection(collection_id: str, ctx: AppContext = Depends(get_ctx)):
        require_collection(ctx, collection_id)
        ctx.store.drop(collection_id)
        ctx.db.delete_collection(collection_id)
        ctx.retriever.invalidate(collection_id)
        shutil.rmtree(ctx.settings.uploads_path / collection_id, ignore_errors=True)
        return Response(status_code=204)

    # ------------------------------------------------------------------ documents

    @app.get("/api/collections/{collection_id}/documents")
    def list_documents(collection_id: str, ctx: AppContext = Depends(get_ctx)):
        require_collection(ctx, collection_id)
        return ctx.db.list_documents(collection_id)

    @app.post("/api/collections/{collection_id}/documents", status_code=201)
    async def upload_document(
        collection_id: str, file: UploadFile = File(...), strategy: str = Form("recursive"), chunk_size: int = Form(1000), overlap: int = Form(150),
        mask_pii: bool = Form(True), ocr: bool = Form(True), metadata: str = Form("{}"), folder_id: str = Form(""), ctx: AppContext = Depends(get_ctx),
    ):
        coll = require_collection(ctx, collection_id)
        folder_id = folder_id.strip() or None
        if folder_id is not None:
            folder = ctx.db.get_folder(folder_id)
            if folder is None or folder["collection_id"] != collection_id:
                raise HTTPException(422, "folder not found in this collection")
        if coll["embedding_model"] != ctx.embedder.model:
            raise HTTPException(409, f"collection was built with embedding model '{coll['embedding_model']}', server uses '{ctx.embedder.model}'")
        filename = Path(file.filename or "upload").name
        suffix = Path(filename).suffix.lower()
        if suffix not in ctx.settings.allowed_extensions:
            raise HTTPException(415, f"unsupported file type {suffix!r}; allowed: {', '.join(ctx.settings.allowed_extensions)}")
        try:
            chunking = ChunkingConfig(strategy=strategy, chunk_size=chunk_size, overlap=overlap)
            user_metadata = normalise_metadata(json.loads(metadata or "{}"))
        except (ValueError, TypeError) as exc:
            raise HTTPException(422, str(exc)) from exc
        document_id = new_id("doc")
        target_dir = ctx.settings.uploads_path / collection_id
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / f"{document_id}{suffix}"
        limit = ctx.settings.max_upload_mb * 1024 * 1024
        written = 0
        with target.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                written += len(chunk)
                if written > limit:
                    out.close()
                    target.unlink(missing_ok=True)
                    raise HTTPException(413, f"file larger than {ctx.settings.max_upload_mb} MB")
                out.write(chunk)
        options = IngestOptions(chunking=chunking, mask_pii=mask_pii, ocr=ocr, metadata=user_metadata, folder_id=folder_id)
        try:
            # The route is async for the streamed file read; the ingest (embedding HTTP calls, OCR) is synchronous and
            # runs in the threadpool so other requests, including answers mid-stream, keep moving during an upload.
            result = await run_in_threadpool(
                ctx.ingestor.ingest, collection_id, target, filename=filename, content_type=file.content_type or "application/octet-stream", options=options, document_id=document_id,
            )
        except Exception as exc:
            observability.INGESTED_DOCUMENTS.labels("failed").inc()
            ctx.ingestor.delete_document(document_id)  # rows and any vectors already stored go; the reason goes back to the client
            target.unlink(missing_ok=True)
            raise HTTPException(422, f"could not ingest {filename}: {exc}") from exc
        observability.INGESTED_DOCUMENTS.labels("ready").inc()
        observability.INGESTED_CHUNKS.inc(result.chunk_count)
        ctx.retriever.invalidate(collection_id)
        doc = ctx.db.get_document(document_id)
        return {**doc, "ingest": result.__dict__}

    @app.get("/api/documents/{document_id}")
    def get_document(document_id: str, ctx: AppContext = Depends(get_ctx)):
        doc = ctx.db.get_document(document_id)
        if doc is None:
            raise HTTPException(404, "document not found")
        return doc

    @app.get("/api/documents/{document_id}/chunks")
    def document_chunks(document_id: str, ctx: AppContext = Depends(get_ctx)):
        if ctx.db.get_document(document_id) is None:
            raise HTTPException(404, "document not found")
        return [{k: v for k, v in c.items() if k != "embed_text"} for c in ctx.db.chunks_for_document(document_id)]

    @app.patch("/api/chunks/{chunk_id}")
    def update_chunk_metadata(chunk_id: str, body: MetadataIn, ctx: AppContext = Depends(get_ctx)):
        """Metadata on one chunk: adds to or overrides the document's for scoping. Title is document-level only."""
        chunk = ctx.db.get_chunk(chunk_id)
        if chunk is None:
            raise HTTPException(404, "chunk not found")
        try:
            metadata = normalise_metadata(body.metadata)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        metadata.pop("title", None)
        ctx.db.update_chunk_metadata(chunk_id, metadata)
        return {k: v for k, v in ctx.db.get_chunk(chunk_id).items() if k != "embed_text"}

    @app.get("/api/collections/{collection_id}/facets")
    def collection_facets(collection_id: str, folder_ids: str = "", document_ids: str = "", ctx: AppContext = Depends(get_ctx)):
        """Categories and tags present on any document or chunk, for the filter chips in the chat.

        ``folder_ids`` and ``document_ids`` (comma-separated) narrow the chips to a chat's own knowledge.
        """
        require_collection(ctx, collection_id)
        folders = ctx.db.list_folders(collection_id)
        documents = with_folder_metadata(ctx.db.list_documents(collection_id), folders)
        scope = documents_in_scope(documents, folders, [d for d in document_ids.split(",") if d], [f for f in folder_ids.split(",") if f])
        return metadata_facets(documents, ctx.db.chunk_scope_rows(collection_id), scope)

    @app.api_route("/api/documents/{document_id}/file", methods=["GET", "HEAD"])  # HEAD lets the UI check that the original was kept
    def document_file(document_id: str, ctx: AppContext = Depends(get_ctx)):
        doc = ctx.db.get_document(document_id)
        if doc is None:
            raise HTTPException(404, "document not found")
        path = ctx.settings.uploads_path / doc["collection_id"] / f"{document_id}{Path(doc['filename']).suffix.lower()}"
        if not path.exists():
            raise HTTPException(404, "file not stored")
        return FileResponse(path, filename=doc["filename"], media_type=doc["content_type"])

    @app.api_route("/api/documents/{document_id}/pages/{page}.png", methods=["GET", "HEAD"])
    def document_page_image(document_id: str, page: int, ctx: AppContext = Depends(get_ctx)):
        """One PDF page rendered to PNG, so the viewer can show the original in any browser (headless ones have no PDF plugin).

        Uses pypdfium2 from the optional OCR extra; without it the UI falls back to the browser's own PDF viewer.
        """
        doc = ctx.db.get_document(document_id)
        if doc is None:
            raise HTTPException(404, "document not found")
        path = ctx.settings.uploads_path / doc["collection_id"] / f"{document_id}{Path(doc['filename']).suffix.lower()}"
        if path.suffix != ".pdf" or not path.exists():
            raise HTTPException(404, "no PDF stored for this document")
        try:
            import pypdfium2 as pdfium
        except ImportError as exc:
            raise HTTPException(501, "page rendering needs the [ocr] extra (pypdfium2)") from exc
        import io

        with _PDFIUM_LOCK:  # pdfium is not thread-safe: two pages rendered at once aborted the process
            pdf = pdfium.PdfDocument(str(path))
            if not 1 <= page <= len(pdf):
                raise HTTPException(404, f"page {page} is outside 1..{len(pdf)}")
            image = pdf[page - 1].render(scale=1.6).to_pil()
            pdf.close()
        buf = io.BytesIO()
        image.save(buf, format="PNG")
        return Response(buf.getvalue(), media_type="image/png", headers={"cache-control": "private, max-age=3600"})

    @app.patch("/api/documents/{document_id}")
    def update_document(document_id: str, body: DocumentPatch, ctx: AppContext = Depends(get_ctx)):
        """Edit a document's metadata, or move it to another folder (or back to the root with move_to_root)."""
        doc = ctx.db.get_document(document_id)
        if doc is None:
            raise HTTPException(404, "document not found")
        fields: dict = {}
        if body.metadata is not None:
            try:
                metadata = normalise_metadata(body.metadata)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
            fields.update(metadata=metadata, title=metadata.get("title") or doc["title"])
        if body.move_to_root:
            fields["folder_id"] = None
        elif body.folder_id is not None:
            folder = ctx.db.get_folder(body.folder_id)
            if folder is None or folder["collection_id"] != doc["collection_id"]:
                raise HTTPException(422, "folder not found in this collection")
            fields["folder_id"] = body.folder_id
        if fields:
            ctx.db.update_document(document_id, **fields)
        return ctx.db.get_document(document_id)

    # ------------------------------------------------------------------ folders (the knowledge garden)

    @app.get("/api/collections/{collection_id}/folders")
    def list_folders(collection_id: str, ctx: AppContext = Depends(get_ctx)):
        require_collection(ctx, collection_id)
        return ctx.db.list_folders(collection_id)

    def folder_in_collection(ctx: AppContext, collection_id: str, folder_id: str | None) -> None:
        if folder_id is None:
            return
        folder = ctx.db.get_folder(folder_id)
        if folder is None or folder["collection_id"] != collection_id:
            raise HTTPException(422, "parent folder not found in this collection")

    @app.post("/api/collections/{collection_id}/folders", status_code=201)
    def create_folder(collection_id: str, body: FolderIn, ctx: AppContext = Depends(get_ctx)):
        """A folder groups documents and carries metadata that every document under it inherits."""
        require_collection(ctx, collection_id)
        folder_in_collection(ctx, collection_id, body.parent_id)
        try:
            metadata = normalise_metadata(body.metadata)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        metadata.pop("title", None)
        return ctx.db.create_folder(new_id("fld"), collection_id, body.name.strip(), body.parent_id, metadata)

    @app.patch("/api/folders/{folder_id}")
    def update_folder(folder_id: str, body: FolderPatch, ctx: AppContext = Depends(get_ctx)):
        folder = ctx.db.get_folder(folder_id)
        if folder is None:
            raise HTTPException(404, "folder not found")
        fields: dict = {}
        if body.name is not None and body.name.strip():
            fields["name"] = body.name.strip()
        if body.metadata is not None:
            try:
                fields["metadata"] = normalise_metadata(body.metadata)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
            fields["metadata"].pop("title", None)
        if body.move_to_root:
            fields["parent_id"] = None
        elif body.parent_id is not None:
            if body.parent_id == folder_id or body.parent_id in folder_descendants_of(ctx, folder):
                raise HTTPException(422, "a folder cannot be moved inside itself")
            folder_in_collection(ctx, folder["collection_id"], body.parent_id)
            fields["parent_id"] = body.parent_id
        if fields:
            ctx.db.update_folder(folder_id, **fields)
        return ctx.db.get_folder(folder_id)

    def folder_descendants_of(ctx: AppContext, folder: dict) -> set[str]:
        return folder_descendants(ctx.db.list_folders(folder["collection_id"]), [folder["id"]]) - {folder["id"]}

    @app.delete("/api/folders/{folder_id}", status_code=204)
    def delete_folder(folder_id: str, ctx: AppContext = Depends(get_ctx)):
        """Removes the folder only: its documents and sub-folders move up one level."""
        if ctx.db.get_folder(folder_id) is None:
            raise HTTPException(404, "folder not found")
        ctx.db.delete_folder(folder_id)
        return Response(status_code=204)

    @app.delete("/api/documents/{document_id}", status_code=204)
    def delete_document(document_id: str, ctx: AppContext = Depends(get_ctx)):
        doc = ctx.db.get_document(document_id)
        if doc is None:
            raise HTTPException(404, "document not found")
        ctx.ingestor.delete_document(document_id)
        ctx.retriever.invalidate(doc["collection_id"])
        (ctx.settings.uploads_path / doc["collection_id"] / f"{document_id}{Path(doc['filename']).suffix.lower()}").unlink(missing_ok=True)
        return Response(status_code=204)

    # ------------------------------------------------------------------ conversations and questions

    @app.get("/api/collections/{collection_id}/conversations")
    def list_conversations(collection_id: str, ctx: AppContext = Depends(get_ctx)):
        require_collection(ctx, collection_id)
        return ctx.db.list_conversations(collection_id)

    def check_document_ids(collection_id: str, ids: list[str] | None) -> list[str]:
        known = {d["id"] for d in ctx.db.list_documents(collection_id)}
        unknown = [i for i in (ids or []) if i not in known]
        if unknown:
            raise HTTPException(422, f"documents not in this collection: {', '.join(unknown)}")
        return list(dict.fromkeys(ids or []))

    def check_folder_ids(collection_id: str, ids: list[str] | None) -> list[str]:
        known = {f["id"] for f in ctx.db.list_folders(collection_id)}
        unknown = [i for i in (ids or []) if i not in known]
        if unknown:
            raise HTTPException(422, f"folders not in this collection: {', '.join(unknown)}")
        return list(dict.fromkeys(ids or []))

    @app.post("/api/collections/{collection_id}/conversations", status_code=201)
    def create_conversation(collection_id: str, body: ConversationIn, ctx: AppContext = Depends(get_ctx)):
        require_collection(ctx, collection_id)
        return ctx.db.create_conversation(
            new_id("conv"), collection_id, body.title.strip() or "New chat",
            check_document_ids(collection_id, body.document_ids), check_folder_ids(collection_id, body.folder_ids),
        )

    @app.patch("/api/conversations/{conversation_id}")
    def update_conversation(conversation_id: str, body: ConversationPatch, ctx: AppContext = Depends(get_ctx)):
        """Rename a chat or change which documents it may draw on. The scope applies to every later question."""
        conv = ctx.db.get_conversation(conversation_id)
        if conv is None:
            raise HTTPException(404, "conversation not found")
        fields: dict = {}
        if body.title is not None and body.title.strip():
            fields["title"] = body.title.strip()
        if body.document_ids is not None:
            fields["document_ids"] = check_document_ids(conv["collection_id"], body.document_ids)
        if body.folder_ids is not None:
            fields["folder_ids"] = check_folder_ids(conv["collection_id"], body.folder_ids)
        if fields:
            ctx.db.update_conversation(conversation_id, **fields)
        return ctx.db.get_conversation(conversation_id)

    @app.get("/api/conversations/{conversation_id}")
    def get_conversation(conversation_id: str, ctx: AppContext = Depends(get_ctx)):
        conv = ctx.db.get_conversation(conversation_id)
        if conv is None:
            raise HTTPException(404, "conversation not found")
        return {**conv, "messages": ctx.db.list_messages(conversation_id)}

    @app.delete("/api/conversations/{conversation_id}", status_code=204)
    def delete_conversation(conversation_id: str, ctx: AppContext = Depends(get_ctx)):
        if ctx.db.get_conversation(conversation_id) is None:
            raise HTTPException(404, "conversation not found")
        ctx.db.delete_conversation(conversation_id)
        return Response(status_code=204)

    @app.post("/api/conversations/{conversation_id}/ask")
    def ask(conversation_id: str, body: AskIn, ctx: AppContext = Depends(get_ctx), x_llm_api_key: str | None = Header(default=None)):
        conv = ctx.db.get_conversation(conversation_id)
        if conv is None:
            raise HTTPException(404, "conversation not found")
        if body.retrieval.document_ids is None and body.retrieval.folder_ids is None:  # the chat's own knowledge selection
            body.retrieval.document_ids, body.retrieval.folder_ids = conv.get("document_ids") or [], conv.get("folder_ids") or []
        retrieval = retrieval_settings(ctx, conv["collection_id"], body.retrieval)
        llm = llm_settings(ctx, body.llm, x_llm_api_key)
        # Earlier answers were saved with the real values shown; the model gets them back as the same keyed placeholders
        # it saw in the passages, so nothing from the vault reaches it through the history either.
        history = [{"role": m["role"], "content": pii.mask(m["content"], keyed=True).text} for m in without_failed_turns(ctx.db.list_messages(conversation_id))]
        user_msg = ctx.db.add_message(new_id("msg"), conversation_id, "user", body.question.strip())
        if conv["title"] == "New chat":
            ctx.db.execute("UPDATE conversations SET title = ? WHERE id = ?", (body.question.strip()[:60], conversation_id))
        assistant_id = new_id("msg")
        request = AskRequest(conv["collection_id"], body.question.strip(), history, retrieval, llm, body.reveal_pii)

        def stream() -> Iterator[str]:
            yield sse("start", {"user_message_id": user_msg["id"], "assistant_message_id": assistant_id})
            try:
                for event in ctx.engine.ask(request):
                    if event.type == "done":
                        trace = event.data["trace"]
                        for stage, ms in trace["timings_ms"].items():
                            observability.STAGE_SECONDS.labels(stage).observe(ms / 1000)
                        observability.ANSWERS.labels("refused" if event.data["refused"] else "answered").inc()
                        saved = ctx.db.add_message(assistant_id, conversation_id, "assistant", event.data["answer"], sources=event.data["sources"], trace=trace,
                                                   settings={"retrieval": retrieval.public(), "llm": llm.public()})
                        log.info("answered conversation=%s refused=%s retrieval_ms=%s generation_ms=%s", conversation_id, event.data["refused"],
                                 trace["timings_ms"].get("retrieval"), trace["timings_ms"].get("generation"))
                        yield sse("done", {**event.data, "message": saved})
                    else:
                        yield sse(event.type, event.data)
            except LLMError as exc:
                log.warning("model error conversation=%s: %s", conversation_id, exc)
                yield sse("error", failed_turn(ctx, assistant_id, conversation_id, str(exc)))
            except Exception:
                log.exception("unexpected error while answering conversation=%s", conversation_id)
                yield sse("error", failed_turn(ctx, assistant_id, conversation_id, "unexpected error; see server logs with this request id"))

        return StreamingResponse(observability.with_request_id(assistant_id, stream()), media_type="text/event-stream",
                                 headers={"cache-control": "no-cache", "x-accel-buffering": "no", "x-request-id": assistant_id})

    @app.post("/api/messages/{message_id}/feedback")
    def feedback(message_id: str, body: FeedbackIn, ctx: AppContext = Depends(get_ctx)):
        if ctx.db.one("SELECT id FROM messages WHERE id = ?", (message_id,)) is None:
            raise HTTPException(404, "message not found")
        ctx.db.set_feedback(message_id, body.feedback)
        return {"id": message_id, "feedback": body.feedback}

    # ------------------------------------------------------------------ evaluation

    @app.get("/api/golden")
    def golden_sets(ctx: AppContext = Depends(get_ctx)):
        return [{"name": g.name, "description": g.description, "questions": len(g.questions), "file": g.path.name if g.path else ""} for g in list_golden(ctx.golden_dir)]

    @app.post("/api/collections/{collection_id}/eval")
    def evaluate(collection_id: str, body: EvalIn, ctx: AppContext = Depends(get_ctx), x_llm_api_key: str | None = Header(default=None)):
        require_collection(ctx, collection_id)
        golden_path = ctx.golden_dir / f"{Path(body.golden).stem}.yaml"
        if not golden_path.exists():
            raise HTTPException(404, "golden set not found")
        golden: GoldenSet = load_golden(golden_path)
        retrieval = retrieval_settings(ctx, collection_id, body.retrieval)
        llm = llm_settings(ctx, body.llm, x_llm_api_key)
        run_id = new_id("eval")

        def stream() -> Iterator[str]:
            results: list[dict] = []
            yield sse("start", {"run_id": run_id, "questions": len(golden.questions)})
            try:
                for result in run_eval(ctx.engine, collection_id, golden, retrieval, llm):
                    results.append(result)
                    yield sse("result", {"index": len(results), "result": result})
                metrics = summarise(results)
                settings = {"golden": golden.name, "retrieval": retrieval.public(), "llm": llm.public()}
                saved = ctx.db.add_eval_run(run_id, collection_id, golden.name, settings, metrics, results)
                log.info("eval run=%s accuracy=%s", run_id, metrics["accuracy_pct"])
                yield sse("done", {"run": saved})
            except LLMError as exc:
                yield sse("error", {"message": str(exc)})
            except Exception:
                log.exception("unexpected error in eval run=%s", run_id)
                yield sse("error", {"message": "unexpected error; see server logs with this request id"})

        return StreamingResponse(observability.with_request_id(run_id, stream()), media_type="text/event-stream",
                                 headers={"cache-control": "no-cache", "x-accel-buffering": "no", "x-request-id": run_id})

    @app.get("/api/collections/{collection_id}/eval/runs")
    def eval_runs(collection_id: str, ctx: AppContext = Depends(get_ctx)):
        return ctx.db.list_eval_runs(collection_id)

    @app.get("/api/eval/runs/{run_id}")
    def eval_run(run_id: str, ctx: AppContext = Depends(get_ctx)):
        run = ctx.db.get_eval_run(run_id)
        if run is None:
            raise HTTPException(404, "run not found")
        return run

    # ------------------------------------------------------------------ frontend (single-container deployment)

    if frontend_dist and (frontend_dist / "index.html").exists():
        app.mount("/assets", StaticFiles(directory=frontend_dist / "assets"), name="assets")

        dist_root = frontend_dist.resolve()

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            candidate = (dist_root / path).resolve()
            if path and candidate.is_relative_to(dist_root) and candidate.is_file():  # never a path that escapes the dist directory
                return FileResponse(candidate)
            return FileResponse(dist_root / "index.html")

    return app
