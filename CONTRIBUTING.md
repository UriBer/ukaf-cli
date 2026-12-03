# Contributing

Thanks for the patch. ukaf stays small: a CSV, a set of pull requests, and a report whose parts add up to the whole.

## Setup

```bash
pip install -e ".[dev]"
ruff check .
ruff format --check .
pytest
```

## The invariant

Stage durations, list price, billed cost, tokens, and event counts sum to the feature. Feature totals plus the overhead bucket sum to the CSV. DORA lead time is testing plus deploy, not a second overlapping window. If a change breaks that, `ukaf report` exits 2 and the tests should fail.

## Data you must not commit

Do not commit a real Cursor usage export, cloud-agent ids from a real account, or email addresses. `examples/usage.csv` and `examples/github.json` are synthetic. Extend those, or add a fixture under `tests/`, when you need another case.

## Pricing

Rates live in `src/ukaf/data/cursor.toml` and follow the public Cursor rate card. When you update a rate, name the docs page and the day you read it in the file header, and add a test that locks the new number.

## Reports

Regenerate the sample after a behavior change:

```bash
ukaf report \
  --usage examples/usage.csv \
  --github-fixture examples/github.json \
  --out examples \
  --lang en
```

## Conduct

See `CODE_OF_CONDUCT.md`.
