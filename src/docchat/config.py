"""Runtime settings, loaded from environment variables (optionally via a .env file).

Everything a deployment may want to change lives here, so that the code never hard-codes a host, a model or a path.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = PACKAGE_ROOT / "data"


def _env_bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    """Defaults point at a local Ollama server, so the app runs with no API key and no cost."""

    llm_base_url: str = "http://localhost:11434/v1"
    llm_api_key: str = "ollama"
    llm_model: str = "qwen2.5:3b"  # same golden-set score as qwen2.5:7b at a quarter of the time on this CPU (log 26)
    embedding_model: str = "nomic-embed-text"
    embedding_batch_size: int = 16
    timeout_seconds: float = 600.0  # a large model on a slow CPU can need minutes for a long answer
    data_dir: Path = DEFAULT_DATA_DIR
    max_upload_mb: int = 25
    allowed_extensions: tuple[str, ...] = (".pdf", ".docx", ".txt", ".md")
    context_budget_chars: int = 3200  # ~800 tokens of retrieved text per answer: on a CPU the prompt is what costs time
    min_relevance: float = 0.35  # cosine similarity of the best hit below which we refuse instead of guessing
    history_turns: int = 2  # previous question/answer pairs sent to the model
    log_json: bool = True
    cors_origins: tuple[str, ...] = field(default_factory=lambda: ("http://localhost:5173",))
    # Hosts a client may point the model at besides the configured one. The API refuses private, loopback and
    # link-local addresses otherwise, so a browser cannot use the server to reach things on its network.
    llm_allowed_hosts: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.timeout_seconds <= 0:
            raise ValueError("LLM_TIMEOUT_SECONDS must be positive")
        if self.context_budget_chars < 500:
            raise ValueError("CONTEXT_BUDGET_CHARS must be at least 500")
        if not 0 <= self.min_relevance <= 1:
            raise ValueError("MIN_RELEVANCE must be between 0 and 1")

    @property
    def sqlite_path(self) -> Path:
        return self.data_dir / "docchat.db"

    @property
    def chroma_path(self) -> Path:
        return self.data_dir / "chroma"

    @property
    def uploads_path(self) -> Path:
        return self.data_dir / "uploads"

    @classmethod
    def from_env(cls, env_file: str | Path | None = None) -> Settings:
        """Build settings from the environment. Values in a .env file never override real env vars."""
        load_dotenv(env_file)
        return cls(
            llm_base_url=os.getenv("LLM_BASE_URL", cls.llm_base_url),
            llm_api_key=os.getenv("LLM_API_KEY", cls.llm_api_key),
            llm_model=os.getenv("LLM_MODEL", cls.llm_model),
            embedding_model=os.getenv("EMBEDDING_MODEL", cls.embedding_model),
            embedding_batch_size=int(os.getenv("EMBEDDING_BATCH_SIZE", cls.embedding_batch_size)),
            timeout_seconds=float(os.getenv("LLM_TIMEOUT_SECONDS", cls.timeout_seconds)),
            data_dir=Path(os.getenv("DATA_DIR", str(cls.data_dir))),
            max_upload_mb=int(os.getenv("MAX_UPLOAD_MB", cls.max_upload_mb)),
            context_budget_chars=int(os.getenv("CONTEXT_BUDGET_CHARS", cls.context_budget_chars)),
            min_relevance=float(os.getenv("MIN_RELEVANCE", cls.min_relevance)),
            history_turns=int(os.getenv("HISTORY_TURNS", cls.history_turns)),
            log_json=_env_bool("LOG_JSON", cls.log_json),
            cors_origins=tuple(o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()),
            llm_allowed_hosts=tuple(h.strip().lower() for h in os.getenv("LLM_ALLOWED_HOSTS", "").split(",") if h.strip()),
        )
