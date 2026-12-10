"""Embeddings through any OpenAI-compatible ``/v1/embeddings`` endpoint (Ollama by default).

The embedding model is fixed per collection: vectors from two different models are not comparable, so a
collection records the model it was built with and refuses to ingest with another one.
"""

from __future__ import annotations

import math
from typing import Protocol

from openai import OpenAI


class Embedder(Protocol):
    model: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class OpenAIEmbedder:
    def __init__(self, base_url: str, api_key: str, model: str, *, batch_size: int = 16, timeout: float = 120.0) -> None:
        self.model = model
        self.batch_size = batch_size
        self._client = OpenAI(base_url=base_url, api_key=api_key, timeout=timeout, max_retries=2)

    def embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            batch = [t if t.strip() else " " for t in texts[start : start + self.batch_size]]
            response = self._client.embeddings.create(model=self.model, input=batch)
            out.extend([d.embedding for d in sorted(response.data, key=lambda d: d.index)])
        return out


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0
