"""Optional tracing of each question in Langfuse.

Tracing is on when LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY are set. Each question is one
trace:

    ask | chat (agent)        input: the question; output: status, answer, warnings
      LangGraph               the graph run, through LangChain's callback handler:
        plan, agent           model calls as generations, with tokens and latency
        tools                 each tool call with its arguments and result
        validate, finalize

The questions of one `chat` session share a Langfuse session, so they show as one conversation.
Each trace is tagged with the command and `status:<status>`. Tracing never changes an answer:
without keys nothing is set up, and a Langfuse failure is logged and ignored.
"""

import logging
from collections.abc import Generator, Mapping, Sequence
from contextlib import AbstractContextManager, contextmanager
from typing import Any, Protocol

from langchain_core.callbacks import BaseCallbackHandler
from langfuse import Langfuse, propagate_attributes
from langfuse.langchain import CallbackHandler

from fin_assist.agent.state import Status
from fin_assist.config import Settings, secret

log = logging.getLogger(__name__)


class TurnTrace(Protocol):
    """The trace of one question, while it runs."""

    @property
    def callbacks(self) -> Sequence[BaseCallbackHandler]:
        """Handlers to pass to the graph run, so its steps are recorded in this trace."""
        ...

    @property
    def url(self) -> str | None: ...

    def finish(self, status: Status, answer: str | None, warnings: Sequence[str]) -> None:
        """Record how the question ended."""
        ...


class Tracer(Protocol):
    def turn(self, question: str, session_id: str) -> AbstractContextManager[TurnTrace]: ...

    def flush(self) -> None:
        """Send what is buffered; called when the session ends."""
        ...


class _Untraced:
    callbacks: Sequence[BaseCallbackHandler] = ()
    url: str | None = None

    def finish(self, status: Status, answer: str | None, warnings: Sequence[str]) -> None:
        pass


class NoTracer:
    """The tracer when Langfuse is not configured: records nothing."""

    @contextmanager
    def turn(self, question: str, session_id: str) -> Generator[TurnTrace]:
        yield _Untraced()

    def flush(self) -> None:
        pass


class _LangfuseTurn:
    def __init__(self, span: Any, handler: BaseCallbackHandler, url: str | None) -> None:
        self._span = span
        self.callbacks: Sequence[BaseCallbackHandler] = (handler,)
        self.url = url

    def finish(self, status: Status, answer: str | None, warnings: Sequence[str]) -> None:
        with propagate_attributes(tags=[f"status:{status}"]):
            self._span.update(
                output={"status": status, "answer": answer, "warnings": list(warnings)},
                level="ERROR" if status == "failed" else "DEFAULT",
                status_message="; ".join(warnings)[:500] or None,
            )


class LangfuseTracer:
    """One Langfuse trace per question, with the graph's steps nested under it."""

    def __init__(
        self, client: Langfuse, public_key: str, *, name: str, metadata: Mapping[str, str]
    ) -> None:
        self._client = client
        self._name = name
        self._metadata = dict(metadata)
        self._handler = CallbackHandler(public_key=public_key)

    @contextmanager
    def turn(self, question: str, session_id: str) -> Generator[TurnTrace]:
        with (
            self._client.start_as_current_observation(
                name=self._name, as_type="agent", input=question, metadata=self._metadata
            ) as span,
            propagate_attributes(
                session_id=session_id,
                trace_name=self._name,
                tags=["fin-assist", self._name],
                metadata=self._metadata,
            ),
        ):
            yield _LangfuseTurn(span, self._handler, self._url())

    def flush(self) -> None:
        try:
            self._client.flush()
        except Exception as error:  # tracing must not fail the command
            log.warning("Langfuse: could not send the traces: %s", error)

    def _url(self) -> str | None:
        try:
            return self._client.get_trace_url()
        except Exception as error:  # the URL needs one API call; without it, no link
            log.warning("Langfuse: no trace link: %s", error)
            return None


def make_tracer(settings: Settings, *, name: str, metadata: Mapping[str, str]) -> Tracer:
    """A Langfuse tracer if both keys are set, otherwise one that records nothing."""
    public_key = settings.langfuse_public_key
    secret_key = secret(settings.langfuse_secret_key)
    if public_key is None or secret_key is None:
        return NoTracer()
    client = Langfuse(
        public_key=public_key, secret_key=secret_key, base_url=settings.langfuse_base_url
    )
    log.info("Langfuse tracing on: %s", settings.langfuse_base_url)
    return LangfuseTracer(client, public_key, name=name, metadata=metadata)
