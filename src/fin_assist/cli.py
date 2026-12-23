"""Command line entry point: `fin-assist` or `python src/main.py`."""

import argparse
import logging
import os
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any, TextIO

from pydantic import ValidationError

from fin_assist import __version__
from fin_assist.config import Settings, get_settings
from fin_assist.doctor import format_report, passed, run_checks

if TYPE_CHECKING:
    from fin_assist.evals.answers import Candidate
    from fin_assist.evals.judge import Judge


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fin-assist",
        description="Answer questions about Apple's 10-K filing, with web search when needed.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    # The agent options are accepted before the command too, so `main.py -v` starts a chat
    # with logging; for `ask` and `chat` they may also follow the command.
    _agent_options(parser, top=True)
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("doctor", help="check the model, the database and the search key")
    parse = commands.add_parser("parse", help="parse a 10-K and write its chunks as JSON lines")
    parse.add_argument("filing", type=Path, help="the filing's HTML file")
    parse.add_argument("--out", type=Path, help="write the chunks to this .jsonl file")
    parse.add_argument("--tables", type=Path, help="write the tables to this .jsonl file")
    index = commands.add_parser("index", help="parse a 10-K, embed it and store it for search")
    index.add_argument("filing", type=Path, help="the filing's HTML file")
    find = commands.add_parser("search", help="show the indexed chunks that best match a question")
    find.add_argument("question")
    find.add_argument("--section", action="append", default=[], help="a section id; repeatable")
    find.add_argument("--kind", choices=["text", "table"])
    find.add_argument("--mode", choices=["hybrid", "fts", "vector"], default="hybrid")
    find.add_argument("--top-k", type=int, help="number of hits (default RETRIEVAL_TOP_K)")
    find.add_argument("--no-expand", action="store_true", help="do not follow cross-references")
    evaluate = commands.add_parser(
        "eval-retrieval", help="measure search on the indexed filing against a question set"
    )
    evaluate.add_argument(
        "--questions", type=Path, default=Path("tests/eval/retrieval_questions.toml")
    )
    evaluate.add_argument("--report", type=Path, help="also write the Markdown report here")
    answers = commands.add_parser(
        "eval-answers",
        help="run the agent on questions with known answers, per model; calls the models",
    )
    answers.add_argument("--questions", type=Path, default=Path("tests/eval/answer_questions.toml"))
    answers.add_argument("--models", type=Path, default=Path("tests/eval/models.toml"))
    answers.add_argument(
        "--model", action="append", default=[], help="a model name from --models; repeatable"
    )
    answers.add_argument("--all", action="store_true", help="run every model in --models")
    answers.add_argument(
        "--question", action="append", default=[], help="only this question id; repeatable"
    )
    answers.add_argument(
        "--examples", action="store_true", help="only the example questions (the golden set)"
    )
    answers.add_argument(
        "--require-pass",
        action="store_true",
        help="exit with 1 if an answer of this run fails a check",
    )
    answers.add_argument(
        "--judge",
        metavar="MODEL",
        action="append",
        default=[],
        help="also judge each answer with this model from --models (faithful, complete); "
        "repeat it for a second judge; writes a sheet to label by hand in .eval/judge/RESULTS/",
    )
    answers.add_argument("--repeats", type=int, default=1, help="answers per question")
    answers.add_argument(
        "--pause", type=float, default=0, help="seconds between questions, for a low quota"
    )
    answers.add_argument(
        "--results", type=Path, default=Path("docs/research/model-eval"), help="one JSON per model"
    )
    answers.add_argument(
        "--report", type=Path, help="write the Markdown report here (default RESULTS/report.md)"
    )
    ask = commands.add_parser("ask", help="answer one question, with checked citations")
    ask.add_argument("question")
    _agent_options(ask)
    chat = commands.add_parser("chat", help="ask questions in an interactive session")
    _agent_options(chat)
    return parser


def _agent_options(parser: argparse.ArgumentParser, *, top: bool = False) -> None:
    # A subcommand's default would overwrite the value given before the command; there the
    # options have no default, and the top-level parser's stand.
    def default(value: object) -> object:
        return value if top else argparse.SUPPRESS

    planning = parser.add_mutually_exclusive_group()
    planning.add_argument(
        "--plan", dest="planning", action="store_true", default=default(None), help="plan first"
    )
    planning.add_argument(
        "--no-plan",
        dest="planning",
        action="store_false",
        default=default(None),
        help="skip the planning step",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        default=default(False),
        help="do not show the steps as they run",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        default=default(False),
        help="log tool calls and their results to stderr",
    )


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        # `fin-assist` alone starts an interactive session, with the options given.
        args.command = "chat"
    _configure_logging(verbose=args.verbose)
    try:
        settings = get_settings()
    except ValidationError as error:
        print(
            f"invalid settings (.env or environment):\n{_settings_problems(error)}", file=sys.stderr
        )
        return 2
    if args.command in ("ask", "chat"):
        return _agent(args, settings)
    if args.command == "doctor":
        results = run_checks(settings)
        print(format_report(results))
        return 0 if passed(results) else 1
    if args.command == "parse":
        return _parse(args.filing, args.out, args.tables)
    if args.command == "index":
        return _index(args.filing)
    if args.command == "search":
        return _search(args)
    if args.command == "eval-answers":
        return _eval_answers(args, settings)
    return _eval_retrieval(args.questions, args.report)


_LOG_COLOURS: Mapping[int, str] = {
    logging.INFO: "\033[2m",  # dim
    logging.WARNING: "\033[33m",  # yellow
    logging.ERROR: "\033[31m",  # red
}


class LogFormatter(logging.Formatter):
    """Log lines with time and level; on a terminal: info dim, warnings yellow, errors red."""

    def __init__(self, *, colour: bool) -> None:
        super().__init__("%(asctime)s %(levelname)s %(name)s: %(message)s")
        self.colour = colour

    def format(self, record: logging.LogRecord) -> str:
        text = super().format(record)
        if not self.colour:
            return text
        code = _LOG_COLOURS.get(min(record.levelno, logging.ERROR))
        return f"{code}{text}\033[0m" if code else text


def use_colour(stream: TextIO) -> bool:
    """Colour only on a terminal, and never with NO_COLOR set (https://no-color.org)."""
    return stream.isatty() and not os.environ.get("NO_COLOR")


def _configure_logging(*, verbose: bool) -> None:
    """Warnings and errors go to stderr; `--verbose` adds this application's info messages.

    Libraries stay at warning level, so `--verbose` shows the agent's own steps (each model and
    tool call, the citation check, the turn's tokens), not HTTP traffic.
    """
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(LogFormatter(colour=use_colour(sys.stderr)))
    logging.basicConfig(level=logging.WARNING, handlers=[handler])
    logging.getLogger("fin_assist").setLevel(logging.INFO if verbose else logging.WARNING)


def _parse(filing: Path, out: Path | None, tables: Path | None) -> int:
    # Imported here: parsing pulls in the parser library, which `doctor` does not need.
    from fin_assist.ingest.export import summary, write_chunks, write_tables
    from fin_assist.ingest.pipeline import ingest

    if not filing.is_file():
        print(f"no such file: {filing}", file=sys.stderr)
        return 2
    parsed = ingest(filing)
    print(summary(parsed))
    if out is not None:
        write_chunks(parsed, out)
        print(f"chunks written to {out}")
    if tables is not None:
        write_tables(parsed, tables)
        print(f"tables written to {tables}")
    return 0


def _index(filing: Path) -> int:
    import time

    import psycopg

    from fin_assist.embedding import load_embedder
    from fin_assist.errors import FinAssistError
    from fin_assist.indexing import index_filing

    if not filing.is_file():
        print(f"no such file: {filing}", file=sys.stderr)
        return 2
    settings = get_settings()
    started = time.monotonic()
    try:
        embedder = load_embedder(
            settings.embedding_cache_dir, query_instruction=settings.embedding_query_instruction
        )
        with psycopg.connect(settings.database_url, autocommit=True) as connection:
            result = index_filing(filing, connection, embedder)
    except psycopg.OperationalError as error:
        first_line = str(error).strip().splitlines()[0] if str(error).strip() else "no answer"
        print(
            f"database: {first_line} (check DATABASE_URL; run docker compose up -d)",
            file=sys.stderr,
        )
        return 1
    except FinAssistError as error:
        print(error, file=sys.stderr)
        return 1
    parsed = result.filing
    print(
        f"indexed {parsed.source_name} as filing {result.filing_id}: {len(parsed.chunks)} chunks "
        f"({sum(c.kind == 'table' for c in parsed.chunks)} tables), {len(parsed.facts)} XBRL "
        f"facts, model {embedder.model}, {time.monotonic() - started:.0f} s"
    )
    if result.over_limit:
        print(f"{len(result.over_limit)} inputs longer than the model's window (see diagnostics):")
        for chunk_id, count in result.over_limit.items():
            print(f"  - {chunk_id}: {count} tokens")
    return 0


def _search(args: argparse.Namespace) -> int:
    import psycopg

    from fin_assist.embedding import load_embedder
    from fin_assist.errors import FinAssistError
    from fin_assist.retrieval.retrieve import retrieve
    from fin_assist.retrieval.search import Filters, SearchSettings

    settings = get_settings()
    search_settings = SearchSettings(
        top_k=args.top_k or settings.retrieval_top_k,
        candidates=settings.retrieval_candidates,
        rrf_k=settings.rrf_k,
    )
    try:
        embedder = load_embedder(
            settings.embedding_cache_dir, query_instruction=settings.embedding_query_instruction
        )
        with psycopg.connect(settings.database_url, autocommit=True) as connection:
            hits = retrieve(
                connection,
                embedder,
                args.question,
                filters=Filters(section_ids=tuple(args.section), kind=args.kind),
                settings=search_settings,
                mode=args.mode,
                expand_references=not args.no_expand,
            )
    except psycopg.OperationalError as error:
        first_line = str(error).strip().splitlines()[0] if str(error).strip() else "no answer"
        print(f"database: {first_line} (check DATABASE_URL)", file=sys.stderr)
        return 1
    except FinAssistError as error:
        print(error, file=sys.stderr)
        return 1
    for position, hit in enumerate(hits, start=1):
        pages = f"p. {hit.pages.start}" if hit.pages.start is not None else "no page"
        if hit.pages.end not in (None, hit.pages.start):
            pages += f"-{hit.pages.end}"
        ranks = f"fts {hit.fts_rank or '-'}, vector {hit.vector_rank or '-'}, score {hit.score:.4f}"
        print(f"{position}. {hit.chunk_id} [{hit.kind}] {pages}  ({ranks})")
        print(f"   {' > '.join(hit.section_path)}")
        for via in hit.via:
            print(f"   via {via.reference} in {via.chunk}")
        snippet = " ".join(hit.text.split())
        print(f"   {snippet[:200]}{'...' if len(snippet) > 200 else ''}")
    return 0


def _eval_retrieval(questions_file: Path, report_file: Path | None) -> int:
    import psycopg

    from fin_assist.embedding import load_embedder
    from fin_assist.errors import FinAssistError
    from fin_assist.evals.retrieval import load_questions, report, run

    if not questions_file.is_file():
        print(f"no such file: {questions_file}", file=sys.stderr)
        return 2
    settings = get_settings()
    questions = load_questions(questions_file)
    try:
        embedders = {
            flag: load_embedder(settings.embedding_cache_dir, query_instruction=flag)
            for flag in (True, False)
        }
        with psycopg.connect(settings.database_url, autocommit=True) as connection:
            results = run(connection, embedders, questions)
    except psycopg.OperationalError as error:
        first_line = str(error).strip().splitlines()[0] if str(error).strip() else "no answer"
        print(f"database: {first_line} (check DATABASE_URL)", file=sys.stderr)
        return 1
    except FinAssistError as error:
        print(error, file=sys.stderr)
        return 1
    targets = sum(len(q.targets) for q in questions)
    text = report(results, header=f"{len(questions)} questions, {targets} targets.\n")
    print(text)
    if report_file is not None:
        report_file.write_text(text, encoding="utf-8")
        print(f"report written to {report_file}")
    return 0


def _judge(settings: Settings, candidate: "Candidate") -> "Judge":
    """The model judge, on the candidate's provider and model."""
    from fin_assist.evals.judge import Judge
    from fin_assist.llm import make_chat_model

    judge_settings = settings.model_copy(
        update={
            "llm_provider": candidate.provider,
            "llm_model": candidate.model,
            "llm_temperature": candidate.temperature,
        }
    )
    return Judge(make_chat_model(judge_settings), candidate.cost)


def _eval_answers(args: argparse.Namespace, settings: Settings) -> int:
    """Answer the question set with each chosen model, save the runs, rebuild the report.

    With no model chosen, only the report is rebuilt from the saved runs.
    """
    import json
    import tomllib
    from datetime import date

    import psycopg

    from fin_assist.agent.runtime import open_session
    from fin_assist.errors import FinAssistError
    from fin_assist.evals import answers

    questions = answers.load_questions(args.questions)
    if args.question:
        unknown = sorted(set(args.question) - {q.id for q in questions})
        if unknown:
            print(f"unknown question ids: {unknown}", file=sys.stderr)
            return 2
        questions = [q for q in questions if q.id in args.question]
    if args.examples:
        questions = [q for q in questions if q.example is not None]
    candidates = answers.load_candidates(args.models)
    names = [c.name for c in candidates] if args.all else args.model
    unknown = sorted(set(names) - {c.name for c in candidates})
    if unknown:
        print(f"unknown model names: {unknown}", file=sys.stderr)
        return 2
    judge_candidates = [c for name in args.judge for c in candidates if c.name == name]
    unknown_judges = sorted(set(args.judge) - {c.name for c in judge_candidates})
    if unknown_judges:
        print(f"unknown judge models: {unknown_judges}", file=sys.stderr)
        return 2
    status = 0
    for candidate in (c for c in candidates if c.name in names):
        print(f"== {candidate.label} ({candidate.provider}: {candidate.model})", file=sys.stderr)
        model_settings = settings.model_copy(
            update={
                "llm_provider": candidate.provider,
                "llm_model": candidate.model,
                "llm_temperature": candidate.temperature,
            }
        )

        def show(run: answers.Run) -> None:
            failed = [name for name, ok in run.checks.items() if not ok]
            print(
                f"   {run.question}: {'pass' if run.passed else 'FAIL ' + ', '.join(failed)}"
                f" ({run.status}, ${run.cost:.4f}, {run.seconds:.0f} s)",
                file=sys.stderr,
            )

        try:
            with open_session(
                model_settings, planning=candidate.planning, command="eval-answers"
            ) as session:
                judges = {c.name: _judge(settings, c) for c in judge_candidates}
                runs = answers.run(
                    lambda: answers.new_thread(session),
                    questions,
                    candidate,
                    repeats=args.repeats,
                    pause=args.pause,
                    on_run=show,
                    judges=judges,
                )
                for judge_candidate in judge_candidates:
                    judge = judges[judge_candidate.name]
                    name = f"{candidate.name}.by-{judge_candidate.name}.md"
                    sheet = Path(".eval/judge") / args.results.name / name
                    sheet.parent.mkdir(parents=True, exist_ok=True)
                    title = f"# {candidate.label} judged by {judge_candidate.label}\n\n"
                    sheet.write_text(title + "\n".join(judge.sheet), encoding="utf-8")
                    records = "".join(
                        json.dumps(r, ensure_ascii=False) + "\n" for r in judge.records
                    )
                    sheet.with_suffix(".jsonl").write_text(records, encoding="utf-8")
                    print(f"   judge sheet: {sheet} (evidence: .jsonl)", file=sys.stderr)
        except (FinAssistError, psycopg.OperationalError) as error:
            print(f"   cannot start: {error}", file=sys.stderr)
            status = 1
            continue
        answers.save(
            args.results / f"{candidate.name}.json", candidate, runs, date=date.today().isoformat()
        )
        if args.require_pass and not all(r.passed for r in runs):
            status = 1
    found = answers.summaries(candidates, args.results)
    if not found:
        print(f"no saved runs in {args.results}", file=sys.stderr)
        return status or 1
    prices = tomllib.loads(args.models.read_text(encoding="utf-8")).get("prices", "")
    dates = sorted({s.date for s in found})
    asked = {r.question for s in found for r in s.runs}
    header = (
        f"Runs of {dates[0]}{f' to {dates[-1]}' if len(dates) > 1 else ''}; "
        f"{sum(q.id in asked for q in questions)} questions. Prices: {prices}\n"
    )
    text = answers.report(found, questions, header=header)
    report_file = args.report or args.results / "report.md"
    report_file.write_text(text, encoding="utf-8")
    print(text)
    print(f"report written to {report_file}", file=sys.stderr)
    return status


def _settings_problems(error: ValidationError) -> str:
    lines: list[str] = []
    for problem in error.errors():
        name = "_".join(str(part) for part in problem["loc"]).upper() or "settings"
        lines.append(f"  {name}: {problem['msg']}")
    return "\n".join(lines)


def _agent(args: argparse.Namespace, settings: Settings) -> int:
    import psycopg

    from fin_assist.agent.report import format_result
    from fin_assist.agent.runtime import open_session
    from fin_assist.errors import FinAssistError

    progress = None if args.quiet else _show_progress
    try:
        with open_session(settings, planning=args.planning, command=args.command) as session:
            if args.command == "ask":
                try:
                    result = session.ask(args.question, progress)
                except KeyboardInterrupt:
                    print("\nstopped", file=sys.stderr)
                    return 130
                print(format_result(result))
                _show_trace(result.trace_url)
                return 0 if result.answer else 1
            print(
                "Ask about Apple's 10-K for fiscal 2026. Ctrl+C stops a question; "
                "an empty line, `exit` or Ctrl+D ends the session."
            )
            while True:
                try:
                    question = input("\n> ").strip()
                except (EOFError, KeyboardInterrupt):
                    print()
                    return 0
                if question.lower() in ("", "exit", "quit"):
                    return 0
                try:
                    result = session.ask(question, progress)
                except KeyboardInterrupt:
                    print(
                        "\nstopped; this question is left out of the conversation", file=sys.stderr
                    )
                    continue
                print("\n" + format_result(result))
                _show_trace(result.trace_url)
    except psycopg.OperationalError as error:
        first_line = str(error).strip().splitlines()[0] if str(error).strip() else "no answer"
        print(
            f"database: {first_line} (check DATABASE_URL; run docker compose up -d)",
            file=sys.stderr,
        )
        return 1
    except FinAssistError as error:
        print(error, file=sys.stderr)
        return 1


def _show_trace(url: str | None) -> None:
    if url is not None:
        print(f"trace: {url}", file=sys.stderr)


def _show_progress(node: str, update: Any) -> None:
    """One line per step, on stderr, so the answer on stdout stays clean."""
    from fin_assist.agent.graph import describe_plan
    from fin_assist.agent.state import Issue

    if not isinstance(update, dict):
        return
    values: dict[str, Any] = update  # pyright: ignore[reportUnknownVariableType]
    if node == "guard" and values.get("scope") is not None:
        print(f"scope: {values['scope']}", file=sys.stderr)
    elif node == "plan" and values.get("plan") is not None:
        steps = describe_plan(values["plan"]) or "(no tool needed)"
        print("plan:\n" + "\n".join(f"  {line}" for line in steps.splitlines()), file=sys.stderr)
    elif node == "agent":
        for message in values.get("messages", []):
            for call in getattr(message, "tool_calls", []):
                arguments = ", ".join(f"{k}={v!r}" for k, v in call["args"].items())
                print(f"-> {call['name']}({arguments})", file=sys.stderr)
    elif node == "validate":
        issues: list[Issue] = values.get("issues") or []
        if not issues:
            print("citation check: passed", file=sys.stderr)
            return
        again = "sent back for correction" if "messages" in values else "no more corrections"
        print(f"citation check: {len(issues)} problem(s), {again}", file=sys.stderr)
        for issue in issues:
            text = issue.message if len(issue.message) <= 200 else issue.message[:197] + "..."
            print(f"  - {text}", file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
