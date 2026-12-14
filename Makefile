.PHONY: run test lint report clean

PY ?= python

run:
	$(PY) -m scraper.cli --site demo

live:
	$(PY) -m scraper.cli --site supplier --webhook $(WEBHOOK)

test:
	$(PY) -m unittest discover -s tests -v

lint:
	$(PY) -m compileall -q scraper
	$(PY) -m ruff check . || echo "ruff not installed: pip install ruff"

report:
	$(PY) -m scraper.cli --report --limit 5

clean:
	rm -rf build __pycache__ scraper/__pycache__ tests/__pycache__