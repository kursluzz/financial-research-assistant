"""The agent commands of the CLI, with the session replaced by a stand-in."""

import logging
from collections.abc import Generator, Iterator
from contextlib import contextmanager

import pytest

from fin_assist import cli
from fin_assist.agent import runtime
from fin_assist.agent.session import TurnResult
from fin_assist.config import Settings


class StandInSession:
    def __init__(self, interrupt_on: str | None = None) -> None:
        self.questions: list[str] = []
        self.interrupt_on = interrupt_on
        self.planning: list[bool | None] = []  # the planning choice of each opened session

    def ask(self, question: str, on_update: object = None) -> TurnResult:
        self.questions.append(question)
        if question == self.interrupt_on:
            raise KeyboardInterrupt
        return TurnResult("answered", f"answer to {question}")


@pytest.fixture
def stand_in(
    monkeypatch: pytest.MonkeyPatch, clean_env: pytest.MonkeyPatch
) -> Iterator[StandInSession]:
    session = StandInSession(interrupt_on="slow question")

    @contextmanager
    def open_session(
        settings: Settings, *, planning: bool | None = None, command: str = "ask"
    ) -> Generator[StandInSession]:
        session.planning.append(planning)
        yield session

    monkeypatch.setattr(runtime, "open_session", open_session)
    monkeypatch.setattr(cli, "get_settings", lambda: Settings(_env_file=None))  # pyright: ignore[reportCallIssue]
    yield session


def test_ask_prints_the_answer_and_the_status(
    stand_in: StandInSession, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["ask", "What was R&D?", "--no-plan"]) == 0
    out = capsys.readouterr().out
    assert "answer to What was R&D?" in out
    assert "Status: answered" in out
    assert stand_in.planning == [False]


def test_chat_keeps_going_after_ctrl_c_and_ends_on_exit(
    stand_in: StandInSession, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lines = iter(["first question", "slow question", "second question", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(lines))
    assert cli.main(["chat"]) == 0
    out, err = capsys.readouterr()
    assert stand_in.questions == ["first question", "slow question", "second question"]
    assert "answer to first question" in out and "answer to second question" in out
    assert "stopped" in err


def test_chat_ends_on_ctrl_d(stand_in: StandInSession, monkeypatch: pytest.MonkeyPatch) -> None:
    def end_of_input(prompt: str = "") -> str:
        raise EOFError

    monkeypatch.setattr("builtins.input", end_of_input)
    assert cli.main(["chat"]) == 0
    assert stand_in.questions == []


def test_without_a_command_a_chat_starts(
    stand_in: StandInSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    lines = iter(["a question", ""])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(lines))
    assert cli.main([]) == 0
    assert stand_in.questions == ["a question"]


@pytest.mark.parametrize(("flags", "level"), [([], logging.WARNING), (["-v"], logging.INFO)])
def test_verbose_logs_the_application_s_info_messages(
    stand_in: StandInSession, flags: list[str], level: int
) -> None:
    logger = logging.getLogger("fin_assist")
    try:
        assert cli.main(["ask", "anything", *flags]) == 0
        assert logger.level == level
    finally:
        logger.setLevel(logging.NOTSET)


def test_invalid_settings_give_a_short_message(
    clean_env: pytest.MonkeyPatch,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    clean_env.setenv("AGENT_TOOL_ROUNDS", "many")
    monkeypatch.setattr(cli, "get_settings", lambda: Settings(_env_file=None))  # pyright: ignore[reportCallIssue]
    assert cli.main(["ask", "anything"]) == 2
    err = capsys.readouterr().err
    assert "AGENT_TOOL_ROUNDS" in err
    assert "Traceback" not in err
