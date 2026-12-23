# Example question 2: gross margin against Microsoft, and margin pressure

Run on December 23, 2026, with Claude Haiku 5.5 on the Anthropic API (`LLM_PROVIDER=anthropic`, the
model's default) and Tavily web search.

```bash
python src/main.py ask "How does Apple's gross margin compare to Microsoft's current gross margin, and what reasons does Apple cite in their 10-K for any margin pressure?"
```

## What it shows

- Filing and web: Apple's margin and reasons from Items 7 and 1A, Microsoft's gross margin from
  `web_search`, the gap computed with `calculate` from a filing cell and a web quote
  (`quote:S17/67.9%`): 19.1 points.
- A tool error the model recovered from: it asked for a cell in column `c3` of the gross margin
  percentage table, whose values sit in header-less columns; the error listed `g3`, and the next
  call used it.
- The citation check sent the first answer back once (an opening sentence with uncited figures);
  the corrected answer cites each one.
- The reasons are the 10-K's: memory and other component costs, tariffs, pricing and
  competition, mix, with Apple's own words on "downward pressure". The answer says that the
  Microsoft figure comes from third-party pages and that the fiscal years differ.

## Steps (stderr)

```text
plan:
  1. document_qa: Retrieve Apple's fiscal 2026 gross margin figures (gross margin dollars, net sales, and gross margin percentage) from the MD&A and income statement tables.
  2. document_qa: Find the reasons Apple cites in MD&A (Item 7) for changes or pressure on gross margin in fiscal 2026, such as tariffs, component costs, product mix, or pricing.
  3. web_search: Find Microsoft's most recent reported gross margin (latest fiscal year or quarter, with gross margin dollars and revenue) from Microsoft's latest annual report or earnings release.
  4. calculate: Compute the difference in percentage points between Apple's fiscal 2026 gross margin percentage and Microsoft's gross margin percentage, using the values retrieved in the earlier steps.
-> document_qa(query='gross margin percentage fiscal 2026 products services net sales cost of sales', items=['7'])
-> document_qa(query='gross margin decreased increased due to tariffs component costs product mix', items=['7'])
-> web_search(query='Microsoft latest annual report fiscal 2026 gross margin revenue cost of revenue')
-> calculate(operation='percentage', inputs=['cell:t00439/r3/c3', 'cell:t00422/r5/c3'], description='Apple total gross margin percentage, fiscal 2026 (gross margin / total net sales)')
-> calculate(operation='difference', inputs=['cell:t00440/r2/c3', 'quote:S17/67.9%'], description='Apple FY2026 gross margin % (filing) minus Microsoft FY2026 gross margin % (web), in points')
2026-12-23 12:03:53,619 WARNING fin_assist.agent.tools: tool error, sent back to the model: calculate: cell:t00440/r2/c3: row r2 (Total gross margin percentage) has no value in column c3; columns with values: g3, g9, g15
-> calculate(operation='difference', inputs=['cell:t00440/r2/g3', 'quote:S17/67.9%'], description='Apple FY2026 gross margin % (filing, 48.8%) minus Microsoft FY2026 gross margin % (web, 67.9%), in points')
citation check: 1 problem(s), sent back for correction
  - '48.8%', '19.1 points', '67.9%' has no citation in: "Apple's fiscal 2026 gross margin was 48.8%, about 19.1 points below Microsoft's 67.9% for its fiscal 2026.". Cite the source that states each fi...
citation check: passed
```

## Answer (stdout)

````markdown
Apple's fiscal 2026 gross margin was 48.8% [S1], about 19.1 points below Microsoft's 67.9% for its fiscal 2026 [S17][C2]. The Microsoft figure comes from third-party web pages, not Microsoft's own filing, and I could not verify it against Microsoft's 10-K. Those pages agree on revenue of $331,839 million and gross margin of $225,465 million [S15][S16]. Microsoft's fiscal year ended June 30 [S18], so the two periods are not identical.

Apple's gross margin was $233,602 million on net sales of $478,834 million [S3][S7][C1]. The gap mostly reflects Apple's hardware-heavy mix. Its products gross margin was 39.3%, while services was 76.2% [S1].

Apple's 10-K gives these reasons for margin pressure and volatility:

- **Component costs:** The company cites supply constraints and rising costs for advanced semiconductors, memory and storage, and expects these to intensify for memory and storage [S12][S14]. For products, it says gross margin rose mainly from product mix and tariff refunds, partly offset by higher costs, including memory [S5].
- **Tariffs:** Tariffs and other trade measures can materially affect pricing and gross margin. The company has applied for refunds of tariffs struck down by the Supreme Court and recognizes refunds as a reduction of products cost of sales [S11].
- **Pricing and competition:** The filing lists product pricing pressure, pricing actions taken in response, and increased competition [S9]. It notes that price increases may not fully offset cost increases and may reduce demand [S12].
- **Mix and other factors:** Shifts in product, service, geographic, currency or channel mix, new products with lower margins, foreign exchange and inflation are also listed [S9]. Services gross margin rose on a different service mix, partly offset by higher costs [S2].

Apple states that it believes gross margins "will be subject to volatility and downward pressure" [S2].

Sources
  [S1] Apple 10-K FY2026: Part II > Item 7. Management’s Discussion and Analysis of Financial Condition and Results of Operations > Product, Service and Software Announcements > Gross Margin, p. 27
  [S17] web: Microsoft FY2026 Earnings: The $133B Profit Machine Now Spends $116B a Year on AI Infrastructure, https://beancount.io/blog/2026/07/29/microsoft-fy2026-earnings-analysis
  [S15] web: Microsoft Profit and Loss FY2026: Income & Margins, https://pathw.com/microsoft-profit-and-loss
  [S16] web: Reading an Income Statement: Format, Lines & EPS | MLQ.ai, https://mlq.ai/academy/financial-statements/reading-an-income-statement
  [S18] web: MSFT Stock Today, Aug 24 2026: 32% EPS Growth Is Really 22%, https://easternherald.com/2026/08/25/msft-stock-price-today-august-24-2026
  [S3] Apple 10-K FY2026: Part II > Item 7. Management’s Discussion and Analysis of Financial Condition and Results of Operations > Product, Service and Software Announcements > Gross Margin, p. 27
  [S7] Apple 10-K FY2026: Part II > Item 7. Management’s Discussion and Analysis of Financial Condition and Results of Operations > Product, Service and Software Announcements > Products and Services Performance, p. 26
  [S12] Apple 10-K FY2026: Part II > Item 7. Management’s Discussion and Analysis of Financial Condition and Results of Operations > Product, Service and Software Announcements > Macroeconomic Conditions, p. 24
  [S14] Apple 10-K FY2026: Part I > Item 1A. Risk Factors > Business Risks > Future operating results depend upon the Company’s ability to obtain components, compute capacity and storage resources in sufficient quantities and on commercially reasonable terms., p. 9 (risk factor 7); reached through "Part I, Item 1A"
  [S5] Apple 10-K FY2026: Part II > Item 7. Management’s Discussion and Analysis of Financial Condition and Results of Operations > Product, Service and Software Announcements > Products Gross Margin, p. 27
  [S11] Apple 10-K FY2026: Part II > Item 7. Management’s Discussion and Analysis of Financial Condition and Results of Operations > Product, Service and Software Announcements > Tariffs and Other Measures, p. 25
  [S9] Apple 10-K FY2026: Part I > Item 1A. Risk Factors > Financial Risks > The Company’s net sales, gross margins and results of operations are subject to volatility and downward pressure due to a variety of factors., p. 18 (risk factor 26); reached through "Part I, Item 1A"
  [S2] Apple 10-K FY2026: Part II > Item 7. Management’s Discussion and Analysis of Financial Condition and Results of Operations > Product, Service and Software Announcements > Services Gross Margin, p. 27

Calculations
  [C2] Apple FY2026 gross margin % (filing, 48.8%) minus Microsoft FY2026 gross margin % (web, 67.9%), in points = -19.10 percentage points (a - b)
       a = Total gross margin percentage | : 48.8 % (cell:t00440/r2/g3, [S1], p. 27)
       b = Microsoft FY2026 Earnings: The $133B Profit Machine Now Spends $116B a Year on AI Infrastructure (web, unverified): 67.9% (quote:S17/67.9%, [S17])
  [C1] Apple total gross margin percentage, fiscal 2026 (gross margin / total net sales) = 48.79% (a / b * 100)
       a = Total gross margin | 2026: $ 233,602 (cell:t00439/r3/c3, [S3], p. 27)
       b = Total net sales | 2026: $ 478,834 (cell:t00422/r5/c3, [S7], p. 26)

Status: answered (the answer passed the citation check)
````
