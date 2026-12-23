# Developer commands. Every target runs through uv; without uv, see README (pip install).
# `make` or `make help` lists the targets.

.DEFAULT_GOAL := help
SHELL := bash
.SHELLFLAGS := -eu -o pipefail -c

RUN := uv run
# Same flags as the commands recorded in the headers of the requirements files.
EXPORT_PROD := uv export --no-hashes --no-dev --no-emit-project --format requirements-txt
EXPORT_DEV := uv export --no-hashes --only-dev --no-emit-project --format requirements-txt

.PHONY: help install doctor \
	db-up db-down db-logs db-psql db-reset \
	format lint typecheck check \
	test test-unit test-integration test-eval test-e2e test-all eval-retrieval eval-answers golden \
	lock requirements requirements-check clean

help: ## List the targets
	@awk '/^## --- / {gsub(/^## --- | ---$$/, ""); printf "\n%s\n", $$0} \
		/^[a-z0-9-]+:.*## / {split($$0, a, ":.*## "); printf "  %-20s %s\n", a[1], a[2]}' \
		$(MAKEFILE_LIST)

## --- Setup ---

install: ## Create .venv with the locked dependencies, dev tools included
	uv sync --locked

doctor: ## Check the model, the database and the Tavily key
	$(RUN) fin-assist doctor

## --- Database (Postgres + pgvector in Docker Compose) ---

db-up: ## Start Postgres and wait until it is healthy
	docker compose up -d --wait

db-down: ## Stop Postgres; the data volume stays
	docker compose down

db-logs: ## Follow the Postgres logs
	docker compose logs -f postgres

db-psql: ## Open psql inside the container
	docker compose exec postgres psql -U fin -d fin_assist

db-reset: ## Delete the data volume and start an empty Postgres
	docker compose down --volumes
	docker compose up -d --wait

## --- Code quality ---

format: ## Format the code and apply safe lint fixes
	$(RUN) ruff format .
	$(RUN) ruff check --fix .

lint: ## Ruff lint and format check, without changing files
	$(RUN) ruff check .
	$(RUN) ruff format --check .

typecheck: ## Pyright, strict
	$(RUN) pyright

check: lint typecheck requirements-check test ## Everything CI checks, before a commit

## --- Tests (the folder under tests/ sets the marker) ---

test: db-up ## All tests except AI evals (no model calls)
	$(RUN) pytest -m "not eval"

test-unit: ## Unit tests; no services needed
	$(RUN) pytest -m unit

test-integration: db-up ## Integration tests against Postgres
	$(RUN) pytest -m integration

test-eval: db-up ## Quality evals; the answer evals call the model and cost money
	$(RUN) pytest -m eval

test-e2e: db-up ## End-to-end CLI runs
	$(RUN) pytest -m e2e

test-all: db-up ## Every test, evals included
	$(RUN) pytest

eval-retrieval: db-up ## Measure search on the indexed filing; prints the metrics table
	$(RUN) fin-assist eval-retrieval

# MODELS="haiku-5.5-anthropic nova-2-lite" runs those models (names in tests/eval/models.toml).
eval-answers: db-up ## Compare models on questions with known answers; MODELS=... calls them and costs money
	$(RUN) fin-assist eval-answers $(foreach m,$(MODELS),--model $(m))

GOLDEN_MODEL ?= haiku-5.5-anthropic
golden: db-up ## The two example questions, live on GOLDEN_MODEL; fails if a check fails (about $0.02)
	$(RUN) fin-assist eval-answers --examples --require-pass --model $(GOLDEN_MODEL) --results .eval/golden

## --- Dependencies ---

lock: ## Update uv.lock after editing pyproject.toml, then export the pip files
	uv lock
	$(MAKE) requirements

requirements: ## Export requirements.txt and requirements-dev.txt from uv.lock
	$(EXPORT_PROD) -o requirements.txt
	$(EXPORT_DEV) -o requirements-dev.txt

# The comparison skips the header comment, which records the export command line.
requirements-check: ## Fail if uv.lock or the pip files are out of date
	uv lock --check
	@diff -u <(grep -v '^#' requirements.txt) <($(EXPORT_PROD) --quiet | grep -v '^#')
	@diff -u <(grep -v '^#' requirements-dev.txt) <($(EXPORT_DEV) --quiet | grep -v '^#')
	@echo "uv.lock and requirements files are up to date"

clean: ## Remove caches and build output (keeps .venv and the database)
	rm -rf .pytest_cache .ruff_cache build dist
	find . -name __pycache__ -type d -not -path './.venv/*' -prune -exec rm -rf {} +
