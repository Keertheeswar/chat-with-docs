import json
from pathlib import Path

from conftest import sse_events, upload
from fastapi.testclient import TestClient

from docchat.api import create_app


def test_health_and_metrics(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok" and "recursive" in body["strategies"] and body["retrieval_modes"] == ["hybrid", "vector", "keyword"]
    assert b"docchat_http_requests_total" in client.get("/metrics").content


def test_collection_crud(client):
    created = client.post("/api/collections", json={"name": "HR"}).json()
    assert created["id"].startswith("col_") and created["embedding_model"] == "fake-embed"
    assert client.post("/api/collections", json={"name": "hr"}).status_code == 409
    assert [c["name"] for c in client.get("/api/collections").json()] == ["HR"]
    assert client.delete(f"/api/collections/{created['id']}").status_code == 204
    assert client.get("/api/collections").json() == []
    assert client.delete("/api/collections/nope").status_code == 404


def test_upload_with_strategy_metadata_and_chunk_view(client, collection, handbook):
    doc = upload(client, collection["id"], handbook, strategy="section", chunk_size=600, overlap=50, metadata=json.dumps({"category": "HR", "tags": ["policy", "Leave"]}))
    assert doc["status"] == "ready" and doc["strategy"] == "section" and doc["chunk_size"] == 600
    assert doc["metadata"] == {"category": "HR", "tags": ["leave", "policy"]} and doc["title"] == "Employee Handbook"
    assert doc["chunk_count"] == doc["ingest"]["chunk_count"] >= 3
    chunks = client.get(f"/api/documents/{doc['id']}/chunks").json()
    assert len(chunks) == doc["chunk_count"] and "embed_text" not in chunks[0]
    assert {c["section"] for c in chunks} >= {"Leave", "Working hours", "Allowances"}
    assert any(c["kind"] == "table" for c in chunks)
    # metadata can be edited after upload
    patched = client.patch(f"/api/documents/{doc['id']}", json={"metadata": {"category": "People", "tags": "policy", "title": "Handbook v2"}}).json()
    assert patched["metadata"]["category"] == "People" and patched["title"] == "Handbook v2"
    assert client.get(f"/api/documents/{doc['id']}/file").status_code == 200
    assert client.delete(f"/api/documents/{doc['id']}").status_code == 204
    assert client.get(f"/api/documents/{doc['id']}").status_code == 404


def test_upload_rejections(client, collection, tmp_path: Path):
    bad = tmp_path / "data.xlsx"
    bad.write_bytes(b"x")
    with bad.open("rb") as f:
        assert client.post(f"/api/collections/{collection['id']}/documents", files={"file": (bad.name, f)}).status_code == 415
    txt = tmp_path / "t.txt"
    txt.write_text("hello", encoding="utf-8")
    with txt.open("rb") as f:
        r = client.post(f"/api/collections/{collection['id']}/documents", files={"file": (txt.name, f)}, data={"strategy": "magic"})
    assert r.status_code == 422
    empty = tmp_path / "empty.txt"
    empty.write_text("   ", encoding="utf-8")
    with empty.open("rb") as f:
        r = client.post(f"/api/collections/{collection['id']}/documents", files={"file": (empty.name, f)})
    assert r.status_code == 422 and "no text" in r.json()["detail"]
    assert client.get(f"/api/collections/{collection['id']}/documents").json() == []  # a failed upload leaves no document behind


def test_failed_ingest_leaves_no_vectors_behind(client, collection, handbook, ctx, monkeypatch):
    # A failure after the vectors are stored (here: the final status update) must take the vectors with the rows.
    def boom(*args, **kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr(ctx.db, "insert_pii_vault", boom)
    with handbook.open("rb") as f:
        r = client.post(f"/api/collections/{collection['id']}/documents", files={"file": (handbook.name, f)})
    assert r.status_code == 422 and "disk full" in r.json()["detail"]
    assert ctx.store.count(collection["id"]) == 0 and client.get(f"/api/collections/{collection['id']}/documents").json() == []


def test_ask_streams_and_persists_conversation(client, collection, handbook, fake_llm):
    upload(client, collection["id"], handbook)
    conv = client.post(f"/api/collections/{collection['id']}/conversations", json={}).json()
    assert conv["title"] == "New chat" and conv["id"].startswith("conv_")
    fake_llm.answer = "Employees accrue 1.5 days per month [1]."
    body = {"question": "How much leave accrues per month?", "retrieval": {"mode": "hybrid", "top_k": 3}, "llm": {"temperature": 0.2}}
    response = client.post(f"/api/conversations/{conv['id']}/ask", json=body, headers={"X-LLM-API-Key": "secret-key"})
    assert response.status_code == 200 and response.headers["content-type"].startswith("text/event-stream")
    events = sse_events(response.text)
    names = [e[0] for e in events]
    assert names[0] == "start" and names[-1] == "done" and "sources" in names and "token" in names
    done = events[-1][1]
    assert done["message"]["id"] == events[0][1]["assistant_message_id"] and done["message"]["role"] == "assistant"
    assert done["message"]["settings"]["llm"]["model"] == "qwen2.5:3b" and "api_key" not in json.dumps(done["message"])
    assert fake_llm.calls[0][1].api_key == "secret-key"  # the header key was used for the call, but never persisted
    # history: two messages with ids, conversation renamed from the first question
    full = client.get(f"/api/conversations/{conv['id']}").json()
    assert [m["role"] for m in full["messages"]] == ["user", "assistant"] and all(m["id"].startswith("msg_") for m in full["messages"])
    assert full["title"].startswith("How much leave")
    assert full["messages"][1]["sources"][0]["cited"] is True and full["messages"][1]["trace"]["timings_ms"]
    listed = client.get(f"/api/collections/{collection['id']}/conversations").json()
    assert listed[0]["message_count"] == 2
    # feedback
    assert client.post(f"/api/messages/{full['messages'][1]['id']}/feedback", json={"feedback": 1}).json()["feedback"] == 1
    assert client.get(f"/api/conversations/{conv['id']}").json()["messages"][1]["feedback"] == 1
    # second turn carries history to the model
    client.post(f"/api/conversations/{conv['id']}/ask", json={"question": "And what is the maximum leave balance?"})
    assert len(fake_llm.calls[1][0]) == 4  # system, user, assistant, user
    # a revealed value in an earlier answer goes back to the model as the keyed placeholder, never as the value
    fake_llm.answer = "Mail hr@meridian.example [1]."
    client.post(f"/api/conversations/{conv['id']}/ask", json={"question": "Leave accrues per month, and the HR mail?"})
    client.post(f"/api/conversations/{conv['id']}/ask", json={"question": "Leave accrues per month, once more?"})
    history_text = "\n".join(m["content"] for m in fake_llm.calls[3][0][1:-1])
    assert "meridian.example" not in history_text and "[EMAIL_" in history_text
    assert client.delete(f"/api/conversations/{conv['id']}").status_code == 204


def test_ask_with_metadata_filters_scopes_retrieval(client, collection, handbook, tmp_path, fake_llm):
    upload(client, collection["id"], handbook, metadata=json.dumps({"category": "HR"}))
    other = tmp_path / "it.md"
    other.write_text("# IT policy\n\nPasswords must be 12 characters and rotate every 90 days.", encoding="utf-8")
    upload(client, collection["id"], other, metadata=json.dumps({"category": "IT"}))
    conv = client.post(f"/api/collections/{collection['id']}/conversations", json={"title": "x"}).json()
    r = client.post(f"/api/conversations/{conv['id']}/ask", json={"question": "password rules", "retrieval": {"filters": {"category": "IT"}}})
    sources = next(d for n, d in sse_events(r.text) if n == "sources")["sources"]
    assert sources and all(s["filename"] == "it.md" for s in sources)
    r = client.post(f"/api/conversations/{conv['id']}/ask", json={"question": "password rules", "retrieval": {"filters": {"category": "Legal"}}})
    done = sse_events(r.text)[-1][1]
    assert done["refused"] and done["sources"] == []


def test_chunk_metadata_scopes_a_single_chunk(client, collection, handbook, fake_llm):
    doc = upload(client, collection["id"], handbook)  # no document metadata at all
    chunks = client.get(f"/api/documents/{doc['id']}/chunks").json()
    assert all(c["metadata"] == {} for c in chunks)
    target = next(c for c in chunks if "hotel" in c["text"].lower())
    r = client.patch(f"/api/chunks/{target['id']}", json={"metadata": {"Category": "Travel", "tags": "rates, Hotel", "title": "ignored"}})
    assert r.status_code == 200
    assert r.json()["metadata"] == {"category": "Travel", "tags": ["hotel", "rates"]}
    assert client.get(f"/api/collections/{collection['id']}/facets").json()["categories"] == [{"value": "Travel", "chunks": 1}]

    conv = client.post(f"/api/collections/{collection['id']}/conversations", json={"title": "x"}).json()
    r = client.post(f"/api/conversations/{conv['id']}/ask", json={"question": "leave days per month", "retrieval": {"filters": {"category": "travel"}}})
    sources = next(d for n, d in sse_events(r.text) if n == "sources")["sources"]
    assert [s["chunk_id"] for s in sources] == [target["id"]]  # only the tagged chunk is searchable in that scope
    done = sse_events(r.text)[-1][1]
    assert done["message"]["trace"]["retrieval"]["scope_chunks"] == 1
    assert client.patch("/api/chunks/chk_missing", json={"metadata": {}}).status_code == 404


def test_conversation_knowledge_selection_scopes_every_question(client, collection, handbook, tmp_path, fake_llm):
    upload(client, collection["id"], handbook)
    other = tmp_path / "it.md"
    other.write_text("# IT policy\n\nPasswords must be 12 characters and rotate every 90 days.", encoding="utf-8")
    it_doc = upload(client, collection["id"], other)
    r = client.post(f"/api/collections/{collection['id']}/conversations", json={"title": "IT only", "document_ids": [it_doc["id"]]})
    assert r.status_code == 201 and r.json()["document_ids"] == [it_doc["id"]]
    conv = r.json()
    r = client.post(f"/api/conversations/{conv['id']}/ask", json={"question": "hotel limit per night"})
    sources = next(d for n, d in sse_events(r.text) if n == "sources")["sources"]
    assert sources and all(s["filename"] == "it.md" for s in sources)
    stages = [d["name"] for n, d in sse_events(r.text) if n == "stage"]
    assert stages[:6] == ["guarding", "embedding", "vector_search", "keyword_search", "fusing", "packing"]
    # widen the chat to everything and the handbook comes back
    assert client.patch(f"/api/conversations/{conv['id']}", json={"document_ids": []}).json()["document_ids"] == []
    r = client.post(f"/api/conversations/{conv['id']}/ask", json={"question": "hotel limit per night"})
    sources = next(d for n, d in sse_events(r.text) if n == "sources")["sources"]
    assert any(s["filename"] != "it.md" for s in sources)
    assert client.patch(f"/api/conversations/{conv['id']}", json={"document_ids": ["doc_nope"]}).status_code == 422


def test_folders_carry_metadata_and_scope_chats(client, collection, handbook, tmp_path, fake_llm):
    cid = collection["id"]
    hr = client.post(f"/api/collections/{cid}/folders", json={"name": "HR", "metadata": {"category": "HR", "tags": "policy"}}).json()
    leave = client.post(f"/api/collections/{cid}/folders", json={"name": "Leave", "parent_id": hr["id"], "metadata": {"tags": ["leave"]}}).json()
    assert client.post(f"/api/collections/{cid}/folders", json={"name": "x", "parent_id": "fld_nope"}).status_code == 422
    doc = upload(client, cid, handbook, folder_id=leave["id"])
    assert doc["folder_id"] == leave["id"]
    other = tmp_path / "it.md"
    other.write_text("# IT policy\n\nPasswords must be 12 characters and rotate every 90 days.", encoding="utf-8")
    it_doc = upload(client, cid, other)
    # facets see the inherited folder metadata
    facets = client.get(f"/api/collections/{cid}/facets").json()
    assert facets["categories"] == [{"value": "HR", "chunks": doc["chunk_count"]}]
    assert [t["value"] for t in facets["tags"]] == ["leave", "policy"]
    # chips offered to a chat follow its knowledge: the IT document alone has no category or tag
    assert client.get(f"/api/collections/{cid}/facets", params={"document_ids": it_doc["id"]}).json()["categories"] == []
    assert client.get(f"/api/collections/{cid}/facets", params={"folder_ids": hr["id"]}).json()["categories"] == [{"value": "HR", "chunks": doc["chunk_count"]}]
    # a chat whose only document was deleted answers from nothing rather than from the whole garden
    gone = upload(client, cid, other)
    orphan = client.post(f"/api/collections/{cid}/conversations", json={"document_ids": [gone["id"]]}).json()
    client.delete(f"/api/documents/{gone['id']}")
    r = client.post(f"/api/conversations/{orphan['id']}/ask", json={"question": "password rotation"})
    assert next(d for n, d in sse_events(r.text) if n == "sources")["sources"] == [] and sse_events(r.text)[-1][1]["refused"]
    # a chat on the HR folder (sub-folders included) never sees the IT document
    conv = client.post(f"/api/collections/{cid}/conversations", json={"folder_ids": [hr["id"]]}).json()
    r = client.post(f"/api/conversations/{conv['id']}/ask", json={"question": "password rotation"})
    sources = next(d for n, d in sse_events(r.text) if n == "sources")["sources"]
    assert sources and all(s["document_id"] == doc["id"] for s in sources)
    # move the document to the root, change the folder tree, delete a folder: documents survive
    assert client.patch(f"/api/documents/{doc['id']}", json={"move_to_root": True}).json()["folder_id"] is None
    assert client.patch(f"/api/folders/{hr['id']}", json={"parent_id": leave["id"]}).status_code == 422  # cannot nest inside own child
    assert client.delete(f"/api/folders/{hr['id']}").status_code == 204
    folders = client.get(f"/api/collections/{cid}/folders").json()
    assert [f["id"] for f in folders] == [leave["id"]] and folders[0]["parent_id"] is None
    assert client.get(f"/api/documents/{it_doc['id']}").status_code == 200


def test_model_errors_are_reported_as_events(client, collection, handbook, fake_llm):
    from docchat.llm import LLMError

    upload(client, collection["id"], handbook)
    conv = client.post(f"/api/collections/{collection['id']}/conversations", json={}).json()

    def boom(messages):
        raise LLMError("model 'x' was not found")

    fake_llm.answer = boom
    events = sse_events(client.post(f"/api/conversations/{conv['id']}/ask", json={"question": "leave?"}).text)
    assert events[-1][0] == "error" and "not found" in events[-1][1]["message"]
    # the failure is kept as the reply to that question, so a reload shows what happened instead of a bare question
    saved = events[-1][1]["assistant_message"]
    assert saved["role"] == "assistant" and saved["trace"] == {"error": "model 'x' was not found"} and "did not answer" in saved["content"]
    messages = client.get(f"/api/conversations/{conv['id']}").json()["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant"]
    # ...but the failed pair is not history the model sees on the next question
    fake_llm.answer = "OK"
    sse_events(client.post(f"/api/conversations/{conv['id']}/ask", json={"question": "sick leave?"}).text)
    sent = fake_llm.calls[-1][0]
    assert not any("did not answer" in m["content"] or m["content"] == "leave?" for m in sent)
    assert client.post("/api/models/test", json={"base_url": "http://models.example.com/v1", "model": "x"}).json()["ok"] is True


def test_client_model_url_cannot_point_at_the_local_network(client, settings):
    from fastapi import HTTPException

    from docchat.api import check_base_url

    assert check_base_url(settings.llm_base_url, settings) == settings.llm_base_url  # the configured default always passes
    assert check_base_url("https://api.openai.com/v1", settings) == "https://api.openai.com/v1"
    for url in ["http://169.254.169.254/latest/meta-data", "http://127.0.0.1:9000/v1", "http://10.0.0.5/v1", "http://[::1]/v1",
                "http://localhost:8000/v1", "http://ollama-box/v1", "http://vault.internal/v1", "ftp://example.com", "not a url"]:
        try:
            check_base_url(url, settings)
        except HTTPException as exc:
            assert exc.status_code == 422, url
        else:
            raise AssertionError(f"{url} was accepted")
    allowed = type(settings)(data_dir=settings.data_dir, llm_allowed_hosts=("ollama-box",))
    assert check_base_url("http://ollama-box:11434/v1", allowed)
    body = {"base_url": "http://169.254.169.254/v1", "model": "x"}
    assert client.post("/api/models/test", json=body).status_code == 422


def test_failed_turns_are_dropped_from_history():
    from docchat.api import without_failed_turns

    messages = [
        {"role": "user", "content": "q1"}, {"role": "assistant", "content": "a1", "trace": {}},
        {"role": "user", "content": "q2"}, {"role": "assistant", "content": "The model did not answer: x", "trace": {"error": "x"}},
        {"role": "user", "content": "q3"},
    ]
    assert [m["content"] for m in without_failed_turns(messages)] == ["q1", "a1", "q3"]


def test_eval_endpoint_streams_results_and_stores_run(client, collection, handbook, fake_llm, ctx):
    upload(client, collection["id"], handbook)
    (ctx.golden_dir / "mini.yaml").write_text(
        "name: mini\nquestions:\n  - {id: q1, question: 'leave per month?', expected_facts: ['1.5 days'], expected_sources: ['handbook.md']}\n"
        "  - {id: q2, question: 'pets?', answerable: false}\n",
        encoding="utf-8",
    )
    assert client.get("/api/golden").json()[0]["questions"] == 2
    fake_llm.answer = lambda m: "1.5 days [1]." if "leave" in m[-1]["content"] else "I could not find this in the documents."
    events = sse_events(client.post(f"/api/collections/{collection['id']}/eval", json={"golden": "mini", "retrieval": {"mode": "keyword"}}).text)
    assert [n for n, _ in events] == ["start", "result", "result", "done"]
    run = events[-1][1]["run"]
    assert run["metrics"]["accuracy_pct"] == 100.0 and run["settings"]["retrieval"]["mode"] == "keyword"
    assert client.get(f"/api/collections/{collection['id']}/eval/runs").json()[0]["id"] == run["id"]
    assert client.get(f"/api/eval/runs/{run['id']}").json()["results"][0]["id"] == "q1"
    assert client.post(f"/api/collections/{collection['id']}/eval", json={"golden": "missing"}).status_code == 404


def test_request_id_header_round_trips(client):
    r = client.get("/api/health", headers={"X-Request-ID": "req_test123"})
    assert r.headers["x-request-id"] == "req_test123"
    assert client.get("/api/health").headers["x-request-id"].startswith("req_")


def test_spa_fallback_never_serves_a_file_outside_the_dist_directory(ctx, tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>app</html>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("not for the browser", encoding="utf-8")
    spa_client = TestClient(create_app(ctx, frontend_dist=dist))
    assert spa_client.get("/assets/app.js").text == "console.log(1)"
    assert spa_client.get("/some/route").text == "<html>app</html>"  # client-side routes fall back to the app
    for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/assets/../../secret.txt", "/assets/%2e%2e/%2e%2e/secret.txt"):
        r = spa_client.get(path)
        assert "not for the browser" not in r.text, path
