ok# How this was built

This project was built with an AI tool, Claude Code, and I want to be clear about what that means. The approach
and the strategy were mine: what to build, in what order, what to measure, what good looks like and what to
leave out. I guided Claude through the whole journey, step by step, reviewing what it produced, sending it back
when it was not right, and deciding every trade-off along the way. It wrote the code, the tests, the commit
messages and the first draft of every document, this one included; the shape of the system, the choices below
and the corrections when things went wrong came from that guidance, and I corrected and approved the text. The
tests and the golden sets settled every disagreement. The README's "How I used AI tools" section says who wrote
what, item by item.

This page is the short version: the system as it is, why it is shaped that way, and what went wrong on the way.
The detail is in `docs/DECISIONS.md` and `docs/ENGINEERING_LOG.md`, each entry with its commit.

## What this is, in one paragraph

A showcase of retrieval-augmented generation done properly, end to end: documents in, grounded and cited answers
out, with every step measurable and visible. The RAG pipeline is the substance; the interface on top of it (the
home screen, the knowledge garden, the agent chats, the live pipeline, the citation viewer) is there so that the
substance can be seen and judged without reading the code. Nothing in the UI does work the library does not
already do.

## How we worked

- Start from the knowledge we already have: a local Qwen model, deterministic tests with fakes, a golden set.
- Every change small, tested without a model or network, committed as it happens. The commit messages are the
  assistant's, written under my instruction, and say so; they record what changed, these notes record how I worked.
- Everything implemented has a written reason next to it, because the questions will be about the code.
- Nothing is reported as done until it is seen running in the UI.
- Numbers before opinions: measure, then decide, then write it down.

## The system

Five layers, one data directory, two models.

| Layer | What lives there | Why it is separate |
|---|---|---|
| **Browser** (React, TypeScript) | Home with two cards; Knowledge Hub; RAG Agents: chat rail, knowledge step, chat, sources drawer, citation viewer; settings; evaluation | It only talks SSE and JSON; everything it shows comes from the trace the server already keeps |
| **API** (FastAPI) | Collections, folders, documents and upload, chunks and metadata, scoped facets, conversations and ask, models, evaluation, health and metrics | Thin: validates, resolves the chat's scope, streams events; no retrieval or prompt logic |
| **Library** (pure Python) | extract, pii, chunking, metadata, embeddings, store, retrieval, guards, answer, ingest, evaluation, llm | Each step is a function with an interface a fake can stand in for; 86 tests run in a second |
| **Storage** | SQLite (documents, chunks, conversations, messages, PII vault, eval runs); ChromaDB (vectors); the original files | SQLite is the source of truth and one file to back up; vectors and BM25 are rebuildable from it |
| **Models** | Ollama for chat and embeddings; any OpenAI-compatible endpoint with a key | Local by default so it runs without an account; the key is a header, never stored |

**A document goes in** as extract → mask PII (keyed placeholders, originals to the vault) → chunk by the chosen
strategy → title and section prepended → embed → store. Every chunk stays visible afterwards.

**A question comes back** as guard → scope (the chat's folders and documents, metadata filters) → hybrid
retrieve (BM25+ and cosine fused by rank) → pack whole chunks into a character budget → relevance gate → prompt
with numbered passages → stream → remove citations that point outside the passages, attribute an uncited sentence
to the passage that holds its words → put the vault's values back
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

## What was achieved

- On the 24-question development set: 21 correct with the shipped 3B model, 22 with the 7B; every answer cited,
  every unanswerable question refused with the exact sentence, zero PII leaks, injection text ignored.
- On questions no change was tuned against: the holdout's first run 14 of 18, the first blind set 11 of 12, and the
  second blind set, committed before the last round of changes and run once, 14 of 20 with the 3B and 17 of 20
  with the 7B. The gap to the development set is the honest number and is reported, not hidden.
- At temperature 0 with a fixed seed the same question gives the same answer, run after run.
- The expected document reaches the top 5 for every question that names one, with hybrid retrieval.
- Answers in a median of 16–18 s on a laptop CPU with a 3B model, down from 191 s; every stage timed and shown.
- Personal data never reaches the model, the index or the logs, and the owner still reads the real values.
- 86 backend tests that run in a second without a model, 3 for the browser's stream client; a deterministic
  evaluation that can be re-run by anyone.

## Known limitations

- **Speed on a CPU.** A 3B model reading 450 tokens of passages and writing the answer is 12–16 s. The
  10-second target needs a GPU or a hosted model.
- **Multi-hop.** A question that names something by description gets a follow-up search that finds the second
  document; the 3B model mostly does not use it (0 of 2 on the second blind set), the 7B does half the time.
- **Small-model habits.** The 3B model sometimes answers correctly without a citation (the citation check now
  repairs that when the passage visibly holds the sentence's words), and threshold reading is unreliable: 2 of 4
  right on the second blind set (the 7B 3 of 4); two prompt rules about it changed no answer.
- **Near misses.** Asked for a value the passages almost give (a fuel limit for a vehicle type the policy does not
  list), both models answer instead of refusing, the 3B once with a number found in no document.
- **Citation check by word overlap.** A paraphrase in other words stays uncited; a sentence whose words are in two
  passages keeps the model's choice. It never attaches a passage that lacks the words.
- **Pattern-based PII.** Emails, phones, PAN, Aadhaar, cards and IPs are masked; names and addresses are not.
- **Extraction heuristics.** PDF headings are guessed from short lines; OCR is line-based.
- **Single machine.** SQLite, in-memory BM25, no authentication, synchronous ingestion: right for a prototype
  that runs on your own laptop, not for many users.

## What changes with a cloud model

The client needs only a URL and a key, so a hosted model is a setting, not a change. What it buys:

- **Latency:** one to three seconds per answer instead of fifteen.
- **Accuracy:** a larger model closes the two remaining misses (the uncited answer and the multi-hop question)
  and does the arithmetic the 3B gets wrong; the same golden set measures it.
- **Privacy stays local:** the vault never leaves the machine; the hosted model receives placeholders only.

Running the whole app in the cloud follows the lines the code is already split on: a stateless API, storage
behind two small interfaces, a model behind one client. The README's "Productionising on a hyperscaler" table
maps each piece to a managed service.

## Changes along the way

What the project looked like at the start and what it became, in the order it happened.

- **Model:** `qwen2.5:7b` chosen on a four-question check → compared on the full golden set against the 3B and
  1.5B → `qwen2.5:3b` as the default, the others removed.
- **Prompt:** a long rule list → a lean prompt with the citation rule and a worked example in the first line,
  because a small model follows the first instruction best; context budget 6,000 → 3,200 characters, history 4
  turns → 2, answers capped at 400 tokens.
- **Retrieval:** vector only → hybrid BM25+ and cosine with rank fusion → a title-match list added so a question
  about "the resume" finds the resume → the match tightened to distinctive title words, ranked by BM25 → the
  list turned from a boost into a guarantee of one passage, after the holdout showed "hardware tokens" flooding
  the context with the hardware catalogue.
- **Metadata:** per document → folders with cascading metadata → chunk-level tags, all usable as filters.
- **Knowledge for a chat:** every chat read the whole collection → a chat picks folders and files first, and the
  filter chips follow that choice.
- **PII:** plain `[EMAIL]` placeholders → keyed placeholders with a vault, values restored after the model, the
  question keyed the same way.
- **Interface:** three panes always open → a sleek dark chat with the orb and the live pipeline → a home screen
  with two 3D cards, each area full width, sources in a drawer, answers that keep streaming across chats.
- **Ollama client:** the OpenAI-compatible endpoint → the native `/api/chat`, because the compatibility layer
  ignores the options that matter on a CPU (context size, keep-alive, thread count).
- **Evaluation:** one full run → seven runs kept side by side in the README, including the ones that did worse,
  plus a retrieval-only matrix because a full run on this CPU takes half an hour → a holdout set written after
  tuning, with two documents the system had never seen, run once and reported next to the development set → the
  holdout's misses read and two of their causes fixed, which made it a second development set, so a blind set
  with one more unseen document was written and run once after that → a second blind set, 20 questions, committed
  before the last round (temperature 0, a follow-up search, the 7B compared) and run once per model.
- **Browser:** hand-written SSE and Markdown parsers → `eventsource-parser` and `react-markdown`; one large App
  component → the garden's data in a hook of its own, deletes confirmed in-app instead of by the browser's dialog.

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
- **An outside review found eight things I had not.** A path check missing in the SPA fallback, headings indexed as
  chunks of their own, an upload that blocked the event loop, a missing lockfile that made the Docker and CI paths
  untrue, a scratch file committed, config drift, loose typing in the frontend, and the README's own-words sections
  shipped with their markers. All eight fixed in one commit, `4a2a2cd` (engineering log 31).
- **A second review found eight more, and one of them was about me.** The title match counted any three-letter word
  shared with a title, so "policy" matched three documents; the browser's SSE reader and Markdown renderer were
  hand-written and wrong at the edges; the main React component held twenty pieces of state; a failed answer left the
  question with no reply and a failed upload could leave vectors behind; a browser could point the server at its own
  network; the only evaluation was on the set the prompt had been tuned with; the docs had stale counts; and the
  README was not plain about who wrote its opinion sections or the commit messages. The first seven are code and
  measurement, fixed in the commit engineering log 32 names, with a holdout set run once. The last one I fixed by
  saying it: the assistant drafted the text and the commit messages under my direction, and every commit message
  now says so. The lesson I keep: the things a reviewer finds are the things the author stopped seeing.
- **A score that improved because I had read the questions.** After fixing two holdout misses the holdout scored
  18 of 18, which measures nothing: its misses were the brief for the fixes. The answer was a rule, not a better
  number: write each new set before the changes it measures, commit it on its own, run it once. The second blind
  set (14 of 20) is lower than every other number in this repository, and it is the one to believe.
- **The evaluation was measuring a different setting from the app.** The browser sent temperature 0; the
  evaluation and the command line used the server default, 0.1. Both are 0 with a fixed seed now, and two
  development runs gave identical answers.
- **Environment:** the corporate npm registry did not resolve, so `npm install` is left to a connected machine;
  pip's resolver hung on the OCR extra, so it is installed separately and stays optional.

## Suggested improvements, in the order I would do them

1. A cross-encoder reranker on the fused top 20, measured on the same golden set.
2. A refusal check for near misses (the answer's number must appear in a cited passage), and a follow-up search
   decided by the model rather than a pattern.
3. Named-entity recognition at upload for names and addresses, feeding the same vault.
4. Ingestion as a background job with progress, so large uploads do not hold a request.
5. The evaluation in CI, blocking a deploy when accuracy drops; sampled production questions reviewed with the
   thumbs-up and thumbs-down already collected.
6. An LLM-as-judge score for answer quality next to the deterministic one, calibrated on the golden set.
7. Postgres and a managed vector store behind the two existing interfaces; authentication and per-collection
   access.
