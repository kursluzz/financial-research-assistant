# Example question 1: top risk factors and R&D share

Run on December 22, 2026, with Claude Sonnet 4.6 on Amazon Bedrock and Tavily web search.

```bash
python src/main.py ask "What are Apple's top 3 risk factors mentioned in their latest 10-K, and what percentage of total revenue did they spend on R&D?"
```

## What it shows

- Filing only: two `document_qa` searches (Item 1A, then the income statement in Item 8) and one
  `calculate` on two table cells. No web search.
- The filing does not rank its risk factors; the answer says so and states how it chose three.
- R&D share: 45,765 / 478,834 = 9.56% [C1], computed from the cells on page 32, not by the
  model.

## Steps (stderr)

```text
plan:
  1. document_qa: Find the top 3 risk factors mentioned in Apple's fiscal 2026 10-K (Item 1A).
  2. document_qa: Find Apple's total revenue and R&D expense from the financial statements or MD&A.
  3. calculate: Calculate R&D as a percentage of total revenue.
-> document_qa(query='top risk factors', items=['1A'], kind='text')
-> document_qa(query='total net sales revenue and R&D research development expense', items=['8'], kind='table')
-> calculate(operation='percentage', inputs=['cell:t00519/r10/c3', 'cell:t00519/r3/c3'], description='R&D as a percentage of total net sales, fiscal 2026')
citation check: passed
```

## Answer (stdout)

````markdown
Here is a direct answer to both parts of your question, drawn entirely from Apple's Form 10-K for fiscal 2026 (year ended September 26, 2026).

---

## Top 3 Risk Factors

**Important note:** Apple's 10-K does not rank its risk factors. The filing states they are not listed in order of importance or likelihood [S1]. The three below are selected as the most prominent based on their breadth of potential impact and the detail given to them in the filing.

**1. Macroeconomic, Trade & Geopolitical Disruptions (including Tariffs)**
Apple's business can be materially disrupted by political events, trade disputes, geopolitical tensions, natural disasters, and public health issues. The filing specifically calls out the new tariffs announced in 2025 on imports from China, India, Japan, South Korea, Taiwan, Vietnam, and the EU, and notes that retaliatory measures by other countries add further uncertainty. The ultimate impact depends on the magnitude and duration of these measures, and Apple may not be able to reclaim tariff refunds if tariffs are later rescinded [S8].

**2. Cybersecurity Threats Amplified by Artificial Intelligence**
Apple faces significant and intensifying cybersecurity risks, with the rapid advancement of AI making attacks more sophisticated — including AI-generated phishing campaigns, automated vulnerability exploitation, and deepfake-based authentication bypass. The filing notes Apple is at a relatively greater risk of being targeted due to its high profile and the value of the data it manages. No security system can address all eventualities [S5].

**3. Volatility and Downward Pressure on Net Sales and Gross Margins**
Apple's net sales and gross margins are subject to a wide range of pressures, including supply constraints and rising costs for advanced semiconductors, product pricing pressures, increased competition, tariffs, foreign exchange fluctuations, and shifts in product/service mix. The filing also highlights that a significant portion of revenue comes from a single product category (iPhone) and certain services (including third-party licensing), making the company vulnerable to demand shifts in those areas [S4].

---

## R&D as a Percentage of Total Revenue

In fiscal 2026, Apple spent **$45.8 billion** on research and development against **$478.8 billion** in total net sales [S13], representing **9.6% of total revenue** [C1].

This is a notable increase from fiscal 2025, when R&D was $34.6 billion on $416.2 billion in sales [S13], and reflects Apple's significant investments in artificial intelligence technologies, infrastructure, and personnel [S3].

Sources
  [S1] Apple 10-K FY2026: Part I > Item 1A. Risk Factors, p. 5
  [S8] Apple 10-K FY2026: Part I > Item 1A. Risk Factors > Macroeconomic and Industry Risks > The Company’s business can be impacted by political events, trade and other international disputes, geopolitical tensions, conflict, terrorism, natural disasters, public health issues, industrial accidents and other business interruptions., p. 6-7 (risk factor 2)
  [S5] Apple 10-K FY2026: Part I > Item 1A. Risk Factors > Business Risks > The Company experiences cybersecurity incidents and inadvertent losses and unauthorized access to or releases of confidential information, including personal information., p. 12-13 (risk factor 16)
  [S4] Apple 10-K FY2026: Part I > Item 1A. Risk Factors > Financial Risks > The Company’s net sales, gross margins and results of operations are subject to volatility and downward pressure due to a variety of factors., p. 18 (risk factor 26)
  [S13] Apple 10-K FY2026: Part II > Item 8. Financial Statements and Supplementary Data > CONSOLIDATED STATEMENTS OF OPERATIONS, p. 32
  [S3] Apple 10-K FY2026: Part I > Item 1A. Risk Factors > Business Risks > Investment in new business strategies, commercial relationships and acquisitions could disrupt the Company’s ongoing business and present risks not originally contemplated., p. 13 (risk factor 17)

Calculations
  [C1] R&D as a percentage of total net sales, fiscal 2026 = 9.56% (a / b * 100)
       a = Research and development | Years Ended / September 26, 2026: 45,765 (cell:t00519/r10/c3, [S13], p. 32)
       b = Total net sales | Years Ended / September 26, 2026: 478,834 (cell:t00519/r3/c3, [S13], p. 32)

Status: answered (the answer passed the citation check)
````
