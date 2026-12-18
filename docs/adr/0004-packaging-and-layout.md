# 0004. One installable package; `python src/main.py` kept; uv for development, pip supported

Status: Accepted

## Context

The project should run with `pip install -r requirements.txt` and `python src/main.py`, with the
agent, tools and utilities under `src/` (`agent.py`, `tools/`, `utils/`). Development uses uv.

## Decision

- The code is one package, `fin_assist`, under `src/fin_assist/` (`agent.py`, `tools/`, `utils/`
  live there). It installs a `fin-assist` command.
- `src/main.py` stays as a thin entry point. Running it puts `src/` on the import path, so it
  works from a clone without installing the package.
- `uv.lock` is the source of truth. `requirements.txt` and `requirements-dev.txt` are exported
  from it, and CI fails if they drift. CI also installs with plain pip on the runner's Python.
- Python 3.11 or newer; see [0005](0005-python-version-support.md).

## Consequences

- `pip install -r requirements.txt && python src/main.py` and `uv run fin-assist` run the same code.
- Imports are absolute (`from fin_assist.tools import ...`), which avoids clashes with other
  top-level modules named `agent` or `utils`.

## Alternatives

- **Flat `src/agent.py` imported as top-level modules**: matches the suggested tree literally, but
  it cannot be installed as a command and its module names are too generic.
