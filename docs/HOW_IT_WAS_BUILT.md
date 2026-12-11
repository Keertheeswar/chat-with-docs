# How this was built

This project was built with an AI tool, Claude Code, and I want to be clear about what that means. The approach
and the strategy were mine: what to build, in what order, what to measure, what good looks like and what to
leave out. I guided Claude through the whole journey, step by step, reviewing what it produced, sending it back
when it was not right, and deciding every trade-off along the way. It wrote the code faster than I could; the
shape of the system, the choices below and the corrections when things went wrong came from that guidance. The
tests and the golden set settled every disagreement.

This page is the short version: the system as it is, why it is shaped that way, and what went wrong on the way.
The detail is in `docs/DECISIONS.md` and `docs/ENGINEERING_LOG.md`, each entry with its commit.

## How we worked

- Start from the knowledge we already have: a local Qwen model, deterministic tests with fakes, a golden set.
- Every change small, tested without a model or network, committed as it happens with a plain-words message.
- Everything implemented has a written reason next to it, because the questions will be about the code.
- Nothing is reported as done until it is seen running in the UI.
- Numbers before opinions: measure, then decide, then write it down.

## The system

Five layers, one data directory, two models.

| Layer | What lives there | Why it is separate |
|---|---|---|
| **Browser** (React, TypeScript) | Home with two cards; Knowledge Hub; RAG Agents: chat rail, knowledge step, chat, sources drawer, citation viewer; settings; evaluation | It only talks SSE and JSON; everything it shows comes from the trace the server already keeps |
| **API** (FastAPI) | Collections, folders, documents and upload, chunks and metadata, scoped facets, conversations and ask, models, evaluation, health and metrics | Thin: validates, resolves the chat's scope, streams events; no retrieval or prompt logic |
| **Library** (pure Python) | extract, pii, chunking, metadata, embeddings, store, retrieval, guards, answer, ingest, evaluation, llm | Each step is a function with an interface a fake can stand in for; 69 tests run in a second |
| **Storage** | SQLite (documents, chunks, conversations, messages, PII vault, eval runs); ChromaDB (vectors); the original files | SQLite is the source of truth and one file to back up; vectors and BM25 are rebuildable from it |
| **Models** | Ollama for chat and embeddings; any OpenAI-compatible endpoint with a key | Local by default so it runs without an account; the key is a header, never stored |

**A document goes in** as extract → mask PII (keyed placeholders, originals to the vault) → chunk by the chosen
strategy → title and section prepended → embed → store. Every chunk stays visible afterwards.

**A question comes back** as guard → scope (the chat's folders and documents, metadata filters) → hybrid
retrieve (BM25+ and cosine fused by rank) → pack whole chunks into a character budget → relevance gate → prompt
with numbered passages → stream → remove citations that point outside the passages → put the vault's values back
→ save the answer with its sources, trace and settings. Each stage is timed and shown in the UI as it runs.

## Why it is shaped this way

- **Option 1, chat with your docs**, because it exercises the whole stack and every part can be measured.
- **Local models by default** (`qwen2.5:3b`, `nomic-embed-text`); a hosted key makes it fast when wanted.
- **Hybrid retrieval**: embeddings catch paraphrases, keywords catch product codes and amounts. Measured: the
  expected document reaches the top 5 for every golden question that names one.
- **No framework.** Each step is readable and the trace shows exactly what happened; that is what a reviewer can
  question.
- **A fixed refusal sentence and numbered citations**, so refusals and citations are checked by code, not by eye.
- **PII masked before indexing, reversible through a vault**: the model never sees a value, the owner still
  reads the real one.
- **Chunking, metadata and generation settings in the UI**, each with a one-line reason, so the trade-offs are
  visible instead of buried in a config file.
- **A chat picks its knowledge first.** A folder or a file, saved on the chat, applied to every question; the
  filter chips follow it.

## Difficulties, and how they were fixed

- **An answer took 191 seconds.** Retrieval took 80 ms; the laptop was on its power-saver profile at 740 MHz.
  Switched the profile, then compared three models on the full golden set with a lean prompt: the 1.5B never
  cites, the 3B matches the 7B (22/24) at a quarter of the time. Pinned Ollama to the physical cores. Result: 12 s
  idle, 15 s median under load. Ten seconds was not reached on this CPU; top-k 3 gets 14.9 s but loses a
  question, so accuracy won.
- **Masked values were unanswerable.** The first PII design threw the values away at upload, so "what is the
  email in the resume" answered `[EMAIL]`. Placeholders are now keyed with a hash of the value, the originals live
  in a vault, and the answer and cited passages get the values back after the model has finished. A question that
  quotes a number is keyed the same way, so it still matches.
- **A chat scoped to one document offered the whole garden's filter chips.** The facets endpoint did not know the
  chat; it now takes the chat's folders and documents.
- **Switching chats lost the answer being written.** Streaming state was global. Each answer in flight now lives
  in a map keyed by chat, and the rail shows "answering…".
- **Three defects found by the tests, not by reading:** a phone number at the end of a sentence was not masked; a
  request id set inside a streaming generator failed across threads; BM25 Okapi returned nothing on small
  collections. Fixed the regex, set the id on every resume, switched to BM25+.
- **A resume's questions were refused.** The question shared no word with the chunk holding the name, and the
  PDF's words were glued together. Added a title-match list to the fusion and a tighter word-gap tolerance.
- **A two-page PDF crashed the server** when the viewer fetched both pages at once: pdfium is not thread-safe.
  One lock around rendering.
- **A chat whose only document had been deleted searched the whole garden.** An empty scope now returns nothing
  and the fixed refusal.
- **Environment:** the corporate npm registry did not resolve, so `npm install` is left to a connected machine;
  pip's resolver hung on the OCR extra, so it is installed separately and stays optional.
