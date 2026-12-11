# How this was built: the directions I gave, in order

This is the record of how I drove the build with an AI pair programmer (Claude Code). Each point is a direction I
gave, in my words at the time, followed by what it turned into. The commits, the decision log and the engineering
log carry the detail; this page is the thread that connects them. It exists because the interview questions will be
about the code, and the honest answer to "how did you build this" is "I decided, it typed, the tests decided who was
right".

## Standing rules, given at the start and kept throughout

- **Reuse what we already know.** We had just finished another assessment in the same workspace. Start from that:
  same model family, same testing style, same step-by-step way of working.
- **Document what was implemented and why, every time.** Questions will be asked on the code, so nothing goes in
  without a reason that can be read later. This became `docs/DECISIONS.md` (30 entries, each with the alternative
  that was rejected) and `docs/ENGINEERING_LOG.md` (30 entries, each pointing at its commit).
- **Small changes, tested with fakes, committed as they happen.** No model, no network in the unit tests. Every
  commit message is written like a human note: a short title and a few lines on why.
- **Push to GitHub as we go.** The history is the evidence of the process.
- **The opinion sections of the README are mine.** The assistant drafts facts; I write what I think.

## The directions, in order

1. **"We will go with option 1, Chat With Your Docs. Read the brief thoroughly."** The brief was turned into a
   requirements table before any code; the use case and the model were chosen on measured numbers (decision 1: the
   7B model answered 4/4 with clean citations, the 4B alternative added a spurious refusal).

2. **"Check the web for the best RAG UI; support tables, text, docx, pdf, OCR if needed; different chunking
   strategies; metadata in the UI for faster retrieval; a proper embedding model; a vector database; BM25 plus
   hybrid search; top-p and top-k in the UI with the reason why; PII masking; guards."** This sentence is the
   feature list. It became: extractors for PDF, DOCX, TXT and Markdown with tables kept as Markdown tables
   (`extract.py`); four chunking strategies with sliders (`chunking.py`); metadata at folder, document and chunk
   level used as retrieval filters (`metadata.py`); nomic-embed-text in ChromaDB; BM25+ and cosine fused with
   reciprocal rank fusion (`retrieval.py`); every generation setting in the settings panel with a one-line "why";
   PII masking with checksums (`pii.py`); injection detection, a relevance gate and citation validation (`guards.py`).

3. **"Run it with the frontend and show me the UI."** Screenshots became part of every round: nothing is reported
   as done until it is seen on screen. The screenshot scripts wait for the Send button to come back, after the
   first one caught an answer mid-stream (log 15).

4. **"I should be able to give metadata at chunk level. The conversation UI is not sleek; make it like this 3D
   reference."** Chunk-level metadata with a Tag button on every chunk (decision 24), and the first visual round:
   the orb, dark glass panels, the pipeline that ticks through its stages, the citation chips that open the passage.

5. **"Before the UI, run the eval again with the new retrieval and show the results."** Measurement before polish.
   The 24-question golden set was re-run after the title-match change; the results table in the README has one row
   per run, including the ones that did worse.

6. **"Don't keep the knowledge and the chats open at once. Show the two options as 3D cards, one after the other.
   A chat should pick its knowledge, a folder or a file. And 191 seconds for an answer is not acceptable; get it
   to 10."** Two outcomes. The home screen with two cards and the "what may this agent read?" step (decision 28,
   commit `cef1325`). And the diagnosis that the laptop was on its power-saver profile with the CPU at 740 MHz
   (log 25), which nothing in the code could have found.

7. **"Compare the models, delete the previous one if the new one performs best, use the best feasible open-source
   model, and check the latency: 10 seconds maximum."** Three models on the full golden set with the same lean
   prompt (log 26): the 1.5B never cites, the 3B matches the 7B at a quarter of the time and gets one question the
   7B refused. `qwen2.5:3b` became the default (decision 29); the 7B and the 1.5B were removed from the machine;
   Ollama was pinned to the physical cores (log 27). The honest result: 12 s idle, 15 s median under load, not 10.

8. **"Run it, make the UI run. 14.5 is decent. Put the 191-to-15 story in a commit."** Measured again on the live
   server, ten questions back to back, and committed with the raw log (log 28, commit `67caded`). I accepted the
   number instead of trading accuracy for it: top-k 3 was faster but lost a question.

9. **"In a new chat with only the resume selected, everything else still appears. And the PII: the name and the
   mobile number are masked, that is right, but when retrieving we should match the masked token with the vault
   and give the actual values."** The filter chips now follow the chat's knowledge, and the masking became
   reversible: keyed placeholders, a vault table, the values put back after the model has answered (decision 30,
   commit `f829ec3`). The model still never sees a value.

10. **"It may be Aadhaar or anything; whatever is masked with a token and stored in the vault should be retrieved,
    with the query checked for masking too."** The restore covers every type, and a question that quotes a number
    is keyed the same way as the documents, so it still matches the index and the raw number stays out of the
    prompt.

11. **"If I choose the next chat, nothing is running in the background."** An answer now keeps streaming after a
    switch; the rail shows the chat as "answering…" and the answer is there when you come back (log 30).

12. **"Add NER to the README. Add the directions I gave, humanised and in points. Explain the project, the
    limitations and the architecture in HTML. Commit."** This page, the NER item under "with more time", and
    `docs/overview.html`.

## What I would say about the process

- The assistant was fastest at the parts that are the same in every project (extractors, the SSE client, the
  CSS) and needed the most direction on the parts that define this one: what to measure, what counts as done,
  which trade-off to take.
- Three of the real defects were found by the tests it wrote from my list of cases, not by either of us reading
  the code (log 5, 6, 7).
- The two biggest findings were outside the code: the power profile of the laptop, and that the first PII design
  had thrown away values I needed. Both came from using the product, not from reviewing it.
- Everything it did is in the commit history, with the reason, so a reader can disagree with a decision at the
  commit where it was made.
