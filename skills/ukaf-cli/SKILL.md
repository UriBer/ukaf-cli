---
name: ukaf-cli
description: Use ukaf to analyze Cursor usage CSV exports and coding-agent cost per feature, reconcile list and billed spend, and explain DORA metrics and lead time from GitHub pull requests.
---

# ukaf-cli

Use this skill when someone asks what Cursor or other coding-agent work cost per feature, what drove billed spend, or how long changes took to ship. Use it to build a report, explain an existing report, or choose which evidence-backed recommendation to investigate.

## Get the inputs

1. Open the Cursor dashboard, go to **Usage/Spending**, select the reporting window, and choose **Export CSV**.
2. Use a GitHub pull-request JSON fixture for offline analysis. See `examples/github.json` for the shape. For live data, use one or more `--repo owner/name` options and provide `GITHUB_TOKEN` (or `GH_TOKEN`) through the environment.
3. Match reporting windows as closely as possible. Pull requests can reference cloud agent IDs in their bodies, for example `Agent: bc-...`. Usage without a matching PR goes to overhead.

## Install and run

Install with `pipx install ukaf-cli`, or invoke it without a persistent install with `uvx --from ukaf-cli ukaf report ...`.

```sh
ukaf report --usage /path/to/usage.csv --github-fixture /path/to/github.json --out ./out
ukaf report --usage /path/to/usage.csv \
  --repo owner/name --repo owner/other \
  --since 2026-11-01 --until 2026-11-30 --max-prs 30 \
  --pricing /path/to/pricing.toml --team-token-rate --lang en --out ./out
```

Pass either `--github-fixture` or `--repo`. For live GitHub, `--since` filters by update date, `--until` filters by creation date, and `--max-prs` defaults to 30. Omit `--pricing` to use the bundled rate card. Add `--team-token-rate` to include the Teams Cursor Token Rate. Use `--lang he` for Hebrew or `--lang en` for English. The output directory contains `report.html`, `report.json`, and `report.md`. Run `ukaf --version` to identify the installed build.

## Read the report

- **List and billed cost.** List uses the rate card. Billed is on-demand usage, with Included and Free rows billed at zero.
- **Waterfall.** Planning, development, testing, deploy and acceptance, and fixes add up to each feature. Features and unattributed overhead add up to the whole export.
- **Tiers.** S, M, L, and XL reflect the higher of the changed-line and file-count thresholds, excluding generated paths and lockfiles.
- **Priciest day.** Group priced usage rows by UTC date and identify the highest list and billed totals separately. Use the models and events on those dates to investigate drivers.
- **DORA.** Read the deploy source and weekly frequency, median lead time (testing plus deploy), change failure rate, and median restore time (fixes on failed changes). Treat missing data as unavailable and read the report's assumptions.
- **Reconciliation.** Require a pass before drawing conclusions. If it fails, surface the failed identity and check the input export, fixture, and pricing before regenerating.

## Act on recommendations

Start with the highest-ranked recommendation. Use its evidence to identify the model, stage, or workflow to change. Treat the monthly impact as an estimate and keep billed savings, list savings, and minutes separate. Run the report again for a comparable window to measure the result.

Keep real exports, private fixtures, generated reports with private data, and tokens out of Git. Share only the figures or files the user authorizes.

## MCP

Use `uvx --from "ukaf-cli[mcp]" ukaf mcp` as a local stdio MCP server. Pass local file paths to `build_report`, `cost_per_feature`, `recommendations`, or `dora_summary`. MCP uses GitHub fixtures. Use the CLI for live GitHub.
