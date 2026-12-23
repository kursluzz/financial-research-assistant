# Model comparison: answer evaluation

Status: first run, 2026-12-23. Decision taken from it: Kimi K2.5 is the default on Bedrock and
Claude Haiku 5.5 on the Anthropic API
([ADR 0010](../adr/0010-default-models-from-the-answer-evaluation.md)).

The question: can a much cheaper model replace Claude Sonnet 4.6 without worse answers? Each
question costs the most in input tokens, because every tool round sends the prompt, the tool
descriptions and the retrieved passages again. A model with a lower input price changes the cost
the most.

## Method

- **Same agent for every model:** the same graph, prompts, tools, retrieval and citation check.
  Only the chat model changes (`LLM_PROVIDER`, `LLM_MODEL`, `LLM_TEMPERATURE`); planning on, up to
  6 tool rounds.
- **Questions:** 9 questions about Apple's 10-K for fiscal 2026 in
  [tests/eval/answer_questions.toml](../../tests/eval/answer_questions.toml): the two example
  questions, five more with figures from the filing (net sales, diluted EPS, Services growth,
  Greater China, employees), one that the filing cannot answer (revenue in Antarctica) and one
  that needs the web (the current stock price). Each figure was checked against the indexed
  filing.
- **Checks, by code:** the status (`answered` means the citation check passed); the expected
  figures in the answer, with rounding allowed (9.56% or 9.6%); a cited filing source in the
  expected section; a cited web source where the web is needed; the expected tools called; for
  the question the filing cannot answer, that the answer says so. A question passes when all its
  checks pass. Web figures change daily and are not compared with a value.
- **Cost:** each answer's input and output tokens, counted from every model call of the turn (the
  planner's included), at the list price on demand; no prompt caching, no batch discount. Prices
  and their sources are in [tests/eval/models.toml](../../tests/eval/models.toml).
- **Runs:** each question twice per model (18 answers per model), each in a new conversation.
  Models ran in parallel, questions one after another. An answer the provider throttled is asked
  again after a minute (column "Re-asked"): a throttled answer says nothing about the model.
- **Models:** every model on the account's Bedrock that took a tool call in a probe, picked for a
  low price and tool use, plus Claude Haiku 5.5 through the Anthropic API (on Bedrock it is not
  enabled for this account yet).
- **Run it:** `make eval-answers MODELS="haiku-5.5-anthropic nova-2-lite"`, or
  `fin-assist eval-answers --model NAME --repeats 2`. Each model's runs, answers included, are
  saved in [model-eval/](model-eval/) as JSON; `make eval-answers` alone rebuilds the
  [report](model-eval/report.md) from them.

## Results

Runs of 2026-12-23; 18 answers per model. The full report, with every question by model and
every failed check, is [model-eval/report.md](model-eval/report.md).

| Model | Provider | Price in / out ($/M) | Passed | Checks | Answered / partial / failed | Cost per answer | vs baseline | Time per answer |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Claude Haiku 5.5 | Anthropic API | 0.10 / 0.50 | 18/18 | 100% | 18 / 0 / 0 | $0.0035 | 4% | 7 s |
| Kimi K2.5 | Bedrock | 0.60 / 3.00 | 18/18 | 100% | 18 / 0 / 0 | $0.0135 | 15% | 8 s |
| Claude Sonnet 4.6 (baseline) | Bedrock | 3.00 / 15.00 | 18/18 | 100% | 18 / 0 / 0 | $0.0887 | 100% | 10 s |
| DeepSeek V3.2 | Bedrock | 0.62 / 1.85 | 16/18 | 95% | 17 / 1 / 0 | $0.0187 | 21% | 27 s |
| Amazon Nova 2 Lite | Bedrock | 0.30 / 2.50 | 13/18 | 84% | 14 / 3 / 1 | $0.0111 | 13% | 11 s |
| Mistral Large 3 | Bedrock | 0.50 / 1.50 | 13/18 | 81% | 14 / 3 / 1 | $0.0113 | 13% | 11 s |
| Amazon Nova Pro | Bedrock | 0.80 / 3.20 | 11/18 | 84% | 17 / 1 / 0 | $0.0243 | 27% | 8 s |
| MiniMax M2.5 | Bedrock | 0.30 / 1.20 | 8/18 | 45% | 8 / 0 / 10 | $0.0071 | 8% | 29 s |
| gpt-oss-120b | Bedrock | 0.15 / 0.60 | 2/18 | 58% | 2 / 16 / 0 | $0.0054 | 6% | 12 s |

The cost per answer is the mean over the 9 questions; the second example question costs the
most (Sonnet 4.6: about $0.29, Claude Haiku 5.5: $0.008), because it takes the most tool rounds.

## Findings

- **Claude Haiku 5.5 matches Sonnet 4.6 on every check at 4% of the cost**, and answers faster.
  Read side by side, its answers to the example questions are shorter and as specific: it says
  how it chose the "top 3" risk factors, which the filing does not rank, and labels the
  Microsoft figure as unverified, from aggregators. Its adaptive thinking is on by default; the
  thinking tokens are in its output count and cost.
- **Kimi K2.5 also passes everything**, at 15% of the cost, and is the best result among the
  models on Bedrock today. It does not say that the web figure is unverified.
- **The other models fail in ways the checks name:**
  - gpt-oss-120b cites in its own style (`【C1】`), not `[C1]`, so the citation check finds no
    citations and the answers end `partial`;
  - MiniMax M2.5 often answers the planner with a call of a real tool instead of a plan, which
    ends the turn `failed`;
  - Mistral Large 3 sometimes writes citations without brackets (`S48`, not `[S48]`), so the
    check finds none (`partial`), and once returned no plan;
  - Nova Pro and Nova 2 Lite did not find the employee count and said the filing does not give
    it; once Nova 2 Lite answered "14,532,259 employees", a share count from the balance sheet.
    The citation check passed it, because the number is in the cited source: the check tests
    that a figure comes from a source, not that it answers the question;
  - DeepSeek V3.2 once declined the stock price ("no access to real-time market data") without
    trying web search, and once added figures that are in none of its sources ($7.26, $6.16),
    to say that the filing does not contain them; the citation check caught those (`partial`).
- **Sonnet 4.6 on this account needs a pause between questions:** run back to back (and next to
  the other Bedrock runs) it was throttled (HTTP 429) on 13 of 18 answers. With 20 seconds
  between questions it was throttled on none. Its account quota, not the model, limits it.

## Defects found and fixed while building this

- `calculate` refused cells in columns without a header (`g3`, `g9`): the parser names them
  that way and the tool error even listed them, but the reference pattern accepted only `c<n>`.
  Every model lost tool rounds on the MD&A's gross margin percentages.
- A planner reply that calls a tool instead of returning the plan raised `KeyError` out of the
  graph on Bedrock (the `langchain-aws` parser), instead of ending the turn `failed`.
- Claude Haiku 5.5 refuses `temperature`: `LLM_TEMPERATURE=default` now sends none.

## Limits of this comparison

- 9 questions, 2 answers each: a difference of one or two failures between models is within
  noise. The questions are about one filing.
- The checks are code. They do not judge whether the reasons in an answer match the filing, or
  the quality of the writing; the side-by-side reading above covers only the two example
  questions.
- Prices are list prices of one day, without prompt caching, which would lower every model's
  input cost on the repeated prompt.
- Claude Haiku 5.5 ran on the Anthropic API, so its data path is not AWS; on Bedrock it is
  listed but not yet enabled for the account.
- Models of Chinese origin (Kimi K2.5, DeepSeek V3.2, MiniMax M2.5) run inside AWS on Bedrock,
  but an organisation's model policy may still exclude them.

## Next

- Enable Claude Haiku 5.5 on Bedrock (`global.anthropic.claude-haiku-5-5`) and rerun it there.
- A larger question set, and a model-graded check of the reasons an answer gives, before the
  default changes.
- Prompt caching on the default model, measured with the same command.
