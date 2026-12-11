"""Shared fixtures: an app built from fakes (in-memory store, deterministic embedder, canned LLM) and a temp data dir."""

from __future__ import annotations

import hashlib
import math
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from docchat.answer import AnswerEngine
from docchat.api import AppContext, create_app
from docchat.config import Settings
from docchat.db import Database
from docchat.ingest import Ingestor
from docchat.llm import LLMSettings
from docchat.retrieval import Retriever, tokenize
from docchat.store import InMemoryStore

DIM = 64


class FakeEmbedder:
    """Bag-of-words hashed into a fixed-size vector: texts that share words get similar vectors. Deterministic, no model."""

    model = "fake-embed"

    def __init__(self) -> None:
        self.calls = 0

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls += 1
        out = []
        for text in texts:
            vec = [0.0] * DIM
            for tok in tokenize(text):
                vec[int(hashlib.md5(tok.encode()).hexdigest(), 16) % DIM] += 1.0
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            out.append([v / norm for v in vec])
        return out


class FakeLLM:
    """Returns a canned answer, or the result of a function of the messages; records every call."""

    def __init__(self, answer: str | Callable[[list[dict]], str] = "The answer is 42 [1].") -> None:
        self.answer = answer
        self.calls: list[tuple[list[dict], LLMSettings]] = []

    def _text(self, messages: list[dict]) -> str:
        return self.answer(messages) if callable(self.answer) else self.answer

    def stream(self, messages: list[dict], settings: LLMSettings) -> Iterator[str]:
        self.calls.append((messages, settings))
        text = self._text(messages)
        for i in range(0, len(text), 7):
            yield text[i : i + 7]

    def complete(self, messages: list[dict], settings: LLMSettings) -> str:
        self.calls.append((messages, settings))
        return self._text(messages)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(data_dir=tmp_path / "data", min_relevance=0.2)


@pytest.fixture
def fake_llm() -> FakeLLM:
    return FakeLLM()


@pytest.fixture
def ctx(settings: Settings, fake_llm: FakeLLM, tmp_path: Path) -> AppContext:
    settings.uploads_path.mkdir(parents=True, exist_ok=True)
    db = Database(":memory:")
    store = InMemoryStore()
    embedder = FakeEmbedder()
    retriever = Retriever(db, store, embedder)
    golden_dir = tmp_path / "golden"
    golden_dir.mkdir()
    return AppContext(settings, db, store, embedder, fake_llm, retriever, Ingestor(db, store, embedder), AnswerEngine(retriever, fake_llm, settings, db.pii_vault), golden_dir)


@pytest.fixture
def client(ctx: AppContext) -> TestClient:
    return TestClient(create_app(ctx))


@pytest.fixture
def collection(client: TestClient) -> dict:
    return client.post("/api/collections", json={"name": "Test"}).json()


def upload(client: TestClient, collection_id: str, path: Path, **fields) -> dict:
    data = {"strategy": "recursive", "chunk_size": "400", "overlap": "60", "metadata": "{}"}
    data.update({k: str(v) for k, v in fields.items()})
    with path.open("rb") as f:
        response = client.post(f"/api/collections/{collection_id}/documents", files={"file": (path.name, f)}, data=data)
    assert response.status_code == 201, response.text
    return response.json()


def sse_events(text: str) -> list[tuple[str, dict]]:
    """Parse a server-sent-events body into (event, data) pairs."""
    import json

    events = []
    for block in text.strip().split("\n\n"):
        name, data = "", "{}"
        for line in block.splitlines():
            if line.startswith("event: "):
                name = line[7:]
            elif line.startswith("data: "):
                data = line[6:]
        if name:
            events.append((name, json.loads(data)))
    return events


@pytest.fixture
def handbook(tmp_path: Path) -> Path:
    path = tmp_path / "handbook.md"
    path.write_text(
        "# Employee Handbook\n\n## Leave\n\nEmployees accrue 1.5 days of paid leave per month, up to a maximum balance of 30 days. "
        "Unused leave above 30 days lapses on 31 March each year.\n\nLeave requests must be submitted in the HR portal at least 3 working days in advance. "
        "Requests of more than 5 consecutive days need approval from the department head.\n\n## Working hours\n\nCore hours are 11:00 to 16:00. "
        "The standard working day is 9:30 to 18:30 with a one hour lunch break.\n\n## Allowances\n\n| City tier | Hotel per night | Meals per day |\n|---|---|---|\n| Metro | INR 4,000 | INR 800 |\n| Tier 2 | INR 2,500 | INR 600 |\n",
        encoding="utf-8",
    )
    return path
