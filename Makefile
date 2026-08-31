.PHONY: install bootstrap run eval test lint typecheck frontend seed clean

install:
	python -m venv .venv
	.venv/Scripts/python -m pip install --upgrade pip
	.venv/Scripts/python -m pip install -e ".[dev]"

# One-command demo: migrate + seed synthetic corpus + run pipeline + score + evaluate
bootstrap:
	.venv/Scripts/python scripts/dev/bootstrap.py

run:
	.venv/Scripts/python -m uvicorn app.main:app --reload --port 8000

eval:
	.venv/Scripts/python scripts/eval/run_evaluation.py

test:
	.venv/Scripts/python -m pytest

lint:
	.venv/Scripts/python -m ruff check backend scripts

typecheck:
	.venv/Scripts/python -m mypy backend/app

frontend:
	cd frontend && npm install && npm run dev

clean:
	rm -rf data/*.db data/storage data/models evaluation/reports data/golden/corpus data/golden/labels.json
