# P/E ratio against Microsoft (filing, web and calculation)

Run on December 22, 2026, with Claude Sonnet 4.6 on Amazon Bedrock and Tavily web search.

```bash
python src/main.py ask "How does Apple's P/E ratio compare to Microsoft's?"
```

## What it shows

- Apple's diluted earnings per share from the filing (p. 39, XBRL fact), the share price from the
  web, the P/E computed with `calculate` ([C1]: $337.76 / $8.98 = 37.61), and Apple's premium
  over Microsoft's quoted P/E ([C2]).
- Status `partial`: the heading "Apple's P/E: ~37.6x" has a figure without a citation, and the
  one correction did not fix it. The answer is shown with that warning.
- The citation check does not catch a claim without a figure: "Both companies' fiscal years end
  in late September" is wrong (Microsoft's ends on June 30). This is the documented limit of the
  check ([architecture](../architecture.md#known-limits)).

## Steps (stderr)

```text
plan:
  1. document_qa: Find Apple's diluted earnings per share for fiscal 2026 from the financial statements.
  2. web_search: Find Apple's current share price and Microsoft's current P/E ratio.
  3. calculate: Calculate Apple's P/E ratio using its current share price and diluted EPS.
-> document_qa(query='diluted earnings per share', items=['8'], kind='table')
-> web_search(query='Apple AAPL current share price December 2026')
-> web_search(query='Microsoft MSFT current P/E ratio December 2026')
-> calculate(operation='ratio', inputs=['quote:S9/$337.76', 'fact:f-423'], description='Apple P/E ratio: share price $337.76 (Dec 18, 2026) divided by diluted EPS $8.98 (fiscal 2026)')
citation check: 3 problem(s), sent back for correction
  - '37.6' has no citation in: "**Apple's P/E: ~37.6×**". Cite the source that states each figure, or compute it with calculate and cite the [C#].
  - '$440' is not stated in [S15], [S17] and is not the result of a cited calculation, in: "| Microsoft (MSFT) | ~$422–$440 (Dec 2026) | ~$19.15–$19.20 (TTM) | ~22–23× [S15][S17] |". Cite the source th...
  - '70%' has no citation in: "Apple trades at a meaningfully higher earnings multiple than Microsoft — roughly **60–70% higher** on a P/E basis.". Cite the source that states each figure, or compute i...
-> calculate(description='Apple P/E premium over Microsoft: percent change from Microsoft P/E 22.88 to Apple P/E 37.61', inputs=['calc:C1', 'quote:S15/22.88'], operation='percent_change')
citation check: 1 problem(s), no more corrections
  - '37.6' has no citation in: "**Apple's P/E: ~37.6×**". Cite the source that states each figure, or compute it with calculate and cite the [C#].
```

## Answer (stdout)

````markdown
## Apple vs. Microsoft P/E Ratio

**Apple's P/E: ~37.6×**
Apple's fiscal 2026 diluted EPS was $8.98 [S1], and its share price closed at $337.76 on December 18, 2026 [S9], giving a trailing P/E ratio of approximately **37.6×** [C1].

**Microsoft's P/E: ~22–23×**
According to multiple third-party sources, Microsoft's trailing P/E ratio in mid-to-late December 2026 ranged from approximately 22.05× [S17] to 23.50× [S16], with one source citing 22.88× as of December 17, 2026 [S15]. These figures are based on Microsoft's TTM diluted EPS of roughly $19.15–$19.20 for the twelve months ended September 2026 [S15][S17].

**Summary**

| Company | Share Price | Diluted EPS | P/E Ratio |
|---|---|---|---|
| Apple (AAPL) | $337.76 (Dec 18, 2026) [S9] | $8.98 (FY2026) [S1] | ~37.6× [C1] |
| Microsoft (MSFT) | ~$422–$439 (Dec 2026) [S17][S15] | ~$19.15–$19.20 (TTM) [S17][S15] | ~22–23× [S17][S15] |

Apple trades at a meaningfully higher earnings multiple than Microsoft — roughly **64% higher** on a P/E basis, comparing Apple's ~37.6× [C1] to Microsoft's ~22.88× [S15] [C2].

A few caveats:
- Apple's diluted EPS comes directly from its 10-K filing [S1]; Microsoft's EPS and P/E figures are from third-party web sources, which are unverified.
- Both companies' fiscal years end in late September, so the earnings bases are roughly comparable on a timing basis.
- Share prices fluctuate daily; these figures reflect mid-December 2026 closes.

Sources
  [S1] Apple 10-K FY2026: Part II > Item 8. Financial Statements and Supplementary Data > Note 3 – Earnings Per Share, p. 39
  [S9] web: Apple Share Price Today & Results (Updated December 2026), https://www.sectoralpha.in/us/stocks/aapl
  [S17] web: MICROSOFT PE Ratio: 22.05 — 32% Below Median | GuruFocus, https://www.gurufocus.com/term/pe-ratio/MSFT
  [S16] web: Microsoft (MSFT) P/E Ratio: Current & Historical Analysis, https://public.com/stocks/msft/pe-ratio
  [S15] web: Microsoft (MSFT) P/E Ratio: Current, History & Chart, https://fullratio.com/stocks/nasdaq-msft/pe-ratio

Calculations
  [C1] Apple P/E ratio: share price $337.76 (Dec 18, 2026) divided by diluted EPS $8.98 (fiscal 2026) = 37.6125 (a / b)
       a = Apple Share Price Today & Results (Updated December 2026) (web, unverified): $337.76 (quote:S9/$337.76, [S9])
       b = Diluted earnings per share | 2026 (us-gaap:EarningsPerShareDiluted): $ 8.98 (fact:f-423, [S1], p. 39)
  [C2] Apple P/E premium over Microsoft: percent change from Microsoft P/E 22.88 to Apple P/E 37.61 = +64.39% ((a - b) / b * 100)
       a = Apple P/E ratio: share price $337.76 (Dec 18, 2026) divided by diluted EPS $8.98 (fiscal 2026): 37.6125 (calc:C1, [C1])
       b = Microsoft (MSFT) P/E Ratio: Current, History & Chart (web, unverified): 22.88 (quote:S15/22.88, [S15])

Status: partial (the answer has problems the citation check could not get fixed; read it with care)
Warnings:
  - '37.6' has no citation in: "**Apple's P/E: ~37.6×**". Cite the source that states each figure, or compute it with calculate and cite the [C#].
````
