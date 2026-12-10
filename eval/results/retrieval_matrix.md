# Retrieval-only comparison: chunking strategy × retrieval mode

Same corpus (8 files), same 21 golden questions that name an expected source document, top-k 5, `nomic-embed-text`.
No generation: the question is whether an expected source document reaches the top 5 and at which rank.
Run with `docchat eval --retrieval-only --mode <mode> -c <collection>` on collections ingested with `--strategy <strategy>`.

| Strategy | Mode | hit@1 | hit@5 | MRR | Questions missed |
|---|---|---|---|---|---|
| recursive | hybrid | 90.5% | 100.0% | 0.952 | - |
| recursive | vector | 95.2% | 100.0% | 0.976 | - |
| recursive | keyword | 95.2% | 95.2% | 0.952 | q16 |
| fixed | hybrid | 95.2% | 100.0% | 0.976 | - |
| fixed | vector | 95.2% | 100.0% | 0.976 | - |
| fixed | keyword | 95.2% | 95.2% | 0.952 | q16 |
| page | hybrid | 90.5% | 100.0% | 0.952 | - |
| page | vector | 90.5% | 100.0% | 0.937 | - |
| page | keyword | 95.2% | 95.2% | 0.952 | q16 |
| section | hybrid | 90.5% | 100.0% | 0.952 | - |
| section | vector | 95.2% | 100.0% | 0.976 | - |
| section | keyword | 95.2% | 95.2% | 0.952 | q16 |

Chunks per document by strategy (recursive / fixed / page / section):

- customer_contacts.docx: 3 / 1 / 2 / 2
- employee_handbook.pdf: 7 / 3 / 3 / 7
- it_security_policy.txt: 1 / 1 / 1 / 1
- product_catalogue.md: 6 / 1 / 6 / 6
- q3_planning_meeting_notes.md: 4 / 1 / 4 / 4
- scanned_facilities_memo.pdf: 1 / 1 / 1 / 1
- travel_expense_policy.docx: 7 / 2 / 7 / 7
- vendor_note_quickship.txt: 1 / 1 / 1 / 1

## Reading

- Hybrid and vector reach every expected document in the top 5 under all four strategies. Keyword-only misses q16 every time:
  the question says *password length and rotation requirements*, the policy says *at least 12 characters* and *changed every 90 days*;
  no shared term, so BM25 cannot find it and vector search does. That is the case hybrid exists for.
- The reverse case (exact codes such as MX-350 that embeddings blur) does not show up as a miss here because the corpus is small; hybrid keeps both.
- Strategies differ little at document level on 8 files; the differences show in the full generation run (which chunk is in the context) and in page/section citations.
- This is a document-level metric on a small corpus and is meant to rank settings cheaply, not to replace the full run in `eval/results/`.
