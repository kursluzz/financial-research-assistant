# Current stock price (web only)

Run on December 22, 2026, with Claude Sonnet 4.6 on Amazon Bedrock and Tavily web search.

```bash
python src/main.py ask "What's Apple's current stock price?"
```

## What it shows

- Web only: the planner chose one `web_search` and no filing search, since the 10-K has no
  current price.
- The search asks for the price as of the date of the run, which the prompts give the model.

## Steps (stderr)

```text
plan:
  1. web_search: Find Apple's current stock price as of December 22, 2026.
-> web_search(query='Apple stock price December 22 2026')
citation check: passed
```

## Answer (stdout)

````markdown
As of December 22, 2026, Apple's stock (AAPL) is trading at **$341.55**, down $0.46 (-0.14%) on the day, according to Yahoo Finance [S2]. The stock is up approximately 26.07% year-to-date [S2].

> **Note:** This price is from Yahoo Finance, a third-party source, and is not verified. It is not from Apple's 10-K filing, which covers the fiscal year ended September 26, 2026.

Sources
  [S2] web: Apple Inc. (AAPL) Stock Price, News, Quote & History - Yahoo Finance, https://finance.yahoo.com/quote/AAPL

Status: answered (the answer passed the citation check)
````
