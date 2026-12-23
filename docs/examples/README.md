# Example outputs

Real runs of `fin-assist ask`, unedited: the steps it printed to stderr and the answer it printed
to stdout. Web results and model wording change from run to run; the figures from the filing do
not. These runs used Claude Sonnet 4.6 on Amazon Bedrock, the default model at the time (now
Kimi K2.5 on Bedrock and Claude Haiku 5.5 on the Anthropic API, [ADR 0010](../adr/0010-default-models-from-the-answer-evaluation.md)). On the Anthropic API
(`LLM_PROVIDER=anthropic`) both example questions were also answered, with the same figures:
R&D 9.56% of net sales, and a gross margin gap to Microsoft of 19.11 points.

| Question | Status |
| --- | --- |
| [Example question 1: top risk factors and R&D share](q1-risk-factors-and-r-and-d.md) | `answered` |
| [Example question 2: gross margin against Microsoft, and margin pressure](q2-gross-margin-vs-microsoft.md) | `answered` |
| [Current stock price (web only)](stock-price.md) | `answered` |
| [P/E ratio against Microsoft (filing, web and calculation)](pe-ratio-vs-microsoft.md) | `partial` |
| [Information that is not available](not-in-the-filing.md) | `answered` |
