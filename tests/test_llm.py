"""The native Ollama client: request shape and NDJSON stream parsing, against a mocked HTTP transport."""

import json

import httpx
import pytest

from docchat.llm import OLLAMA_KEEP_ALIVE, OLLAMA_NUM_CTX, LLMError, LLMSettings, OllamaLLM, RoutingLLM, is_ollama


def _serve(handler):
    """Patch httpx.stream so OllamaLLM talks to the handler instead of the network."""
    transport = httpx.MockTransport(handler)
    real = httpx.stream

    def fake_stream(method, url, **kw):
        kw.pop("timeout", None)
        return httpx.Client(transport=transport).stream(method, url, **kw)

    httpx.stream = fake_stream
    return real


def test_ollama_stream_sends_options_and_yields_tokens(monkeypatch):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        lines = [{"message": {"content": "Hel"}}, {"message": {"content": "lo"}}, {"done": True, "prompt_eval_count": 10, "eval_count": 2}]
        return httpx.Response(200, text="\n".join(json.dumps(line) for line in lines) + "\n")

    real = _serve(handler)
    try:
        llm = OllamaLLM(num_thread=4)
        settings = LLMSettings(base_url="http://localhost:11434/v1", api_key="", model="qwen2.5:3b", temperature=0, top_p=0.9, top_k=40, max_tokens=50)
        assert "".join(llm.stream([{"role": "user", "content": "hi"}], settings)) == "Hello"
    finally:
        httpx.stream = real
    assert seen["url"] == "http://localhost:11434/api/chat"
    body = seen["body"]
    assert body["model"] == "qwen2.5:3b" and body["stream"] is True and body["keep_alive"] == OLLAMA_KEEP_ALIVE
    assert body["options"] == {"temperature": 0, "top_p": 0.9, "num_predict": 50, "num_ctx": OLLAMA_NUM_CTX, "top_k": 40, "seed": 42, "num_thread": 4}


def test_thread_count_comes_from_physical_cores_or_the_environment(monkeypatch):
    from docchat.llm import physical_cores

    monkeypatch.setenv("OLLAMA_NUM_THREAD", "7")
    assert physical_cores() == 7 and OllamaLLM().num_thread == 7
    monkeypatch.delenv("OLLAMA_NUM_THREAD")
    cores = physical_cores()  # whatever this machine has; must be a positive count or unknown
    assert cores is None or cores >= 1
    assert OllamaLLM(num_thread=0).num_thread == 0  # 0 = let Ollama choose


def test_ollama_errors_become_llm_errors():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": "model not found"})

    real = _serve(handler)
    try:
        settings = LLMSettings(base_url="http://localhost:11434/v1", api_key="", model="nope", max_tokens=5)
        with pytest.raises(LLMError, match="not found"):
            list(OllamaLLM().stream([{"role": "user", "content": "hi"}], settings))
    finally:
        httpx.stream = real


def test_routing_picks_ollama_only_for_port_11434():
    router = RoutingLLM()
    assert is_ollama("http://localhost:11434/v1") and not is_ollama("https://api.openai.com/v1")
    assert router._pick(LLMSettings(base_url="http://127.0.0.1:11434/v1", api_key="", model="m")) is router.ollama
    assert router._pick(LLMSettings(base_url="https://api.groq.com/openai/v1", api_key="k", model="m")) is router.openai
