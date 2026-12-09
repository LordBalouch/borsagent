PY := .venv/bin/python

.PHONY: test lint fmt fetch build sectors ask eval pages all

test:
	.venv/bin/pytest

lint:
	.venv/bin/ruff check .
	.venv/bin/ruff format --check .

fmt:
	.venv/bin/ruff check --fix .
	.venv/bin/ruff format .

# Download the open sources into data/raw/ (not in git). About an hour: the report server is slow.
fetch:
	caffeinate -i $(PY) -m borsagent.sources

# Raw downloads -> data/selskaper.json, tall.json, valuta.json, short.json (in git).
build:
	$(PY) -m borsagent.build

# Sector per company: the industry code where it is clear, a local model for the rest.
sectors:
	caffeinate -i $(PY) -m borsagent.sectors

# Ask one question: make ask Q="Hvilket rederi hadde høyest driftsmargin i 2024?"
ask:
	$(PY) -m borsagent.ask "$(Q)"

# The test questions with answer keys, per model -> resultater/.
eval:
	caffeinate -i $(PY) -m borsagent.eval_ask

# The page: docs/index.html.
pages:
	$(PY) -m borsagent.dashboard

all: build sectors pages
