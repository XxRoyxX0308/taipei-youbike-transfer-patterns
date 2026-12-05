# Contributing

## Development setup

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

Spark needs Java 17 or newer on `PATH`.

## Before opening a pull request

```bash
ruff check src tests
ruff format src tests
pytest                       # add `-m "not spark"` to skip the Spark tests
```

CI runs the same checks on Python 3.11 and 3.12.

## Conventions

* **Configuration over constants.** Paths, URLs, thresholds and seeds belong in
  `configs/pipeline.toml`. Thresholds that decide a hypothesis verdict must not be
  changed after looking at test-split results.
* **One module per concern.** Stages live in `collect`, `cleanse`, `organize`,
  `analysis` and `visualization`; file locations are defined once in `layout.py`.
* **Pure functions first.** Keep the logic (mappers, matching, statistics) in plain
  functions that can be tested without Spark or the network; keep I/O in the stage's
  `runner.py`.
* **Generated outputs are not hand-edited.** `reports/` is rebuilt by `ybp visualize`
  and `ybp report`.
* **Station aliases** (`configs/station_aliases.csv`) are added only for clear renames
  or spelling variants at the same location, with a note explaining the evidence.
* Commit messages use the imperative mood ("Add rain placebo test").
