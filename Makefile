.PHONY: check dev local-mfe
check:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy
	uv run python -m unittest discover -s tests -p "test_*.py"
	uv run python tests/check_render.py
	uv build

dev:
	npm run dev

local-mfe: ## Rebuild Learning in the local stack: make local-mfe [STACK=~/Projects/quantum-hub-curriculum]
	dev/local-mfe.sh $(STACK)
