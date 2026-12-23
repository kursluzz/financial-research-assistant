# Example question 1: top risk factors and R&D share

Run on December 23, 2026, with Claude Haiku 5.5 on the Anthropic API (`LLM_PROVIDER=anthropic`, the
model's default) and Tavily web search.

```bash
python src/main.py ask "What are Apple's top 3 risk factors mentioned in their latest 10-K, and what percentage of total revenue did they spend on R&D?"
```

## What it shows

- Filing only: the plan names Item 1A for the risks and the income statement for R&D; no web
  search.
- The filing does not rank its 28 risk factors, and the answer says so and how it chose three
  (how prominently they recur), each cited to its risk factor with page and number.
- R&D share from `calculate` on two cells of the income statement: 45,765 / 478,834 = 9.56%
  ([C1]), not the MD&A's rounded 10%. It notes that the filing says "net sales", not "revenue".
- Two sources were reached through cross-references ("reached through Part II, Item 7").
- Passed the citation check on the first answer.

## Steps (stderr)

```text
plan:
  1. document_qa: Retrieve the top risk factors Apple identifies in Item 1A (Risk Factors) of its fiscal 2026 10-K, with their headings and pages.
  2. document_qa: Retrieve the fiscal 2026 consolidated statement of operations table (Item 8) showing total net sales and research and development expense.
  3. calculate: Compute R&D expense as a percentage of total net sales (R&D / total net sales * 100) using the values from the income statement table.
-> document_qa(query='risk factors summary headings Apple business risks', items=['1A'])
-> document_qa(query='consolidated statements of operations total net sales research and development expense', items=['8'], kind='table')
-> calculate(operation='percentage', inputs=['cell:t00519/r10/c3', 'cell:t00519/r3/c3'], description='R&D expense as a percentage of total net sales, fiscal 2026')
-> document_qa(query='summary of factors that could have a material adverse effect: macroeconomic, business, legal and regulatory, financial risks headings', items=['1A'], kind='text')
citation check: passed
```

## Answer (stdout)

````markdown
Apple's 10-K does not rank its risk factors, so I picked three by how prominently they recur across the filing: macroeconomic conditions, trade and geopolitical disruption, and artificial intelligence. Each appears in Item 1A and is also raised elsewhere in the filing.

1. **Macroeconomic and regional economic conditions.** Sales outside the U.S. are a majority of net sales, and slow growth, inflation, interest rates and currency moves can hurt demand [S21]. The MD&A also cites component pricing and supply constraints as macro pressures [S26].
2. **Political events, trade disputes and business interruptions.** Tariffs, export controls and supply concentration in regions such as China mainland and Taiwan could disrupt production and raise costs [S7]. MD&A notes that trade disputes can reduce consumer spending [S27].
3. **Artificial intelligence.** The filing lists risks including competition, product liability, data privacy, and evolving AI regulation [S5][S25].

Legal and regulatory matters, including the EU Digital Markets Act and litigation, are also significant risk categories [S3][S4].

On R&D: Apple's fiscal 2026 research and development expense was $45,765 million, against total net sales of $478,834 million [S13]. That is 9.56% of total net sales [C1]. The 10-K reports net sales rather than a separate "total revenue" line, so I used net sales as the denominator.

Sources
  [S21] Apple 10-K FY2026: Part I > Item 1A. Risk Factors > Macroeconomic and Industry Risks > The Company’s operations and performance depend significantly on global and regional economic conditions., p. 6 (risk factor 1)
  [S26] Apple 10-K FY2026: Part II > Item 7. Management’s Discussion and Analysis of Financial Condition and Results of Operations > Product, Service and Software Announcements > Macroeconomic Conditions, p. 24; reached through "Part II, Item 7"
  [S7] Apple 10-K FY2026: Part I > Item 1A. Risk Factors > Macroeconomic and Industry Risks > The Company’s business can be impacted by political events, trade and other international disputes, geopolitical tensions, conflict, terrorism, natural disasters, public health issues, industrial accidents and other business interruptions., p. 6 (risk factor 2)
  [S27] Apple 10-K FY2026: Part II > Item 7. Management’s Discussion and Analysis of Financial Condition and Results of Operations > Product, Service and Software Announcements > Tariffs and Other Measures, p. 25; reached through "Part II, Item 7"
  [S5] Apple 10-K FY2026: Part I > Item 1A. Risk Factors > Business Risks > Issues related to artificial intelligence may result in reputational, competitive and financial harm to the Company, regulatory action, legal liability, and other adverse effects to the Company’s business., p. 13 (risk factor 18)
  [S25] Apple 10-K FY2026: Part I > Item 1A. Risk Factors > Business Risks > Issues related to artificial intelligence may result in reputational, competitive and financial harm to the Company, regulatory action, legal liability, and other adverse effects to the Company’s business., p. 14 (risk factor 18)
  [S3] Apple 10-K FY2026: Part I > Item 1A. Risk Factors > Legal and Regulatory Compliance Risks > The technology industry, including, in some instances, the Company, is subject to intense media, political and regulatory scrutiny, which exposes the Company to increasing regulation, government investigations, legal actions and penalties., p. 16 (risk factor 23)
  [S4] Apple 10-K FY2026: Part I > Item 1A. Risk Factors > Legal and Regulatory Compliance Risks > The Company is subject to the risks of adverse impacts from legal proceedings and government investigations., p. 14 (risk factor 20)
  [S13] Apple 10-K FY2026: Part II > Item 8. Financial Statements and Supplementary Data > CONSOLIDATED STATEMENTS OF OPERATIONS, p. 32

Calculations
  [C1] R&D expense as a percentage of total net sales, fiscal 2026 = 9.56% (a / b * 100)
       a = Research and development | Years Ended / September 26, 2026: 45,765 (cell:t00519/r10/c3, [S13], p. 32)
       b = Total net sales | Years Ended / September 26, 2026: 478,834 (cell:t00519/r3/c3, [S13], p. 32)

Status: answered (the answer passed the citation check)
````
