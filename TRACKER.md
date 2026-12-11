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
| 6 | Live ingest + first evaluation with qwen2.5:7b (hybrid, top-k 5) | DONE: 22/24, 100% refusal accuracy, 0 leaks, 31 min | `eval/results/qwen2.5-7b_hybrid_top5_recursive/` |
| 7 | React UI: three panes, upload dialog with strategy + metadata, chunk viewer, settings with "why", sources + trace, chat history with ids, feedback, eval view | DONE; typechecked and built in a scratch copy with a sibling project's node_modules (npm registry unreachable here); screenshots taken against the real server | `docs/screenshots/` |
| 8 | Dockerfile, compose with Ollama, CI workflow | WRITTEN; Docker not installed here, so untested locally | `.github/workflows/ci.yml` |
| 9 | Evaluation comparison: retrieval-only matrix 4 strategies × 3 modes; full re-run with the tightened prompt | DONE: matrix; re-run 22/24 again (prompt change did not move the two misses) | `eval/results/` |
| 10 | README (setup, architecture, decisions, production path, AI usage, what next), screenshots | DONE with both runs; opinion sections marked TODO for the user's own words | `README.md` |
| 11 | Engineering log of defects found | 20 entries | `docs/ENGINEERING_LOG.md` |
| 12 | Second UI round (2026-12-10 night): three-column layout (nav / workspace / agent), dark glowing theme with light toggle, Knowledge Hub with folders, chunk-level metadata, per-chat knowledge selection, live pipeline stages, citation viewer with highlighted words, query settings popover with recommended defaults (temp 0) | DONE; 66 backend tests; bundle rebuilt in the scratch copy; screenshots retaken | commits `b4dc335`, `c1e42d2` and following |
| 13 | Live defect: "name from the resume" refused three times; slow generation | Fixed retrieval (title-match list, PDF word spacing); speed is memory-bound on this laptop (documented) | `docs/ENGINEERING_LOG.md` 18–20 |
| 14 | Third UI round (2026-12-11): home screen with two 3D cards, Knowledge Hub full width, RAG Agents with a chat list, a knowledge-selection step before each chat and a sources drawer | DONE | commit `cef1325` |
| 15 | Answers in ~10 s: root cause was the laptop's power-saver profile (CPU at 740 MHz); model comparison 7B / 3B / 1.5B on the golden set; `qwen2.5:3b` with a lean, citation-first prompt and Ollama pinned to physical cores is the default; 7B and 1.5B removed at the user's request | DONE; 67 tests; 7 eval reports | `docs/ENGINEERING_LOG.md` 25–27, decision 29 |
| 16 | Before/after measured on the live server (2026-12-11): 191.9 s for one answer before, median 15.3 s / average 17.5 s over ten golden questions after, UI served from the build and checked in a headless browser | DONE | `docs/ENGINEERING_LOG.md` 28 |
| 17 | Scoped filter chips, reversible PII masking with a vault (reveal toggle, history re-keyed, quoted numbers keyed in the question), empty document scope refuses instead of searching everything | DONE; 69 tests; demo garden re-ingested | `docs/ENGINEERING_LOG.md` 29, decision 30 |
| 18 | Answers keep streaming when the user switches chats (per-chat live map, rail pulse); NER under future work; `docs/HOW_IT_WAS_BUILT.md` (system view, choices, difficulties); `docs/overview.html` (project, architecture, limitations on one page) | DONE | `docs/ENGINEERING_LOG.md` 30 |
| 19 | `docs/WALKTHROUGH.md`: guided tour with a screenshot for every feature (19 screens, 7 new); upload dialog text updated for the vault | DONE | linked from README and overview |

## Open items for the user
- `cd frontend && npm install` needs a reachable npm registry; the configured one (`ruby.intellectdesign.com`) does not resolve from here.
- The README's opinion sections are drafted from the decision log and marked for rewriting in the user's own words.
