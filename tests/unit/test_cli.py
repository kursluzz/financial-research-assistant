"""The agent commands of the CLI, with the session replaced by a stand-in."""

import io
import logging
from collections.abc import Generator, Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from fin_assist import cli
from fin_assist.agent import runtime
from fin_assist.agent.session import TurnResult
from fin_assist.config import Settings
from fin_assist.evals import answers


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


@pytest.mark.parametrize(
    "argv",
    [
        ["-v", "--no-plan", "ask", "anything"],
        ["ask", "anything", "-v", "--no-plan"],
        ["-v", "--no-plan"],  # no command: the session starts with the options given
    ],
)
def test_the_agent_options_work_before_or_after_the_command(
    stand_in: StandInSession, monkeypatch: pytest.MonkeyPatch, argv: list[str]
) -> None:
    monkeypatch.setattr("builtins.input", lambda prompt="": "")
    logger = logging.getLogger("fin_assist")
    try:
        assert cli.main(argv) == 0
        assert logger.level == logging.INFO
        assert stand_in.planning == [False]
    finally:
        logger.setLevel(logging.NOTSET)


def test_options_after_the_command_win_over_those_before_it(stand_in: StandInSession) -> None:
    assert cli.main(["--no-plan", "ask", "anything", "--plan"]) == 0
    assert stand_in.planning == [True]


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


def test_eval_answers_runs_the_chosen_model_and_writes_the_report(
    monkeypatch: pytest.MonkeyPatch, clean_env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    questions = tmp_path / "questions.toml"
    questions.write_text('[[question]]\nid = "rnd"\nquestion = "What was R&D?"\n')
    models = tmp_path / "models.toml"
    models.write_text(
        'prices = "test prices."\n'
        '[[model]]\nname = "cheap"\nlabel = "Cheap"\nprovider = "anthropic"\n'
        'model = "cheap-1"\ninput_price = 1.0\noutput_price = 2.0\ntemperature = "default"\n'
        '[[model]]\nname = "other"\nlabel = "Other"\nprovider = "bedrock"\n'
        'model = "other-1"\ninput_price = 1.0\noutput_price = 2.0\nplanning = false\n'
    )
    opened: list[tuple[str, str, object, object]] = []

    class EvalSession:
        def ask(self, question: str, on_update: object = None, **kwargs: object) -> TurnResult:
            return TurnResult("answered", "R&D was $45,765 million [S1].")

    @contextmanager
    def open_session(settings: Settings, **kwargs: object) -> Generator[EvalSession]:
        opened.append(
            (settings.llm_provider, settings.model, settings.llm_temperature, kwargs["planning"])
        )
        yield EvalSession()

    monkeypatch.setattr(runtime, "open_session", open_session)

    def same_session(session: object) -> object:
        return session

    monkeypatch.setattr(answers, "new_thread", same_session)
    monkeypatch.setattr(cli, "get_settings", lambda: Settings(_env_file=None))  # pyright: ignore[reportCallIssue]
    results = tmp_path / "results"
    args = ["eval-answers", "--questions", str(questions), "--models", str(models)]
    assert cli.main([*args, "--model", "cheap", "--results", str(results)]) == 0
    assert opened == [("anthropic", "cheap-1", "default", None)]
    assert (results / "cheap.json").is_file()
    assert not (results / "other.json").exists()
    report = (results / "report.md").read_text()
    assert "test prices." in report
    assert "| Cheap | anthropic | 1 / 2 | 1/1 | 100% |" in report
    # Without a model, only the report is rebuilt; an unknown model is refused.
    assert cli.main([*args, "--results", str(results)]) == 0
    assert len(opened) == 1
    assert cli.main([*args, "--model", "nope", "--results", str(results)]) == 2
    assert cli.main([*args, "--model", "other", "--results", str(results)]) == 0
    assert opened[-1] == ("bedrock", "other-1", None, False)


def test_eval_answers_runs_only_the_examples_and_can_require_every_check_to_pass(
    monkeypatch: pytest.MonkeyPatch, clean_env: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    questions = tmp_path / "questions.toml"
    questions.write_text(
        '[[question]]\nid = "one"\nexample = 1\nquestion = "First?"\nfigures = ["45,765"]\n'
        '[[question]]\nid = "other"\nquestion = "Other?"\n'
    )
    models = tmp_path / "models.toml"
    models.write_text(
        '[[model]]\nname = "cheap"\nlabel = "Cheap"\nprovider = "anthropic"\n'
        'model = "cheap-1"\ninput_price = 1.0\noutput_price = 2.0\n'
    )
    asked: list[str] = []
    reply = ["R&D was $45,765 million."]

    class EvalSession:
        def ask(self, question: str, on_update: object = None, **kwargs: object) -> TurnResult:
            asked.append(question)
            return TurnResult("answered", reply[0])

    @contextmanager
    def open_session(settings: Settings, **kwargs: object) -> Generator[EvalSession]:
        yield EvalSession()

    def same_session(session: object) -> object:
        return session

    monkeypatch.setattr(runtime, "open_session", open_session)
    monkeypatch.setattr(answers, "new_thread", same_session)
    monkeypatch.setattr(cli, "get_settings", lambda: Settings(_env_file=None))  # pyright: ignore[reportCallIssue]
    args = ["eval-answers", "--questions", str(questions), "--models", str(models)]
    args += ["--model", "cheap", "--results", str(tmp_path / "results"), "--examples"]
    assert cli.main([*args, "--require-pass"]) == 0
    assert asked == ["First?"]
    reply[0] = "R&D was $45 billion."
    assert cli.main(args) == 0  # a failed check is reported, not an error
    assert cli.main([*args, "--require-pass"]) == 1
    report = (tmp_path / "results" / "report.md").read_text()
    assert "; 1 questions." in report  # those with runs, not the whole file


def _record(level: int) -> logging.LogRecord:
    return logging.LogRecord("fin_assist.x", level, __file__, 1, "something happened", None, None)


def test_log_lines_are_coloured_by_level_on_a_terminal() -> None:
    formatter = cli.LogFormatter(colour=True)
    assert formatter.format(_record(logging.INFO)).startswith("\033[2m")  # dim
    assert formatter.format(_record(logging.WARNING)).startswith("\033[33m")  # yellow
    assert formatter.format(_record(logging.ERROR)).startswith("\033[31m")  # red
    assert formatter.format(_record(logging.INFO)).endswith("\033[0m")
    plain = cli.LogFormatter(colour=False).format(_record(logging.WARNING))
    assert "\033[" not in plain and plain.endswith("WARNING fin_assist.x: something happened")


def test_colour_only_on_a_terminal_and_never_with_no_color(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Terminal(io.StringIO):
        def isatty(self) -> bool:
            return True

    monkeypatch.delenv("NO_COLOR", raising=False)
    assert cli.use_colour(Terminal()) is True
    assert cli.use_colour(io.StringIO()) is False  # a file or a pipe
    monkeypatch.setenv("NO_COLOR", "1")
    assert cli.use_colour(Terminal()) is False
