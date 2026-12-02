# Une seule source de vérité : les mêmes commandes en local, dans les hooks et en CI.
.PHONY: check lint test build secrets format web-deps

check: lint test build

web-deps: web/node_modules/.package-lock.json

web/node_modules/.package-lock.json: web/package-lock.json
	npm ci --prefix web --ignore-scripts

lint: web-deps
	uv run ruff format --check .
	uv run ruff check .
	uv run mypy
	uv run lint-imports
	npm --prefix web run typecheck
	npm --prefix web run lint
	$(MAKE) --no-print-directory secrets

secrets:
	gitleaks dir . --no-banner --redact --config .gitleaks.toml

test: web-deps
	uv run pytest -n auto
	npm --prefix web run test

build: web-deps
	npm --prefix web run build
	uv run python scripts/web_budget.py web/dist 200000

format:
	uv run ruff format .
	uv run ruff check --fix .
