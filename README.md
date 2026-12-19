# ukaf-cli

<!-- mcp-name: io.github.UriBer/ukaf-cli -->

[![Sponsor](https://img.shields.io/badge/sponsor-ukaf-ea4aaa?logo=github-sponsors)](https://github.com/sponsors/UriBer)
[![CI](https://github.com/UriBer/ukaf-cli/actions/workflows/ci.yml/badge.svg)](https://github.com/UriBer/ukaf-cli/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

A Cursor usage export tells you what the agents spent. It does not tell you what that spend actually shipped, or whether the parts add up.

ukaf-cli reads the export and the pull requests that went with it, then tells the month as one story.

- Every feature is five stages in a row — planning, development, testing, deploy, and fixes. The stages add up to the feature. Features plus an explicit overhead bucket add up to the export.
- List price (the rate card, before the included pool) and billed cost (what the CSV charged) are both in the story. A reconciliation check fails the run if a part does not meet the whole.
- The report is HTML, JSON, and Markdown, and it opens offline. It includes cost by change-size tier, the priciest usage day, and ranked recommendations — each with an action, evidence from this window, and a monthly estimate in dollars or minutes.
- An optional MCP server and agent skill let Cursor, Claude Code, or Codex build the same report.
- English or Hebrew (right-to-left) labels. MIT licensed. Funding is for maintenance, not a paid tier.

```bash
pip install ukaf-cli
```

Then see **Install** and **Quickstart** below.

There is no second clock. Lead time is testing plus deploy. Time to restore is the fixes stage. You will not see "launch → merge" sitting next to "PR open → merge".

## Install

Use Python 3.11 or later.

| Method | Command |
| --- | --- |
| pipx | `pipx install ukaf-cli` |
| uvx | `uvx --from ukaf-cli ukaf --version` |
| pip | `python -m pip install ukaf-cli` |

Homebrew is not supported yet: the `UriBer/homebrew-tap` tap does not publish an `ukaf-cli` formula. See [packaging/homebrew](packaging/homebrew/README.md) for the formula template and the steps to publish it.

To install from source:

```bash
git clone https://github.com/UriBer/ukaf-cli.git
cd ukaf-cli
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
```

## Quickstart

```bash
ukaf report \
  --usage examples/usage.csv \
  --github-fixture examples/github.json \
  --out ./out \
  --lang en
```

That writes `report.html`, `report.json`, and `report.md`. The [sample HTML report](examples/report.html) shows list and billed totals, how stages and overhead add up, cost by tier, the priciest usage day, and ranked recommendations. It opens offline.

Screenshots of that sample, in English and Hebrew, are on the [GitHub Pages showcase](https://uriber.github.io/ukaf-cli/) rather than in this repository. The same kind of walkthrough can also live on [di2ops.com](https://di2ops.com).

![ukaf report, English](https://uriber.github.io/ukaf-cli/after-en.png)

Generate the same report with Hebrew labels and a right-to-left layout:

```bash
ukaf report --usage examples/usage.csv --github-fixture examples/github.json --out /tmp/ukaf-he --lang he
```

![ukaf report, Hebrew RTL](https://uriber.github.io/ukaf-cli/after-he.png)

`examples/usage.csv` is synthetic. It has the same columns as a Cursor usage export and none of anyone's real rows. Do not commit a real export.

### Live GitHub data

```bash
export GITHUB_TOKEN=...   # or GH_TOKEN
ukaf report \
  --usage ~/Downloads/usage.csv \
  --repo owner/name \
  --repo owner/other \
  --out ./out
```

Put the cloud agent id in the pull request body (`Agent: bc-...`) so the run attaches to that feature. An agent id with no pull request, and every row with no agent id, stays in overhead. ukaf will not guess editor traffic onto whichever PR happens to be open.

## The additive story

| Stage | Clock |
| --- | --- |
| Planning / spec | Issue opened → agent launch |
| Development | Agent launch → first push |
| Testing / CI | First push → first green check (or the last check, if it never went green) |
| Deploy + acceptance | That check → production deploy (or the merge, if there is no deploy) |
| Fixes | Acceptance → restore, revert, or a later commit |

A milestone that arrives out of order becomes a zero-length stage. It does not start a second, overlapping interval. Rework before the first green check stays inside testing. The fixes stage is only what happens after acceptance.

List price comes from `src/ukaf/data/cursor.toml` (USD per million tokens, taken from the [Cursor models and pricing](https://cursor.com/docs/models-and-pricing) page on 2026-12-03). `Included` and `Free` bill as zero and still have a list price, so you can see what the pool absorbed. Each event is rounded half-even to a micro-dollar and then summed. The published total is that sum.

## Complexity

Hand-written SLOC is additions plus deletions, excluding lockfiles and generated paths (`package-lock.json`, `*.pb.go`, `dist/`, and the rest listed in `src/ukaf/delivery.py`). The tier is the higher of the two gates:

| Tier | Hand-written SLOC | Counted files |
| --- | --- | --- |
| S | under 50 | 3 or fewer |
| M | 50–299 | 4–10 |
| L | 300–999 | 11–30 |
| XL | 1000 or more | 31 or more |

Cost by tier is a partition of feature spend. Overhead is a separate row. Those rows add up to the export. They are not an extra tax on top of the feature story.

## Recommendations

Rules only. Each one names the action, the evidence from this window, and a monthly estimate in dollars or minutes. They are ranked by billed saving, then list-price saving, then minutes. Nothing in the report says "consider optimizing your workflow."

## Pre-job check

Compare agent-only, human-only, and hybrid costs before starting a coding job. The hybrid estimate is the baseline. Use `--dry-run` to explore models, effort levels, and Fast pricing with the included what-if table. Use `--store` (the default) to record the estimate and apply the approval gate. Add `--what-if` to include the table in store mode. Repeat `--what-if-model` to choose the alternative models. Fast uses the bundled rate card's paired prices where available. An explicit `--fast` requires a published pair for the selected model. Both the CLI and the local MCP tool `check_estimate` compute the estimate offline.

```bash
ukaf check --dry-run --tier M --files 7 --sloc 180
ukaf check --dry-run --job job.toml --json
ukaf check --job job.toml --no-fast --json
ukaf check --store --tier L --id feature-42 --json
ukaf calibrate --add-actual feature-42 --tokens 24200000 --human-hours 1.5
ukaf calibrate --jobs completed.jsonl --json
```

Job files contain a top-level JSON object or TOML fields named `tier`, `files`, `sloc`, `repo`, `model`, `effort`, `fast`, `id`, and `task_type`. Only `tier` is required, and CLI flags override the file.

### Task types and the runbook `cost_estimate` record

The bundled priors come from feature pull requests, so a verification or review-only job (re-checking work that is already merged) is overestimated by tier alone. Pass an optional task type to scale the tier median: `--task-type Feature|Bug|Security|Documentation|Verification|Review` (case-insensitive, also the `task_type` job field and the `task_type` argument of the MCP tool). The bundled multipliers (Feature 1.0, Bug 0.7, Security 0.9, Documentation 0.35, Verification 0.3, Review 0.25) are **uncalibrated planning assumptions**: there is no bundled evidence for task types other than Feature. Jobs recorded with a task type in the ledger or a jobs file teach `ukaf calibrate` and are weighted by similarity, so the estimate improves as completed jobs accumulate. Jobs without a task type behave exactly as before. There is deliberately no tier below S, because the DI2OPS runbook `complexity_tier` values are S, M, L, and XL.

Every `ukaf check --json` document also has an additive `cost_estimate` object that follows the DI2OPS runbook pre-task estimate fields. `ukaf check --runbook-json` prints only that object:

```bash
ukaf check --dry-run --tier S --task-type Verification --runbook-json
```

| Field | Value |
| --- | --- |
| `estimated_tokens` | p50 total tokens |
| `estimated_cost_usd` | hybrid-baseline agent p50 at list price (a number) |
| `confidence` | `low`, `medium`, or `high`. The raw `estimate.confidence` value `none` is reported as `low`, and confidence is capped at `low` for a model missing from the rate card or a task type with no completed jobs |
| `basis` | `historical` when completed jobs informed the estimate, otherwise `heuristic` |
| `estimator`, `estimator_version`, `assumed_model`, `complexity_tier`, `task_type`, `note` | as named. Add `assumed_vendor` and `estimated_at` yourself, because the CLI stays offline and deterministic |

The rate card covers Cursor models only. For other vendors the record is priced at the default list price and capped at `low` confidence, so treat it as a rough baseline and record actuals from the provider's own usage report.

### Other vendors and where actuals come from

Besides the Cursor table, the bundled rate card includes direct-vendor API list prices from `src/ukaf/data/vendors.toml`. Each row names its vendor, source page and capture date, and only prices stated unambiguously on the vendor's own page are included (all USD per million tokens, read on 2026-12-13):

| Model | Input | Cache write | Cache read | Output | Source |
| --- | --- | --- | --- | --- | --- |
| `gpt-6.3-astra` | 8 | 10 | 0.4 | 40 | [OpenAI pricing](https://developers.openai.com/api/docs/pricing), Standard |
| `gpt-6.2-sol` | 2 | 2.5 | 0.1 | 10 | same |
| `gpt-6.1-terra` | 1 | 1.25 | 0.05 | 5 | same |
| `gpt-6-luna` | 0.1 | 0.125 | 0.01 | 0.5 | same |
| `claude-fable-5.2` | 8 | 10 | 0.2 | 40 | [Anthropic pricing](https://platform.claude.com/docs/en/about-claude/pricing), base tokens |
| `claude-opus-5.5` | 4 | 5 | 0.2 | 20 | same |
| `gemini-4-neon` | 3 | 3 | 0.15 | 15 | [Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing), paid tier |
| `gemini-4-hydrogen` | 1.5 | 1.5 | 0.075 | 7.5 | same |

OpenAI cache writes use the 30-minute price and Anthropic cache writes the 5-minute price. Gemini caching is implicit, so writes are billed as input. Not included because the page does not give an unambiguous flat price: the xAI Grok API cache-read price, Anthropic Haiku 5.5 (tiered by prompt length), Gemini 3.8 Flash (promotional price that changes on 2027-01-01), and every batch, flex, fast and data-residency variant. Prices change, so check the source page and use `--pricing` with your own card when it matters. A custom card replaces the bundled vendor rows. A model missing from every card is priced at the default rate and its `cost_estimate` confidence is capped at `low`. When a vendor row is used, `ukaf check --json` adds a `pricing` object with the vendor, source URL and capture date, and `cost_estimate.assumed_vendor`.

`ukaf calibrate --add-actual` takes `--actual-source` with one of `cursor_export_ukaf_cli`, `provider_reported`, or `not_measured`, the values the DI2OPS runbook uses. Use `not_measured` with `--not-measured-reason` when there is no usage data: the job is recorded without tokens and calibration skips it. `--json` output then includes an `actual_cost` object in the runbook shape. Import many provider-reported rows at once with `--usage-file`, a JSONL or CSV file whose rows hold only `job_id`, `tokens`, and optionally `agent_cost_usd`, `human_hours`, and `source` (default `provider_reported`), never prompt content. The file is rejected as a whole if any row is invalid. The fit report counts completed jobs by source and model, and `--only-source` fits using one measured source only.

```bash
ukaf calibrate --add-actual feature-42 --tokens 9100000 --agent-cost-usd 4.20 --actual-source provider_reported
ukaf calibrate --add-actual task-7 --actual-source not_measured --not-measured-reason "local run, no usage export"
ukaf calibrate --usage-file provider-usage.csv
ukaf calibrate --only-source provider_reported --json
```

### Runbook cost records

Teams that follow the DI2OPS multi-agent Scrum runbook can map `ukaf check` and `ukaf calibrate` output to its pre-task `cost_estimate` record and its retro cost table. [docs/runbook-integration.md](docs/runbook-integration.md) has the field-by-field mapping, the variance formula and accuracy measures, and a synthetic end-to-end example. `examples/retro_table.py` builds the retro table from your ledger.

The gate uses the baseline hybrid **agent** list cost only, excluding human hours (decided 2026-12-04). It compares that cost at `gate_quantile` (p75 by default) with the approval threshold ($30 by default). The threshold and human rate ($50/hour by default) resolve in order from CLI flags, environment variables, the `[check]` config table, and built-in defaults. Use `--approval-threshold`, `UKAF_APPROVAL_THRESHOLD_USD`, or `approval_threshold_usd` for the threshold, and `--human-rate`, `UKAF_HUMAN_RATE_USD`, or `human_rate_usd_per_hour` for the rate. Set `gate_quantile` in the table or pass `--gate-quantile` with `p50`, `p75`, or `p90`. The config is selected in order from `--config`, `UKAF_CONFIG`, `./ukaf.toml`, and `~/.config/ukaf/config.toml`.

Dry-run stores nothing and skips the approval gate. It exits 0 on success or 2 for invalid input, including combinations with `--approved` or `--store`. JSON reports `"mode": "dry-run"`, `"approval_required": false`, and the threshold result in `would_require_approval`. Each what-if row reports `would_require_approval` as an informational threshold result in both modes.

Before starting a job, run `ukaf check --store --json` with the chosen job inputs. Store mode appends the estimate to the ledger, generates a job ID if omitted, reports `"mode": "store"`, and sets `would_require_approval` to the same value as `approval_required`. The CLI exits 0 when the job can proceed, 2 for invalid input, or 3 when approval is required and missing. Above the threshold, the CLI prompts on an interactive terminal. JSON and `--non-interactive` skip the prompt. If `approval_required` is true, ask the human before starting, and pass `--approved` only after explicit human approval.

The local ledger and calibration default to `~/.config/ukaf/ledger.jsonl` and `~/.config/ukaf/calibration.json`. Override them with `--ledger` and `--calibration`, `UKAF_LEDGER` and `UKAF_CALIBRATION`, or the `ledger` and `calibration` config keys. Calibration with no input flags reads the ledger. To combine it with an external jobs file, select both with `--ledger` and `--jobs`. A completed JSONL line can look like `{"job":{"tier":"M","files":7},"actual":{"tokens":18200000}}`. Optional actuals are `agent_cost_usd` and `human_hours`. The last actual for a supplied job ID wins. Calibration uses leave-one-out token error to select shrinkage. Token predictions borrow relative overruns and underruns from similar jobs using each job’s tier and effort baseline.

Measured human hours update each tier’s hybrid estimate by shrinking the median log hours toward the bundled prior using the same shrinkage parameter. Agent-only and human-only estimates use the bundled hours. With at least two measured jobs, the fit report includes `human_hours_priors_only_error` and `human_hours_calibrated_error` as leave-one-out median absolute log errors. Measured hours below 0.000001 are floored at that value for the logarithm.

See the [functional design](docs/check-design.md) and the [pre-job agent skill](skills/ukaf-check).

### Long-context pricing

Cursor applies long-context pricing to the whole Grok 4.7 request when input exceeds 256,000 tokens, up to a 500k context window. Input, cache reads, and output cost 2× standard rates, or 3× standard with Fast (1.5× the Fast rates). The published 500k SKUs already carry those rates. The xAI Grok API starts long-context billing at 200,000 prompt tokens, inclusive, and charges 2× for the whole request. The bundled rate card follows Cursor. [Cursor Grok 4.7](https://cursor.com/docs/models/grok-4-7) · [Cursor models and pricing](https://cursor.com/docs/models-and-pricing) · [xAI API pricing](https://docs.grok.com/developers/pricing)

Cursor leaves the treatment of cache reads for the threshold unspecified. ukaf assumes that prompt length includes uncached input, cache writes, and cache reads. A custom `--pricing` TOML file for `check` or `report` can set `[models."<id>".long_context]` with `threshold_tokens`, `threshold_basis`, and the `input`, `cache_write`, `cache_read`, and `output` multipliers. Use `threshold_basis = "input"` to count uncached input and cache writes only.

The check baseline assumes requests stay within the selected model's standard threshold. What-if shows a **long context** scenario for the selected model and effort at each available speed with a rule. Its costs use the same token estimates and human hours. The JSON `long_context` object includes the scenario's informational approval result.

Aggregated usage rows above the threshold have `unknown` long-context status when per-request input lengths are unavailable. Reports keep those rows at their listed prices in the headline total and show a range up to the cost of pricing all tokens in those rows at long-context rates. Rows at or below the threshold use their listed prices at both ends of the range.

## MCP server

The stdio server uses the optional MCP extra. Run it with `uvx --from "ukaf-cli[mcp]" ukaf mcp` or install the extra with `pip install "ukaf-cli[mcp]"` and run `ukaf mcp`. Supply paths readable by the local server. Absolute paths work regardless of the client's working directory.

### Cursor

[![Add to Cursor](https://cursor.com/deeplink/mcp-install-dark.svg)](https://cursor.com/en/install-mcp?name=ukaf&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyItLWZyb20iLCJ1a2FmLWNsaVttY3BdIiwidWthZiIsIm1jcCJdfQ%3D%3D)

[Add to Cursor](https://cursor.com/en/install-mcp?name=ukaf&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyItLWZyb20iLCJ1a2FmLWNsaVttY3BdIiwidWthZiIsIm1jcCJdfQ%3D%3D) or add this to `.cursor/mcp.json`.

```json
{
  "mcpServers": {
    "ukaf": {
      "command": "uvx",
      "args": ["--from", "ukaf-cli[mcp]", "ukaf", "mcp"]
    }
  }
}
```

### Claude Code

```bash
claude mcp add ukaf -- uvx --from "ukaf-cli[mcp]" ukaf mcp
```

### Codex

Add this to `~/.codex/config.toml`.

```toml
[mcp_servers.ukaf]
command = "uvx"
args = ["--from", "ukaf-cli[mcp]", "ukaf", "mcp"]
```

Or run:

```bash
codex mcp add ukaf -- uvx --from "ukaf-cli[mcp]" ukaf mcp
```

### Tools

| Tool | Inputs | Result |
| --- | --- | --- |
| `check_estimate` | `tier` plus optional job features, gate settings, `what_if`, and mutually exclusive `dry_run` / `store` modes | Returns the same JSON estimate as the CLI and never prompts. Store mode is the default and writes the ledger. Set `dry_run: true` for what-if comparisons and an informational threshold result without writing the ledger. |
| `build_report` | `usage_csv`, `out_dir`; optional `github_fixture`, `lang` (`en` or `he`), `pricing` | HTML, JSON, and Markdown paths, plus headline totals. Omitting the fixture puts usage in overhead. |
| `cost_per_feature` | `usage_csv`, `github_fixture` | Per-feature list and billed costs, stage breakdown, and tier. |
| `recommendations` | `usage_csv`, `github_fixture` | Ranked actions with evidence and estimated impact. |
| `dora_summary` | `usage_csv`, `github_fixture` | Deployment frequency, median lead time, failure rate, and restore time. |

## Agent skill

Copy the [`skills/ukaf-cli` directory](skills/ukaf-cli) from this repo to `~/.cursor/skills/` or your project's `.claude/skills/`. You can also use `npx skills add UriBer/ukaf-cli`.

## Sponsorship

The tool is MIT. Funding is for maintenance, not a paid tier.

Projects that are serious about this (the ones GitHub's own docs are written around, and the ones that keep a public sponsor button) do four small things and then stop:

1. `.github/FUNDING.yml`, which is what turns on the Sponsor button. `github: UriBer` is set. `open_collective`, `ko_fi`, `buy_me_a_coffee`, `polar`, and `thanks_dev` are comments, because those accounts are the maintainer's to open.
2. A sponsor badge and a short section in this README.
3. A [SUPPORTERS.md](SUPPORTERS.md) that separates sponsors and backers, and says when the list is empty.
4. One line in `ukaf --version` and in the report footer. No nag on every log line.

`ukaf 0.1.0 · sponsor the work: https://github.com/sponsors/UriBer`

**Owner step:** GitHub Sponsors has to be enabled on the [UriBer profile](https://github.com/sponsors/UriBer) (the Stripe tax interview). Until that is approved, the button and the badge point at a page that cannot accept money. ukaf does not create a Polar, Open Collective, Ko-fi, or Buy Me a Coffee account.

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md) and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md). CI runs ruff and pytest.

```bash
ukaf --version
```
