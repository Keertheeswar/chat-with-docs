# Walkthrough: every feature, one screen at a time

A guided tour of the application in the order a user meets it. Each screenshot was taken against the running app
with the sample corpus (a fictional company, Meridian Logistics) plus one real resume. Read it top to bottom and
you have seen everything the product does; the README and `docs/HOW_IT_WAS_BUILT.md` explain why.

## 1. Home: two places to go

![Home](screenshots/00_home.png)

Two 3D cards arrive one after the other and tilt under the pointer. **Knowledge Hub** is where documents live;
**RAG Agents** is where questions are asked. The top bar carries the garden selector (a garden is a separate index),
the health light with the model in use, the Model settings button and the theme switch. The counters under the cards
are live: documents, folders, chats.

## 2. Knowledge Hub: folders with metadata that cascades

![Knowledge Hub](screenshots/01_knowledge_hub_folders.png)

Folders nest. A folder's metadata (category, tags, anything custom) is inherited by every document and chunk inside
it, so tagging "Policies" once tags fifteen chunks. The table shows each document's status, metadata, chunk count,
date and size. The whole area has the width of the screen; nothing else competes with it.

## 3. Add knowledge: the choices made at upload

![Add knowledge](screenshots/12_add_knowledge_dialog.png)

PDF, DOCX, TXT or Markdown, up to 25 MB. The choices that cannot be changed later are made here, each with a line
on when to pick it: the folder, the chunking strategy (recursive, fixed window, per page, per section), chunk size
and overlap, whether to mask personal data before indexing (on by default; the originals go to a vault), whether
to OCR scanned pages, and the document's own metadata. The dialog streams the ingest log while it runs.

## 4. A folder's metadata

![New folder](screenshots/13_new_folder_metadata.png)

Creating or editing a folder sets its name, parent and metadata. Because it cascades, this is the fastest way to
make a whole area of the garden filterable in a chat.

## 5. A document, chunk by chunk

![Document chunks](screenshots/08_document_chunks_metadata.png)

Opening a document shows exactly what was indexed: every chunk in order, with its page, section, token estimate,
whether it came from OCR, and whether it was flagged for instruction-like text. The document's metadata is editable
here, and a filter box searches the chunk text. "Open original" shows the uploaded file.

## 6. Metadata on a single chunk

![Chunk tag editor](screenshots/14_chunk_tag_editor.png)

The Tag button on a chunk gives that one chunk its own category, tags or custom fields, added to or overriding the
document's. This is how a single pricing table inside a long manual becomes findable on its own.

## 7. Start an agent chat: choose what it may read

![Knowledge selection](screenshots/02_chat_knowledge_selection.png)

A new chat begins with one question: what may this agent read? Tick folders (sub-folders follow) or single files.
The choice is saved on the chat and applied to every question in it; leave everything unticked and the chat reads
the whole garden. The chat's name is set here too.

## 8. The pipeline, live

![Live pipeline](screenshots/03_live_pipeline.png)

While a question runs, each stage ticks as it finishes with its time: question checked, embedded, vector search,
keyword search, fused, packed into the context budget, then the model writing. The answer streams in under it.
Nothing is hidden: if a stage is slow, you see which.

## 9. The answer, with a citation on every sentence

![Answer](screenshots/04_answer_with_citation.png)

Every sentence that uses a passage ends in a numbered chip. Under the answer: the message id (which is also the
request id in the server logs), retrieval and generation times, how many of the passages shown were actually cited,
and thumbs up or down, which is stored with the message. The two answers in this screenshot are the same question
before and after the speed work: 191.9 s and 12.1 s.

## 10. Click a citation: the passage, with the answer's words highlighted

![Citation viewer](screenshots/05_citation_viewer_highlights.png)

A chip opens the cited chunk in place with the sentence the answer drew on highlighted, so checking a claim takes one
click. The viewer shows the document, page and section the passage came from.

## 11. The original file, at the cited page

![Original PDF](screenshots/06_original_pdf_overlay.png)

The same overlay can show the original PDF, rendered on the server at the cited page with the page framed, so it
works in any browser. For DOCX and text files the stored original opens directly.

## 12. Sources and trace: how the answer was found

![Sources and trace](screenshots/07_sources_trace_and_query_settings.png)

The drawer lists every passage the model was shown with its vector score, keyword rank, fused rank and why it was
included, plus the trace: candidates, best similarity, context characters, citations removed, citations the check added or moved, the follow-up search if one ran, personal data
revealed or masked, and the exact retrieval and model settings the answer was produced with.

## 13. A scoped chat: the chips follow the knowledge, personal data comes back from the vault

![Scoped chat](screenshots/10_scoped_chat_pii_revealed.png)

This chat may read one folder and one document, so the filter chips above the composer offer only that knowledge.
The answer carries a real email and phone number: the model saw placeholders such as `[EMAIL_3fa2c1]`, and the
values were put back from the vault after it finished. The foot note says which mode is on.

## 14. When the answer is not there

![Refusal](screenshots/18_refusal_not_found.png)

An off-topic question gets the fixed sentence and a "not found" badge. The gate decides before the model is called
when nothing relevant was retrieved; otherwise the model is told to use the same sentence, and the trace records
which of the two refused.

## 15. Answers keep streaming when you switch chats

![Background answer](screenshots/11_answer_streams_in_background.png)

Ask in one chat, open another: the first keeps going, the rail shows it as "answering…", the second chat's composer
works, and the finished answer is there when you come back.

## 16. Model and retrieval settings, each with its reason

![Settings](screenshots/15_settings_local_model.png)

Local models installed in Ollama are listed with the measured reason for the default. Temperature, top-p, top-k,
answer length, retrieval mode (hybrid, vector, keyword) and number of passages each carry a one-line explanation
and a "recommended" marker, so a reviewer can change a knob and see what it does to an answer. The reveal toggle for
personal data is here too.

## 17. Your own API key

![Hosted key](screenshots/16_settings_hosted_key.png)

Any OpenAI-compatible endpoint works by pasting a base URL, model name and key. The key lives in the browser tab's
memory only, travels in a request header and is never stored or logged. A hosted model answers in one to three
seconds instead of fifteen, and still only ever sees placeholders for personal data.

## 18. Evaluation: the golden set, run from the UI

![Evaluation](screenshots/17_evaluation_runs.png)

The 24-question golden set runs with the current settings and scores deterministically: expected facts present, an
expected source cited, nothing forbidden leaked, unanswerable questions refused. Every run is stored and listed, so
two settings can be compared side by side; the committed reports in `eval/results/` are the same data. The holdout
set (`eval/holdout.yaml`) and the two blind sets (`eval/blind.yaml`, `eval/blind2.yaml`) are listed too once their
extra documents are in the garden.

## 18b. Deleting anything asks first

![Confirm delete](screenshots/19_confirm_delete.png)

Deleting a garden, a folder, a document or a chat opens this dialog instead of the browser's own; the question
names what will go. Cancel or a click outside closes it.

## 19. Light theme

![Light theme](screenshots/09_light_theme.png)

One click on the top bar. Every colour is a token, so both themes share one stylesheet.
