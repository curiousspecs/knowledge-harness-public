# How work lands in this repository

## One increment, one branch, one pull request
- The order of work and each increment's entry and exit conditions are in `docs/25-build-order.md`. Build exactly one increment per session.
- Branch: `inc/<id>-<short-name>`, for example `inc/0-skeleton`, `inc/p2-fixtures`. Pull request title: `[inc <id>] <name>`. Open it as a draft against `main`.
- `main` holds only merged increments. Merging is the owner's.
- An increment is eligible when every increment in its "Can start" cell is merged into `main`, its seat is `cloud`, and no branch or pull request for it exists, open or closed.

## Rules for every increment
- Implement from `docs/` only. Copy no third-party source.
- Write the tests before the code they test.
- The system under test never reads a truth file. Do not open `fixtures/*/truth/` while building a detector; only the scorer reads it.
- Report detector results as caught/of with the interval. A check that could not run says "not checked".
- An increment is done when its exit tests pass and the suite fails with that increment's detector switched off.
- Where an owner decision (`docs/26-open-decisions.md`) is unanswered, use its "If no answer" default and list it in the pull request under "Assumed".

## Commands
```
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest -q
```

## Pull request body
Headings, in this order: **Increment** (id and name), **Exit tests** (each test id with its result as caught/of, or "not run" with the reason), **Verified** (what was run in this session), **Not verified** (what was not, and why), **Assumed** (decision defaults used), **Needs the owner**.

## Commits
Conventional Commits. No secrets, no addresses, no run data, no model files.
