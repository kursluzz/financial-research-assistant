# Current stock price (web only)

Run on December 23, 2026, with Claude Haiku 5.5 on the Anthropic API (`LLM_PROVIDER=anthropic`, the
model's default) and Tavily web search.

```bash
python src/main.py ask "What's Apple's current stock price?"
```

## What it shows

- Web only: the planner chose one `web_search` and no filing search, since the 10-K has no
  current price.
- The search asks for the price on the date of the run, which the prompts give the model. No
  quote for that day was found, and the answer says the price is the last close it could
  confirm.
- Sources disagree; the answer says which it relies on and why it set the others aside.

## Steps (stderr)

```text
plan:
  1. web_search: Find Apple Inc.'s current stock price (AAPL) as of December 23, 2026, from a market data source.
-> web_search(query='Apple Inc. AAPL stock price December 23, 2026')
citation check: passed
```

## Answer (stdout)

````markdown
Apple's last close I could confirm was **$341.54** on December 22, 2026, down $0.47 (-0.14%) that day, according to Yahoo Finance [S1]. This is a web figure, not from Apple's 10-K. I could not find a December 23 quote, so this may not be the latest price.

StockAnalysis reports a December 21 close of $342.01 [S5], which matches the change implied by Yahoo's figures [S1]. Two other sites show much lower prices, around $329 and $319.70 [S2][S4], but they look stale, so I did not rely on them.

Sources
  [S1] web: Apple Inc. (AAPL) Stock Price, News, Quote & History - Yahoo Finance, https://finance.yahoo.com/quote/AAPL
  [S5] web: Apple (AAPL) Stock Price History 1982-2026, https://stockanalysis.com/stocks/aapl/history?range=1M&cb=z929a2
  [S2] web: AAPL Stock Price Prediction 2026–2036 | Hexn, https://hexn.io/price-prediction-stocks/AAPL
  [S4] web: Apple Inc (AAPL) stock — price, analysis & key metrics | December 2026, https://www.belegget.com/en/stock/apple-inc--AAPL

Status: answered (the answer passed the citation check)
````
