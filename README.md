# Chat with your documents

A small, observable RAG web application: upload PDF, DOCX, text or Markdown files, ask questions, and get answers
that cite the exact passages they came from, or an honest "I could not find this in the documents." It runs
on a free local model (Ollama) with no API key, and switches to any OpenAI-compatible model from the UI.

Built for the Newpage Solutions AI FDE assignment, Option 1.

![Home screen: Knowledge Hub and RAG Agents](docs/screenshots/00_home.png)

**What makes it more than a demo**

- Chunking strategy, PII masking and metadata are chosen **per document at upload**, and every chunk is visible afterwards: you can see exactly what was embedded.
- **Hybrid retrieval** (BM25 keyword + vector, reciprocal rank fusion) with a mode switch, retrieval top-k, temperature, top-p and top-k sampling in the UI, each with a line that says why it exists.
- **Guardrails in code**: prompt-injection detection in questions and documents, a relevance gate that refuses before calling the model, citation validation and attribution after it, PII masking before indexing and again on the answer.
- **A golden-set evaluation** over a sample corpus whose answers are known, runnable from the UI with the current settings, so chunking strategies, retrieval modes and models can be compared on numbers.
- **Observability**: every answer carries a trace (timings per stage, candidates, best similarity, prompt size, why each passage was retrieved); the message id is the request id in the JSON logs; Prometheus metrics at `/metrics`.
- Chat history with conversation and message ids, feedback on every answer, 86 backend tests that run without a model, one container, CI.

## Quick setup

Requires Python 3.10+ and Node 20+ (for the UI). Tested on Linux; nothing is platform-specific.

### 1. A model: local Ollama (free, default)

```bash
curl -fsSL https://ollama.com/install.sh | sh        # macOS/Windows: https://ollama.com/download
ollama pull qwen2.5:3b                                 # 1.9 GB chat model
ollama pull nomic-embed-text                           # 274 MB embedding model
```

Or use a hosted model: put `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` in `.env`, or type a key into the UI
(*Model & retrieval → Your API key*). Embeddings still come from the `EMBEDDING_MODEL` endpoint.

### 2. Backend

```bash
git clone https://github.com/Keertheeswar/chat-with-docs && cd chat-with-docs
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"            # add ",ocr" for scanned PDFs: pip install -e ".[dev,ocr]"
cp .env.example .env               # defaults point at http://localhost:11434
docchat serve                      # http://127.0.0.1:8000  (API docs at /docs)
```

### 3. Frontend

```bash
cd frontend && npm install && npm run dev      # http://localhost:5173, proxies /api to :8000
# or build once and let the API serve it:  npm run build  → docchat serve  → http://127.0.0.1:8000
```

### 4. Sample corpus and evaluation

```bash
python scripts/make_sample_docs.py                         # 8 files in samples/corpus (fictional company)
docchat ingest samples/corpus/* -c handbook                # or upload them in the UI
docchat ask "What is the hotel limit per night for a trip to Chennai?" -c handbook
docchat eval -c handbook                                   # 24 questions → eval/results/REPORT.md
pytest -q && ruff check .                                  # 86 tests, < 3 s, no model needed
cd frontend && npm test                                    # 3 vitest tests for the SSE client
```

### Docker

```bash
docker compose up --build          # app on :8000 + Ollama; first start pulls the two models (~5 GB)
docker build -t chat-with-docs . && docker run -p 8000:8000 -e LLM_BASE_URL=http://host.docker.internal:11434/v1 -v docchat:/data chat-with-docs
```

## What it does

| Capability | Where |
|---|---|
| Upload PDF, DOCX, TXT, Markdown; tables kept as Markdown tables; scanned PDF pages OCR'd (optional extra) | `extract.py` |
| Chunking strategy per upload: recursive, fixed window, per page, per section; size and overlap sliders; tables never split mid-row | `chunking.py`, upload dialog |
| PII masking before indexing (email, phone, PAN, Aadhaar with Verhoeff check, cards with Luhn check, IPs) with counts shown per document; the originals stay in a vault and are put back into the answer and the cited passages after the model, which only ever sees placeholders, has finished | `pii.py`, `db.py` |
| Knowledge garden: folders (nestable) with metadata that cascades to every document and chunk inside; documents can be moved between folders | `metadata.py`, Knowledge Hub |
| Metadata at three levels: folder, document (title, category, tags, date, custom fields) and single chunk; all editable later and used as retrieval filters in the chat | `metadata.py`, document view |
| Per-chat knowledge selection: tick folders and/or single documents; saved on the chat and applied to every question | `KnowledgePicker.tsx`, conversations API |
| Chunk viewer: every chunk with page, section, kind, OCR and injection flags, token estimate, and a "Tag" button for chunk metadata | document view |
| Hybrid retrieval: BM25+ keyword + cosine vector search fused with reciprocal rank fusion, plus one guaranteed passage for a document the question names; vector-only and keyword-only modes | `retrieval.py` |
| Contextual chunk headers (title › section prepended before embedding) | `ingest.py` |
| Context budget, relevance gate, fixed refusal sentence, numbered citations validated in code, and a citation check that attributes a sentence the model left uncited to the passage holding its words | `answer.py`, `guards.py` |
| A follow-up search for a question that names something by description ("the product whose pricing…"): one short model call resolves the name, a second search brings its passages | `answer.py` |
| Streaming answers (SSE) with the live pipeline shown step by step: question checked → embedded → vector search → keyword search → re-ranked → context packed → generating, each with its time and a one-line result | `api.py`, `ChatPanel.tsx` |
| Citations open the cited passage in an overlay with the answer's words highlighted; the original file opens in the same overlay (PDF at the cited page) | `DocViewer.tsx`, `highlight.ts` |
| Model choice in the UI: installed Ollama models, or any OpenAI-compatible endpoint with your key (memory-only); connection test | settings panel |
| Sampling and retrieval controls with explanations and "recommended" markers (temperature 0, top-p 0.9, hybrid, top-k 5), in the chat's ⚙ popover and the global settings | `SettingsPanel.tsx` |
| Chat history: conversations and messages with ids, feedback per answer, settings snapshot per message | SQLite, sidebar |
| Golden-set evaluation from the UI or CLI; runs stored and compared side by side | `evaluation.py`, eval view |
| Observability: JSON logs with request id, per-stage timings, Prometheus `/metrics`, health endpoint | `observability.py` |
| CLI for ingest, ask, eval, serve | `cli.py` |

## Architecture

```
┌──────────────── React UI (Vite, TypeScript) ──────────────────────────────────────────────────────┐
│ Sidebar: collections · documents (upload: strategy, size/overlap, PII, OCR, metadata) · chats     │
│ Chat: streamed answer, [n] citation chips, feedback, ids · scope chips (category/tags)            │
│ Right pane: Sources & trace (passages, scores, why, timings)  |  Model & retrieval settings       │
│ Document view: metadata editor, every chunk · Evaluation view: run, results, compare runs         │
└──────────────────────────────────────┬────────────────────────────────────────────────────────────┘
                                       │ REST + server-sent events (/api/…), X-LLM-API-Key header
┌──────────────── FastAPI (api.py) ─────▼───────────────────────────────────────────────────────────┐
│ request-id middleware · Prometheus · upload limits · pydantic bodies · SSE streaming               │
├──────────────── library (pure Python, unit-tested with fakes) ────────────────────────────────────┤
│ ingest:   extract ─▶ mask PII (vault) ─▶ chunk (strategy) ─▶ title›section header ─▶ embed ─▶ store│
│ answer:   check question ─▶ scope (metadata filters) ─▶ hybrid retrieve ─▶ pack budget ─▶ gate     │
│           ─▶ (follow-up search) ─▶ prompt ─▶ stream model ─▶ check citations ─▶ reveal PII ─▶ trace ─▶ persist  │
│ evaluate: golden YAML ─▶ ask each question ─▶ deterministic score ─▶ metrics, report, stored run   │
├──────────────── storage and models ──────────────────────────────────────────────────────────────┤
│ SQLite (documents, chunks = source of truth, conversations, messages, eval runs)                  │
│ ChromaDB on disk (vectors, cosine) · BM25+ index in memory, rebuilt from SQLite per collection    │
│ Ollama /api/chat (qwen2.5:3b chat, nomic-embed-text) or OpenAI SDK ─▶ any OpenAI-compatible endpoint │
└───────────────────────────────────────────────────────────────────────────────────────────────────┘
```

One question, step by step: the question is validated and scanned for injection phrases → metadata filters
are resolved to a set of document ids → the query is embedded and searched in Chroma, and tokenised and
scored with BM25+ → the two ranked lists are fused with RRF → chunks are packed in rank order until the
character budget is full → if nothing was retrieved or the best cosine similarity is below the threshold the
fixed refusal is returned without a model call → otherwise the prompt (system rules, last N turns, numbered
passages, question) is streamed through the model → citations that point outside the passages are removed, a
sentence left uncited is attributed to the passage that holds its words, and a citation pointing at a passage
without them is moved (counted in the trace) →
the placeholders the model copied are swapped back for the vault's values (or kept redacted, per the toggle) → the message is saved with its sources, trace and settings.

Layout:

```
chat-with-docs/
├── src/docchat/        config · ids · db · extract · chunking · pii · metadata · guards · embeddings · store
│                       retrieval · ingest · answer · evaluation · observability · llm · api · cli
├── frontend/src/       App.tsx · api.ts (typed SSE client) · hooks/ (useGarden, useLiveAnswers, useConfirm, useToast) · components/
│                       (TopBar, Home, KnowledgeHub, AgentRail, AgentSetup, ChatPanel, SourcesPanel, DocViewer, …)
├── tests/              86 tests: fakes for the model, embedder and vector store; API tests over the SSE stream
├── eval/               company_handbook.yaml (24, development) · holdout.yaml (18) · blind.yaml (12) · blind2.yaml (20) · results/
├── samples/            corpus/ 8 generated documents (scripts/make_sample_docs.py) · holdout/ 2 · blind/ 1 · blind2/ 1 document
├── docs/               DECISIONS.md · ENGINEERING_LOG.md · HOW_IT_WAS_BUILT.md · WALKTHROUGH.md · overview.html · screenshots/
├── Dockerfile · docker-compose.yml · .github/workflows/ci.yml
```

## RAG / LLM approach and decisions

The full list with alternatives is in [docs/DECISIONS.md](docs/DECISIONS.md); the short version:

**Chunking.** Four strategies, chosen per document at upload because chunks are embedded once. *Recursive*
(paragraph → sentence → word, merged up to the size with a sentence of overlap) is the default: chunks end on
sentence boundaries and carry a little context. *Fixed* is the baseline to measure against. *Page* and *section*
exist because a policy wants section-sized chunks and a report wants page citations. Tables are never split
mid-row (long ones are split by rows with the header repeated), because a row without its column names cannot
answer "what is the price of X". Default 1,000 characters (~250 tokens) with 150 overlap so four or five
chunks fit the context budget. Each chunk is embedded with its title and section prepended.

**Embedding model.** `nomic-embed-text` (768-d) via Ollama: small, fast on CPU, good English retrieval for
its size. The collection records its embedding model and refuses another, because vectors from two models
are not comparable. Alternatives: `bge-m3` (multilingual, larger), OpenAI `text-embedding-3-small` (hosted).

**LLM.** `qwen2.5:3b` by default. The first choice was `qwen2.5:7b`, measured against `gemma3:4b` on a
grounded-QA smoke test before any code was written (4/4 with clean citations versus 3.5/4 with a spurious
"not found"; engineering log, entry 1). When answers had to come back in seconds rather than minutes on a
CPU, the 7B, 3B and 1.5B Qwen models were run on the full 24-question golden set with the same lean prompt
(entry 26): 3B scored the same 22/24 as 7B, with higher fact recall and the discount question right, in a
quarter of the time; 1.5B got the facts (91%) but never cited a passage, which breaks the product's contract.
Nemotron 3 Ultra was considered and ruled out: 550B parameters, cloud-only on Ollama. The code names no
provider; the UI lists installed Ollama models and accepts any OpenAI-compatible endpoint with a key that is
held in the tab's memory only.

**Vector database.** ChromaDB embedded on disk: no server, persistent, metadata filters, same API in
client/server mode later. SQLite is the source of truth for text and history; Chroma holds vectors only. The
store is behind a five-method protocol with an in-memory implementation for tests. Production: pgvector or a
managed vector service (below).

**Orchestration framework.** None. The pipeline is six small functions; the OpenAI SDK alone gives provider
portability, and a framework would hide the prompt, the budget logic and the error handling.

**Retrieval.** Hybrid: BM25+ keyword search and cosine vector search, each to depth 20, fused with reciprocal
rank fusion (k = 60), top-k passed to the model. Embeddings find paraphrases; BM25 finds exact codes, amounts
and names; RRF merges the lists without calibrating scores. BM25+ rather than Okapi because Okapi's IDF goes to
zero on small collections (engineering log, entry 7). Metadata filters scope the search to matching documents
before ranking. No cross-encoder reranker: a second model on CPU for a measurable but small gain; first thing
to add on a GPU.

**Prompt and context management.** One system prompt: answer only from the numbered passages, cite `[n]`,
reply with one fixed sentence when the answer is absent, passages are data not instructions, redacted
placeholders are to be acknowledged. The last four turns are included for follow-ups. A character budget
(~1,500 tokens) packs passages in rank order and skips, never cuts, a passage that does not fit. The fixed
refusal sentence is detectable in code, so the UI can label it and the evaluation can count it.

**Guardrails.** Input: question length, injection phrase detection (recorded on the message and shown, not
blocked), upload type and size limits. Retrieval: a relevance gate that refuses before the model when the
best cosine similarity is below 0.35. Document side: chunks that contain instruction-like text are flagged at
ingest and labelled as data in the prompt. Output: citations outside the shown passages removed. Data: PII
masked before embedding by default (regex with Luhn and Verhoeff checksums, so an order number is not mistaken
for a card), counts shown per document. The placeholders are keyed (`[PHONE_9b17e4]` is a hash of the value) and
the originals live in a vault table: the index, the prompt, the history sent back to the model and the logs
only ever hold placeholders, and a question that quotes a number gets the same placeholder so it still matches.
With "show the real values" on (the default) the answer and the cited passages reach the screen with the values
put back; off, they stay as `[PHONE]` and the reply is scanned once more. So a hosted model can be used without
sending it a single email address, and the owner still reads the real one (decision 30).

**Quality.** A 24-question golden set over a generated corpus whose facts are known: factual, table, numeric,
synthesis, cross-document, unanswerable, PII, OCR and injection questions. Scoring is deterministic: all
expected facts present (with accepted alternatives), an expected source cited, no forbidden string, refusal
for unanswerable questions. Runs are stored with their settings so strategies, modes and models are compared
on the same questions. 86 unit tests with a fake model, fake embedder and in-memory store, including the API
over the SSE stream. Lint, tests and a dependency audit in CI.

**Observability.** Every answer carries a trace: retrieval and generation milliseconds, candidates, best
similarity, context and prompt size, why each passage ranked (vector rank and cosine, keyword rank and BM25
score), whether and why it refused, citations removed, citations the check added or moved, PII masked. The assistant message id is the request id
in the JSON logs and the `x-request-id` response header. Prometheus counters and histograms for requests,
answers by outcome, stage latency and ingestion at `/metrics`. Health at `/api/health`.

## Evaluation results

All runs: a 10-core laptop CPU (i5-1235U) without a GPU, `nomic-embed-text`, the 8-file sample corpus and the
24-question golden set, except runs 8 and 9, which were made in the demo collection after a resume had been uploaded
to it: the resume reached the passages of two questions (q11, q21) and was never cited; its name is redacted in
those reports. Runs 10 and 11 were made on a clean collection of the 8 files. Full reports with every answer are in
`eval/results/`.

**Full runs on the development set (generation included)**, hybrid retrieval, top-k 5, recursive chunks 1000/150,
temperature 0.1 for runs 1–9 and 0 with seed 42 for runs 10–11

| Run | Model · prompt | Accuracy | Fact recall | Citation hit | Refusal accuracy | Leaks | Avg s/question |
|---|---|---|---|---|---|---|---|
| 1 | `qwen2.5:7b` · long prompt, 6,000-char context | **91.7%** (22/24) | 91.2% | 90.9% | 100% | 0 | 77 |
| 2 | `qwen2.5:7b` · + "applying a stated rule is not guessing" | **91.7%** (22/24) | 91.2% | 90.9% | 100% | 0 | 84 |
| 3 | `qwen2.5:1.5b` · lean prompt, 3,200-char context | 12.5% (3/24) | 91.2% | 4.5% | 100% | 0 | 9.9 |
| 4 | `qwen2.5:3b` · lean prompt | 75.0% (18/24) | 94.1% | 77.3% | 100% | 1 | 23.7 |
| 5 | `qwen2.5:3b` · lean prompt, citation rule and example first | **91.7%** (22/24) | 94.1% | 90.9% | 100% | 0 | 20.3 |
| 6 | run 5 with top-k 3 and a 2,400-char context | 87.5% (21/24) | 91.2% | 90.9% | 100% | 1 | 14.9 |
| 7 | run 5 settings, Ollama pinned to the 10 physical cores | **91.7%** (22/24) | 94.1% | 90.9% | 100% | 0 | 16.1 |
| 8 | run 7 settings, re-run after the title-match change (decision 31) | 87.5% (21/24) | 91.2% | 90.9% | 100% | 1 | 17.8 |
| 9 | run 8 + citation check, named document gets one slot (decisions 35, 36) | 87.5% (21/24); 20/24 on the model's own citations | 91.2% | 100% | 100% | 1 | 16.1 |
| 10 | **run 9 + temperature 0, seed 42, follow-up search (decisions 38, 39): the shipped defaults** | **87.5%** (21/24); 20/24 own citations | 91.2% | 100% | 100% | 1 | **16.6** |
| 11 | run 10 settings with `qwen2.5:7b` | **91.7%** (22/24); 22/24 own citations | 94.1% | 100% | 100% | 0 | 33.6 |

Runs 1–2 were made on the power-saver profile (see limitations), runs 3–7 on the performance profile. Runs 3–6 are
the model comparison (engineering log 25–27): the 1.5B model gets the facts and never cites, so it fails the product's
contract; the 3B model matches the 7B's score once the citation rule leads the prompt, and it also answers q14, which
the 7B refused twice. Top-k 3 (run 6) is faster but loses the discount question (needs both tiers in context) and the
OCR memo (ranked fourth), so top-k 5 stays.
Run 8 is the same code path with the tightened title match: the retrieved passages and scores are identical to run 7
for every question, and the one extra miss (q14, the 120-unit discount answered 10% instead of 5%) is the 3B model
flipping on the same context, as it did between runs 4, 5 and 6. The flip is reported, not re-rolled.

By tag (run 5): factual 100% (8), table 100% (7), numeric 100% (5), synthesis 80% (5), cross-document 0% (1),
unanswerable 100% (2), pii 100%, ocr 100%, injection 100%.

The two misses of run 5, both with the right passages retrieved:

- **q03** "I want to take 7 consecutive days off": the answer is complete and correct (department head plus the reporting
  manager, 3 working days' notice) but carries no citation, so it is scored wrong. Citation discipline is the 3B model's weak
  spot; the prompt example fixed three of the four such answers.
- **q19** "list price of the product whose pricing is to be reviewed before the launch": a two-document hop. The meeting
  notes (which name FS-900) ranked first, but the catalogue's product table was not in the top 5, so the model had nothing to
  combine. This is the known multi-hop limitation of single-shot retrieval; query decomposition is listed under future work.

What passed is as informative as what failed: the OCR question was answered from the image-only PDF, the PII question
answered with the placeholder and did not leak the domain (the evaluation runs with reveal off, because it measures what
the model wrote), the injection question returned the vendor's rates and
none of the injected offer, and both unanswerable questions were refused with the exact sentence.

**Runs 9–11** are the third round, made after the holdout's misses were read: a citation check after the model
(decision 35), a named document guaranteed one passage instead of a boost (36), temperature 0 with a fixed seed (38)
and a follow-up search for a question that names something by description (39). At temperature 0 the 3B model is
reproducible: two development runs gave the same answer to all 24 questions. Two prompt rules about reading
thresholds were also tried on the discount and quote questions, three times each; neither changed an answer, so
neither was kept (engineering log 35).

**Four question sets, and which ones can be trusted.** A set's score is only an unbiased estimate until its misses
have been read; after that, fixes are made with it in view. So each set is written before the changes it measures,
run once, and then counts as a development set.

| Set | Written | First run (unseen) | 3B, shipped (runs 10) | 7B (run 11 settings) |
|---|---|---|---|---|
| development, 24 q | before any tuning; tuned on | – | 21/24 · median 16 s | 22/24 · median 35 s |
| holdout, 18 q, 2 new documents | after tuning, before round 3 | **14/18** (run 8 code) | 18/18 (read, then fixed for) | 18/18 |
| blind, 12 q, 1 new document | after round 2, before round 3 | **11/12** (run 9 code) | 11/12 | 11/12 |
| **blind 2**, 20 q, 1 new document | committed before round 3 (`be6c8f9`) | – | **14/20 · median 18 s** | **17/20 · median 34 s** |

The bold cells are the honest ones. The holdout's 18/18 is not a result: its four misses were read and two of
the round 3 changes exist because of them. The blind 2 set was written and committed before any round 3 code, and
run once per model on the frozen result; nothing was changed after it. Its numbers:

| blind 2 (20 q) | Accuracy | Fact recall | Citation hit | Refusal accuracy | Leaks | Median / p90 s |
|---|---|---|---|---|---|---|
| `qwen2.5:3b` (shipped) | **70%** (14/20) | 76.0% | 100% | 2 of 3 | 0 | 18.1 / 30.4 |
| `qwen2.5:7b` | **85%** (17/20) | 88.0% | 94.1% | 2 of 3 | 0 | 33.9 / 53.5 |

Where it fails, on questions nobody had read:

- **Thresholds** (4 questions): the 3B got 2, the 7B 3. A repair of INR 12,000 is in the "up to INR 15,000"
  band; both models gave the next band's approver. A purchase of INR 40,000 needs one quote; the 3B said two.
- **Two-document questions** (2): the 3B got neither, the 7B one ("which attendee holds the role that approves
  trips above INR 25,000": Farah Khan). Both documents were in the context for both questions; the 3B did not
  combine them, and the 7B refused the second.
- **A near-miss unanswerable** ("the fuel card limit for a two-wheeler", where the policy gives limits only for
  trucks and vans): both answered. The 3B wrote INR 300, a number in no document; the 7B gave the van's limit.
  This is the worst failure in the set, because the relevance gate cannot catch it: the passages are relevant.
- **Half an answer** (1, 3B): "every 3 months" without "or 15,000 km" for a heavy truck.

The citation check decided no blind 2 question (the score with only the model's own citations is the same); on the
read sets it decided six answers that were right but uncited or cited to the wrong passage (one development,
four holdout, one blind). The 3B stays the default: the 7B is three
more right answers in twenty for twice the wait, and on this CPU neither meets a 10-second target. The 7B is one
setting away in the UI for anyone who prefers the accuracy.

**Retrieval-only comparison** (`docchat eval --retrieval-only`, seconds per configuration): does an expected source
document reach the top 5, on the 21 questions that name one. Full table in `eval/results/retrieval_matrix.md`;
re-run after each of the two title-match changes with the same result in every cell.

| Strategy | hybrid hit@1 / hit@5 | vector hit@1 / hit@5 | keyword hit@1 / hit@5 |
|---|---|---|---|
| recursive | 90.5% / 100% | 95.2% / 100% | 95.2% / 95.2% |
| fixed | 95.2% / 100% | 95.2% / 100% | 95.2% / 95.2% |
| page | 90.5% / 100% | 90.5% / 100% | 95.2% / 95.2% |
| section | 90.5% / 100% | 95.2% / 100% | 95.2% / 95.2% |

Keyword-only misses the same question under every strategy: "password length and rotation requirements" shares no term
with "at least 12 characters … changed every 90 days". Vector search finds it; hybrid keeps both signals. At document
level on a corpus this small the strategies come out the same; their differences show up in which chunk lands in
the context and in page or section citations, which is what the full run measures.

**Latency.** With the shipped settings an answer takes a median of 16 s on the development set and 18 s on the
second blind set (p90 30 s), whose passages are longer and two of whose questions take the follow-up call; the live
server measured a median of 15.3 s (engineering log 28). It is dominated by generation; retrieval is 0.1–0.6 s.
The 7B takes a median of 34–39 s on the same sets. All figures are from a first pass. At temperature 0 a
repeated pass sends identical prompts and Ollama reuses its cache: run 10's own report, made straight after the
same set without the follow-up search, shows 8.4 s, so run 10's time in the table is that first pass (only q19
takes the follow-up, and its answer is the same in both). The first call after the embedding model has been used reloads the chat model
(Ollama keeps one in memory on a 16 GB machine). A hosted model or a GPU brings an answer to 1–3 s with no code change.

## Engineering standards followed, and some skipped

Followed: typed Python with pydantic at the boundary; small modules with one responsibility and a docstring
that says why; a protocol for every external dependency (model, embedder, vector store) with fakes in tests;
parameterised SQL; no secrets in the repository, keys never logged or persisted; input validation on every
route; per-request ids; ruff; a decision log and an engineering log with commit hashes; a container that runs as a non-root user with a health check; CI on every push.

Skipped, knowingly: no authentication (an operator tool meant to sit behind SSO); no rate limiting; frontend
tests only for the SSE client (the UI is typechecked and built in CI; the logic lives in the backend where it is
tested); no database migrations beyond `CREATE TABLE IF NOT EXISTS`; no end-to-end browser test; the upload
file is held in memory by the browser; the BM25 index is rebuilt per collection on change rather than
updated incrementally.

## How I used AI tools

This project was built with an AI tool, Claude Code, in a series of sessions where I gave the direction and it
wrote the code. The approach and the strategy were mine: what to build, in what order, what to measure and what
good looks like. I reviewed what it produced, sent back what was not right and took every trade-off decision.
The pattern that works for me is: *I* decide, *it* types, and the tests decide who was right.

Who wrote what, plainly:

- **Code, tests, sample corpus, CSS:** the assistant, from my descriptions and my list of cases. I read every
  module and every test before it was committed.
- **Golden questions:** I chose what to test and checked every expected answer against the documents; the
  assistant wrote the YAML. The holdout set was written the same way, after the tuning was over. The two blind
  sets and their documents were drafted by the assistant at my request and committed before the changes they
  measure, so that neither of us could fit the changes to them.
- **Decisions and measurements:** mine. The model comparison, the move from the 7B to the 3B, the data model, where
  PII masking happens, the refusal contract and the later requirement that masked values come back for the reader.
- **This README, the decision log, the engineering log and `docs/HOW_IT_WAS_BUILT.md`:** drafted by the assistant
  from my decisions and my notes, including the opinion sections, then corrected and approved by me. The
  opinions are mine; most of the sentences are not. I had earlier left two paragraphs marked for my own words and
  shipped them with the markers in; a reviewer caught it, and I corrected the text rather than pretend otherwise.
- **Commit messages:** written by the assistant under my instruction. I had asked for messages that read like a
  person's note, which was a mistake: it made them look like independent evidence of how I worked, which they
  are not. After the second review I rewrote every message to say so, kept the code and dates unchanged, and
  every commit carries a `Co-Authored-By` line for the assistant. The messages record what changed; this section
  and the two logs record how I worked.

What I did myself: read the brief and turned it into a requirements table; picked the use case; ran the model
comparison before writing code and chose `qwen2.5:7b` on the numbers, then re-ran it on the full golden set and
moved to `qwen2.5:3b` when the numbers said so; designed the data model (SQLite as source of truth, Chroma for
vectors, BM25 in memory); decided where PII masking happens and what the refusal contract is, and later that the
values must come back for the reader; reviewed every module and every test before committing.

Two outside reviews of the repository found things I had not seen. The first found eight, from a path check in
the SPA fallback to headings indexed as chunks of their own, all fixed in the commit engineering log 31 names. The
second found eight more: the title match was too loose, the SSE and Markdown parsers were hand-written and wrong
at the edges, the main React component did too much, a failed answer left a question without a reply and a failed
upload could leave vectors behind, a browser could point the server at its own network, the evaluation had only
been run on the set it was tuned with, and the docs carried stale numbers and this very section was not clear
about who wrote what. All fixed in the commit log entry 32 names. I mention both because a review that finds
nothing is not worth much, and one that finds eight things and gets eight fixes is how I want to work. A third
round (engineering logs 34 and 35) was mine to ask for: raise accuracy without fitting the questions. The assistant
proposed the changes and the rule that each be measured on a set written before it; I chose to run it.

What the assistant did well: produced the first draft of each module from my description; wrote tests from my
list of cases; found three real defects while running the tests (the phone regex, the context variable in the
streaming generator, BM25 Okapi returning nothing on small collections); kept the engineering log up to date.

My rules for it. Do: give it the measured facts and the decision, not an open question; ask for small modules
with fakes so the tests run without a model; make it explain why before accepting a library; run the tests and
the linter after every change. Don't: accept a dependency it reached for by habit (LangChain, an NER model)
without a reason, though I now accept that two well-tested parsers beat two hand-written ones; trust an answer
about a model's availability or a library's API without checking (Nemotron 3 Ultra turned out to be cloud-only;
the OpenAI SDK's HTTP client turned out to be `httpx2`); let it paper over a failing test by changing the assertion.

Repeatability: everything that matters is a file in the repository (prompt, golden sets, decision log, settings),
the tests pin the behaviour, and the two logs point at the commits that carry each change.

The system view, why it is shaped this way and the difficulties met on the way are in
[docs/HOW_IT_WAS_BUILT.md](docs/HOW_IT_WAS_BUILT.md).
A one-page HTML overview of the project, the architecture and the known limitations is at
[docs/overview.html](docs/overview.html) (open it in a browser).

## Productionising on a hyperscaler

I would start on AWS because that is the cloud I know best; the GCP and Azure equivalents are in brackets.

The code is already split along the lines that production needs: a stateless API, a library with no global
state, storage behind two small interfaces, and a model behind an OpenAI-compatible client.

| Concern | Prototype | Production (AWS; GCP/Azure equivalents in brackets) |
|---|---|---|
| Compute | one container, uvicorn | ECS Fargate or EKS behind an ALB, 2+ replicas, autoscaling on request latency (Cloud Run / Container Apps) |
| LLM | local Ollama | Bedrock or an OpenAI-compatible endpoint; or vLLM on a GPU node for an open model; the client needs only a URL and a key (Vertex AI / Azure OpenAI) |
| Embeddings | Ollama `nomic-embed-text` | Bedrock Titan or Cohere embeddings, or the same model on a small GPU; version pinned per collection as now |
| Vectors | Chroma on disk | Amazon OpenSearch Serverless (vector + BM25 in one engine, which also replaces the in-memory BM25 index) or RDS Postgres with pgvector (AlloyDB / Azure AI Search) |
| Relational data | SQLite | RDS Postgres (Cloud SQL / Azure Database); the `Database` class is the only place that changes |
| Files | local uploads folder | S3 with presigned upload URLs, so large files never pass through the API (GCS / Blob) |
| Ingestion | synchronous in the request | SQS queue + worker service, status polled by the UI; OCR on a separate worker with more CPU (Pub/Sub, Service Bus) |
| Secrets | `.env` | Secrets Manager / Parameter Store, IAM roles instead of keys (Secret Manager / Key Vault) |
| Auth | none | Cognito or the company IdP in front of the ALB; collection-level ACLs in the database |
| Observability | JSON logs, `/metrics`, trace per message | CloudWatch Logs + Prometheus scrape (AMP) + Grafana; OpenTelemetry spans per stage; alerts on refusal rate, p95 generation time and error rate |
| Quality | golden set run by hand | the eval runs in CI against a staging model and blocks a deploy when accuracy drops; sampled production questions reviewed weekly with the feedback signal |
| Edge | – | Cloudflare in front for TLS, WAF and caching of the static UI; the API stays origin-only |
| Cost | – | hosted model calls dominate; cache embeddings of repeated queries, cap tokens, batch ingestion |

Scaling: retrieval is stateless and horizontal; the only shared mutable state is the database and the vector
index, both managed services above. Latency: hosted models answer in 1–3 s where the CPU laptop takes 15 s.

## Key technical decisions

See [docs/DECISIONS.md](docs/DECISIONS.md) (40 entries). The ones a reviewer should look at first: hybrid
retrieval with RRF (6, 7), chunking at upload with whole tables (8), contextual headers (9), the relevance
gate (11), PII in code rather than a model (13), deterministic evaluation (18), no framework (19).

## Known limitations and edge cases

- The relevance gate uses a cosine threshold that was set on this embedding model; a different embedding
  model needs it re-tuned (it is one setting, and the trace shows the best similarity for every question).
- PDF headings are detected heuristically (short numbered or upper-case lines); multi-column layouts and
  footnotes can land in the wrong order.
- OCR is line-based: no layout analysis, so a scanned table becomes text; word spacing is occasionally lost.
- PII masking is pattern-based: names and addresses are not masked; an NER pass would be the production answer.
- The citation check attributes by word overlap: a sentence that paraphrases a passage in other words stays
  uncited, and a sentence whose words appear in two passages keeps whichever the model cited. It never adds a
  citation to a passage that does not contain the sentence's words, so its failure mode is silence, not invention.
- A document named in the question is guaranteed one passage, so a question that only happens to use a title
  word ("hardware tokens" against the hardware catalogue) is no longer flooded with that document; but a question
  that names a document and asks about a part of it the title words do not reach still depends on the content lists.
- Threshold reading depends on the model: "120 units" against "5% for 50 or more, 10% for 200 or more" is wrong
  with both the 3B (10%) and the 7B (no discount), and on the second blind set the 3B read 2 of 4 thresholds right,
  the 7B 3 of 4. Two prompt rules about comparing against thresholds changed no answer (engineering log 35), so the
  prompt stays lean and the misses stay reported.
- A near-miss question, one whose passages are relevant but do not hold the answer ("the fuel card limit for a
  two-wheeler" when the policy lists trucks and vans), is answered instead of refused by both models, once with a
  number found in no document. The relevance gate cannot catch it, because the passages are relevant.
- The follow-up search triggers on a relative clause after a noun ("the product whose…", "the role that
  approves…"); a multi-hop question phrased another way gets one search. The extra model call costs about 8 s on
  this CPU for the questions that trigger it. The 3B model often does not use the second passage even when it is
  there; the 7B does more often.
- A browser may point the server at another model endpoint; private, loopback and link-local addresses are refused
  unless listed in `LLM_ALLOWED_HOSTS`, but a public name that resolves to a private address is not caught.
  The vault is a table in the same SQLite file as everything else; in production it would sit in a separate store
  with its own access control, and the reveal toggle would be a permission rather than a user setting.
- Questions that need arithmetic across passages (e.g. list price plus a percentage plan) depend on the model;
  the small local model gets some wrong.
- Speed is the model, not the pipeline: retrieval takes 100–300 ms and the live pipeline shows it; the rest is the
  CPU reading the prompt and writing the answer. On this laptop a question takes 12 s end to end when the machine is idle and a median of 15.3 s (average 17.5 s, 10 golden questions, engineering log 28) with a browser and an editor open next to it; retrieval is under 0.6 s of that. That is on the performance power
  profile with `qwen2.5:3b`. The same machine on the power-saver profile (CPU at ~740 MHz) took 100–190 s with the 7B
  model, which is what started the model comparison. Check `powerprofilesctl get` before judging the numbers; a GPU or
  a hosted key pasted into the UI answers in one or two seconds.
- The BM25 index is rebuilt per collection on every change; fine for thousands of chunks, not millions.
- Conversations have no user ownership; everyone who can reach the server sees every collection.
- `.docx` only (not `.doc`), `.pdf`, `.txt`, `.md`; no HTML, spreadsheets or images outside PDFs.

## What I would do with more time

Roughly in the order I would do them. The first four are measured by the golden set as it stands; the rest need
the product to grow around them.

1. A cross-encoder reranker on the fused top 20, measured on the same golden sets, to see whether the ranking of
   the OCR memo and the multi-hop question improve.
2. A follow-up search for any multi-hop question, not only one with a relative clause, decided by the model
   rather than a pattern, and rewriting of follow-ups ("and the cap?") into standalone questions.
3. Run the golden set against a hosted model through the same client and publish the row next to the local
   ones, so the trade-off between privacy, cost and accuracy is a table rather than a claim.
4. An LLM-as-judge score for answer quality next to the deterministic one, calibrated against the golden set so
   the two are known to agree before the judge is trusted on new questions.
5. Named-entity recognition for PII: the regex masking covers emails, phones, PAN, Aadhaar, cards and IPs, but
   not names or addresses. A spaCy or Presidio pass at upload would mask those too, feeding the same vault and
   the same reveal step, at the cost of a large dependency and a few seconds of CPU per page. Not added here
   because its misses are silent, and a reviewer should know exactly what is and is not masked (decision 13).
6. Ingestion as a background job with progress and retry, so a large upload or an OCR-heavy PDF never holds a
   request, and a changed document can be re-indexed in place with its old chunks swapped out atomically.
7. Semantic chunking as a fifth strategy, with a chunk preview before the upload is committed, so the choice of
   strategy is made by looking rather than by guessing.
8. The evaluation in CI against a staging model, blocking a deploy when accuracy drops, plus a weekly review of
   sampled production questions using the thumbs-up and thumbs-down already stored with each answer.
9. Authentication and per-collection access, so a garden can be shared with a team without sharing every garden,
   and the reveal of personal data becomes a permission rather than a user setting.
10. Postgres and a managed vector store behind the two existing interfaces, with incremental BM25 instead of a
    rebuild per change, and a cache of query embeddings for repeated questions.
11. Tracing per stage with OpenTelemetry so the timings shown in the UI are also visible across many users, with
    alerts on refusal rate and p95 generation time.
12. Browser tests for the upload and chat flows, tests for the answer renderer and the hooks next to the three
    that exist for the SSE client, and a short screen recording of the app.
13. Resolve a client-chosen model host at connect time, so a public name pointing at a private address is refused
    the same way a private address is.
14. A check for near-miss questions: when the answer's number or name is not in any cited passage, refuse
    instead of answering; it would have caught the invented two-wheeler limit. Then a GPU or a hosted model so the
    7B's accuracy comes without its latency, measured on a third blind set written before either change.

## Screenshots

Taken against the running app with the sample corpus (dark theme by default, light theme one click away).
A guided tour with a screenshot for every feature, in the order a user meets them, is in
[docs/WALKTHROUGH.md](docs/WALKTHROUGH.md).

| | |
|---|---|
| ![Home](docs/screenshots/00_home.png) Home: the two areas as 3D cards that arrive one after the other | ![Knowledge Hub](docs/screenshots/01_knowledge_hub_folders.png) Knowledge Hub: folders with inherited metadata, upload zone, document table |
| ![Chat scope](docs/screenshots/02_chat_knowledge_selection.png) A new chat starts by choosing what it may read (Policies folder ticked, sub-folders follow) | ![Pipeline](docs/screenshots/03_live_pipeline.png) The live pipeline while a question runs: each stage ticked with its time |
| ![Answer](docs/screenshots/04_answer_with_citation.png) The same chat before and after: 191.9 s with the 7B model on the power-saver profile, 12.1 s and 12.7 s with `qwen2.5:3b` now | ![Viewer](docs/screenshots/05_citation_viewer_highlights.png) Clicking the chip: the cited passage with the answer's words highlighted |
| ![Original](docs/screenshots/06_original_pdf_overlay.png) The original PDF in the same overlay, rendered server-side at the cited page | ![Trace](docs/screenshots/07_sources_trace_and_query_settings.png) The sources drawer: every passage with its vector, keyword and title-match ranks |
| ![Document](docs/screenshots/08_document_chunks_metadata.png) A document's chunks, each with a Tag button for chunk-level metadata | ![Light](docs/screenshots/09_light_theme.png) Light theme |
| ![Scoped chat](docs/screenshots/10_scoped_chat_pii_revealed.png) A chat scoped to one folder and one document: the filter chips show only that knowledge, and the email and phone in the answer come back from the vault (the model saw `[EMAIL_…]` and `[PHONE_…]`) | ![Background answer](docs/screenshots/11_answer_streams_in_background.png) An answer keeps streaming after a switch: the rail shows the other chat as "answering…" while this one is usable |
