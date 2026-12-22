# Example question 2: gross margin against Microsoft, and margin pressure

Run on December 22, 2026, with Claude Sonnet 4.6 on Amazon Bedrock and Tavily web search.

```bash
python src/main.py ask "How does Apple's gross margin compare to Microsoft's current gross margin, and what reasons does Apple cite in their 10-K for any margin pressure?"
```

## What it shows

- Filing and web: Apple's figures and reasons from Items 7, 8 and 1A, Microsoft's gross margin
  from `web_search`, the gap computed with `calculate` from a web quote and a filing calculation
  ([C3]: 67.9% - 48.79% = 19.11 points).
- The first answer had segment margins without citations; the citation check sent it back once
  and the model computed or cited each figure.
- Flaws: the corrected answer opens with "Here is the corrected answer in full.", a sentence
  about its own work that the prompts forbid but nothing removes. Microsoft's figure comes from
  third-party sites, not Microsoft's own filing; the answer says so.

## Steps (stderr)

```text
plan:
  1. document_qa: Find Apple's revenue and cost of sales (or gross margin figures) from the fiscal 2026 10-K income statement.
  2. web_search: Find Microsoft's current gross margin percentage.
  3. document_qa: Find Apple's discussion of gross margin pressure and reasons cited in MD&A (Item 7) of the fiscal 2026 10-K.
  4. calculate: Calculate Apple's gross margin percentage from its revenue and gross profit figures.
-> document_qa(query='revenue net sales cost of sales gross margin', items=['8'], kind='table')
-> document_qa(query='gross margin pressure factors reasons discussion', items=['7'], kind='text')
-> web_search(query='Microsoft gross margin percentage fiscal 2026 annual report')
-> document_qa(items=['7'], kind='table', query='gross margin percentage products services 2026 2025')
-> calculate(operation='percentage', inputs=['fact:f-88', 'fact:f-76'], description='Apple gross margin as a percentage of total net sales, fiscal 2026')
-> calculate(operation='percentage', inputs=['fact:f-89', 'fact:f-77'], description='Apple gross margin as a percentage of total net sales, fiscal 2025')
-> calculate(description='Difference between Microsoft FY2026 gross margin and Apple FY2026 gross margin (Microsoft minus Apple, in percentage points)', inputs=['quote:S20/67.9%', 'calc:C1'], operation='difference')
citation check: 4 problem(s), sent back for correction
  - '39.3%', '36.8%' has no citation in: "| Products | 39.3% | 36.8% |". Cite the source that states each figure, or compute it with calculate and cite the [C#].
  - '76.2%', '75.4%' has no citation in: "| Services | 76.2% | 75.4% |". Cite the source that states each figure, or compute it with calculate and cite the [C#].
  - '48.8%', '46.9%' has no citation in: "| **Total** | **48.8%** | **46.9%** |". Cite the source that states each figure, or compute it with calculate and cite the [C#].
  - '$123.3 billion' is not stated in [S25], [S26] and is not the result of a cited calculation, in: "The high-margin Services segment ($123.3 billion in revenue, 76.2% gross margin) significantly lift...
-> calculate(description='Apple Services gross margin percentage, fiscal 2026', inputs=['cell:t00439/r2/c3', 'fact:f-73'], operation='percentage')
-> calculate(description='Apple Services gross margin percentage, fiscal 2025', inputs=['cell:t00439/r2/c9', 'fact:f-74'], operation='percentage')
-> calculate(description='Apple Products gross margin percentage, fiscal 2026', inputs=['cell:t00439/r1/c3', 'fact:f-70'], operation='percentage')
-> calculate(description='Apple Products gross margin percentage, fiscal 2025', inputs=['cell:t00439/r1/c9', 'fact:f-71'], operation='percentage')
-> document_qa(items=['7'], kind='table', query='Services net sales revenue 2026 2025')
citation check: passed
```

## Answer (stdout)

````markdown
Here is the corrected answer in full.

---

## Gross Margin Comparison: Apple vs. Microsoft

### Apple (fiscal year ended September 26, 2026)

Apple's total gross margin was $233.6 billion on total net sales of $478.8 billion [S1], yielding an overall gross margin of **48.8%** [S26], up from 46.9% in fiscal 2025 [S26]. The 10-K breaks this down by segment [S25][S26]:

| Segment | FY2026 Gross Margin % | FY2025 Gross Margin % |
|---|---|---|
| Products | 39.3% [S26] | 36.8% [S26] |
| Services | 76.2% [S26] | 75.4% [S26] |
| **Total** | **48.8%** [S26] | **46.9%** [S26] |

The high-margin Services segment ($123.3 billion in revenue [S27], 76.2% gross margin [S26]) significantly lifts the blended rate above the hardware-only Products margin.

---

### Microsoft (fiscal year ended June 30, 2026)

According to third-party financial data sites drawing on Microsoft's SEC filings, Microsoft's gross margin for its fiscal year 2026 (ended June 30, 2026) was **67.9%** [S20][S23]. Note that Microsoft's fiscal year ends on June 30, roughly three months before Apple's.

---

### The Gap

Microsoft's gross margin exceeds Apple's by approximately **19.1 percentage points** [C3]. This reflects a fundamental difference in business mix: Microsoft derives the majority of its revenue from software and cloud services (Azure, Office 365, etc.), which carry structurally higher margins than Apple's hardware products. Apple's blended margin is pulled down by its Products segment (39.3% [S26]), even though its Services segment (76.2% [S26]) is broadly comparable to software-oriented businesses.

---

## Margin Pressure Factors Apple Cites in Its 10-K

Apple's 10-K acknowledges that gross margins are subject to **volatility and downward pressure** [S9] and identifies the following key factors:

1. **Component cost inflation — especially memory and storage.** Apple is experiencing supply constraints and rising costs driven by industry-wide supply-demand imbalances for advanced semiconductors, memory, and storage, and expects these trends to intensify [S12]. Products gross margin in 2026 improved partly due to tariff refunds, but was partially offset by higher costs including memory [S11].

2. **Tariffs and trade restrictions.** The imposition of new or increased tariffs, their magnitude and duration, and retaliatory actions are cited as a direct margin risk [S17].

3. **Foreign exchange rate fluctuations.** Weakening foreign currencies reduce the U.S. dollar value of international sales and earnings; strengthening currencies can increase the cost of components sourced abroad [S18]. Apple hedges portions of this exposure but acknowledges hedges may not fully offset adverse effects [S19].

4. **Product and service mix shifts.** Gross margins vary significantly across products, services, geographies, and distribution channels. Shifts in mix — including regulatory-driven changes to product and service offerings — can move the blended margin materially [S17].

5. **Increased competition and pricing pressure.** Competitive dynamics can force pricing actions that compress margins, and compressed product life cycles add further pressure [S17].

6. **Investments in new strategies, including AI.** Investments in artificial intelligence technologies and other new business strategies are cited as a factor that can weigh on margins [S17].

7. **Changes to licensing arrangements.** Services revenue includes significant third-party licensing income; adverse regulatory developments or changes in commercial relationships could reduce this high-margin revenue stream [S17].

8. **Macroeconomic conditions broadly.** Inflation, interest rates, and other macro pressures have directly and indirectly impacted costs and gross margin [S12].

The filing notes that Apple believes gross margins will generally remain **subject to volatility and downward pressure** over time [S9].

Sources
  [S1] Apple 10-K FY2026: Part II > Item 8. Financial Statements and Supplementary Data > CONSOLIDATED STATEMENTS OF OPERATIONS, p. 32; reached through "Part II, Item 8", "Part II, Item 8"
  [S26] Apple 10-K FY2026: Part II > Item 7. Management’s Discussion and Analysis of Financial Condition and Results of Operations > Product, Service and Software Announcements > Gross Margin, p. 27
  [S25] Apple 10-K FY2026: Part II > Item 7. Management’s Discussion and Analysis of Financial Condition and Results of Operations > Product, Service and Software Announcements > Gross Margin, p. 27
  [S27] Apple 10-K FY2026: Part II > Item 7. Management’s Discussion and Analysis of Financial Condition and Results of Operations > Product, Service and Software Announcements > Products and Services Performance, p. 26
  [S20] web: Microsoft (MSFT) gross margin: annual and quarterly history · AapWire, https://aapwire.com/stocks/MSFT/gross-margin
  [S23] web: Microsoft Gross Margin (MSFT): 67.9% Latest FY | MLQ.ai, https://mlq.ai/companies/microsoft/gross-profit-margin
  [S9] Apple 10-K FY2026: Part II > Item 7. Management’s Discussion and Analysis of Financial Condition and Results of Operations > Product, Service and Software Announcements > Services Gross Margin, p. 27
  [S12] Apple 10-K FY2026: Part II > Item 7. Management’s Discussion and Analysis of Financial Condition and Results of Operations > Product, Service and Software Announcements > Macroeconomic Conditions, p. 24
  [S11] Apple 10-K FY2026: Part II > Item 7. Management’s Discussion and Analysis of Financial Condition and Results of Operations > Product, Service and Software Announcements > Products Gross Margin, p. 27
  [S17] Apple 10-K FY2026: Part I > Item 1A. Risk Factors > Financial Risks > The Company’s net sales, gross margins and results of operations are subject to volatility and downward pressure due to a variety of factors., p. 18 (risk factor 26); reached through "Part I, Item 1A"
  [S18] Apple 10-K FY2026: Part I > Item 1A. Risk Factors > Financial Risks > The Company’s financial performance is subject to risks associated with changes in the value of the U.S. dollar relative to local currencies., p. 18 (risk factor 27); reached through "Part I, Item 1A"
  [S19] Apple 10-K FY2026: Part II > Item 8. Financial Statements and Supplementary Data > Note 4 – Financial Instruments > Foreign Exchange Rate Risk, p. 41; reached through "Part II, Item 8", "Part II, Item 8"

Calculations
  [C3] Difference between Microsoft FY2026 gross margin and Apple FY2026 gross margin (Microsoft minus Apple, in percentage points) = 19.11 percentage points (a - b)
       a = Microsoft (MSFT) gross margin: annual and quarterly history · AapWire (web, unverified): 67.9% (quote:S20/67.9%, [S20])
       b = Apple gross margin as a percentage of total net sales, fiscal 2026: 48.79% (calc:C1, [C1])

Status: answered (the answer passed the citation check)
````
