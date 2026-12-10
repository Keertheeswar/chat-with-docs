"""User metadata on documents, and the filters that scope retrieval to a subset of documents.

Metadata is a flat dict: ``title``, ``category``, ``date`` (strings), ``tags`` (list of strings) and any other
string key the user adds. A filter matches a document when every given key matches: ``tags`` must intersect,
other keys compare case-insensitively. Filters narrow the search space before ranking, which raises precision
(the model never sees passages from the wrong department); at this scale they do not change speed.
"""

from __future__ import annotations

RESERVED = ("title", "category", "date", "tags")
MAX_KEYS = 20
MAX_VALUE_CHARS = 200


def normalise(metadata: dict | None) -> dict:
    """Validate and tidy user metadata: strings trimmed, tags de-duplicated, sizes capped."""
    out: dict = {}
    for key, value in (metadata or {}).items():
        key = str(key).strip().lower()[:40]
        if not key:
            continue
        if key == "tags":
            tags = value if isinstance(value, list) else str(value).split(",")
            out["tags"] = sorted({str(t).strip().lower()[:MAX_VALUE_CHARS] for t in tags if str(t).strip()})
        elif value is not None and str(value).strip():
            out[key] = str(value).strip()[:MAX_VALUE_CHARS]
    if len(out) > MAX_KEYS:
        raise ValueError(f"at most {MAX_KEYS} metadata keys")
    return out


def matches(metadata: dict, filters: dict) -> bool:
    for key, wanted in filters.items():
        if wanted in (None, "", []):
            continue
        key = str(key).strip().lower()
        have = metadata.get(key)
        if key == "tags":
            wanted_tags = {str(t).strip().lower() for t in (wanted if isinstance(wanted, list) else str(wanted).split(","))}
            if not wanted_tags & set(have or []):
                return False
        elif have is None or str(have).strip().lower() != str(wanted).strip().lower():
            return False
    return True


def resolve_filters(documents: list[dict], filters: dict | None, document_ids: list[str] | None) -> tuple[str, ...] | None:
    """Document ids that satisfy the filters (and the explicit id list); None means 'no scope, search everything'."""
    if not filters and not document_ids:
        return None
    ids = [d["id"] for d in documents if matches(d.get("metadata") or {}, filters or {})]
    if document_ids:
        ids = [i for i in ids if i in set(document_ids)]
    return tuple(ids)
