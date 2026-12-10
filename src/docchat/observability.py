"""Structured logs with a request id, and Prometheus metrics for requests, answers, stages and ingestion.

The request id is the message id when a question is asked, so one id links the UI, the log lines and the trace.
"""

from __future__ import annotations

import contextvars
import json
import logging
import sys
import time

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

HTTP_REQUESTS = Counter("docchat_http_requests_total", "HTTP requests", ["route", "method", "status"])
HTTP_LATENCY = Histogram("docchat_http_request_seconds", "HTTP request latency", ["route"], buckets=(0.01, 0.05, 0.1, 0.5, 1, 5, 15, 60, 300))
ANSWERS = Counter("docchat_answers_total", "Questions answered by outcome", ["outcome"])  # answered | refused | error
STAGE_SECONDS = Histogram("docchat_stage_seconds", "Time per pipeline stage", ["stage"], buckets=(0.05, 0.1, 0.5, 1, 2, 5, 10, 30, 60, 120, 300))
INGESTED_DOCUMENTS = Counter("docchat_ingested_documents_total", "Documents ingested by status", ["status"])
INGESTED_CHUNKS = Counter("docchat_ingested_chunks_total", "Chunks written to the index")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created)),
            "level": record.levelname,
            "logger": record.name,
            "request_id": request_id_var.get(),
            "msg": record.getMessage(),
        }
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


class PlainFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return f"{time.strftime('%H:%M:%S', time.gmtime(record.created))} {record.levelname:<7} [{request_id_var.get()}] {record.name}: {record.getMessage()}"


def configure_logging(json_logs: bool = True, level: int = logging.INFO) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter() if json_logs else PlainFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    for noisy in ("httpx", "httpx2", "httpcore", "httpcore2", "openai", "chromadb", "uvicorn.access"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def metrics_payload() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST


def with_request_id(request_id: str, inner):
    """Wrap a generator so the request id is set on every resume.

    Starlette drives a sync streaming generator from a thread pool and each ``next()`` runs in a copy of the
    context, so a value set once at the start would not survive the first ``yield``.
    """
    iterator = iter(inner)
    while True:
        request_id_var.set(request_id)
        try:
            item = next(iterator)
        except StopIteration:
            return
        yield item
