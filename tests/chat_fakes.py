"""A scripted chat model for tests: no provider is called.

The model answers each call with the next item of its script, so a test states exactly what
the model "decides". The scope check, the planner and the agent share one script, in the order
the graph calls them.
"""

import itertools
from collections.abc import Callable, Sequence
from typing import Any

import botocore.exceptions
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolCall
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool
from pydantic import ConfigDict, Field

_ids = itertools.count(1)


class ScriptedChatModel(BaseChatModel):
    """Answers call n with script[n]; an exception in the script is raised instead."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    # Any, so that pydantic keeps exceptions as they are instead of validating them as messages.
    script: list[Any] = Field(default_factory=list[Any])
    calls: list[list[BaseMessage]] = Field(default_factory=list[list[BaseMessage]])
    bindings: list[list[str]] = Field(default_factory=list[list[str]])
    structured_method: str | None = None

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.calls.append(list(messages))
        if not self.script:
            raise AssertionError("the model was called more often than scripted")
        item = self.script.pop(0)
        if isinstance(item, BaseException):
            raise item
        return ChatResult(generations=[ChatGeneration(message=item)])

    def bind_tools(
        self, tools: Sequence[dict[str, Any] | type | Callable[..., Any] | BaseTool], **kwargs: Any
    ) -> Runnable[Any, AIMessage]:
        self.bindings.append([getattr(t, "name", getattr(t, "__name__", "?")) for t in tools])
        return self  # pyright: ignore[reportReturnType]

    def with_structured_output(  # pyright: ignore[reportIncompatibleMethodOverride]
        self, schema: Any, *, method: str | None = None, include_raw: bool = False, **kwargs: Any
    ) -> Runnable[Any, Any]:
        self.structured_method = method
        return super().with_structured_output(schema, include_raw=include_raw)


def call(name: str, **args: Any) -> ToolCall:
    return ToolCall(name=name, args=args, id=f"call-{next(_ids)}", type="tool_call")


def asks(*calls: ToolCall, text: str = "") -> AIMessage:
    """A model turn that asks for tools."""
    return AIMessage(content=text, tool_calls=list(calls))


def says(text: str) -> AIMessage:
    """A model turn that answers."""
    return AIMessage(content=text)


def plan(*steps: tuple[str, str]) -> AIMessage:
    """The planner's reply: a call of the Plan schema, as function-calling output arrives."""
    return asks(call("Plan", steps=[{"tool": tool, "goal": goal} for tool, goal in steps]))


def scope(kind: str) -> AIMessage:
    """The scope check's reply: in_scope, conversation or out_of_scope."""
    return asks(call("ScopeCheck", scope=kind))


def client_error(code: str, status: int, message: str = "refused") -> Exception:
    return botocore.exceptions.ClientError(
        {
            "Error": {"Code": code, "Message": message},
            "ResponseMetadata": {
                "HTTPStatusCode": status,
                "RequestId": "test",
                "HostId": "test",
                "HTTPHeaders": {},
                "RetryAttempts": 0,
            },
        },
        "Converse",
    )
