# Retrieval evaluation

Status: baseline, pending review of the questions and targets. The acceptance bar for recall is
provisional until then.

## Method

- **Questions:** 24 questions about Apple's 10-K for fiscal 2026 with 27 targets, in
  [tests/eval/retrieval_questions.toml](../../tests/eval/retrieval_questions.toml). A target is
  a piece of evidence the answer needs, named by anchors (section path, text, table title, kind,
  page) rather than by chunk id, and each anchor was checked against the filing. Four questions
  split the two example queries into the searches an agent would make.
- **Metrics:** recall@5 and recall@8 over all targets; recall over every hit returned (which
  differs only with expansion); MRR of the first hit matching any target; the example targets
  found in the top 8; the mean number of hits returned.
- **Configurations:** full text only, vectors only, and hybrid (rank fusion), each with and
  without the query instruction of the embedding model, and hybrid with cross-reference
  expansion. Top 8, 40 candidates per list, RRF k = 60.
- **Run:** `make eval-retrieval` on the indexed filing (local model, no API calls).
  `make test-eval` indexes the pinned copy into a test database and checks the acceptance
  criteria.

## Results

24 questions, 27 targets.

| Configuration | recall@5 | recall@8 | recall, all returned | MRR | example targets in top 8 | hits returned (mean) |
| --- | --- | --- | --- | --- | --- | --- |
| fts | 0.70 | 0.85 | 0.85 | 0.54 | 6/6 | 8.0 |
| vector, no instruction | 0.85 | 0.85 | 0.85 | 0.73 | 4/6 | 8.0 |
| vector | 0.85 | 0.85 | 0.85 | 0.71 | 4/6 | 8.0 |
| hybrid, no instruction | 0.89 | 0.96 | 0.96 | 0.85 | 5/6 | 8.0 |
| hybrid | 0.89 | 0.96 | 0.96 | 0.83 | 5/6 | 8.0 |
| hybrid + expansion | 0.89 | 0.96 | 0.96 | 0.83 | 5/6 | 10.0 |

Rank of the first hit that matches each target; `-` means not returned. With expansion,
ranks above 8 are chunks reached through a cross-reference.

| Question | Target | fts | vector, no instruction | vector | hybrid, no instruction | hybrid | hybrid + expansion |
| --- | --- | --- | --- | --- | --- | --- | --- |
| risks (example 1) | a risk factor in Item 1A | 6 | 4 | 4 | 3 | 3 | 3 |
| rnd-share (example 1) | R&D row of the operating expenses table | 1 | 3 | 3 | 1 | 1 | 1 |
| rnd-share (example 1) | total net sales of 478,834 | 3 | 2 | 2 | 4 | 4 | 4 |
| gross-margin (example 2) | gross margin percentage table | 1 | - | - | 1 | 1 | 1 |
| margin-pressure (example 2) | risk factor on volatility and downward pressure on gross margins | 1 | 1 | 1 | 1 | 1 | 1 |
| margin-pressure (example 2) | MD&A explanation of the Products gross margin | 8 | - | - | - | - | - |
| holders | holders of record | - | 1 | 1 | 1 | 1 | 1 |
| buybacks | repurchases of 297 million shares for $85.8 billion | 2 | 1 | 1 | 1 | 1 | 1 |
| dividend | quarterly dividend of $0.27 | 2 | 1 | 1 | 1 | 1 | 1 |
| tax-rate | effective tax rate table | 8 | 4 | 4 | 1 | 2 | 2 |
| tax-rate-why | MD&A explanation | 7 | 2 | 2 | 1 | 1 | 1 |
| tax-rate-why | 2026 reconciliation to the statutory rate (Note 8) | 3 | - | - | 2 | 2 | 2 |
| unrecognized-tax | uncertain tax positions | 2 | 1 | 1 | 1 | 1 | 1 |
| state-aid | State Aid Decision section | 1 | 1 | 1 | 1 | 1 | 1 |
| epic | Epic Games section | 2 | 1 | 1 | 1 | 1 | 1 |
| dma | DMA investigations | 1 | 1 | 1 | 1 | 1 | 1 |
| cybersecurity | Item 1C | 1 | 1 | 1 | 1 | 1 | 1 |
| employees | headcount | 2 | 1 | 1 | 1 | 1 | 1 |
| auditor | auditor tenure | - | - | - | 8 | 7 | 7 |
| greater-china | Greater China segment discussion | 4 | 1 | 1 | 1 | 1 | 1 |
| iphone-sales | iPhone net sales of 254,098 | - | 2 | 5 | 6 | 7 | 7 |
| segments | segment net sales table | - | 3 | 2 | 2 | 2 | 2 |
| tariffs | tariffs in MD&A | 1 | 1 | 2 | 1 | 1 | 1 |
| fx-risk | foreign exchange rate risk | 1 | 1 | 1 | 1 | 1 | 1 |
| cash | cash and marketable securities | 2 | 1 | 1 | 1 | 1 | 1 |
| leases | lease maturities table | 5 | 4 | 3 | 3 | 3 | 3 |
| compute | compute capacity risk factor | 1 | 1 | 1 | 1 | 1 | 1 |


## Findings

- **Fusion works.** Full text and vectors each find 85% of the targets in the top 8, but not
  the same ones. Only full text finds the gross margin table (rank 1), the 2026 tax
  reconciliation (rank 3) and the Products gross margin paragraph (rank 8); only vectors find
  the shareholders of record, the segment table and iPhone net sales. The auditor's tenure is
  found by neither list alone and by fusion at rank 7. Together they find 96% of the targets,
  and MRR rises from 0.54 (full text) and 0.71 (vectors) to 0.83.
- **The query instruction makes no difference.** Recall is the same with and without it; MRR is
  0.85 without and 0.83 with: three targets move by one rank, in both directions. The setting stays on until the question
  set is reviewed; the numbers argue for switching it off, which is also fastembed's default.
- **Expansion adds context, not recall, on these questions.** It returns 2 more chunks per
  question on average, and no target depends on it: the one question built around a reference
  ("refer to Note 8") already finds the note through fusion at rank 2.
- **One example target is missed.** For "What factors does Apple cite as putting downward
  pressure on its gross margins?", the MD&A paragraph on Products gross margin ("partially offset
  by higher costs, including memory") is at fused rank 22. It is 8th in full text but not among
  the 40 nearest vectors, because the paragraph talks about margins rising. Its sibling, Services
  Gross Margin, is 2nd. A question worded "Why did Apple's gross margin change in 2026?" finds it
  at rank 3.

## Open questions

1. **The missed target.** Options: keep it and accept that the agent must also search for what
   changed the margin (the planner can ask both questions); add neighbouring chunks of the same
   heading to a hit (a change to the retrieval design); or reword the search in the question set.
   The question and target are left unchanged pending review.
2. **The recall bar.** The test uses 0.85 for recall@8 as a provisional bar; hybrid reaches
   0.96.
3. **Noise in the results:** the table of contents (`c0023`) ranks in the top 8 for broad
   questions; the auditor's reports carry a wrong section path (they sit under "Note 14" in the
   parsed headings); and the 2026 tax reconciliation table has the title of the table before it.
   These come from parsing, not from search.
