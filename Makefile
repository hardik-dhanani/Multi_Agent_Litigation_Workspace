PYTHON ?= python3

.PHONY: install lint test demo fixtures up down

install:
	$(PYTHON) -m pip install -e ".[dev]"

lint:
	ruff check .

test:
	pytest

demo:
	$(PYTHON) scripts/demo.py

fixtures:
	$(PYTHON) scripts/make_fixtures.py

up:
	docker compose up --build

down:
	docker compose down
