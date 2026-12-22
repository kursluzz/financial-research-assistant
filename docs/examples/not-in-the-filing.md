# Information that is not available

Run on December 22, 2026, with Claude Sonnet 4.6 on Amazon Bedrock and Tavily web search.

```bash
python src/main.py ask "How much revenue did Apple make in Antarctica in fiscal 2026?"
```

## What it shows

- The filing reports five geographic segments; the answer says Antarctica is not among them and
  cites the segment tables it checked, instead of guessing a figure.

## Steps (stderr)

```text
plan:
  1. document_qa: Find Apple's revenue breakdown by geographic region in fiscal 2026 to check if Antarctica is listed.
-> document_qa(query='revenue by geographic region', items=['7', '8'], kind='table')
citation check: passed
```

## Answer (stdout)

````markdown
Antarctica is not listed anywhere in Apple's fiscal 2026 Form 10-K. The filing breaks down net sales by five geographic segments — Americas, Europe, Greater China, Japan, and Rest of Asia Pacific — and separately discloses the U.S., China, and "Other countries" [S1][S4]. Antarctica is not a segment, country, or sub-region reported anywhere in the filing, and Apple does not disclose any revenue attributable to it.

Sources
  [S1] Apple 10-K FY2026: Part II > Item 8. Financial Statements and Supplementary Data > Note 14 – Segment Information and Geographic Data, p. 52
  [S4] Apple 10-K FY2026: Part II > Item 8. Financial Statements and Supplementary Data > Note 14 – Segment Information and Geographic Data, p. 53

Status: answered (the answer passed the citation check)
````
