# Working on ukaf-cli

Use the [ukaf-cli skill](skills/ukaf-cli/SKILL.md) for Cursor usage exports, cost per feature, DORA, and lead-time reports. Use the [ukaf-check skill](skills/ukaf-check/SKILL.md) for pre-job estimates, approval, and calibration.

```sh
. .venv/bin/activate
python -m pip install -e '.[dev]'
ruff check .
ruff format --check .
python -m pytest
```

This repository uses SHA-256 Git objects. Keep the manual clone checkout step in `.github/workflows/ci.yml` intact. Release workflows use the same manual clone pattern for tags.

Set release versions in `src/ukaf/__init__.py` and update both version fields in `server.json` before tagging. Core runtime dependencies stay empty. MCP dependencies belong in the optional extra.

For PyPI Trusted Publishing, register the GitHub publisher for owner `UriBer`, repository `ukaf-cli`, workflow `release.yml`, and environment `pypi`. The release workflow builds and tests the wheel before publishing it.
