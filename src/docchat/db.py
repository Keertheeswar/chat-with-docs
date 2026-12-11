"""SQLite persistence: collections, documents, chunks (the source of truth for text), conversations, messages, eval runs.

Vectors live in the vector store; everything else is here so it can be queried, listed and exported with plain SQL.
All statements are parameterised. Rows are returned as dicts so the API layer never touches sqlite3 objects.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS collections (
    id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE, embedding_model TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS folders (
    id TEXT PRIMARY KEY, collection_id TEXT NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
    parent_id TEXT, name TEXT NOT NULL, metadata TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY, collection_id TEXT NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
    filename TEXT NOT NULL, title TEXT NOT NULL, content_type TEXT NOT NULL, size_bytes INTEGER NOT NULL,
    strategy TEXT NOT NULL, chunk_size INTEGER NOT NULL, overlap INTEGER NOT NULL, pii_masked INTEGER NOT NULL,
    pii_counts TEXT NOT NULL DEFAULT '{}', metadata TEXT NOT NULL DEFAULT '{}', pages INTEGER, ocr_pages TEXT NOT NULL DEFAULT '[]',
    chunk_count INTEGER NOT NULL DEFAULT 0, flagged_chunks INTEGER NOT NULL DEFAULT 0, warnings TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL, error TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, folder_id TEXT);
CREATE TABLE IF NOT EXISTS chunks (
    id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    collection_id TEXT NOT NULL, ordinal INTEGER NOT NULL, page INTEGER, section TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT 'text', ocr INTEGER NOT NULL DEFAULT 0, flagged INTEGER NOT NULL DEFAULT 0,
    text TEXT NOT NULL, embed_text TEXT NOT NULL, token_estimate INTEGER NOT NULL, metadata TEXT NOT NULL DEFAULT '{}');
CREATE INDEX IF NOT EXISTS chunks_by_collection ON chunks(collection_id);
CREATE INDEX IF NOT EXISTS chunks_by_document ON chunks(document_id, ordinal);
CREATE TABLE IF NOT EXISTS pii_vault (
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE, token TEXT NOT NULL, value TEXT NOT NULL,
    PRIMARY KEY (document_id, token));
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY, collection_id TEXT NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
    title TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, document_ids TEXT NOT NULL DEFAULT '[]', folder_ids TEXT NOT NULL DEFAULT '[]');
CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role TEXT NOT NULL, content TEXT NOT NULL, sources TEXT NOT NULL DEFAULT '[]', trace TEXT NOT NULL DEFAULT '{}',
    settings TEXT NOT NULL DEFAULT '{}', feedback INTEGER, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS messages_by_conversation ON messages(conversation_id, created_at);
CREATE TABLE IF NOT EXISTS eval_runs (
    id TEXT PRIMARY KEY, collection_id TEXT NOT NULL, golden_name TEXT NOT NULL, settings TEXT NOT NULL,
    metrics TEXT NOT NULL, results TEXT NOT NULL, created_at TEXT NOT NULL);
"""

JSON_COLUMNS = {"pii_counts", "metadata", "ocr_pages", "warnings", "sources", "trace", "settings", "metrics", "results", "document_ids", "folder_ids"}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Database:
    """One connection, one lock: SQLite serialises writers anyway, and the app is a single process."""

    def __init__(self, path: Path | str) -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.execute("PRAGMA journal_mode = WAL")
        self._conn.executescript(SCHEMA)
        self._migrate()
        self._lock = threading.RLock()

    def _migrate(self) -> None:
        """Columns added after the first release; CREATE TABLE IF NOT EXISTS does not touch an existing table."""
        chunk_columns = {r[1] for r in self._conn.execute("PRAGMA table_info(chunks)").fetchall()}
        if "metadata" not in chunk_columns:
            self._conn.execute("ALTER TABLE chunks ADD COLUMN metadata TEXT NOT NULL DEFAULT '{}'")
        conv_columns = {r[1] for r in self._conn.execute("PRAGMA table_info(conversations)").fetchall()}
        if "document_ids" not in conv_columns:
            self._conn.execute("ALTER TABLE conversations ADD COLUMN document_ids TEXT NOT NULL DEFAULT '[]'")
        if "folder_ids" not in conv_columns:
            self._conn.execute("ALTER TABLE conversations ADD COLUMN folder_ids TEXT NOT NULL DEFAULT '[]'")
        doc_columns = {r[1] for r in self._conn.execute("PRAGMA table_info(documents)").fetchall()}
        if "folder_id" not in doc_columns:
            self._conn.execute("ALTER TABLE documents ADD COLUMN folder_id TEXT")
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    # ------------------------------------------------------------------ generic helpers

    def execute(self, sql: str, params: tuple | list = ()) -> None:
        with self._lock:
            self._conn.execute(sql, params)
            self._conn.commit()

    def executemany(self, sql: str, rows: list[tuple]) -> None:
        with self._lock:
            self._conn.executemany(sql, rows)
            self._conn.commit()

    def query(self, sql: str, params: tuple | list = ()) -> list[dict]:
        with self._lock:
            return [self._decode(dict(r)) for r in self._conn.execute(sql, params).fetchall()]

    def one(self, sql: str, params: tuple | list = ()) -> dict | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    @staticmethod
    def _decode(row: dict) -> dict:
        for col in JSON_COLUMNS & row.keys():
            if isinstance(row[col], str):
                row[col] = json.loads(row[col])
        for col in ("pii_masked", "ocr", "flagged"):
            if col in row and row[col] is not None:
                row[col] = bool(row[col])
        return row

    # ------------------------------------------------------------------ collections

    def create_collection(self, id: str, name: str, embedding_model: str) -> dict:
        self.execute("INSERT INTO collections VALUES (?,?,?,?)", (id, name, embedding_model, now_iso()))
        return self.get_collection(id)  # type: ignore[return-value]

    def get_collection(self, id: str) -> dict | None:
        return self.one("SELECT * FROM collections WHERE id = ?", (id,))

    def list_collections(self) -> list[dict]:
        return self.query(
            "SELECT c.*, (SELECT COUNT(*) FROM documents d WHERE d.collection_id = c.id) AS document_count, "
            "(SELECT COUNT(*) FROM chunks k WHERE k.collection_id = c.id) AS chunk_count FROM collections c ORDER BY created_at"
        )

    def delete_collection(self, id: str) -> None:
        self.execute("DELETE FROM collections WHERE id = ?", (id,))

    # ------------------------------------------------------------------ folders

    def create_folder(self, id: str, collection_id: str, name: str, parent_id: str | None, metadata: dict) -> dict:
        self.execute("INSERT INTO folders VALUES (?,?,?,?,?,?)", (id, collection_id, parent_id, name, json.dumps(metadata), now_iso()))
        return self.get_folder(id)  # type: ignore[return-value]

    def get_folder(self, id: str) -> dict | None:
        return self.one("SELECT * FROM folders WHERE id = ?", (id,))

    def list_folders(self, collection_id: str) -> list[dict]:
        return self.query(
            "SELECT f.*, (SELECT COUNT(*) FROM documents d WHERE d.folder_id = f.id) AS document_count "
            "FROM folders f WHERE collection_id = ? ORDER BY name COLLATE NOCASE",
            (collection_id,),
        )

    def update_folder(self, id: str, **fields: object) -> None:
        sets = ", ".join(f"{k} = ?" for k in fields)
        values = [json.dumps(v) if k in JSON_COLUMNS else v for k, v in fields.items()]
        self.execute(f"UPDATE folders SET {sets} WHERE id = ?", [*values, id])

    def delete_folder(self, id: str) -> None:
        """Documents and sub-folders move up to the parent; nothing is lost by deleting a folder."""
        folder = self.get_folder(id)
        if folder is None:
            return
        with self._lock:
            self._conn.execute("UPDATE documents SET folder_id = ? WHERE folder_id = ?", (folder["parent_id"], id))
            self._conn.execute("UPDATE folders SET parent_id = ? WHERE parent_id = ?", (folder["parent_id"], id))
            self._conn.execute("DELETE FROM folders WHERE id = ?", (id,))
            self._conn.commit()

    # ------------------------------------------------------------------ documents and chunks

    def insert_document(self, row: dict) -> None:
        cols = list(row)
        values = [json.dumps(row[c]) if c in JSON_COLUMNS else row[c] for c in cols]
        self.execute(f"INSERT INTO documents ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", values)

    def update_document(self, id: str, **fields: object) -> None:
        sets = ", ".join(f"{k} = ?" for k in fields)
        values = [json.dumps(v) if k in JSON_COLUMNS else v for k, v in fields.items()]
        self.execute(f"UPDATE documents SET {sets} WHERE id = ?", [*values, id])

    def get_document(self, id: str) -> dict | None:
        return self.one("SELECT * FROM documents WHERE id = ?", (id,))

    def list_documents(self, collection_id: str) -> list[dict]:
        return self.query("SELECT * FROM documents WHERE collection_id = ? ORDER BY created_at", (collection_id,))

    def delete_document(self, id: str) -> None:
        self.execute("DELETE FROM documents WHERE id = ?", (id,))

    # ------------------------------------------------------------------ PII vault

    def insert_pii_vault(self, document_id: str, values: dict[str, str]) -> None:
        """Keyed placeholder -> original value for one document; rows go with the document when it is deleted."""
        if values:
            self.executemany("INSERT OR REPLACE INTO pii_vault (document_id, token, value) VALUES (?, ?, ?)", [(document_id, t, v) for t, v in values.items()])

    def pii_vault(self, collection_id: str) -> dict[str, str]:
        """Every placeholder a collection's documents produced. Placeholders are value hashes, so two documents that
        hold the same number agree on the token and the value."""
        rows = self.query("SELECT v.token, v.value FROM pii_vault v JOIN documents d ON d.id = v.document_id WHERE d.collection_id = ?", (collection_id,))
        return {r["token"]: r["value"] for r in rows}

    CHUNK_COLUMNS = ("id", "document_id", "collection_id", "ordinal", "page", "section", "kind", "ocr", "flagged", "text", "embed_text", "token_estimate")

    def insert_chunks(self, rows: list[tuple]) -> None:
        """Rows follow CHUNK_COLUMNS; chunk metadata starts empty and is edited later from the document page."""
        self.executemany(f"INSERT INTO chunks ({', '.join(self.CHUNK_COLUMNS)}) VALUES ({', '.join('?' * len(self.CHUNK_COLUMNS))})", rows)

    def get_chunk(self, id: str) -> dict | None:
        return self.one("SELECT * FROM chunks WHERE id = ?", (id,))

    def update_chunk_metadata(self, id: str, metadata: dict) -> None:
        self.execute("UPDATE chunks SET metadata = ? WHERE id = ?", (json.dumps(metadata), id))

    def chunk_scope_rows(self, collection_id: str) -> list[dict]:
        """Only what scope resolution needs: id, document and chunk metadata. Text stays on disk."""
        return self.query("SELECT id, document_id, metadata FROM chunks WHERE collection_id = ?", (collection_id,))

    def chunks_for_document(self, document_id: str) -> list[dict]:
        return self.query("SELECT * FROM chunks WHERE document_id = ? ORDER BY ordinal", (document_id,))

    def chunks_for_collection(self, collection_id: str) -> list[dict]:
        return self.query("SELECT * FROM chunks WHERE collection_id = ? ORDER BY document_id, ordinal", (collection_id,))

    def chunks_by_ids(self, ids: list[str]) -> dict[str, dict]:
        if not ids:
            return {}
        rows = self.query(f"SELECT * FROM chunks WHERE id IN ({', '.join('?' * len(ids))})", ids)
        return {r["id"]: r for r in rows}

    def chunk_ids_for_document(self, document_id: str) -> list[str]:
        return [r["id"] for r in self.query("SELECT id FROM chunks WHERE document_id = ?", (document_id,))]

    # ------------------------------------------------------------------ conversations and messages

    def create_conversation(self, id: str, collection_id: str, title: str, document_ids: list[str] | None = None, folder_ids: list[str] | None = None) -> dict:
        ts = now_iso()
        self.execute("INSERT INTO conversations (id, collection_id, title, created_at, updated_at, document_ids, folder_ids) VALUES (?,?,?,?,?,?,?)",
                     (id, collection_id, title, ts, ts, json.dumps(document_ids or []), json.dumps(folder_ids or [])))
        return self.get_conversation(id)  # type: ignore[return-value]

    def update_conversation(self, id: str, **fields: object) -> None:
        sets = ", ".join(f"{k} = ?" for k in fields)
        values = [json.dumps(v) if k in JSON_COLUMNS else v for k, v in fields.items()]
        self.execute(f"UPDATE conversations SET {sets} WHERE id = ?", [*values, id])

    def get_conversation(self, id: str) -> dict | None:
        return self.one("SELECT * FROM conversations WHERE id = ?", (id,))

    def list_conversations(self, collection_id: str) -> list[dict]:
        return self.query(
            "SELECT c.*, (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = c.id) AS message_count "
            "FROM conversations c WHERE collection_id = ? ORDER BY updated_at DESC",
            (collection_id,),
        )

    def delete_conversation(self, id: str) -> None:
        self.execute("DELETE FROM conversations WHERE id = ?", (id,))

    def add_message(self, id: str, conversation_id: str, role: str, content: str, *, sources=None, trace=None, settings=None) -> dict:
        ts = now_iso()
        self.execute(
            "INSERT INTO messages (id, conversation_id, role, content, sources, trace, settings, created_at) VALUES (?,?,?,?,?,?,?,?)",
            (id, conversation_id, role, content, json.dumps(sources or []), json.dumps(trace or {}), json.dumps(settings or {}), ts),
        )
        self.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (ts, conversation_id))
        return self.one("SELECT * FROM messages WHERE id = ?", (id,))  # type: ignore[return-value]

    def list_messages(self, conversation_id: str) -> list[dict]:
        return self.query("SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at, rowid", (conversation_id,))

    def set_feedback(self, message_id: str, feedback: int | None) -> None:
        self.execute("UPDATE messages SET feedback = ? WHERE id = ?", (feedback, message_id))

    # ------------------------------------------------------------------ evaluation runs

    def add_eval_run(self, id: str, collection_id: str, golden_name: str, settings: dict, metrics: dict, results: list) -> dict:
        self.execute(
            "INSERT INTO eval_runs VALUES (?,?,?,?,?,?,?)",
            (id, collection_id, golden_name, json.dumps(settings), json.dumps(metrics), json.dumps(results), now_iso()),
        )
        return self.one("SELECT * FROM eval_runs WHERE id = ?", (id,))  # type: ignore[return-value]

    def list_eval_runs(self, collection_id: str) -> list[dict]:
        return self.query("SELECT id, collection_id, golden_name, settings, metrics, created_at FROM eval_runs WHERE collection_id = ? ORDER BY created_at DESC", (collection_id,))

    def get_eval_run(self, id: str) -> dict | None:
        return self.one("SELECT * FROM eval_runs WHERE id = ?", (id,))
