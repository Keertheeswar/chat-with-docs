"""Chat completions with streaming: Ollama's native API for a local model, the OpenAI-compatible API for everything else.

Ollama also speaks the OpenAI protocol, but that layer ignores ``options`` and ``keep_alive``: the context window
stays at Ollama's 4096-token default (a long prompt is then silently cut from the front, system prompt first) and
the model is unloaded five minutes after the last question, so the next one pays the reload. The native ``/api/chat``
call sets both. The UI can override the endpoint, key and model per request; a key supplied by the browser is used
for that request only and is never stored or logged.
"""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol

import httpx
from openai import APIConnectionError, APIStatusError, OpenAI

log = logging.getLogger(__name__)

OLLAMA_NUM_CTX = 4096  # system prompt + 3,200 characters of passages + trimmed history + a 400-token answer fit with room
OLLAMA_KEEP_ALIVE = "30m"


def physical_cores() -> int | None:
    """Physical core count from /proc/cpuinfo (Linux), else None.

    Ollama's default thread count was measured at 52 tokens/s of prompt reading on an i5-1235U (2 performance + 8
    efficiency cores, 12 hardware threads); the same prompt read at 93 tokens/s with 10 threads and generation fell to
    3 tokens/s with 12, because two threads on one core fight for its vector units. OLLAMA_NUM_THREAD overrides.
    """
    override = os.getenv("OLLAMA_NUM_THREAD")
    if override:
        return int(override)
    try:
        cores: set[tuple[str, str]] = set()
        physical = core = ""
        for line in open("/proc/cpuinfo", encoding="utf-8"):
            key, _, value = line.partition(":")
            key = key.strip()
            if key == "physical id":
                physical = value.strip()
            elif key == "core id":
                core = value.strip()
            elif key == "":
                if core:
                    cores.add((physical, core))
                physical = core = ""
        return len(cores) or None
    except OSError:
        return None


def is_ollama(base_url: str) -> bool:
    return ":11434" in base_url


def ollama_root(base_url: str) -> str:
    root = base_url.rstrip("/")
    return root[: -len("/v1")] if root.endswith("/v1") else root


@dataclass(frozen=True)
class LLMSettings:
    """Everything that decides which model answers and how it samples. Shown in the UI with a 'why' for each knob."""

    base_url: str
    api_key: str
    model: str
    temperature: float = 0.0  # greedy: the same question on the same passages gives the same answer
    top_p: float = 0.9
    top_k: int | None = None  # token-sampling top-k; Ollama only (the OpenAI API has no such parameter)
    max_tokens: int = 400
    seed: int | None = 42  # fixes what sampling remains (ties, a temperature above 0); None leaves it to the server

    def public(self) -> dict:
        """Settings safe to persist on a message: no key."""
        return {"base_url": self.base_url, "model": self.model, "temperature": self.temperature, "top_p": self.top_p, "top_k": self.top_k, "max_tokens": self.max_tokens, "seed": self.seed}


class ChatLLM(Protocol):
    def stream(self, messages: list[dict[str, str]], settings: LLMSettings) -> Iterator[str]: ...

    def complete(self, messages: list[dict[str, str]], settings: LLMSettings) -> str: ...


class LLMError(RuntimeError):
    """The model endpoint rejected the request or could not be reached."""


class OpenAICompatibleLLM:
    def __init__(self, timeout: float = 600.0, num_thread: int | None = None) -> None:
        self.timeout = timeout
        self.num_thread = physical_cores() if num_thread is None else num_thread

    def _client(self, settings: LLMSettings) -> OpenAI:
        return OpenAI(base_url=settings.base_url, api_key=settings.api_key or "none", timeout=self.timeout, max_retries=1)

    def _params(self, settings: LLMSettings) -> dict:
        params: dict = {"model": settings.model, "temperature": settings.temperature, "top_p": settings.top_p, "max_tokens": settings.max_tokens}
        if settings.top_k is not None and "11434" in settings.base_url:  # Ollama accepts top_k as an extra body field
            params["extra_body"] = {"top_k": settings.top_k}
        if settings.seed is not None:
            params["seed"] = settings.seed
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


class OllamaLLM:
    """Streams from Ollama's ``/api/chat`` (newline-delimited JSON) with an explicit context window and keep-alive."""

    def __init__(self, timeout: float = 600.0, num_thread: int | None = None) -> None:
        self.timeout = timeout
        self.num_thread = physical_cores() if num_thread is None else num_thread

    def _body(self, messages: list[dict[str, str]], settings: LLMSettings, stream: bool) -> dict:
        options = {"temperature": settings.temperature, "top_p": settings.top_p, "num_predict": settings.max_tokens, "num_ctx": OLLAMA_NUM_CTX}
        if settings.top_k is not None:
            options["top_k"] = settings.top_k
        if settings.seed is not None:
            options["seed"] = settings.seed
        if self.num_thread:
            options["num_thread"] = self.num_thread
        return {"model": settings.model, "messages": messages, "stream": stream, "options": options, "keep_alive": OLLAMA_KEEP_ALIVE}

    def stream(self, messages: list[dict[str, str]], settings: LLMSettings) -> Iterator[str]:
        url = f"{ollama_root(settings.base_url)}/api/chat"
        try:
            with httpx.stream("POST", url, json=self._body(messages, settings, True), timeout=self.timeout) as response:
                if response.status_code != 200:
                    response.read()
                    raise LLMError(_describe_http(response.status_code, response.text, settings))
                for line in response.iter_lines():
                    if not line.strip():
                        continue
                    event = json.loads(line)
                    if event.get("error"):
                        raise LLMError(f"Ollama: {event['error']}")
                    text = (event.get("message") or {}).get("content")
                    if text:
                        yield text
                    if event.get("done"):
                        log.info("ollama done model=%s prompt_tokens=%s answer_tokens=%s prompt_ms=%s answer_ms=%s", settings.model, event.get("prompt_eval_count"),
                                 event.get("eval_count"), _ns_to_ms(event.get("prompt_eval_duration")), _ns_to_ms(event.get("eval_duration")))
        except httpx.HTTPError as exc:
            raise LLMError(f"could not reach {settings.base_url}: {exc}") from exc

    def complete(self, messages: list[dict[str, str]], settings: LLMSettings) -> str:
        return "".join(self.stream(messages, settings))


class RoutingLLM:
    """Picks the client from the base URL: Ollama natively, anything else through the OpenAI protocol."""

    def __init__(self, timeout: float = 600.0) -> None:
        self.ollama = OllamaLLM(timeout)
        self.openai = OpenAICompatibleLLM(timeout)

    def _pick(self, settings: LLMSettings) -> ChatLLM:
        return self.ollama if is_ollama(settings.base_url) else self.openai

    def stream(self, messages: list[dict[str, str]], settings: LLMSettings) -> Iterator[str]:
        return self._pick(settings).stream(messages, settings)

    def complete(self, messages: list[dict[str, str]], settings: LLMSettings) -> str:
        return self._pick(settings).complete(messages, settings)


def _ns_to_ms(ns: int | None) -> int | None:
    return None if ns is None else int(ns / 1_000_000)


def _describe_http(status: int, text: str, settings: LLMSettings) -> str:
    if status == 404:
        return f"model '{settings.model}' was not found at {settings.base_url}"
    return f"the endpoint returned HTTP {status}: {text[:200]}"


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
