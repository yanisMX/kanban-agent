# Une seule source de vérité : les mêmes commandes en local, dans les hooks et en CI.
.PHONY: check lint test secrets format deploy

check: lint test

lint:
	uv run ruff format --check .
	uv run ruff check .
	uv run mypy
	uv run lint-imports
	$(MAKE) --no-print-directory secrets

secrets:
	gitleaks dir . --no-banner --redact --config .gitleaks.toml

test:
	uv run pytest

format:
	uv run ruff format .
	uv run ruff check --fix .

# Déploie un commit de main (CI verte) sur le serveur : make deploy [REF=<commit>]
deploy:
	./scripts/deploy.sh $(REF)
