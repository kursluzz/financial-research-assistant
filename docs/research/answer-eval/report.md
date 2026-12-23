Runs of 2026-12-23; 21 questions. Prices: list prices in USD per million tokens, on demand, read 2026-12-23 (AWS Price List API, us-east-1; Anthropic pricing page).

| Model | Provider | Price in / out ($/M) | Passed | Checks | Answered / partial / failed | Cost per answer | vs baseline | Time per answer | Re-asked (throttled) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| MiniMax M2.1 | bedrock | 0.3 / 1.2 | 41/42 | 99% | 41 / 1 / 0 | $0.0072 | - | 11 s | 0 |
| Claude Haiku 5.5 | anthropic | 0.1 / 0.5 | 39/42 | 98% | 39 / 3 / 0 | $0.0040 | - | 7 s | 0 |
| Kimi K2.5 | bedrock | 0.6 / 3 | 38/42 | 96% | 41 / 1 / 0 | $0.0113 | - | 5 s | 0 |
| Ministral 3 14B | bedrock | 0.2 / 0.2 | 36/42 | 93% | 42 / 0 / 0 | $0.0068 | - | 5 s | 0 |

## By question

| Question | MiniMax M2.1 | Claude Haiku 5.5 | Kimi K2.5 | Ministral 3 14B |
| --- | --- | --- | --- | --- |
| `risks-and-rnd` | pass 2/2 | pass 2/2 | pass 2/2 | fail 0/2 (mentions, sections) |
| `gross-margin-vs-microsoft` | pass 2/2 | pass 2/2 | mixed 1/2 (web source) | pass 2/2 |
| `net-sales` | pass 2/2 | pass 2/2 | mixed 1/2 (status) | pass 2/2 |
| `diluted-eps` | pass 2/2 | pass 2/2 | pass 2/2 | pass 2/2 |
| `services-growth` | pass 2/2 | pass 2/2 | pass 2/2 | pass 2/2 |
| `greater-china` | pass 2/2 | pass 2/2 | pass 2/2 | pass 2/2 |
| `employees` | pass 2/2 | pass 2/2 | pass 2/2 | fail 0/2 (figures, sections) |
| `not-in-the-filing` | pass 2/2 | pass 2/2 | pass 2/2 | pass 2/2 |
| `stock-price` | pass 2/2 | mixed 1/2 (status) | pass 2/2 | pass 2/2 |
| `operating-margin` | pass 2/2 | pass 2/2 | pass 2/2 | pass 2/2 |
| `net-income-growth` | pass 2/2 | pass 2/2 | pass 2/2 | pass 2/2 |
| `rnd-growth` | pass 2/2 | pass 2/2 | pass 2/2 | pass 2/2 |
| `segment-margins` | pass 2/2 | pass 2/2 | pass 2/2 | fail 0/2 (figures, sections) |
| `ipad-sales` | pass 2/2 | pass 2/2 | pass 2/2 | pass 2/2 |
| `americas-operating-income` | pass 2/2 | pass 2/2 | pass 2/2 | pass 2/2 |
| `tax-rate` | mixed 1/2 (status) | pass 2/2 | pass 2/2 | pass 2/2 |
| `dividends-per-share` | pass 2/2 | pass 2/2 | pass 2/2 | pass 2/2 |
| `auditor` | pass 2/2 | pass 2/2 | pass 2/2 | pass 2/2 |
| `cybersecurity-page` | pass 2/2 | pass 2/2 | fail 0/2 (figures, sections) | pass 2/2 |
| `us-share-of-sales` | pass 2/2 | pass 2/2 | pass 2/2 | pass 2/2 |
| `market-cap-vs-equity` | pass 2/2 | fail 0/2 (status) | pass 2/2 | pass 2/2 |

## Failed checks

- MiniMax M2.1, `tax-rate`: status (partial). '17.0%', '15.6%' has no citation in: "Apple's effective tax rate was 17.0% in fiscal 2026 [cell:t00459/r1/c3] and 15.6% in fiscal 2025 [cell:t00459/r1/c9]."....
- Claude Haiku 5.5, `stock-price`: status (partial). '$340.73', '$341.90' has no citation in: "Apple's latest web-reported share prices range from $340.73 to $341.90, but I could not confirm a live quote for De...
- Claude Haiku 5.5, `market-cap-vs-equity`: status (partial). '14,532,182,000' is not stated in [S117] and is not the result of a cited calculation, in: "- **Shares (filing):** 14,532,182,000 shares were issued and outs...
- Claude Haiku 5.5, `market-cap-vs-equity`: status (partial). '$4.96 trillion' has no citation in: "Treat the $4.96 trillion as a third-party estimate, not a verified figure.". Cite the source that states each figure, o...
- Kimi K2.5, `gross-margin-vs-microsoft`: web source (answered).
- Kimi K2.5, `net-sales`: status (partial). '$355,533 million' is not stated in [S22] and is not the result of a cited calculation, in: "The figure is also confirmed in Note 2 – Revenue, which breaks d...
- Kimi K2.5, `cybersecurity-page`: figures, sections (answered).
- Kimi K2.5, `cybersecurity-page`: figures, sections (answered).
- Ministral 3 14B, `risks-and-rnd`: mentions (answered).
- Ministral 3 14B, `employees`: figures, sections (answered).
- Ministral 3 14B, `segment-margins`: sections (answered).
- Ministral 3 14B, `risks-and-rnd`: mentions, sections (answered).
- Ministral 3 14B, `employees`: figures, sections (answered).
- Ministral 3 14B, `segment-margins`: figures, sections (answered).
