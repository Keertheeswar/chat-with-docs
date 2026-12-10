"""Chat completions through any OpenAI-compatible endpoint, with streaming.

One client class serves local Ollama and hosted providers; the UI can override the endpoint, key and model per
request. A key supplied by the browser is used for that request only: it is never stored or logged.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol

import httpx
from openai import APIConnectionError, APIStatusError, OpenAI

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class LLMSettings:
    """Everything that decides which model answers and how it samples. Shown in the UI with a 'why' for each knob."""

    base_url: str
    api_key: str
    model: str
    temperature: float = 0.1  # low: grounded answers should be stable run to run
    top_p: float = 0.9
    top_k: int | None = None  # token-sampling top-k; Ollama only (the OpenAI API has no such parameter)
    max_tokens: int = 700

    def public(self) -> dict:
        """Settings safe to persist on a message: no key."""
        return {"base_url": self.base_url, "model": self.model, "temperature": self.temperature, "top_p": self.top_p, "top_k": self.top_k, "max_tokens": self.max_tokens}


class ChatLLM(Protocol):
    def stream(self, messages: list[dict[str, str]], settings: LLMSettings) -> Iterator[str]: ...

    def complete(self, messages: list[dict[str, str]], settings: LLMSettings) -> str: ...


class LLMError(RuntimeError):
    """The model endpoint rejected the request or could not be reached."""


class OpenAICompatibleLLM:
    def __init__(self, timeout: float = 600.0) -> None:
        self.timeout = timeout

    def _client(self, settings: LLMSettings) -> OpenAI:
        return OpenAI(base_url=settings.base_url, api_key=settings.api_key or "none", timeout=self.timeout, max_retries=1)

    def _params(self, settings: LLMSettings) -> dict:
        params: dict = {"model": settings.model, "temperature": settings.temperature, "top_p": settings.top_p, "max_tokens": settings.max_tokens}
        if settings.top_k is not None and "11434" in settings.base_url:  # Ollama accepts top_k as an extra body field
            params["extra_body"] = {"top_k": settings.top_k}
        return params

    def stream(self, messages: list[dict[str, str]], settings: LLMSettings) -> Iterator[str]:
        try:
            response = self._client(settings).chat.completions.create(messages=messages, stream=True, **self._params(settings))  # type: ignore[arg-type]
            for chunk in response:
                if chunk.choices and chunk.choices[0].delta and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
        except (APIConnectionError, APIStatusError) as exc:
            raise LLMError(_describe(exc, settings)) from exc

    def complete(self, messages: list[dict[str, str]], settings: LLMSettings) -> str:
        try:
            response = self._client(settings).chat.completions.create(messages=messages, **self._params(settings))  # type: ignore[arg-type]
        except (APIConnectionError, APIStatusError) as exc:
            raise LLMError(_describe(exc, settings)) from exc
        return response.choices[0].message.content or ""


def _describe(exc: Exception, settings: LLMSettings) -> str:
    if isinstance(exc, APIStatusError):
        if exc.status_code == 401:
            return f"the endpoint {settings.base_url} rejected the API key"
        if exc.status_code == 404:
            return f"model '{settings.model}' was not found at {settings.base_url}"
        return f"the endpoint returned HTTP {exc.status_code}: {exc.message}"
    return f"could not reach {settings.base_url}: {exc}"


def list_ollama_models(base_url: str, timeout: float = 5.0) -> list[dict]:
    """Chat models available on a local Ollama server (``/api/tags``); empty when the server is not an Ollama."""
    root = base_url.rstrip("/")
    root = root[: -len("/v1")] if root.endswith("/v1") else root
    try:
        response = httpx.get(f"{root}/api/tags", timeout=timeout)
        response.raise_for_status()
    except (httpx.HTTPError, ValueError) as exc:
        log.info("Ollama model list unavailable at %s: %s", root, exc)
        return []
    models = []
    for m in response.json().get("models", []):
        name = m.get("name", "")
        if "embed" in name.lower():
            continue
        models.append({"name": name, "size_gb": round(m.get("size", 0) / 1e9, 1), "family": (m.get("details") or {}).get("family", "")})
    return sorted(models, key=lambda m: m["name"])
