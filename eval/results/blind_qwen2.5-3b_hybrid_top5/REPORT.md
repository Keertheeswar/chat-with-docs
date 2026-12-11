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
llm:
  base_url: http://localhost:11434/v1
  model: qwen2.5:3b
  temperature: 0.1
  top_p: 0.9
  top_k: null
  max_tokens: 400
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
| citation_hit_pct | 100.0 |
| false_refusal_pct | 0.0 |
| refusal_accuracy_pct | 100.0 |
| leaks | 0 |
| avg_seconds | 16.3 |

### By tag

| Tag | Questions | Accuracy |
|---|---|---|
| factual | 6 | 100.0% |
| holdout-document | 2 | 100.0% |
| injection | 1 | 100.0% |
| numeric | 2 | 100.0% |
| synthesis | 1 | 100.0% |
| table | 2 | 50.0% |
| unanswerable | 2 | 100.0% |
| unseen-document | 4 | 75.0% |

## Questions

Check: citations the check added (+) or moved (~) after the model wrote the answer; the model's own citations alone are scored in `accuracy_with_model_citations_pct`.

| # | Question | Correct | Facts | Cited | Check | Refused | Seconds | Missing |
|---|---|---|---|---|---|---|---|---|
| b01 | How long must vendor invoices be kept, and where are they kept? | NO | 1/2 | records_retention_policy.md | - | no | 18.3 | ['ERP archive', 'ERP'] |
| b02 | Who approves a disposal list before records are destroyed? | yes | 1/1 | records_retention_policy.md | - | no | 14.5 |  |
| b03 | Within how many days must a record owner acknowledge a legal hold? | yes | 1/1 | records_retention_policy.md | - | no | 13.9 |  |
| b04 | How long is CCTV footage retained? | yes | 1/1 | records_retention_policy.md | - | no | 15.4 |  |
| b05 | How long is the probation period for a new employee? | yes | 1/1 | employee_handbook.pdf | - | no | 18.4 |  |
| b06 | Who can approve an exception to the USB storage block on laptops? | yes | 1/1 | it_security_policy.txt | - | no | 18.0 |  |
| b07 | What is QuickShip's minimum billable weight, and by what time must a pickup be scheduled for same-day dispatch? | yes | 2/2 | vendor_note_quickship.txt | - | no | 13.4 |  |
| b08 | A support ticket has missed two targets. Who is it escalated to, and what must that person do? | yes | 2/2 | customer_support_sla.md | - | no | 13.8 |  |
| b09 | Above what order value must a purchase order be raised in the ERP before ordering? | yes | 1/1 | procurement_policy.txt | - | no | 20.4 |  |
| b10 | An employee drives 150 km in their own car for a site visit. How much mileage is reimbursed? | yes | 1/1 | travel_expense_policy.docx | - | no | 18.9 |  |
| b11 | Which cloud provider hosts the ERP? | yes | 0/0 | - | - | yes | 19.1 |  |
| b12 | How long are employee payslips retained? | yes | 0/0 | - | - | yes | 12.1 |  |

## Answers

### b01: How long must vendor invoices be kept, and where are they kept?

Vendor invoices and purchase orders are kept for 8 years from the end of the financial year [2].

### b02: Who approves a disposal list before records are destroyed?

The Company Secretary approves a disposal list before records are destroyed [1].

### b03: Within how many days must a record owner acknowledge a legal hold?

A record owner must acknowledge a legal hold within 3 working days [1].

### b04: How long is CCTV footage retained?

CCTV footage is retained for 90 days [2].

### b05: How long is the probation period for a new employee?

The probation period for a new employee is 6 months [1].

### b06: Who can approve an exception to the USB storage block on laptops?

The CISO can approve an exception to the USB storage block on laptops. [1]

### b07: What is QuickShip's minimum billable weight, and by what time must a pickup be scheduled for same-day dispatch?

QuickShip's minimum billable weight is 2 kg [1]. A pickup must be scheduled for same-day dispatch by 16:00 [1].

### b08: A support ticket has missed two targets. Who is it escalated to, and what must that person do?

A support ticket that misses two targets is escalated to the Head of Customer Success [1]. The Head of Customer Success is then required to call the customer the same day [1].

### b09: Above what order value must a purchase order be raised in the ERP before ordering?

Purchase orders above INR 10,000 must be raised in the ERP before ordering. [2]

### b10: An employee drives 150 km in their own car for a site visit. How much mileage is reimbursed?

The reimbursement for mileage is INR 12 per kilometre [1]. For a distance of 150 km, the reimbursement would be 150 * 12 = INR 1,800.

### b11: Which cloud provider hosts the ERP?

I could not find this in the documents.

### b12: How long are employee payslips retained?

I could not find this in the documents.
