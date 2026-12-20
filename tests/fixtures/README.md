# Test fixtures

| File | What it is |
| --- | --- |
| `aapl-20260926.htm` | Apple's FY2026 10-K, byte for byte the file in [data/](../../data/README.md) (same SHA-256). The acceptance tests run on this copy, so they do not change when the file in `data/` is replaced. |
| `mini-10k.htm` | A small inline XBRL document written for the adapter's contract test: page breaks, styled headings, a superscript inside a paragraph, a tagged table cell. |
| `apple-2026-risk-factors.txt` | The 28 risk-factor headings of Apple's FY2026 10-K, Item 1A, in order. |
| `apple-2026-risk-categories.txt` | The 5 risk categories of the same Item. |
