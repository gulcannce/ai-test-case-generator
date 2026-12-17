.PHONY: install test lint format examples app

install:
	pip install -e ".[all,dev]"

test:
	pytest --cov=tcgen --cov-report=term-missing

lint:
	ruff check .
	ruff format --check .

format:
	ruff format .
	ruff check --fix .

# Regenerates the golden files checked by tests/test_examples.py
examples:
	rm -rf examples/output
	for s in examples/*.md; do tcgen generate --input $$s --mock --format all --out examples/output; done

app:
	streamlit run app.py
