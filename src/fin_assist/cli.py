"""Command line entry point: `fin-assist` or `python src/main.py`."""

import argparse
import sys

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
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "doctor":
        results = run_checks(get_settings())
        print(format_report(results))
        return 0 if all(result.ok for result in results) else 1
    build_parser().print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
