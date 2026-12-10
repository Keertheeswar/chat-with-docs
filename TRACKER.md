# Newpage Solutions assignment: tracker

Brief: `../Newpage_Solutions/Assignment - AI FDE.docx` (Option 1, chat with your documents). Started 2026-12-10 20:50 IST.
Repository: https://github.com/Keertheeswar/chat-with-docs

| # | Item | Status | Evidence |
|---|---|---|---|
| 1 | Read the brief, review the ProManage repos for reusable patterns | DONE | memory note, this file |
| 2 | Model check: qwen2.5:7b vs gemma3:4b grounded QA; Nemotron 3 Ultra availability | DONE | `docs/ENGINEERING_LOG.md` entry 1, `docs/DECISIONS.md` 2 |
| 3 | Backend library: extraction, chunking, PII, guards, retrieval, answer, evaluation | DONE, 54 tests | commit `8f769ac` |
| 4 | Sample corpus (8 files) and 24-question golden set | DONE | `scripts/make_sample_docs.py`, `eval/company_handbook.yaml` |
| 5 | PDF reading order and headings; OCR verified on the scanned memo | DONE | commit `66f4bcd` |
| 6 | Live ingest + first evaluation with qwen2.5:7b (hybrid, top-k 5) | RUNNING (started 16:03 UTC) | `eval/results/` when done |
| 7 | React UI: three panes, upload dialog with strategy + metadata, chunk viewer, settings with "why", sources + trace, chat history with ids, feedback, eval view | WRITTEN, not yet built: npm registry unreachable on this machine | commit `f3b0fa6` |
| 8 | Dockerfile, compose with Ollama, CI workflow | WRITTEN; Docker not installed here, so untested locally | `.github/workflows/ci.yml` |
| 9 | Evaluation comparison runs (vector vs keyword vs hybrid; strategies) | TODO after 6 | |
| 10 | README (setup, architecture, decisions, production path, AI usage, what next), screenshots | TODO | |
| 11 | Engineering log of defects found | IN PROGRESS | `docs/ENGINEERING_LOG.md` |

## Open items for the user
- `cd frontend && npm install` needs a reachable npm registry; the configured one (`ruby.intellectdesign.com`) does not resolve from here.
- The README's opinion sections are drafted from the decision log and marked for rewriting in the user's own words.
