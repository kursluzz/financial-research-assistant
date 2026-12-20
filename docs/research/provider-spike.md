# Provider spike: Claude on Bedrock through LangChain

A short check, before the agent is built, of what [ADR 0007](../adr/0007-langgraph-agent-orchestration.md)
relies on. Run on 2026-12-20 with `ChatBedrockConverse` and Claude Sonnet 4.6
(`global.anthropic.claude-sonnet-4-6`, us-east-1), temperature 0, in a throwaway environment:
langchain-aws 1.10.4, langchain-core 1.9.5, langgraph 1.3.5, botocore 1.45.5. The tools returned
fixed text; no project code was involved.

Every point holds, so no decision changes. ADR 0001 now links here and notes that prompt caching
works through Converse.

## Results

| Point | Result |
| --- | --- |
| Tool calls | Hold. The model searched, then called `calculate` with both inputs as `{source_id: "S1", value: ...}`, then answered citing `[S1]` and `[C1]`. A union input type (source input or calculation input) works as a tool argument. |
| Structured output for the plan | Holds with `method="function_calling"`, the default. `method="json_schema"` fails: Bedrock's native structured output rejects `maxItems`, which pydantic emits for a list with `max_length`. The step limit is enforced when the reply is parsed: a longer plan raises `ValidationError`, which the graph maps to `failed`. |
| Call after the tool budget is used | Holds with the tools still bound: with a "budget used, answer from what you have" instruction after a tool round, 3 runs out of 3 answered without a tool call. `tool_choice="none"` is not available on Bedrock: `ChatBedrockConverse` sends it as a tool name and Converse rejects it. The route to `exhausted` stays as the guard. |
| Call with tool history and no tools bound | Works, but not natively: langchain-aws converts the tool blocks to text, with a warning, to avoid Converse's `ValidationException`. The design does not use this path. |
| Provider errors | Provider errors are raised as botocore `ClientError` subclasses, not wrapped by LangChain, with the code and HTTP status: unknown model id `ValidationException` 400; model without access `AccessDeniedException` 403; `ThrottlingException` 429 and `ServiceUnavailableException` 503 (stubbed). The planned graph error handling maps provider failures to `failed`; this mapping was not tested in the spike because no project code was involved. |
| Retries | botocore's own, `standard` mode, read timeout 60 s. The real errors above came back with 0 retries, as they are not retryable. This is the single retry layer ADR 0007 asks for. |
| Prompt caching | Works through Converse: a system prompt ending in a `cachePoint` block was written on the first call and read on the second (5,615 tokens from the cache). |

Not checked: native `search_result` citation blocks. They are optional; the agent uses its own
`[S#]` and `[C#]` ids.

## Requirements for M3

Two findings that the agent (M3) has to handle. They are not M2 work.

1. **Figures without a citation.** In the budget runs the model computed 9.6% itself, without
   `calculate` and without a `[C#]`. Citation validation must detect a numerical claim that
   carries no `[S#]` or `[C#]` reference; checking only the references that are present is not
   enough.
2. **Tool coverage in the planner prompt.** Given only tool names, the planner planned a filing
   search for Microsoft's gross margin and set `needs_web` to false. The planning prompt must say
   what each tool can and cannot cover: `document_qa` searches Apple's filing only, `web_search`
   handles everything outside it, such as other companies and current figures.
