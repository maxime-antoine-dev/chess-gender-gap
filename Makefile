# Reproduce every table and figure of the article from the raw FIDE lists.
#   make all      download (if needed), parse, analyse
#   make test     unit tests
# Requires uv (https://docs.astral.sh/uv/). Python and dependencies are
# pinned by pyproject.toml / uv.lock.

PY := uv run python

.PHONY: all data build analysis games stockfish test clean-cache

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

# Game-level data (Stafford 2018 sample, Lichess broadcasts): separate, larger downloads.
games:
	$(PY) analysis/09_fetch_games.py
	$(PY) analysis/10_build_games.py
	$(PY) analysis/11_game_tests.py
	$(PY) analysis/13_regression_to_mean.py
	$(PY) analysis/14_matched_and_time.py
	$(PY) analysis/15_within_woman.py

# Our own Stockfish evaluations of 30,000 games (about 3 hours, resumable).
stockfish:
	$(PY) analysis/12_stockfish_check.py sample
	$(PY) analysis/12_stockfish_check.py run --nodes 20000
	$(PY) analysis/12_stockfish_check.py compare

test:
	uv run pytest -q

clean-cache:
	rm -rf data/processed/lists data/processed/canonical_sex*.parquet
