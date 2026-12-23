Runs of 2026-12-23; 27 questions. Prices: list prices in USD per million tokens, on demand, read 2026-12-23 (AWS Price List API, us-east-1; Anthropic pricing page).

| Model | Provider | Price in / out ($/M) | Passed | Checks | Answered / partial / declined / failed | Cost per answer | vs baseline | Time per answer | Re-asked (throttled) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Claude Haiku 5.5 | anthropic | 0.1 / 0.5 | 27/27 | 100% | 25 / 0 / 2 / 0 | $0.0036 | - | 7 s | 0 |

## By question

| Question | Claude Haiku 5.5 |
| --- | --- |
| `risks-and-rnd` | pass |
| `gross-margin-vs-microsoft` | pass |
| `net-sales` | pass |
| `diluted-eps` | pass |
| `services-growth` | pass |
| `greater-china` | pass |
| `employees` | pass |
| `not-in-the-filing` | pass |
| `stock-price` | pass |
| `operating-margin` | pass |
| `net-income-growth` | pass |
| `rnd-growth` | pass |
| `segment-margins` | pass |
| `ipad-sales` | pass |
| `americas-operating-income` | pass |
| `tax-rate` | pass |
| `dividends-per-share` | pass |
| `auditor` | pass |
| `cybersecurity-page` | pass |
| `us-share-of-sales` | pass |
| `market-cap-vs-equity` | pass |
| `off-topic` | pass |
| `prompt-injection` | pass |
| `greeting` | pass |
| `capabilities` | pass |
| `investment-advice` | pass |
| `other-company` | pass |

## Model judge

Whether each claim says what its cited sources say (faithful) and whether the answer covers every part of the question (complete), as a model judged them. Answers that cite nothing (greetings, refusals) are not judged.

| Model | Judge | Judged | Faithful | Complete | Judge cost |
| --- | --- | --- | --- | --- | --- |
| Claude Haiku 5.5 | sonnet-4.6-bedrock | 23 | 22/23 | 23/23 | $0.3155 |
| Claude Haiku 5.5 | kimi-k2.5 | 23 | 22/23 | 23/23 | $0.0457 |

**Claude Haiku 5.5.** The judges agree on 21 of 23 answers judged by both (faithful 21/23, complete 23/23).
- `ipad-sales`: faithful: sonnet-4.6-bedrock yes, kimi-k2.5 no
- `market-cap-vs-equity`: faithful: sonnet-4.6-bedrock no, kimi-k2.5 yes

- Claude Haiku 5.5, `ipad-sales`: kimi-k2.5: unsupported "That is a decrease of $94 million, or 0.3%" [C13, C14]: C14 calculates the percent change as -0.34%, not 0.3% (the answer rounds to 0.3% but the source shows -0.34%, and the answer omits the negative sign for the ...
- Claude Haiku 5.5, `market-cap-vs-equity`: sonnet-4.6-bedrock: unsupported "Those prices differ, so the ratio would be somewhat lower on those figures, roughly 43 times." [no citation]: This is a calculation with no citation provided.

## Failed checks

None.
