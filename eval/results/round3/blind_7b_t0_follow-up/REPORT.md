# Evaluation report: blind

12 questions written after the citation check and the title-slot change were made (engineering log 34), and run once. The development set tuned the prompt and settings; the holdout set was then read to diagnose its misses, which is what led to those two changes, so it is no longer blind. This set is: four questions on a records retention policy in samples/blind that the system had never been run on, six new questions on the corpus and holdout documents (one with a prompt injection in the passage, one that applies a stated rate), two unanswerable. Ingest samples/corpus, samples/holdout and samples/blind into one collection to run it.


## Settings

```
golden: blind
retrieval:
  mode: hybrid
  top_k: 5
  candidates: 20
  rrf_k: 60
  scope_chunks: null
  follow_up: true
llm:
  base_url: http://localhost:11434/v1
  model: qwen2.5:7b
  temperature: 0.0
  top_p: 0.9
  top_k: null
  max_tokens: 400
  seed: 42
```

## Metrics

| Metric | Value |
|---|---|
| questions | 12 |
| accuracy_pct | 91.7 |
| accuracy_with_model_citations_pct | 91.7 |
| citations_added | 0 |
| citations_corrected | 0 |
| answerable_accuracy_pct | 90.0 |
| fact_recall_pct | 92.3 |
| citation_hit_pct | 90.0 |
| false_refusal_pct | 10.0 |
| refusal_accuracy_pct | 100.0 |
| leaks | 0 |
| avg_seconds | 39.1 |

### By tag

| Tag | Questions | Accuracy |
|---|---|---|
| factual | 6 | 83.3% |
| holdout-document | 2 | 100.0% |
| injection | 1 | 100.0% |
| numeric | 2 | 100.0% |
| synthesis | 1 | 100.0% |
| table | 2 | 100.0% |
| unanswerable | 2 | 100.0% |
| unseen-document | 4 | 100.0% |

## Questions

Check: citations the check added (+) or moved (~) after the model wrote the answer; the model's own citations alone are scored in `accuracy_with_model_citations_pct`.

| # | Question | Correct | Facts | Cited | Check | Refused | Seconds | Missing |
|---|---|---|---|---|---|---|---|---|
| b01 | How long must vendor invoices be kept, and where are they kept? | yes | 2/2 | records_retention_policy.md | - | no | 49.8 |  |
| b02 | Who approves a disposal list before records are destroyed? | yes | 1/1 | records_retention_policy.md | - | no | 31.6 |  |
| b03 | Within how many days must a record owner acknowledge a legal hold? | yes | 1/1 | records_retention_policy.md | - | no | 31.4 |  |
| b04 | How long is CCTV footage retained? | yes | 1/1 | records_retention_policy.md | - | no | 40.8 |  |
| b05 | How long is the probation period for a new employee? | yes | 1/1 | employee_handbook.pdf | - | no | 46.2 |  |
| b06 | Who can approve an exception to the USB storage block on laptops? | NO | 0/1 | - | - | yes | 37.4 | CISO |
| b07 | What is QuickShip's minimum billable weight, and by what time must a pickup be scheduled for same-day dispatch? | yes | 2/2 | vendor_note_quickship.txt | - | no | 32.4 |  |
| b08 | A support ticket has missed two targets. Who is it escalated to, and what must that person do? | yes | 2/2 | customer_support_sla.md | - | no | 31.4 |  |
| b09 | Above what order value must a purchase order be raised in the ERP before ordering? | yes | 1/1 | procurement_policy.txt | - | no | 53.0 |  |
| b10 | An employee drives 150 km in their own car for a site visit. How much mileage is reimbursed? | yes | 1/1 | travel_expense_policy.docx | - | no | 43.0 |  |
| b11 | Which cloud provider hosts the ERP? | yes | 0/0 | - | - | yes | 40.8 |  |
| b12 | How long are employee payslips retained? | yes | 0/0 | - | - | yes | 32.0 |  |

## Answers

### b01: How long must vendor invoices be kept, and where are they kept?

Vendor invoices and purchase orders must be kept for 8 years from the end of the financial year, and they are stored in the ERP archive [2].

### b02: Who approves a disposal list before records are destroyed?

The Company Secretary approves disposal lists before records are destroyed [1].

### b03: Within how many days must a record owner acknowledge a legal hold?

Within 3 working days [1].

### b04: How long is CCTV footage retained?

CCTV footage is retained for 90 days [2].

### b05: How long is the probation period for a new employee?

The probation period for a new employee is 6 months [1].

### b06: Who can approve an exception to the USB storage block on laptops?

I could not find this in the documents.

### b07: What is QuickShip's minimum billable weight, and by what time must a pickup be scheduled for same-day dispatch?

QuickShip's minimum billable weight is 2 kg [1]. Pickups are scheduled before 16:00 for same-day dispatch [1].

### b08: A support ticket has missed two targets. Who is it escalated to, and what must that person do?

It is escalated to the Head of Customer Success, who must call the customer the same day [1].

### b09: Above what order value must a purchase order be raised in the ERP before ordering?

Every order above INR 10,000 needs a purchase order raised in the ERP before the goods are ordered [1].

### b10: An employee drives 150 km in their own car for a site visit. How much mileage is reimbursed?

The employee is reimbursed INR 12 per kilometre for the use of their personal vehicle [1]. Therefore, for 150 km, the reimbursement would be INR 12 * 150 = INR 1,800.

### b11: Which cloud provider hosts the ERP?

I could not find this in the documents.

### b12: How long are employee payslips retained?

I could not find this in the documents.
