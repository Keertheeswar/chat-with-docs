"""Short, prefixed, URL-safe identifiers (``doc_3f9a1c2b7e4d``): readable in logs and in the UI, unguessable enough."""

from __future__ import annotations

import secrets


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(6)}"
