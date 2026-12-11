"""User metadata on documents and on single chunks, and the filters that scope retrieval.

Metadata is a flat dict: ``title``, ``category``, ``date`` (strings), ``tags`` (list of strings) and any other
string key the user adds. It cascades: a folder's metadata applies to every document under it (sub-folders
included), a document's to every chunk in it, and each level can add keys or override the one above (tags are
the union of all levels). A filter matches a chunk when every given key matches
its effective metadata: ``tags`` must intersect, other keys compare case-insensitively. Filters narrow the
search space before ranking, which raises precision (the model never sees passages from the wrong department);
at this scale they do not change speed.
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


def effective(document_metadata: dict | None, chunk_metadata: dict | None) -> dict:
    """What a chunk is filtered on: the document's metadata with the chunk's own keys on top; tags are merged."""
    merged = dict(document_metadata or {})
    for key, value in (chunk_metadata or {}).items():
        if key == "tags":
            merged["tags"] = sorted(set(merged.get("tags") or []) | set(value or []))
        else:
            merged[key] = value
    return merged


def folder_chain_metadata(folders: list[dict]) -> dict[str, dict]:
    """Effective metadata per folder id: the root's, then each child's on top, down to that folder."""
    by_id = {f["id"]: f for f in folders}
    cache: dict[str, dict] = {}

    def resolve(folder_id: str, seen: frozenset[str] = frozenset()) -> dict:
        if folder_id in cache:
            return cache[folder_id]
        folder = by_id.get(folder_id)
        if folder is None or folder_id in seen:  # unknown parent or a cycle: stop here
            return {}
        parent = folder.get("parent_id")
        base = resolve(parent, seen | {folder_id}) if parent else {}
        cache[folder_id] = effective(base, folder.get("metadata") or {})
        return cache[folder_id]

    return {fid: resolve(fid) for fid in by_id}


def with_folder_metadata(documents: list[dict], folders: list[dict]) -> list[dict]:
    """Copies of the documents whose ``metadata`` already includes what their folder chain contributes."""
    chain = folder_chain_metadata(folders)
    return [{**d, "metadata": effective(chain.get(d.get("folder_id") or "", {}), d.get("metadata"))} for d in documents]


def folder_descendants(folders: list[dict], folder_ids: list[str]) -> set[str]:
    """The given folders and every folder nested under them."""
    children: dict[str | None, list[str]] = {}
    for f in folders:
        children.setdefault(f.get("parent_id"), []).append(f["id"])
    out: set[str] = set()
    stack = list(folder_ids)
    while stack:
        fid = stack.pop()
        if fid in out:
            continue
        out.add(fid)
        stack.extend(children.get(fid, []))
    return out


def documents_in_scope(documents: list[dict], folders: list[dict], document_ids: list[str] | None, folder_ids: list[str] | None) -> list[str] | None:
    """Document ids a chat may draw on: the documents picked one by one plus everything under the picked folders.

    None means the chat is not restricted. An explicit but empty selection also means unrestricted, so a new chat
    works before the user has chosen anything.
    """
    if not document_ids and not folder_ids:
        return None
    wanted_folders = folder_descendants(folders, folder_ids or [])
    picked = set(document_ids or [])
    return [d["id"] for d in documents if d["id"] in picked or (d.get("folder_id") in wanted_folders)]


def active(filters: dict | None) -> bool:
    return any(v not in (None, "", []) for v in (filters or {}).values())


def resolve_scope(documents: list[dict], chunks: list[dict], filters: dict | None, document_ids: list[str] | None) -> tuple[str, ...] | None:
    """Chunk ids that satisfy the filters (and the explicit document list); None means 'no scope, search everything'.

    ``chunks`` need only ``id``, ``document_id`` and ``metadata``. Resolved per chunk so that a single table or
    section tagged by the user is found even when its document carries no metadata at all.
    """
    if not active(filters) and document_ids is None:
        return None
    # An empty list is a real scope (the chat's documents were deleted), not "search everything": it yields no chunks.
    doc_meta = {d["id"]: d.get("metadata") or {} for d in documents}
    wanted_docs = set(document_ids) if document_ids is not None else None
    return tuple(
        c["id"] for c in chunks
        if (wanted_docs is None or c["document_id"] in wanted_docs)
        and matches(effective(doc_meta.get(c["document_id"]), c.get("metadata")), filters or {})
    )


def facets(documents: list[dict], chunks: list[dict], document_ids: list[str] | None = None) -> dict:
    """Distinct values the UI offers as scope chips: every category and tag on any document or chunk, with counts.

    ``document_ids`` narrows the count to a chat's own knowledge, so a chat scoped to one document is not offered
    the whole garden's chips. None means every document.
    """
    categories: dict[str, int] = {}
    tags: dict[str, int] = {}
    keys: set[str] = set()
    doc_meta = {d["id"]: d.get("metadata") or {} for d in documents}
    wanted = set(document_ids) if document_ids is not None else None
    for c in chunks:
        if wanted is not None and c["document_id"] not in wanted:
            continue
        meta = effective(doc_meta.get(c["document_id"]), c.get("metadata"))
        keys.update(k for k in meta if k not in ("title", "date"))
        if meta.get("category"):
            categories[meta["category"]] = categories.get(meta["category"], 0) + 1
        for t in meta.get("tags") or []:
            tags[t] = tags.get(t, 0) + 1
    return {
        "categories": [{"value": k, "chunks": v} for k, v in sorted(categories.items(), key=lambda kv: kv[0].lower())],
        "tags": [{"value": k, "chunks": v} for k, v in sorted(tags.items())],
        "keys": sorted(keys),
    }
