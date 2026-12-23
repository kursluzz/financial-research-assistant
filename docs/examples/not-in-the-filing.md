# Information that is not available

Run on December 23, 2026, with Claude Haiku 5.5 on the Anthropic API (`LLM_PROVIDER=anthropic`, the
model's default) and Tavily web search.

```bash
python src/main.py ask "How much revenue did Apple make in Antarctica in fiscal 2026?"
```

## What it shows

- The answer says the filing does not report it, and shows what the filing does report: five
  geographic segments and a country table with only the U.S., China and "Other countries".
- No figure is invented; the ones given are cited to the filing.

## Steps (stderr)

```text
plan:
  1. document_qa: Find whether Apple's fiscal 2026 10-K reports net sales by geographic segment or country, including any disclosure for Antarctica or a rest-of-world category that would include it.
-> document_qa(query='net sales by geographic segment Americas Europe Greater China Japan Rest of Asia Pacific')
-> document_qa(query='Antarctica revenue net sales country')
citation check: passed
```

## Answer (stdout)

````markdown
Apple's 10-K does not report revenue for Antarctica, so the fiscal 2026 figure cannot be found in the filing.

Apple reports net sales by five geographic segments: Americas, Europe, Greater China, Japan and Rest of Asia Pacific. Americas covers North and South America, and Europe covers European countries plus India, the Middle East and Africa [S1]. The filing does not say where Antarctica falls in these definitions. Its country-level table shows only the U.S., China and "Other countries" ($228,710 million in 2026, out of $478,834 million total net sales) [S7]. Antarctica is not named in that table or in the segment text.

Apple's total fiscal 2026 net sales were $478,834 million [S13].

Sources
  [S1] Apple 10-K FY2026: Part II > Item 8. Financial Statements and Supplementary Data > Note 14 – Segment Information and Geographic Data, p. 52
  [S7] Apple 10-K FY2026: Part II > Item 8. Financial Statements and Supplementary Data > Note 14 – Segment Information and Geographic Data, p. 53
  [S13] Apple 10-K FY2026: Part II > Item 8. Financial Statements and Supplementary Data > CONSOLIDATED STATEMENTS OF OPERATIONS, p. 32

Status: answered (the answer passed the citation check)
````
