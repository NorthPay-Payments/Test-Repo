.PHONY: install lint test contract cov scan clean

PY ?= python

install:
	$(PY) -m pip install -e ".[dev,sandbox]"

lint:
	ruff check src tests

test:
	TESTER_LLM=mock pytest

contract:
	TESTER_LLM=mock pytest tests/contract

cov:
	TESTER_LLM=mock pytest --cov=tester_agent --cov-report=term-missing

scan:
	bandit -q -r src
	gitleaks git --redact --verbose .

clean:
	rm -rf .pytest_cache .ruff_cache .coverage htmlcov
