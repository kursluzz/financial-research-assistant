# P/E ratio against Microsoft (filing, web and calculation)

Run on December 23, 2026, with Claude Haiku 5.5 on the Anthropic API (`LLM_PROVIDER=anthropic`, the
model's default) and Tavily web search.

```bash
python src/main.py ask "How does Apple's P/E ratio compare to Microsoft's?"
```

## What it shows

- All three tools: Apple's diluted EPS from the filing (XBRL fact `f-118`, $8.98), prices and
  Microsoft's EPS from the web, and `calculate` for each P/E: a price in USD over EPS in USD
  per share gives a plain ratio.
- Every web figure enters `calculate` as a quote (`quote:S14/$327.68`), accepted only because the
  page text states it.
- The answer says that the web figures are third-party and unverified, and that the two
  companies' fiscal years differ. On Claude Sonnet 4.6 the same question ended `partial`.

## Steps (stderr)

```text
plan:
  1. document_qa: Retrieve Apple's diluted earnings per share for fiscal 2026 from the income statement (Item 8).
  2. web_search: Find Apple's current share price as of December 2026 and Apple's trailing P/E ratio.
  3. web_search: Find Microsoft's current share price and diluted earnings per share (trailing twelve months) to compute its P/E ratio as of December 2026.
  4. calculate: Compute Apple's P/E ratio as share price divided by fiscal 2026 diluted EPS.
  5. calculate: Compute Microsoft's P/E ratio as share price divided by its diluted EPS, then compare with Apple's P/E.
-> document_qa(query='diluted earnings per share fiscal 2026 consolidated statements of operations', items=['8'])
-> web_search(query='Apple AAPL stock price December 2026 P/E ratio')
-> web_search(query='Microsoft MSFT stock price December 2026 P/E ratio trailing diluted EPS')
-> calculate(operation='ratio', inputs=['quote:S14/$327.68', 'fact:f-118'], description='Apple P/E on Dec 15, 2026: closing price divided by fiscal 2026 diluted EPS')
-> calculate(operation='ratio', inputs=['quote:S14/$422.28', 'quote:S14/$19.15'], description='Microsoft P/E on Dec 15, 2026: closing price divided by trailing diluted EPS')
-> calculate(operation='difference', inputs=['quote:S14/36.5', 'quote:S14/22.1'], description="Gap between Apple's and Microsoft's trailing P/E as published by YX Insights")
citation check: passed
```

## Answer (stdout)

````markdown
Apple trades at a higher trailing P/E than Microsoft: about 36.5x versus 22.1x on December 15, 2026, a gap of roughly 14 points [C1][C2][C3]. Both figures come from a single third-party web page, not from the filings or a primary market source.

- **Apple:** Fiscal 2026 diluted EPS was $8.98 [S1]. Dividing the $327.68 close on December 15, 2026 [S14] by that EPS gives 36.5x [C1].
- **Microsoft:** Trailing diluted EPS was $19.15 and the close was $422.28 on the same date [S14], giving 22.1x [C2]. Microsoft's fiscal year ends June 30, so this trailing figure runs through the September 2026 quarter, not its fiscal year-end. Apple's fiscal year ends in late September, so the two periods are close but not identical.

Other web sources show similar levels, though the exact figures vary by date and by source. Apple's P/E appears between about 36 and 39 in early to mid-December [S10][S12][S9]. Microsoft's appears around 22.9 on December 17 [S16]. The gap stays in the low-to-mid teens of points in each case. These are unverified third-party figures, so treat them as approximate.

Sources
  [S1] Apple 10-K FY2026: Part II > Item 8. Financial Statements and Supplementary Data > CONSOLIDATED STATEMENTS OF OPERATIONS, p. 32
  [S14] web: Trailing P/E Ratio: Five Large US Companies From Filings, https://www.yxinsights.com/p/trailing-pe-ratio
  [S10] web: Apple (AAPL) P/E Ratio: Current & Historical Analysis, https://public.com/stocks/aapl/pe-ratio
  [S12] web: AAPL P/E ratio: 36.4× (Dec 15, 2026) & 10-Year History — stockrow, https://stockrow.com/AAPL/metrics/pe-ratio
  [S9] web: Apple (AAPL) P/E Ratio: Current & Historical Analysis, https://public.com/stocks/aapl/pe-ratio?wpsrc=Organic+Search&wpsn=www.google.com
  [S16] web: Microsoft (MSFT) PE Ratio (Diluted EPS) - Current & Historical Data (Dec 2026), https://www.financecharts.com/stocks/MSFT/value/pe-ratio-diluted

Calculations
  [C1] Apple P/E on Dec 15, 2026: closing price divided by fiscal 2026 diluted EPS = 36.4900 (a / b)
       a = Trailing P/E Ratio: Five Large US Companies From Filings (web, unverified): $327.68 (quote:S14/$327.68, [S14])
       b = Diluted | Years Ended / September 26, 2026 (us-gaap:EarningsPerShareDiluted): $ 8.98 (fact:f-118, [S1], p. 32)
  [C2] Microsoft P/E on Dec 15, 2026: closing price divided by trailing diluted EPS = 22.0512 (a / b)
       a = Trailing P/E Ratio: Five Large US Companies From Filings (web, unverified): $422.28 (quote:S14/$422.28, [S14])
       b = Trailing P/E Ratio: Five Large US Companies From Filings (web, unverified): $19.15 (quote:S14/$19.15, [S14])
  [C3] Gap between Apple's and Microsoft's trailing P/E as published by YX Insights = 14.4 (a - b)
       a = Trailing P/E Ratio: Five Large US Companies From Filings (web, unverified): 36.5 (quote:S14/36.5, [S14])
       b = Trailing P/E Ratio: Five Large US Companies From Filings (web, unverified): 22.1 (quote:S14/22.1, [S14])

Status: answered (the answer passed the citation check)
````
