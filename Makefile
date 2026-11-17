# Amorce créée par factory init : le ticket 00 la remplace par les 5 portes.
.PHONY: lint test check

lint:
	@echo "lint : pas encore configuré (ticket 00)"

test:
	python3 -m pytest

check: lint test
