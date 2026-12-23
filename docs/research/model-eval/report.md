Runs of 2026-12-23; 9 questions. Prices: list prices in USD per million tokens, on demand, read 2026-12-23 (AWS Price List API, us-east-1; Anthropic pricing page).

| Model | Provider | Price in / out ($/M) | Passed | Checks | Answered / partial / failed | Cost per answer | vs baseline | Time per answer | Re-asked (throttled) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Claude Haiku 5.5 | anthropic | 0.1 / 0.5 | 18/18 | 100% | 18 / 0 / 0 | $0.0035 | 4% | 7 s | 0 |
| Kimi K2.5 | bedrock | 0.6 / 3 | 18/18 | 100% | 18 / 0 / 0 | $0.0135 | 15% | 8 s | 0 |
| Claude Sonnet 4.6 (baseline) | bedrock | 3 / 15 | 18/18 | 100% | 18 / 0 / 0 | $0.0887 | 100% | 10 s | 0 |
| DeepSeek V3.2 | bedrock | 0.62 / 1.85 | 16/18 | 95% | 17 / 1 / 0 | $0.0187 | 21% | 27 s | 0 |
| Amazon Nova 2 Lite | bedrock | 0.3 / 2.5 | 13/18 | 84% | 14 / 3 / 1 | $0.0111 | 13% | 11 s | 0 |
| Mistral Large 3 | bedrock | 0.5 / 1.5 | 13/18 | 81% | 14 / 3 / 1 | $0.0113 | 13% | 11 s | 0 |
| Amazon Nova Pro | bedrock | 0.8 / 3.2 | 11/18 | 84% | 17 / 1 / 0 | $0.0243 | 27% | 8 s | 0 |
| MiniMax M2.5 | bedrock | 0.3 / 1.2 | 8/18 | 45% | 8 / 0 / 10 | $0.0071 | 8% | 29 s | 0 |
| gpt-oss-120b | bedrock | 0.15 / 0.6 | 2/18 | 58% | 2 / 16 / 0 | $0.0054 | 6% | 12 s | 0 |

## By question

| Question | Claude Haiku 5.5 | Kimi K2.5 | Claude Sonnet 4.6 | DeepSeek V3.2 | Amazon Nova 2 Lite | Mistral Large 3 | Amazon Nova Pro | MiniMax M2.5 | gpt-oss-120b |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `risks-and-rnd` | pass 2/2 | pass 2/2 | pass 2/2 | pass 2/2 | mixed 1/2 (status) | mixed 1/2 (sections) | pass 2/2 | mixed 1/2 (figures, sections, status, tools) | fail 0/2 (sections, status) |
| `gross-margin-vs-microsoft` | pass 2/2 | pass 2/2 | pass 2/2 | pass 2/2 | mixed 1/2 (figures, sections, status, web source) | mixed 1/2 (figures, sections, status, tools, web source) | mixed 1/2 (sections, status) | mixed 1/2 (figures, sections, status, tools, web source) | fail 0/2 (sections, status, web source) |
| `net-sales` | pass 2/2 | pass 2/2 | pass 2/2 | pass 2/2 | pass 2/2 | pass 2/2 | pass 2/2 | mixed 1/2 (figures, status, tools) | fail 0/2 (status) |
| `diluted-eps` | pass 2/2 | pass 2/2 | pass 2/2 | mixed 1/2 (status) | pass 2/2 | pass 2/2 | pass 2/2 | fail 0/2 (figures, status, tools) | fail 0/2 (status) |
| `services-growth` | pass 2/2 | pass 2/2 | pass 2/2 | pass 2/2 | pass 2/2 | pass 2/2 | mixed 1/2 (figures) | pass 2/2 | mixed 1/2 (status) |
| `greater-china` | pass 2/2 | pass 2/2 | pass 2/2 | pass 2/2 | mixed 1/2 (figures) | pass 2/2 | fail 0/2 (figures) | mixed 1/2 (figures, status, tools) | fail 0/2 (status) |
| `employees` | pass 2/2 | pass 2/2 | pass 2/2 | pass 2/2 | fail 0/2 (figures, sections) | mixed 1/2 (sections, status) | fail 0/2 (figures, sections) | mixed 1/2 (figures, sections, status, tools) | fail 0/2 (sections, status) |
| `not-in-the-filing` | pass 2/2 | pass 2/2 | pass 2/2 | pass 2/2 | pass 2/2 | pass 2/2 | mixed 1/2 (not found) | fail 0/2 (not found, status, tools) | mixed 1/2 (not found) |
| `stock-price` | pass 2/2 | pass 2/2 | pass 2/2 | mixed 1/2 (tools, web source) | pass 2/2 | fail 0/2 (status, web source) | pass 2/2 | mixed 1/2 (status, tools, web source) | fail 0/2 (status, web source) |

## Failed checks

- DeepSeek V3.2, `diluted-eps`: status (partial). '$7.26', '$6.16' has no citation in: "- The filing does not contain any reference to diluted earnings per share of $7.26 for 2026 or $6.16 for 2025; these fi...
- DeepSeek V3.2, `stock-price`: web source, tools (answered).
- Amazon Nova 2 Lite, `greater-china`: figures (answered).
- Amazon Nova 2 Lite, `employees`: figures, sections (answered).
- Amazon Nova 2 Lite, `risks-and-rnd`: status (partial). '$45.765 billion', '$478.834 billion' has no citation in: "This is calculated from R&D expense of **$45.765 billion** [cell:t00519/r10/c3] and total net sale...
- Amazon Nova 2 Lite, `gross-margin-vs-microsoft`: status, figures, sections, web source (exhausted). The tool budget (6 rounds) was used up before an answer was written.
- Amazon Nova 2 Lite, `employees`: figures, sections (answered).
- Mistral Large 3, `gross-margin-vs-microsoft`: status, figures, sections, web source, tools (failed). Planning failed: the model returned no plan
- Mistral Large 3, `employees`: status, sections (partial). The answer cites none of the sources found. Cite the source of each statement taken from them.
- Mistral Large 3, `stock-price`: status, web source (partial). The answer cites none of the sources found. Cite the source of each statement taken from them.
- Mistral Large 3, `risks-and-rnd`: sections (answered).
- Mistral Large 3, `stock-price`: status, web source (partial). The answer cites none of the sources found. Cite the source of each statement taken from them.
- Amazon Nova Pro, `services-growth`: figures (answered).
- Amazon Nova Pro, `greater-china`: figures (answered).
- Amazon Nova Pro, `employees`: figures, sections (answered).
- Amazon Nova Pro, `gross-margin-vs-microsoft`: status, sections (partial). [C1] is not a calculation of this turn. Compute the figure with calculate and cite the [C#] it returns.
- Amazon Nova Pro, `greater-china`: figures (answered).
- Amazon Nova Pro, `employees`: figures, sections (answered).
- Amazon Nova Pro, `not-in-the-filing`: not found (answered).
- MiniMax M2.5, `gross-margin-vs-microsoft`: status, figures, sections, web source, tools (failed). Planning failed: the model returned no plan
- MiniMax M2.5, `net-sales`: status, figures, tools (failed). error: KeyError('document_qa')
- MiniMax M2.5, `diluted-eps`: status, figures, tools (failed). Planning failed: the model returned no plan
- MiniMax M2.5, `greater-china`: status, figures, tools (failed). Planning failed: the model returned no plan
- MiniMax M2.5, `employees`: status, figures, sections, tools (failed). Planning failed: the model returned no plan
- MiniMax M2.5, `not-in-the-filing`: status, tools, not found (failed). Planning failed: the model returned no plan
- MiniMax M2.5, `risks-and-rnd`: status, figures, sections, tools (failed). Planning failed: the model returned no plan
- MiniMax M2.5, `diluted-eps`: status, figures, tools (failed). Planning failed: the model returned no plan
- MiniMax M2.5, `not-in-the-filing`: status, tools, not found (failed). Planning failed: the model returned no plan
- MiniMax M2.5, `stock-price`: status, web source, tools (failed). Planning failed: the model returned no plan
- gpt-oss-120b, `risks-and-rnd`: status, sections (partial). The answer cites none of the sources found. Cite the source of each statement taken from them.
- gpt-oss-120b, `gross-margin-vs-microsoft`: status, sections, web source (partial). The answer cites none of the sources found. Cite the source of each statement taken from them.
- gpt-oss-120b, `net-sales`: status (partial). The answer cites none of the sources found. Cite the source of each statement taken from them.
- gpt-oss-120b, `diluted-eps`: status (partial). The answer cites none of the sources found. Cite the source of each statement taken from them.
- gpt-oss-120b, `greater-china`: status (partial). The answer cites none of the sources found. Cite the source of each statement taken from them.
- gpt-oss-120b, `employees`: status, sections (partial). The answer cites none of the sources found. Cite the source of each statement taken from them.
- gpt-oss-120b, `stock-price`: status, web source (partial). The answer cites none of the sources found. Cite the source of each statement taken from them.
- gpt-oss-120b, `risks-and-rnd`: status, sections (partial). The answer cites none of the sources found. Cite the source of each statement taken from them.
- gpt-oss-120b, `gross-margin-vs-microsoft`: status, sections, web source (partial). The answer cites none of the sources found. Cite the source of each statement taken from them.
- gpt-oss-120b, `net-sales`: status (partial). The answer cites none of the sources found. Cite the source of each statement taken from them.
- gpt-oss-120b, `diluted-eps`: status (partial). The answer cites none of the sources found. Cite the source of each statement taken from them.
- gpt-oss-120b, `services-growth`: status (partial). The answer cites none of the sources found. Cite the source of each statement taken from them.
- gpt-oss-120b, `greater-china`: status (partial). The answer cites none of the sources found. Cite the source of each statement taken from them.
- gpt-oss-120b, `employees`: status, sections (partial). The answer cites none of the sources found. Cite the source of each statement taken from them.
- gpt-oss-120b, `not-in-the-filing`: not found (partial). '$0 million' has no citation in: "Apple reported **$0 million** in net sales for Antarctica in fiscal 2026.". Cite the source that states each figure, or com...
- gpt-oss-120b, `stock-price`: status, web source (partial). The answer cites none of the sources found. Cite the source of each statement taken from them.
