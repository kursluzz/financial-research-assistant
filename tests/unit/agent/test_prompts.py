import pytest

from fin_assist.agent.prompts import load


def test_placeholders_are_filled() -> None:
    text = load("budget", rounds=6)
    assert "All 6 tool rounds" in text
    assert "{{" not in text


def test_a_missing_value_is_an_error() -> None:
    with pytest.raises(KeyError, match="rounds"):
        load("budget")


def test_the_prompts_say_what_each_tool_cannot_do() -> None:
    tools = load("tools")
    assert "nothing about other companies" in tools
    assert "quote:S7/68.8%" in tools
    planner = load("planner", tools=tools, max_steps=5, today="December 22, 2026")
    assert "Never plan a filing search for another company" in planner
    system = load("system", tools=tools, today="December 22, 2026")
    for rule in ("[S1]", "[C1]", "Never invent an id", "does not rank them", "unverified"):
        assert rule in system


def test_the_agent_keeps_to_its_scope_and_gives_no_advice() -> None:
    system = load("system", tools=load("tools"), today="December 22, 2026")
    assert "Decline anything else" in system
    assert "Do not give personal investment advice" in system
    guard = load("guard", today="December 22, 2026")
    for kind in ("in_scope", "conversation", "out_of_scope"):
        assert f"- {kind}:" in guard
