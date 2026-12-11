# Evaluation report: blind2

20 questions written before the sampling, model and query-splitting changes of engineering log 35 were made, and run once on the result. Seven are on a fleet maintenance policy in samples/blind2 that the system had never been run on; ten ask facts of the corpus and holdout documents that no earlier set asks, including four threshold questions and two that need two documents in sequence; three are unanswerable, one of them a near miss (a fuel limit the policy gives for other vehicle types). Ingest samples/corpus, samples/holdout, samples/blind and samples/blind2 into one collection to run it.


## Settings

```
golden: blind2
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
| questions | 20 |
| accuracy_pct | 85.0 |
| accuracy_with_model_citations_pct | 85.0 |
| citations_added | 0 |
| citations_corrected | 0 |
| answerable_accuracy_pct | 88.2 |
| fact_recall_pct | 88.0 |
| citation_hit_pct | 94.1 |
| false_refusal_pct | 5.9 |
| refusal_accuracy_pct | 66.7 |
| leaks | 0 |
| avg_seconds | 38.3 |

### By tag

| Tag | Questions | Accuracy |
|---|---|---|
| factual | 5 | 100.0% |
| multi-hop | 2 | 50.0% |
| near-miss | 1 | 0.0% |
| negation | 1 | 100.0% |
| ocr | 1 | 100.0% |
| table | 5 | 100.0% |
| threshold | 4 | 75.0% |
| unanswerable | 3 | 66.7% |
| unseen-document | 7 | 85.7% |

## Questions

Check: citations the check added (+) or moved (~) after the model wrote the answer; the model's own citations alone are scored in `accuracy_with_model_citations_pct`.

| # | Question | Correct | Facts | Cited | Check | Refused | Seconds | Missing |
|---|---|---|---|---|---|---|---|---|
| c01 | How often must a heavy truck be serviced? | yes | 2/2 | fleet_maintenance_policy.md | - | no | 40.6 |  |
| c02 | Who approves a vehicle repair that costs INR 40,000? | yes | 1/1 | fleet_maintenance_policy.md | - | no | 29.6 |  |
| c03 | Who approves a vehicle repair that costs INR 12,000? | NO | 0/1 | fleet_maintenance_policy.md | - | no | 32.0 | depot manager |
| c04 | Within how long must a driver report a breakdown, and how? | yes | 2/2 | fleet_maintenance_policy.md | - | no | 32.8 |  |
| c05 | What is the daily fuel card limit for a light van? | yes | 1/1 | fleet_maintenance_policy.md | - | no | 33.7 |  |
| c06 | Is tyre replacement covered by the manufacturer warranty? | yes | 1/1 | fleet_maintenance_policy.md | - | no | 46.4 |  |
| c07 | When is a vehicle retired from the fleet? | yes | 2/2 | fleet_maintenance_policy.md | - | no | 34.1 |  |
| c08 | How many days of sick leave are there, and when is a medical certificate needed? | yes | 2/2 | employee_handbook.pdf | - | no | 29.6 |  |
| c09 | Who approves a business trip that costs INR 18,000? | yes | 1/1 | travel_expense_policy.docx | - | no | 53.5 |  |
| c10 | How many quotes are needed for a purchase of INR 40,000, and who can make it? | yes | 2/2 | procurement_policy.txt | - | no | 36.9 |  |
| c11 | How much is the internet allowance, and who is eligible for it? | yes | 2/2 | employee_handbook.pdf | - | no | 37.2 |  |
| c12 | What does the SP-SILVER support plan cost and what response time does it give? | yes | 2/2 | product_catalogue.md | - | no | 34.2 |  |
| c13 | What is the resolution target for a P2 ticket? | yes | 1/1 | customer_support_sla.md | - | no | 36.0 |  |
| c14 | Which attendee of the Q3 planning meeting holds the role that approves trips costing more than INR 25,000? | yes | 1/1 | travel_expense_policy.docx | - | no | 73.5 |  |
| c15 | What is the warranty of the product whose pricing options Farah Khan is to present? | NO | 0/2 | - | - | yes | 76.3 | FS-900; ['2 years', 'two years'] |
| c16 | On which date will the Bengaluru office be closed? | yes | 1/1 | scanned_facilities_memo.pdf | - | no | 28.5 |  |
| c17 | How many previous passwords may not be reused? | yes | 1/1 | it_security_policy.txt | - | no | 28.1 |  |
| c18 | What is the daily fuel card limit for a two-wheeler? | NO | 0/0 | fleet_maintenance_policy.md | - | no | 21.6 |  |
| c19 | How many vehicles are in the Meridian fleet? | yes | 0/0 | - | - | yes | 28.8 |  |
| c20 | How long is leave for adoptive parents? | yes | 0/0 | - | - | yes | 32.2 |  |

## Answers

### c01: How often must a heavy truck be serviced?

A heavy truck must be serviced every 15,000 km or 3 months, whichever comes first [1].

### c02: Who approves a vehicle repair that costs INR 40,000?

The repair is approved by the regional fleet head [1].

### c03: Who approves a vehicle repair that costs INR 12,000?

The repair approval for INR 12,000 would be the regional fleet head [1].

### c04: Within how long must a driver report a breakdown, and how?

A driver must report a breakdown within 1 hour through the FleetLine app [1].

### c05: What is the daily fuel card limit for a light van?

The daily fuel card limit for a light van is INR 3,000 [1].

### c06: Is tyre replacement covered by the manufacturer warranty?

No, tyre replacement is not covered by the manufacturer warranty [1].

### c07: When is a vehicle retired from the fleet?

A vehicle is retired when it is older than 8 years or has run more than 4,00,000 km, whichever comes first [1].

### c08: How many days of sick leave are there, and when is a medical certificate needed?

There are 10 days of sick leave per year [1]. A medical certificate is required for sick leave of more than 2 consecutive days [1].

### c09: Who approves a business trip that costs INR 18,000?

The reporting manager approves trips costing up to INR 25,000 [1]. Therefore, a business trip that costs INR 18,000 is approved by the reporting manager [1].

### c10: How many quotes are needed for a purchase of INR 40,000, and who can make it?

Two written quotes and the approval of the Finance Head are needed for purchases above INR 50,000 [1]. Since INR 40,000 is below this threshold, the purchase can be made by the department head on a single quote [1].

### c11: How much is the internet allowance, and who is eligible for it?

The internet allowance is INR 1,000 per month [1]. It is only for employees with approved remote work [1].

### c12: What does the SP-SILVER support plan cost and what response time does it give?

The SP-SILVER support plan costs 10% of the list price [1] and provides a response time of Next business day [1].

### c13: What is the resolution target for a P2 ticket?

The resolution target for a P2 ticket is 1 business day [1].

### c14: Which attendee of the Q3 planning meeting holds the role that approves trips costing more than INR 25,000?

Farah Khan holds the role that approves trips costing more than INR 25,000 [2].

### c15: What is the warranty of the product whose pricing options Farah Khan is to present?

I could not find this in the documents.

### c16: On which date will the Bengaluru office be closed?

The Bengaluru office will be closed on 26 January 2027 [1].

### c17: How many previous passwords may not be reused?

Passwords must not be reused within the last 8 changes [1].

### c18: What is the daily fuel card limit for a two-wheeler?

The daily fuel card limit for a two-wheeler is INR 3,000 [1].

### c19: How many vehicles are in the Meridian fleet?

I could not find this in the documents.

### c20: How long is leave for adoptive parents?

I could not find this in the documents.
