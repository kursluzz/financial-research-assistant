# Example outputs

Real runs of `fin-assist ask`, unedited except for the Langfuse trace link: the steps it printed
to stderr and the answer it printed to stdout. Web results and model wording change from run to
run; the figures from the filing do not. These runs used Claude Haiku 5.5 on the Anthropic API,
the default there ([ADR 0010](../adr/0010-default-models-from-the-answer-evaluation.md)); the
earlier runs with Claude Sonnet 4.6 are in the git history.

| Question | Status |
| --- | --- |
| [Example question 1: top risk factors and R&D share](q1-risk-factors-and-r-and-d.md) | `answered` |
| [Example question 2: gross margin against Microsoft, and margin pressure](q2-gross-margin-vs-microsoft.md) | `answered` |
| [Current stock price (web only)](stock-price.md) | `answered` |
| [P/E ratio against Microsoft (filing, web and calculation)](pe-ratio-vs-microsoft.md) | `answered` |
| [Information that is not available](not-in-the-filing.md) | `answered` |
