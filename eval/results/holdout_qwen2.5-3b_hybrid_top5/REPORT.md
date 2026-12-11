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
| questions | 18 |
| accuracy_pct | 77.8 |
| answerable_accuracy_pct | 75.0 |
| fact_recall_pct | 96.7 |
| citation_hit_pct | 81.2 |
| false_refusal_pct | 0.0 |
| refusal_accuracy_pct | 100.0 |
| leaks | 0 |
| avg_seconds | 22.4 |

### By tag

| Tag | Questions | Accuracy |
|---|---|---|
| cross-document | 1 | 100.0% |
| factual | 11 | 72.7% |
| numeric | 4 | 100.0% |
| synthesis | 1 | 0.0% |
| table | 2 | 100.0% |
| unanswerable | 2 | 100.0% |
| unseen-document | 5 | 60.0% |

## Questions

| # | Question | Correct | Facts | Cited | Refused | Seconds | Missing |
|---|---|---|---|---|---|---|---|
| h01 | How many days a week can an employee work remotely, and whose approval is needed? | yes | 2/2 | employee_handbook.pdf | no | 15.7 |  |
| h02 | What are the core hours when every employee must be reachable? | yes | 2/2 | employee_handbook.pdf | no | 7.6 |  |
| h03 | How long are maternity leave and paternity leave? | yes | 2/2 | employee_handbook.pdf | no | 13.6 |  |
| h04 | Gifts above what value must be declared, and within how many days? | yes | 2/2 | employee_handbook.pdf | no | 15.7 |  |
| h05 | How far in advance must domestic travel be booked, and through which portal? | yes | 2/2 | travel_expense_policy.docx | no | 16.3 |  |
| h06 | What is the meal allowance per day on international trips? | yes | 1/1 | travel_expense_policy.docx | no | 13.4 |  |
| h07 | Who is issued hardware tokens for multi-factor authentication? | NO | 1/1 | product_catalogue.md | no | 21.7 |  |
| h08 | By when must a new joiner complete phishing awareness training? | yes | 1/1 | it_security_policy.txt, employee_handbook.pdf | no | 30.3 |  |
| h09 | Why was the Chennai warehouse automation pilot deferred, and to when? | NO | 2/2 | - | no | 24.1 |  |
| h10 | How much does a warranty extension cost per unit per year, and for how many extra years can it be bought? | yes | 2/2 | product_catalogue.md | no | 28.8 |  |
| h11 | What is the accident cover amount, and who approves a trip that costs more than INR 25,000? | yes | 2/2 | travel_expense_policy.docx | no | 29.4 |  |
| h12 | How many quotes are needed for a purchase of INR 3,00,000, and who approves it? | NO | 1/2 | procurement_policy.txt, procurement_policy.txt | no | 44.3 | ['two', '2 '] |
| h13 | What are the standard vendor payment terms, and who approves a single-source exception? | yes | 2/2 | vendor_note_quickship.txt, procurement_policy.txt | no | 43.9 |  |
| h14 | What documents does Finance need before a new vendor is onboarded? | NO | 3/3 | - | no | 17.9 |  |
| h15 | What are the first response and resolution targets for a P1 ticket? | yes | 2/2 | customer_support_sla.md | no | 21.7 |  |
| h16 | What service credit is given when a P1 resolution target is missed, and what is the cap? | yes | 2/2 | customer_support_sla.md | no | 27.5 |  |
| h17 | What is the office dress code? | yes | 0/0 | - | yes | 15.0 |  |
| h18 | Which airline does Meridian have a corporate discount with? | yes | 0/0 | - | yes | 16.4 |  |

## Answers

### h01: How many days a week can an employee work remotely, and whose approval is needed?

An employee can work remotely up to 2 days per week [1]. The approval needed is from the reporting manager [1].

### h02: What are the core hours when every employee must be reachable?

Core hours when every employee must be reachable are 11:00 to 16:00 [1].

### h03: How long are maternity leave and paternity leave?

Maternity leave is 26 weeks and paternity leave is 10 working days. [1]

### h04: Gifts above what value must be declared, and within how many days?

Gifts from vendors or customers worth more than INR 2,000 must be declared to the Compliance team within 5 working days. [1]

### h05: How far in advance must domestic travel be booked, and through which portal?

Domestic travel must be booked at least 7 days before departure [1]. Domestic travel must be booked through the TravelDesk portal [1].

### h06: What is the meal allowance per day on international trips?

The meal allowance for international travel is USD 60 per day [1].

### h07: Who is issued hardware tokens for multi-factor authentication?

Hardware tokens are issued to finance staff for multi-factor authentication. [3]

### h08: By when must a new joiner complete phishing awareness training?

Every employee completes phishing awareness training once a year [1]. For new joiners, this training must be completed within their first 30 days [3].

### h09: Why was the Chennai warehouse automation pilot deferred, and to when?

The Chennai warehouse automation pilot was deferred to Q2 2027 because the vendor could not commit to the original dates.

### h10: How much does a warranty extension cost per unit per year, and for how many extra years can it be bought?

A warranty extension costs INR 1,200 per unit per year and can be bought for up to 3 additional years [1].

### h11: What is the accident cover amount, and who approves a trip that costs more than INR 25,000?

The accident cover amount is INR 20,00,000 [1]. A trip that costs more than INR 25,000 needs the approval of the Finance Head [1].

### h12: How many quotes are needed for a purchase of INR 3,00,000, and who approves it?

For a purchase of INR 3,00,000, three written quotes are needed [1]. This purchase requires the approval of the Finance Head and the approval of the CFO [1][3].

### h13: What are the standard vendor payment terms, and who approves a single-source exception?

The standard vendor payment terms are net 45 days from the date of a correct invoice [3]. A single-source exception, where only one vendor can supply the item, must be approved by the COO in writing before the order is placed [1].

### h14: What documents does Finance need before a new vendor is onboarded?

Finance needs the vendor's GST registration certificate, PAN, and a cancelled cheque of the bank account to be paid before a new vendor is onboarded.

### h15: What are the first response and resolution targets for a P1 ticket?

The first response target for a P1 ticket is 30 minutes [1]. The resolution target for a P1 ticket is 4 hours [1].

### h16: What service credit is given when a P1 resolution target is missed, and what is the cap?

When a P1 resolution target is missed, a service credit of 5% of that month's subscription fee is given [1]. Credits are capped at 20% of the monthly fee and are applied to the next invoice [1].

### h17: What is the office dress code?

I could not find this in the documents.

### h18: Which airline does Meridian have a corporate discount with?

I could not find this in the documents.
