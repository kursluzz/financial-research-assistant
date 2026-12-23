# Model comparison: answer evaluation

Status: runs of 2026-12-23. Decision taken from it: Kimi K2.5 is the default on Bedrock and
Claude Haiku 5.5 on the Anthropic API
([ADR 0010](../adr/0010-default-models-from-the-answer-evaluation.md)). The four leading models
were then run on 21 questions (27 since), after two fixes those runs found
([answer evaluation](answer-eval.md)); the runs below predate the fixes.

The question: can a much cheaper model replace Claude Sonnet 4.6 without worse answers? Most of
a question's cost is input tokens: every tool round sends the prompt, the tool descriptions and
the retrieved passages again. A model with a lower input price changes the cost the most.

## Method

- **Same agent for every model:** the same graph, prompts, tools, retrieval and citation check.
  Only the chat model changes (`LLM_PROVIDER`, `LLM_MODEL`, `LLM_TEMPERATURE`), and for the
  variants marked "no plan" the planning step is off (`PLANNING_ENABLED=false`); up to 6 tool
  rounds.
- **Questions:** 9 questions about Apple's 10-K for fiscal 2026, the first 9 of
  [tests/eval/answer_questions.toml](../../tests/eval/answer_questions.toml) (21 since, for the
  [answer evaluation](answer-eval.md) of the four leading models): the two example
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
  again after a minute: a throttled answer says nothing about the model. Sonnet 4.6 ran alone,
  with 20 seconds between questions (see Findings).
- **Models:** Claude Haiku 5.5 through the Anthropic API (on Bedrock it is listed but not
  enabled for the account), and every Bedrock model on the account that took a tool call in a
  probe, picked for a low price and tool use.
- **Run it:** `make eval-answers MODELS="haiku-5.5-anthropic kimi-k2.5"`, or
  `fin-assist eval-answers --model NAME --repeats 2`. Each model's runs, answers included, are
  saved in [model-eval/](model-eval/) as JSON; `make eval-answers` alone rebuilds the
  [report](model-eval/report.md) from them.

## Results

18 answers per row. The full report, with every question by model and every failed check, is
[model-eval/report.md](model-eval/report.md). "Origin" is where the model's developer is based;
every Bedrock model runs inside AWS.

| Model | Provider | Origin | Price in / out ($/M) | Passed | Answered / partial / failed | Cost per answer | vs Sonnet 4.6 | Time |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Claude Haiku 5.5 | Anthropic API | US | 0.1 / 0.5 | 18/18 | 18 / 0 / 0 | $0.0035 | 4% | 7 s |
| MiniMax M2.1 | Bedrock | China | 0.3 / 1.2 | 18/18 | 18 / 0 / 0 | $0.0069 | 8% | 10 s |
| Kimi K2.5 | Bedrock | China | 0.6 / 3 | 18/18 | 18 / 0 / 0 | $0.0138 | 16% | 8 s |
| Claude Sonnet 4.6 (baseline) | Bedrock | US | 3 / 15 | 18/18 | 18 / 0 / 0 | $0.0887 | 100% | 10 s |
| MiniMax M2.1, no plan | Bedrock | China | 0.3 / 1.2 | 17/18 | 17 / 1 / 0 | $0.0074 | 8% | 17 s |
| Claude Haiku 5.5, no plan | Anthropic API | US | 0.1 / 0.5 | 16/18 | 16 / 2 / 0 | $0.0031 | 3% | 5 s |
| Ministral 3 14B, no plan | Bedrock | France | 0.2 / 0.2 | 16/18 | 16 / 0 / 2 | $0.0066 | 7% | 4 s |
| Ministral 3 14B | Bedrock | France | 0.2 / 0.2 | 16/18 | 16 / 0 / 2 | $0.0079 | 9% | 6 s |
| DeepSeek V3.2 | Bedrock | China | 0.62 / 1.85 | 16/18 | 17 / 1 / 0 | $0.0187 | 21% | 27 s |
| Kimi K2.5, no plan | Bedrock | China | 0.6 / 3 | 15/18 | 18 / 0 / 0 | $0.0073 | 8% | 6 s |
| Ministral 3 8B | Bedrock | France | 0.15 / 0.15 | 13/18 | 16 / 1 / 1 | $0.0065 | 7% | 6 s |
| Amazon Nova 2 Lite | Bedrock | US | 0.3 / 2.5 | 13/18 | 14 / 3 / 1 | $0.0111 | 13% | 11 s |
| GLM 4.7 Flash | Bedrock | China | 0.07 / 0.4 | 11/18 | 14 / 3 / 1 | $0.0020 | 2% | 5 s |
| GLM 4.7 Flash, no plan | Bedrock | China | 0.07 / 0.4 | 11/18 | 15 / 3 / 0 | $0.0021 | 2% | 4 s |
| Qwen3 Next 80B A3B | Bedrock | China | 0.15 / 1.2 | 11/18 | 13 / 5 / 0 | $0.0063 | 7% | 8 s |
| MiniMax M2.5 | Bedrock | China | 0.3 / 1.2 | 11/18 | 11 / 1 / 6 | $0.0092 | 10% | 36 s |
| Amazon Nova Pro | Bedrock | US | 0.8 / 3.2 | 11/18 | 17 / 1 / 0 | $0.0243 | 27% | 8 s |
| Mistral Large 3 | Bedrock | France | 0.5 / 1.5 | 10/18 | 13 / 5 / 0 | $0.0149 | 17% | 8 s |
| Ministral 3 3B | Bedrock | France | 0.1 / 0.1 | 9/18 | 10 / 8 / 0 | $0.0037 | 4% | 5 s |
| Qwen3 Next 80B A3B, no plan | Bedrock | China | 0.15 / 1.2 | 9/18 | 16 / 2 / 0 | $0.0054 | 6% | 6 s |
| gpt-oss-120b | Bedrock | US | 0.15 / 0.6 | 7/18 | 5 / 13 / 0 | $0.0049 | 6% | 10 s |
| Nemotron Nano 9B v2, no plan | Bedrock | US | 0.06 / 0.23 | 4/18 | 5 / 13 / 0 | $0.0023 | 3% | 22 s |
| Nemotron Nano 9B v2 | Bedrock | US | 0.06 / 0.23 | 0/18 | 0 / 0 / 18 | $0.0003 | 0% | 7 s |
| Gemma 3 12B, no plan | Bedrock | US | 0.09 / 0.29 | 0/18 | 2 / 16 / 0 | $0.0003 | 0% | 4 s |
| Gemma 3 12B | Bedrock | US | 0.09 / 0.29 | 0/18 | 0 / 18 / 0 | $0.0005 | 1% | 7 s |

The cost per answer is the mean over the 9 questions; the second example question costs the
most (Sonnet 4.6: about $0.29, Claude Haiku 5.5: $0.008), because it takes the most tool rounds.

## Findings

- **Four models pass every check:** Claude Sonnet 4.6, Claude Haiku 5.5 (4% of Sonnet's cost),
  MiniMax M2.1 (8%) and Kimi K2.5 (16%). Read side by side with Sonnet's, Claude Haiku 5.5's
  answers to the example questions are shorter and as specific: it says how it chose the "top 3"
  risk factors, which the filing does not rank, and labels the Microsoft figure as unverified.
  Kimi K2.5 does not say that the web figure is unverified.
- **Planning helps the strong models:** without it Claude Haiku 5.5 passes 16/18 and Kimi K2.5
  15/18, against 18/18 with it. MiniMax M2.1, Ministral 3 14B and GLM 4.7 Flash do about the same
  either way.
- **Ministral 3 14B is the best model of non-Chinese origin on Bedrock:** 16/18 at 9% of the
  cost. Both of its failures are on the employee count, where it used up the 6 tool rounds.
- **The other models fail in ways the checks name:**
  - gpt-oss-120b mostly cites in its own style (`【C1】`, not `[C1]`), so the citation check finds
    no citations and the answers end `partial`;
  - MiniMax M2.5 often returns no plan even when the plan is forced (6 of 18), unlike M2.1;
  - Mistral Large 3 writes figures without a citation or with bare ids (`S48`, not `[S48]`); it
    passed 13/18 in a first run and 10/18 in the second, so its result varies more than the
    others';
  - Gemma 3 12B does not call tools on its own: it cites `[S1]` without having searched;
  - Nemotron Nano 9B v2 returns plans that do not fit the schema, and without planning mostly
    uncited answers;
  - Nova Pro and Nova 2 Lite did not find the employee count and said the filing does not give
    it; once Nova 2 Lite answered "14,532,259 employees", a share count from the balance sheet.
    The citation check passed it, because the number is in the cited source: the check tests
    that a figure comes from a source, not that it answers the question;
  - DeepSeek V3.2 once declined the stock price ("no access to real-time market data") without
    trying web search, and once added figures that are in none of its sources ($7.26, $6.16) to
    say that the filing does not contain them; the citation check caught those (`partial`).
- **Sonnet 4.6 on this account needs a pause between questions:** run back to back next to the
  other Bedrock runs, it was throttled (HTTP 429) on 13 of 18 answers. With 20 seconds between
  questions it was throttled on none. The account's token quota limits it, not the model.

## Choosing a model

The requirements: every check passed, the lowest cost per answer, data that stays inside the
cloud account (Bedrock), and a model an organisation's model policy accepts. No model meets all
four today; the candidates:

| Model | Passed | Cost per answer | Where | Origin | Fits | Gap |
| --- | --- | --- | --- | --- | --- | --- |
| Claude Haiku 5.5 | 18/18 | $0.0035 | Anthropic API; Bedrock once enabled | US | All checks, the lowest cost, the best answers after Sonnet 4.6 | Not enabled on Bedrock for this account yet |
| MiniMax M2.1 | 18/18 | $0.0069 | Bedrock | China | All checks, half of Kimi K2.5's cost | One run only, after the tool-choice fix; origin |
| Kimi K2.5 | 18/18 | $0.0138 | Bedrock | China | All checks in two runs, before and after the fix | Origin; does not label web figures as unverified |
| Ministral 3 14B | 16/18 | $0.0079 | Bedrock | France | Best model of non-Chinese origin on Bedrock | Ran out of tool rounds on one question, both times |

- **Target:** Claude Haiku 5.5 on Bedrock (`global.anthropic.claude-haiku-5-5`), once enabled for
  the account. It meets every requirement; rerun it there with `make eval-answers` first.
- **Until then, on Bedrock:** Kimi K2.5 (the current default) where models of Chinese origin are
  accepted, Ministral 3 14B where they are not.
- **To lower the Bedrock cost further:** MiniMax M2.1, after a second run confirms its 18/18.
- **Not recommended:** the other models. DeepSeek V3.2 passes 16/18 but costs more than every
  candidate above; the rest pass 13/18 or fewer.

## Defects found and fixed while building this

- **Forced tool choice on Bedrock.** `langchain-aws` forces a tool (as the planner's structured
  output needs) only for the model families it lists: Claude, Nova, Mistral Large, GLM and
  DeepSeek. For every other model it sent no tool choice, so the planner's call was a
  suggestion, and several models answered it by calling `document_qa` instead of returning the
  plan. A Converse call showed that Kimi, MiniMax, Qwen, Ministral, Mistral Large 3, gpt-oss,
  Gemma and Nemotron all obey a forced tool, and `fin_assist/llm.py` now declares it for them.
  MiniMax M2.1 went from 8/18 to 18/18, Qwen3 Next 80B from 1/18 to 11/18 and gpt-oss-120b from
  2/18 to 7/18; Kimi K2.5 passed 18/18 before and after. The table shows the runs after the fix.
- **`calculate` and header-less columns.** The parser names value columns that have no header
  `g<n>` (the MD&A's gross margin percentages), and the tool's error even listed them, but the
  reference pattern accepted only `c<n>`. Every model lost tool rounds on that table.
- **Planner replies that call a tool.** On Bedrock the `langchain-aws` parser raised `KeyError`
  out of the graph instead of ending the turn `failed`.
- **Temperature.** Claude Haiku 5.5 refuses `temperature`: models that refuse it now get none.

## Limits of this comparison

- 9 questions, 2 answers each: a difference of one or two failures between models is within
  noise (Mistral Large 3 moved by three between two runs). The questions are about one filing.
- The checks are code. They do not judge whether the reasons in an answer match the filing, or
  the quality of the writing; the side-by-side reading covers only the two example questions.
- Prices are list prices of one day, without prompt caching, which would lower every model's
  input cost on the repeated prompt. The Qwen3 Next price is not in the AWS Price List API and
  comes from the Bedrock pricing page.
- Claude Haiku 5.5 ran on the Anthropic API, so its data path is not AWS.
- Models of Chinese origin run inside AWS on Bedrock, but an organisation's model policy may
  still exclude them.

## Next

- Enable Claude Haiku 5.5 on Bedrock (`global.anthropic.claude-haiku-5-5`) and rerun it there.
- A larger question set, and a model-graded check of the reasons an answer gives.
- Prompt caching on the default models, measured with the same command.
