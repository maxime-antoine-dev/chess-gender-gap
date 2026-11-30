# Reproduce every table and figure of the article from the raw FIDE lists.
#   make all      download (if needed), parse, analyse
#   make test     unit tests
# Requires uv (https://docs.astral.sh/uv/). Python and dependencies are
# pinned by pyproject.toml / uv.lock.

PY := uv run python

.PHONY: all data build analysis test clean-cache

all: data build analysis

data:
	$(PY) analysis/01_fetch_data.py

build:
	$(PY) analysis/02_build_datasets.py

analysis:
	$(PY) analysis/03_descriptive.py
	$(PY) analysis/04_participation.py
	$(PY) analysis/05_decomposition.py
	$(PY) analysis/06_federations.py
	$(PY) analysis/07_pipeline.py
	$(PY) analysis/08_fact_checks.py

test:
	uv run pytest -q

clean-cache:
	rm -rf data/processed/lists data/processed/canonical_sex*.parquet
