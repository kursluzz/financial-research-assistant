"""What the model sees of the conversation: earlier turns in short, the current turn in full.

A turn starts with the user's question. The validator's feedback and the note that the tool
budget is used are also human messages, named `FEEDBACK` and `BUDGET`, and belong to the turn.
An earlier turn is kept as its question and its final answer only: its tool calls and results
are left out, as are turns that ended without an answer. The last `max_turns` earlier turns
are kept; the current turn is always kept whole.
"""

from collections.abc import Sequence

from langchain_core.messages import AIMessage, AnyMessage, BaseMessage, HumanMessage

FEEDBACK = "citation_check"
BUDGET = "tool_budget"


def is_question(message: BaseMessage) -> bool:
    return isinstance(message, HumanMessage) and message.name not in (FEEDBACK, BUDGET)


def split_turns(messages: Sequence[AnyMessage]) -> list[list[AnyMessage]]:
    """The messages grouped by turn, oldest first."""
    turns: list[list[AnyMessage]] = []
    for message in messages:
        if is_question(message) or not turns:
            turns.append([])
        turns[-1].append(message)
    return turns


def final_answer(turn: Sequence[AnyMessage]) -> str | None:
    """The last answer of the turn: its last model message without tool calls, if any."""
    for message in reversed(turn):
        if isinstance(message, AIMessage) and not message.tool_calls and message.text.strip():
            return message.text
    return None


def model_messages(messages: Sequence[AnyMessage], max_turns: int) -> list[BaseMessage]:
    """The messages to send to the model for the current (last) turn."""
    turns = split_turns(messages)
    if not turns:
        return []
    earlier = turns[:-1][-max_turns:] if max_turns > 0 else []
    history: list[BaseMessage] = []
    for turn in earlier:
        answer = final_answer(turn)
        if answer is not None:
            history += [HumanMessage(turn[0].text), AIMessage(answer)]
    return history + list(turns[-1])
