"""What the model sees of the conversation: whole turns, earlier ones in short."""

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, ToolMessage

from fin_assist.agent.history import FEEDBACK, final_answer, model_messages, split_turns

from ...chat_fakes import asks, call


def turn(question: str, answer: str | None) -> list[AnyMessage]:
    lookup = call("document_qa", query=question)
    messages: list[AnyMessage] = [
        HumanMessage(question),
        asks(lookup),
        ToolMessage("[S1] result", tool_call_id=lookup["id"] or ""),
    ]
    if answer is not None:
        messages.append(AIMessage(answer))
    return messages


def test_a_turn_starts_at_each_question_and_keeps_its_feedback() -> None:
    feedback = HumanMessage("fix the citations", name=FEEDBACK)
    messages = [*turn("q1", "a1"), feedback, AIMessage("a1 fixed"), *turn("q2", "a2")]
    turns = split_turns(messages)
    assert [t[0].text for t in turns] == ["q1", "q2"]
    assert feedback in turns[0]
    assert final_answer(turns[0]) == "a1 fixed"


def test_earlier_turns_are_kept_as_question_and_final_answer() -> None:
    messages = [*turn("q1", "a1"), *turn("q2", None), *turn("q3", "a3"), HumanMessage("q4")]
    sent = model_messages(messages, max_turns=5)
    assert [(type(m).__name__, m.text) for m in sent] == [
        ("HumanMessage", "q1"),
        ("AIMessage", "a1"),  # q2 ended without an answer and is left out
        ("HumanMessage", "q3"),
        ("AIMessage", "a3"),
        ("HumanMessage", "q4"),
    ]


def test_only_the_last_turns_are_kept_and_the_current_turn_is_whole() -> None:
    current = turn("q4", None)
    messages = [*turn("q1", "a1"), *turn("q2", "a2"), *turn("q3", "a3"), *current]
    sent = model_messages(messages, max_turns=2)
    assert [m.text for m in sent[:4]] == ["q2", "a2", "q3", "a3"]
    assert sent[4:] == current  # tool calls and results of the current turn included
    assert model_messages(messages, max_turns=0) == current


def test_a_turn_that_ended_on_a_tool_call_has_no_final_answer() -> None:
    assert final_answer([HumanMessage("q"), asks(call("web_search", query="x"))]) is None
