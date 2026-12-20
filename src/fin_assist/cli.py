"""Command line entry point: `fin-assist` or `python src/main.py`."""

import argparse
import sys
from pathlib import Path

from fin_assist import __version__
from fin_assist.config import get_settings
from fin_assist.doctor import format_report, run_checks


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fin-assist",
        description="Answer questions about Apple's 10-K filing, with web search when needed.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("doctor", help="check the model, the database and the search key")
    parse = commands.add_parser("parse", help="parse a 10-K and write its chunks as JSON lines")
    parse.add_argument("filing", type=Path, help="the filing's HTML file")
    parse.add_argument("--out", type=Path, help="write the chunks to this .jsonl file")
    parse.add_argument("--tables", type=Path, help="write the tables to this .jsonl file")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "doctor":
        results = run_checks(get_settings())
        print(format_report(results))
        return 0 if all(result.ok for result in results) else 1
    if args.command == "parse":
        return _parse(args.filing, args.out, args.tables)
    build_parser().print_help()
    return 0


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


if __name__ == "__main__":
    sys.exit(main())
