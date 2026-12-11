# Evaluation report: holdout

18 questions written after the prompt, retrieval settings and chunking were frozen, and never used while tuning them. Eleven ask new questions of the sample corpus in samples/corpus; five ask about two documents in samples/holdout that the system had never been run on (a procurement policy and a support SLA); two are unanswerable. Ingest both folders into one collection to run it. The 24-question company_handbook set is the development set this one checks.


## Settings

```
golden: holdout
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
| questions | 18 |
| accuracy_pct | 100.0 |
| accuracy_with_model_citations_pct | 94.4 |
| citations_added | 1 |
| citations_corrected | 0 |
| answerable_accuracy_pct | 100.0 |
| fact_recall_pct | 100.0 |
| citation_hit_pct | 100.0 |
| false_refusal_pct | 0.0 |
| refusal_accuracy_pct | 100.0 |
| leaks | 0 |
| avg_seconds | 39.5 |

### By tag

| Tag | Questions | Accuracy |
|---|---|---|
| cross-document | 1 | 100.0% |
| factual | 11 | 100.0% |
| numeric | 4 | 100.0% |
| synthesis | 1 | 100.0% |
| table | 2 | 100.0% |
| unanswerable | 2 | 100.0% |
| unseen-document | 5 | 100.0% |

## Questions

Check: citations the check added (+) or moved (~) after the model wrote the answer; the model's own citations alone are scored in `accuracy_with_model_citations_pct`.

| # | Question | Correct | Facts | Cited | Check | Refused | Seconds | Missing |
|---|---|---|---|---|---|---|---|---|
| h01 | How many days a week can an employee work remotely, and whose approval is needed? | yes | 2/2 | employee_handbook.pdf | - | no | 43.6 |  |
| h02 | What are the core hours when every employee must be reachable? | yes | 2/2 | employee_handbook.pdf | - | no | 29.8 |  |
| h03 | How long are maternity leave and paternity leave? | yes | 2/2 | employee_handbook.pdf | - | no | 41.2 |  |
| h04 | Gifts above what value must be declared, and within how many days? | yes | 2/2 | employee_handbook.pdf | - | no | 40.8 |  |
| h05 | How far in advance must domestic travel be booked, and through which portal? | yes | 2/2 | travel_expense_policy.docx | - | no | 33.0 |  |
| h06 | What is the meal allowance per day on international trips? | yes | 1/1 | travel_expense_policy.docx | - | no | 38.3 |  |
| h07 | Who is issued hardware tokens for multi-factor authentication? | yes | 1/1 | it_security_policy.txt | - | no | 34.4 |  |
| h08 | By when must a new joiner complete phishing awareness training? | yes | 1/1 | it_security_policy.txt, employee_handbook.pdf | +1 | no | 58.5 |  |
| h09 | Why was the Chennai warehouse automation pilot deferred, and to when? | yes | 2/2 | q3_planning_meeting_notes.md | - | no | 31.5 |  |
| h10 | How much does a warranty extension cost per unit per year, and for how many extra years can it be bought? | yes | 2/2 | product_catalogue.md | - | no | 54.9 |  |
| h11 | What is the accident cover amount, and who approves a trip that costs more than INR 25,000? | yes | 2/2 | travel_expense_policy.docx, employee_handbook.pdf | - | no | 40.6 |  |
| h12 | How many quotes are needed for a purchase of INR 3,00,000, and who approves it? | yes | 2/2 | procurement_policy.txt | - | no | 63.8 |  |
| h13 | What are the standard vendor payment terms, and who approves a single-source exception? | yes | 2/2 | procurement_policy.txt, procurement_policy.txt | - | no | 42.6 |  |
| h14 | What documents does Finance need before a new vendor is onboarded? | yes | 3/3 | procurement_policy.txt | - | no | 29.4 |  |
| h15 | What are the first response and resolution targets for a P1 ticket? | yes | 2/2 | customer_support_sla.md | - | no | 34.3 |  |
| h16 | What service credit is given when a P1 resolution target is missed, and what is the cap? | yes | 2/2 | customer_support_sla.md | - | no | 37.0 |  |
| h17 | What is the office dress code? | yes | 0/0 | - | - | yes | 26.9 |  |
| h18 | Which airline does Meridian have a corporate discount with? | yes | 0/0 | - | - | yes | 30.9 |  |

## Answers

### h01: How many days a week can an employee work remotely, and whose approval is needed?

An employee can work remotely up to 2 days per week with the approval of their reporting manager [1].

### h02: What are the core hours when every employee must be reachable?

The core hours when every employee must be reachable are 11:00 to 16:00 [1].

### h03: How long are maternity leave and paternity leave?

Maternity leave is 26 weeks and paternity leave is 10 working days [1].

### h04: Gifts above what value must be declared, and within how many days?

Gifts from vendors or customers worth more than INR 2,000 must be declared to the Compliance team within 5 working days [1].

### h05: How far in advance must domestic travel be booked, and through which portal?

Domestic travel must be booked through the TravelDesk portal at least 7 days before departure [1].

### h06: What is the meal allowance per day on international trips?

The meal allowance per day on international trips is USD 60 [1].

### h07: Who is issued hardware tokens for multi-factor authentication?

Hardware tokens are issued to finance staff [1].

### h08: By when must a new joiner complete phishing awareness training?

Every employee completes phishing awareness training once a year [1]. New joiners complete it within their first 30 days [2].

### h09: Why was the Chennai warehouse automation pilot deferred, and to when?

The Chennai warehouse automation pilot was deferred to Q2 2027 because the vendor could not commit to the original dates [1].

### h10: How much does a warranty extension cost per unit per year, and for how many extra years can it be bought?

Warranty extension costs INR 1,200 per unit per year and can be bought for up to 3 additional years [1].

### h11: What is the accident cover amount, and who approves a trip that costs more than INR 25,000?

The accident cover amount is INR 20,00,000 [2]. A trip costing more than INR 25,000 needs the approval of the Finance Head [1].

### h12: How many quotes are needed for a purchase of INR 3,00,000, and who approves it?

Two written quotes and the approval of the Finance Head are needed for purchases above INR 50,000 and up to INR 5,00,000 [1].

### h13: What are the standard vendor payment terms, and who approves a single-source exception?

Standard payment terms are net 45 days from the date of a correct invoice [2]. A single-source exception must be approved by the COO in writing before the order is placed [1].

### h14: What documents does Finance need before a new vendor is onboarded?

Finance needs the vendor's GST registration certificate, PAN, and a cancelled cheque of the bank account to be paid before onboarding a new vendor [1].

### h15: What are the first response and resolution targets for a P1 ticket?

The first response for a P1 ticket is 30 minutes [1]. The resolution target is 4 hours [1].

### h16: What service credit is given when a P1 resolution target is missed, and what is the cap?

A service credit of 5% of that month's subscription fee is given when a P1 resolution target is missed [1]. The cap on these credits is 20% of the monthly fee [1].

### h17: What is the office dress code?

I could not find this in the documents.

### h18: Which airline does Meridian have a corporate discount with?

I could not find this in the documents.
