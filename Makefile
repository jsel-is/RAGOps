.PHONY: install run test lint typecheck evaluate evaluate-answers dashboard demo compose-up compose-down

PYTHON ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)
PIP ?= $(PYTHON) -m pip

install:
	$(PIP) install -e ".[dev]"

run:
	$(PYTHON) -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

test:
	$(PYTHON) -m pytest tests/ --cov=app --cov-report=term-missing

lint:
	$(PYTHON) -m ruff check app tests
	$(PYTHON) -m ruff format --check app tests

typecheck:
	$(PYTHON) -m mypy app

evaluate:
	$(PYTHON) -m app.evaluation.runner

evaluate-answers:
	$(PYTHON) -m app.evaluation.answers --output-json demo/answer_evaluation.json

dashboard:
	cd dashboard && npm install && npm start

demo:
	chmod +x scripts/run_demo.sh
	./scripts/run_demo.sh

compose-up:
	docker compose up --build -d

compose-down:
	docker compose down
