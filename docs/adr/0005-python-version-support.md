# 0005. Python 3.11 or newer; CI tests the oldest and the newest

Status: Accepted

## Context

The project must install with plain pip on the user's own Python, so the lowest supported
version decides who can run it without installing another interpreter. Supporting old versions
costs: every one of them is tested, and newer language features are off limits.

- Two runtime dependencies require Python 3.11 or newer: `pydantic-settings` and `httpx2`, the
  HTTP client of the `anthropic` SDK. Python 3.10 is therefore not an option.
- Python 3.10 reached end of life in October 2026. Python 3.11 receives security fixes until
  October 2027.
- The newest stable release is 3.14.

## Decision

- `requires-python = ">=3.11"`. Pyright checks the code against 3.11 (`pythonVersion`), so a
  feature from a newer release is a type error, not a crash on the user's machine.
- CI tests 3.11 and 3.14, the oldest and the newest supported release. The pip-only job uses the
  runner's default `python3`.
- Development uses the version pinned in `.python-version` (3.13). It is pinned to the patch
  release because uv writes that value into `.venv/pyvenv.cfg`, and VS Code's Python
  Environments extension rejects a venv whose version has no patch number.

## Consequences

- Syntax added after 3.11 is not used, for example `type` aliases and generic parameters in
  `def f[T]()` (3.12).
- When 3.11 reaches end of life, raise the minimum and the oldest CI version together.

## Alternatives

- **3.12 or newer**: newer generics syntax, but a user on Debian 12 (3.11) would need another
  interpreter first. Nothing in the code needs 3.12.
- **Every version from 3.11 to 3.14 in CI**: twice the test jobs for little gain; breakage almost
  always shows at the oldest or the newest release.
