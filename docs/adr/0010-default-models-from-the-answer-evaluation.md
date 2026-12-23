# 0010. Default models: Kimi K2.5 on Bedrock, Claude Haiku 5.5 on the Anthropic API

Status: Accepted. Revises the default model of [0001](0001-claude-through-the-anthropic-sdk.md).

## Context

ADR 0001 chose Claude Sonnet 4.6 as the default and planned to try cheaper models against the
evaluations first. Most of a question's cost is input tokens: every tool round sends the prompt,
the tool descriptions and the retrieved passages again, so Sonnet 4.6 cost about $0.09 per answer
on average and about $0.29 on the second example question.

The answer evaluation ([model-eval.md](../research/model-eval.md), 2026-12-23) ran 9 questions
twice on Sonnet 4.6 and 16 cheaper models, with the same agent, prompts and tools, and checked
the answers by code. Claude Haiku 5.5 (Anthropic API), MiniMax M2.1 and Kimi K2.5 (Bedrock)
passed all 18 like Sonnet 4.6, at 4%, 8% and 16% of its cost per answer. Claude Haiku 5.5 is
listed on Bedrock but not enabled for the account the evaluation used.

## Decision

- The default model depends on the provider: `moonshotai.kimi-k2.5` on Bedrock and
  `claude-haiku-5-5` on the Anthropic API. `LLM_MODEL` still picks any other model, Claude
  Sonnet 4.6 included.
- Bedrock stays the provider when `LLM_PROVIDER` is unset. `.env.example` sets the Anthropic
  API, which needs only a key to start.
- The temperature is 0, except for models that refuse the parameter (the Claude 5 models, Kimi
  K3), which get none. `LLM_TEMPERATURE` overrides both.

## Consequences

- An answer costs about $0.014 on Bedrock and $0.0035 on the Anthropic API at list prices,
  instead of about $0.09.
- Langfuse prices Claude models itself; for Kimi K2.5 it shows tokens, and the cost needs a model
  price defined in the Langfuse project.
- Kimi K2.5 is a model of Chinese origin. It runs inside AWS on Bedrock, but an organisation's
  model policy may exclude it; Claude Haiku 5.5 on Bedrock is the alternative once it is enabled
  for the account, and Ministral 3 14B until then
  ([choosing a model](../research/model-eval.md#choosing-a-model)).
- The evaluation is small (9 questions, then 21 for the four leading models in the
  [answer evaluation](../research/answer-eval.md)) and checks figures, citations and tools, not
  the reasoning of an answer. A default change is rerun with `make eval-answers MODELS=...`.
- The example outputs in [docs/examples/](../examples/README.md) were run again on Claude
  Haiku 5.5 on the Anthropic API.

## Alternatives considered

- **Keep Claude Sonnet 4.6:** the same results on every check at 7 to 25 times the cost.
- **Claude Haiku 5.5 as the only default:** the cheapest model that passed, but on the Anthropic
  API only for this account until Bedrock enables it.
- **MiniMax M2.1 on Bedrock:** also 18/18, at about half of Kimi K2.5's cost; it passed only
  once the planner's tool choice was forced, in the last run of the day, and is of Chinese origin
  too.
- **Ministral 3 14B on Bedrock:** the best model of non-Chinese origin there, 16/18 at 9% of
  Sonnet's cost; both failures were the same question.
- **Other Bedrock models** (DeepSeek V3.2, Nova 2 Lite and Pro, Mistral Large 3, Ministral 8B and
  3B, GLM 4.7 Flash, Qwen3 Next, MiniMax M2.5, gpt-oss-120b, Gemma 3 12B, Nemotron Nano 9B):
  each failed more checks, on citation format, planning or finding the figure.
