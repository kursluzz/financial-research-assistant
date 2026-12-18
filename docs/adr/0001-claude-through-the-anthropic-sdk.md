# 0001. Claude through the Anthropic SDK; Bedrock by default, the Anthropic API as a switch

Status: Accepted

## Context

The agent needs a model that is good at choosing tools and at citing sources. The project runs
on Amazon Bedrock; other users may have only an Anthropic API key.

## Decision

- Use Claude through the official `anthropic` Python SDK.
- `LLM_PROVIDER` chooses the endpoint: `bedrock` (default; Bedrock's `bedrock-runtime` endpoint,
  through `AnthropicBedrock`) or `anthropic` (the Anthropic API).
  Both clients expose the same `client.messages.create`, so only `fin_assist/llm.py` knows which
  one is in use.
- The default model is Claude Sonnet 4.6 (`global.anthropic.claude-sonnet-4-6` on Bedrock, a
  global cross-region inference profile). `LLM_MODEL` overrides it. Cheaper models are to be tried
  against the evals before the default changes.
- This is a switch, not a fallback: a run uses one provider. Failing over in the middle of a
  conversation would mix two accounts and hide a configuration problem.

## Consequences

- Native features of the Messages API are available on both endpoints: tool use, prompt caching,
  and `search_result` content blocks, which give citations that point at our own chunks.
- AWS credentials come from the standard AWS chain or from `.env`; nothing is hardcoded.
- `fin-assist doctor` sends one small request, so a missing model grant shows up before a query.

## Alternatives

- **LiteLLM or another gateway** to reach OpenAI and others: more providers, but tool calls and
  citations are normalised to the lowest common format. Not needed for one model family.
- **OpenAI or Gemini as a fallback**: a second tool format and citation format to test.
- **Bedrock Converse API**: provider-neutral, but it does not carry every Messages API feature.
- **Bedrock's Messages API endpoint (`bedrock-mantle`, `AnthropicBedrockMantle`)**: the same API
  as the Anthropic API, but the models we can use were not enabled there for this account.
