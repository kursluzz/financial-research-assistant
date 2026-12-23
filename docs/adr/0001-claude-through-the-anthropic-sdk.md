# 0001. Claude through LangChain chat models; Bedrock by default, the Anthropic API as a switch

Status: Accepted. Revised when [0007](0007-langgraph-agent-orchestration.md) was accepted: the
provider switch stays, the client moves from the `anthropic` SDK to LangChain chat models. The
move was made in M3: `fin_assist/llm.py` returns a chat model, which the agent and
`fin-assist doctor` use. The default model is revised by
[0010](0010-default-models-from-the-answer-evaluation.md).

## Context

The agent needs a model that is good at choosing tools and at citing sources. The project runs
on Amazon Bedrock; other users may have only an Anthropic API key. The agent graph
([0007](0007-langgraph-agent-orchestration.md)) runs tools through LangGraph's `ToolNode`, which
works with LangChain chat models and message types.

## Decision

- Use Claude through LangChain chat models: `ChatBedrockConverse` (`langchain-aws`) on Bedrock,
  `ChatAnthropic` (`langchain-anthropic`) on the Anthropic API.
- `LLM_PROVIDER` chooses the provider: `bedrock` (default) or `anthropic`. Only
  `fin_assist/llm.py` knows which one is in use; it returns a chat model, and the graph and
  `fin-assist doctor` use that one path.
- The default model is Claude Sonnet 4.6 (`global.anthropic.claude-sonnet-4-6` on Bedrock, a
  global cross-region inference profile). `LLM_MODEL` overrides it. Cheaper models are to be tried
  against the evals before the default changes. Revised by
  [ADR 0010](0010-default-models-from-the-answer-evaluation.md) after the
  [model comparison](../research/model-eval.md): Kimi K2.5 on Bedrock, Claude Haiku 5.5 on the
  Anthropic API.
- This is a switch, not a fallback: a run uses one provider. Failing over in the middle of a
  conversation would mix two accounts and hide a configuration problem.
- Retries on provider errors are the SDKs' own; a final failure ends the turn as `failed`.

## Consequences

- The graph state holds only `langchain-core` messages; Bedrock and Anthropic formats stay inside
  the chat model classes.
- Bedrock goes through the Converse API, which does not carry every Messages API feature (native
  citation blocks, some prompt-caching controls). Citations do not depend on them: they are our
  own `[S#]` and `[C#]` ids, checked by the graph. Prompt caching itself works through Converse
  (`cachePoint` blocks). Tool calls, structured output, the tool-budget behaviour, error mapping
  and caching on Bedrock were checked in a [spike](../research/provider-spike.md).
- The Anthropic API path was checked live on 2026-12-22 with `claude-sonnet-4-6`: `doctor`, and
  both example questions answered with the same figures as on Bedrock (tool calls, structured
  plan output, `calculate` and the citation check), traced in Langfuse with token cost. No code
  differs between the providers.
- AWS credentials come from the standard AWS chain or from `.env`; nothing is hardcoded.
- `fin-assist doctor` sends one small request, so a missing model grant shows up before a query.

## Alternatives

- **The `anthropic` SDK directly** (the original decision): every Messages API feature on both
  endpoints, but a second message format next to the one LangGraph's tool node expects.
- **LiteLLM or another gateway** to reach OpenAI and others: more providers, but tool calls and
  citations are normalised to the lowest common format. Not needed for one model family.
- **OpenAI or Gemini as a fallback**: a second tool format and citation format to test.
- **Bedrock's Messages API endpoint (`bedrock-mantle`)**: the same API as the Anthropic API, but
  the models we can use were not enabled there for this account.
