.PHONY: check
check:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy
	uv run python tests/check_render.py
	uv build
