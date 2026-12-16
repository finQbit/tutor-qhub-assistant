.PHONY: check setup check-python check-frontend dev local-mfe
check: check-python check-frontend

setup:
	uv sync --locked
	npm ci

check-python:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy
	uv run python -m unittest discover -s tests -p "test_*.py"
	uv run python tests/check_render.py
	uv build

check-frontend:
	npm test
	npm run build

dev:
	uv run npm run dev

local-mfe: ## Rebuild Learning in the local stack: make local-mfe [STACK=~/Projects/quantum-hub-curriculum]
	dev/local-mfe.sh $(STACK)
