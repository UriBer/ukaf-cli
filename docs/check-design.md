# ukaf check — functional design

Current implementation. `ukaf check --dry-run` compares options without writing to the ledger or applying the approval gate. `ukaf check --store` records the estimate and applies the gate. Store mode is the default.

> Public version. Project names and local paths have been replaced with generic labels (repo-A, repo-B, package X). Aggregate figures have been retained.

Date — 4 December 2026 (Asia/Jerusalem) · Target — `ukaf-cli` (MIT, free, FinOps only) · Codebase — UriBer/ukaf-cli @ `6adf974` (version 0.1.0) · Status — **Updated with Uri's decisions of 4 December 2026 (section 18 takes precedence over every other section)**. P0+P1 implementation is in the draft PR on `feat/ukaf-check`.

> Numbers marked **[observed]** come from the data available on the local machine (Cursor export, 4 November–3 December 2026, 15,755 rows, the attributed PR dashboard, `estimates-ledger.md`, and `estimate.md`). Numbers marked **[assumption]** are unmeasured design parameters that require calibration. Every number belongs to one of these two categories.

> **4 December 2026 update — binding decisions (see section 18).** (1) The human hourly rate is configurable and defaults to $50/h. (2) `ukaf check` requires approval in store mode when the job estimate exceeds the threshold, which defaults to $30 per job. Precedence is CLI flag > environment variable > config file > default. (3) Estimation uses induction, generalizing from completed jobs by tier, files/SLOC, repo, model, and effort, with similarity weighting and shrinkage toward global priors. This works with zero history and supersedes exact cell matching. (4) Fast changes only billing. Token counts stay fixed and dollar amounts change. What-if compares Fast alongside model and effort. (5) Ship the `ukaf check` command, the `check_estimate` MCP tool, and an agent skill. (6) `ukaf calibrate` learns from ledger actuals versus estimates and updates parameters and priors. (7) Every estimate has three variants — agent-only, human-only, and hybrid (the baseline).

---

## 0. Executive summary

1. **Proposed commands.** Two new ukaf-cli commands, `ukaf estimate` (a calibrated estimate for a new job, with ranges) and `ukaf dry-run` (the same estimate plus simulation of the work plan, model, Fast/effort, remaining plan pool, and a what-if table), run without starting an agent. Additional commands are `calibrate` (build a calibration profile from history), `ledger` (save estimates and compare them with actuals), and `check` (a pre-job gate with exit codes). Five new MCP tools serve coding agents.
2. **Existing data.** The design builds on `Story.features`. Each PR already has a tier, tokens, list price, billed amount, and five time stages. Three measurements are missing: tokens by type, the agent activity span, and the aggregate non-Fast list price. These are the only additions to the existing core. The core retains zero new dependencies and uses only the standard library.
3. **Tier is a weak predictor of token use [observed].** Across 28 repo-A PRs, median usage is S 13.1M · M 18.3M · L 23.9M · XL 23.7M tokens. The overall range is 0.2M–121.2M and p90/p50 = 2.73. An estimate therefore needs a **distribution with p10/p50/p75/p90 and a confidence level**. Summing individual job medians **understates** the package total (package X: sum of medians $111–114, aggregate median $150.5, p90 $215.9).
4. **Manual estimates can diverge sharply from actuals [observed].** In `estimates-ledger.md`, manual estimates of 5–6 days and 4.5 days took 27 minutes and 20 minutes, respectively. For package X A+B, the manual agent-only estimate was 51.5–77 hours, compared with ≈2.8–3.4 hours when historical launch→merge medians are summed. The tool surfaces this discrepancy with `manual_estimate_gap`.
5. **Free and commercial scope.** Calculation, calibration, and reporting are free (MIT). Commercial Ukaf handles automatic enforcement in orchestration, including budget-based model/Fast/effort selection, routing across plan pools, job splitting, scheduled automatic calibration, and cross-team benchmarking.

---

## 1. Goals and non-goals

### Goals

- **G1** Estimate tokens by type, list price in dollars, expected billing against the plan pool, machine wall-clock time, and a breakdown of human time to production before execution.
- **G2** Return a distribution (p10/p50/p75/p90), confidence, and risk flags for each estimate. Use the user's own history (repo × model × tier), with a gradual fallback to priors when history is unavailable.
- **G3** Keep `dry-run` simulation-only and deterministic, with zero agents, zero writes outside `--out`, and zero network access apart from optional GitHub reads.
- **G4** Compare Fast on/off, effort, model, Max Mode, remaining plan pool, and a higher-than-expected tier.
- **G5** Save every estimate, compare it with actuals after merge (MAPE, bias, interval coverage), and feed the results back into calibration.
- **G6** Support people in the CLI, coding agents via MCP, and an automated pre-job gate (`check`).
- **G7** Preserve additivity, have `reconcile` fail when a part does not reconcile with the whole, and support Hebrew and English (`i18n.py`).

### Non-goals

- Agent execution, PR creation, or GitHub writes. GitHub access is read-only, as in `github_api.py`.
- Predicting code quality or likelihood of success. The scope is cost and time.
- Heavy ML or dependencies such as numpy/scikit-learn. Use explainable statistics such as quantiles, shrinkage, and deterministic bootstrap.
- Replacing Cursor pricing. The plan pool size is unpublished, so the tool takes it as input or estimates it from history.
- Calculating human labor cost in Israeli shekels. The tool has no rate and returns hours for conversion by an external tool.
- Automating decisions about what to run. That is part of commercial Ukaf.

---

## 2. Free ukaf-cli and commercial Ukaf

| Capability | ukaf-cli (MIT) | Commercial Ukaf |
|---|---|---|
| `calibrate`, `estimate`, `dry-run`, `check`, `ledger score` | Yes | Yes (same core) |
| MCP tools (5 new) | Yes | Yes |
| Built-in priors (cold start) | Yes, small and documented | Richer priors by industry and repo size |
| Calibration from CSV and local PR data | Yes, manual or from CI | Scheduled automatic calibration and drift detection |
| Enforcement that blocks jobs over budget | `check` returns an exit code for the caller to act on | Orchestrator gate that automatically selects model/Fast/effort |
| Routing across plan pools or accounts | No | Yes |
| Splitting large jobs by budget | Recommendation only | Execution |
| Cross-team or cross-organization benchmarking | No | Yes |
| Approval SLA (human time) and reminders | Measurement only | Yes |

The calculator and measurement are free. The system that makes and executes decisions is commercial. This follows the existing FinOps-only scope of ukaf-cli.

---

## 3. User stories

### 3.1 CLI (human)

- **U1** A manager or developer asks how much an M job using grok-4.7 with Fast off will cost. `ukaf estimate job.json --calibration cal.json` returns tokens, dollars, and time with ranges.
- **U2** A manager asks how Fast compares with non-Fast and how much remains in the pool. `ukaf dry-run job.json --pool-list-remaining-usd 0` returns what-if results.
- **U3** A project lead asks what the package's 11 jobs will cost and when they will reach production. `ukaf estimate package.json` aggregates jobs using deterministic Monte Carlo simulation, avoiding a sum of medians.
- **U4** The tool owner asks how far off the estimates were. `ukaf ledger score` returns MAPE, bias, and coverage by dimension and tier.

### 3.2 MCP (coding agent, before starting work)

- **U5** An agent calls `estimate_job` with a description and signals, and receives p50/p90 and risk flags before starting. If the estimate exceeds the user's budget, the agent stops and asks.
- **U6** An agent calls `dry_run_job` to compare Fast and effort settings, then chooses or recommends an option without executing it.
- **U7** At job completion, the agent or hook calls `record_estimate` to save the estimate for comparison with actuals.

### 3.3 Pre-job check

- **U8** A hook, CI job, pre-commit check, or Cursor rule runs `ukaf check job.json --max-list-usd 40 --percentile p90 --require-confidence medium`. Exit 0 means proceed, 10 means over budget, 11 means insufficient pool or cap, 12 means confidence is too low, and 2 means invalid input (as in today's `ukaf report`).

---

## 4. Fit with the existing code (UriBer/ukaf-cli @ 6adf974)

| Existing component | Use in this design |
|---|---|
| `usage.py` → `UsageEvent` (cache_write, input, cache_read, output, model, fast, `list_micro`, `non_fast_list_micro`, `billed_micro`, `at`) | Source for tokens by type, the Fast counterfactual, and the activity span |
| `pricing.py` → `PriceCard.resolve`, `price_tokens`, `cursor.toml` (including `fast`, `non_fast`, Max Mode +20%) | The **same pricing code** prices projected tokens and Fast/model what-ifs so estimates and actuals use exactly the same rate card |
| `delivery.py` → `measure`, `tier_for`, `TIER_ORDER`, `Pull`, `FileChange`, `Deployment` | The S/M/L/XL tier rubric uses SLOC and file counts. Reusing the same function makes predicted and measured tiers comparable |
| `story.py` → `Feature` (tier, tokens, list/billed, five `Stage` entries with `duration_us`, `lead_time_us`, `fast_*`) | Calibration unit — a merged PR with attributed usage |
| `reporting.py` → `analyze`, `load_events` | `calibrate` reuses these entry points for analysis |
| `serialize.py` → `story_document` (JSON with `version`, `features`, `tiers`, `assumptions`) | Same output conventions (`*_micro` integers and `*_usd` strings) and same `assumptions` format |
| `recommend.py` → Fast and tier_split rules | Feed risk flags and reuse the same counterfactual calculation for Fast what-if |
| `reconcile.py` | Adds estimate reconciliation identities (section 12) |
| `mcp_server.py` (`MCPServer`, `ToolError`, `@server.tool(structured_output=True)`, local file paths) | Same pattern for the five new tools |
| `i18n.py` | he/en labels |
| `cli.py` (`argparse`, exit code 2 on error, `SPONSOR_LINE`) | New commands follow the existing style. `ukaf mcp` stays as is |

The core additions are minimal and backward-compatible.

1. Add `tokens_by_type` (cache_write, input, cache_read, output), aggregate `non_fast_list_micro`, `models` (model → tokens), and `agent_active_us` (see 6.4) to `Feature`. `_feature()` already visits all events for the PR, so this adds a few counters.
2. Read review fields (`first_review_at`, `approved_at`) in `github_api.py` / `Pull` to break human time into review, approval, and merge wait. These fields are currently unavailable and are a phase 2 dependency.
3. Add a standard-library-only module `src/ukaf/estimate/` with `spec.py`, `classify.py`, `calibrate.py`, `model.py`, `whatif.py`, `pool.py`, `ledger.py`, `render.py`, and bundled `data/priors.toml` (like `cursor.toml`).
4. Add `calibrate`, `estimate`, `dry-run`, `check`, and `ledger` to `cli.py` and five tools to `mcp_server.py`.
5. Use the separate schema version `estimate_schema = 1` and preserve the `version` key in report.json.

---

## 5. Inputs

### 5.1 Job spec (JSON or TOML, avoiding YAML to keep the core dependency-free)

```json
{
  "id": "sz-f1",
  "title": "Multiple diagnoses, hierarchy, gallery filtering",
  "repo": "repo-A",
  "requirements": ["REQ-0008", "REQ-0018", "REQ-0029", "REQ-0033"],
  "description": "Free text or a link to the requirements document",
  "tier": "XL",
  "signals": {
    "files_touched": 20,
    "predicted_sloc": 1400,
    "repo_files": 900,
    "hot_files": [{"path": "Component.tsx", "lines": 4499}],
    "layers": ["data", "functions", "ui"],
    "migration": true,
    "new_dependency": false,
    "tests_required": true
  },
  "model": "grok-4.7",
  "effort": "high",
  "fast": false,
  "max_mode": false,
  "mode": "hybrid",
  "human": {"touch_hours": null, "approval_gate_hours": null, "deploy_manual": false}
}
```

- `tier` accepts S/M/L/XL, `"auto"` (default), or `null` with a distribution in `tier_alternatives` such as `{"L": 0.25, "XL": 0.75}`.
- `mode` accepts `agent_only`, `hybrid`, or `human_only`. For `human_only`, the tool returns just the time breakdown if human calibration is available.
- `model` is required if calibration has no default. It uses aliases from `cursor.toml`.
- A package is a file with `jobs: [...]` and `shared: {...}` (repo, model, fast).

### 5.2 Automatic classification (`tier: "auto"`)

Use the first available option.

1. Explicit `tier`.
2. `signals.predicted_sloc` + `signals.files_touched` → `tier_for(sloc, files)`. Use the **same function** as the existing tool. The higher tier from the two thresholds wins.
3. Partial `signals` (for example, files only) → tier from the available threshold, with `confidence: low`.
4. Text or REQ only → suggestion based on the REQ/AC count and the repo's historical SLOC/AC ratio if a REQ↔PR link exists, otherwise "unknown". The output makes the basis explicit with `tier_source` and `tier_dist`.

- `hot_files` flags a very large touched file (for example, the 4,499-line `Component.tsx` from `estimate.md`) with `large_file_context` and raises the weight of the next tier in `tier_dist` (**[assumption]** +0.15 probability per file over 3,000 lines, capped at 0.4, to be calibrated in phase 3).
- Repository signal. `--repo-path .` scans `git ls-files` locally for file and line counts without network access.

### 5.3 Environment inputs (dry-run)

`--pool-list-remaining-usd`, `--on-demand-cap-remaining-usd`, `--pricing` (TOML, as in `report`), `--team-token-rate`, `--workday` (see 7.4), `--now`.

---

## 6. Historical calibration model

### 6.1 Calibration unit

A completed job is a merged `Feature` (PR) with attributed usage (`events > 0`). PRs associated with a revert or incident retain the `failed` flag. They are excluded from the median cost to ship and included in `rework_factor` (see 6.6). PRs without attributed usage (`no-usage-rows`) are excluded, as in the dashboard.

### 6.2 Cell key

`(repo, model_family, effort, fast, tier)`. Normalize token counts so that Fast leaves them unchanged (**[assumption]**). The `ukaf` counterfactual reprices the same tokens. All 28 repo-A PRs ran on `grok-4.7-high-fast`, so there is currently no empirical non-Fast evidence. Runs from 4 December 2026 onward will generate that evidence (see 6.8).

### 6.3 Distributions and observed data

Each cell stores `n` and p10/p25/p50/p75/p90 quantiles for total tokens, list price, billed amount, machine span, and human times. Example (repo-A, `repo-A`, 28 attributed PRs, **[observed]**):

| tier | n | Tokens p50 | Range | Non-Fast list price p50 | launch→merge p50 | PR→merge p50 / p75 / p90 (min) |
|---|---:|---:|---|---:|---:|---|
| S | 3 | 13.1M | 12.1–18.4M | $7.30 | 1.8 | 2.2 / 7.6 / 23.1 |
| M | 9 | 18.3M | 1.0–121.2M | $10.45 | 11.1 | 9.6 / 23.5 / 323.7 |
| L | 11 | 23.9M | 0.2–96.0M | $13.22 | 27.0 | 19.8 / 141.5 / 336.8 |
| XL | 5 | 23.7M | 20.1–67.3M | $13.69 | 54.8 | 52.2 / 247.0 / 616.7 |
| All merged PRs | 46 (3 repos) | — | — | — | — | 13.1 / 53.1 / 401.4 |

Timing figures (launch→merge and PR→merge) cover all repos (S=8, M=17, L=14, XL=7 merged PRs). Tokens and list prices cover repo-A only. The aggregate token distribution per PR (repo-A, n=28) has p10 / p25 / p50 / p75 / p90 = 0.38 / 0.60 / 1.00 / 1.55 / 2.73 times the median (21.6M). Mean/median = 1.36.

Token mix **[observed]** is 96.1% cache read / 3.4% input (including cache writes, which Grok 4.7 prices as input without a separate fee) / 0.4% output (99.9% total due to rounding). Grok 4.7 non-Fast rates are $2 / $0.5 / $6 per million tokens (input / cache / output). Fast costs 2× (`cursor.toml`). The blended non-Fast rate is 0.961×0.5 + 0.034×2 + 0.004×6 = **$0.5725 per million tokens** (derived). As a check, 13.1M × 0.5725 = $7.50 versus $7.30 in the table. Different PR groups and rounding account for the difference.

### 6.4 Machine wall-clock time

- **Measurement.** For each `agent_id` in a PR, `agent_active_us` sums intervals between adjacent events with a gap ≤ `idle_gap` (default 10 minutes, **[assumption]**), representing time the agent was actively running. `agent_span_us` = last − first event. Both come from `UsageEvent.at`.
- **Why launch→PR is unreliable.** At least some PRs opened before the first usage row (`launch_after_pr`) **[observed]**.
- **Prediction.** Use `agent_active` quantiles by cell directly when available. With sparse data, use `tokens / throughput`, where throughput (tokens per minute) is calibrated by model and Fast setting. No Fast versus non-Fast throughput data is currently available locally **[observed]**. Only derived dashboards remain, and the raw CSV rows are unavailable. `fast_speedup` therefore defaults to `null`, which the tool reports as unknown.
- **Known calibration points [observed].** Initial code generation only, excluding review and deployment. repo-B PR3 added +7.6k lines in ≈30 minutes, and PR4 added +14.4k lines in ≈40 minutes. Sprint median PR→merge was 13 minutes and idea→prod was ≈45 minutes.
- **Breakdown by ukaf stage.** Each stage (planning / development / testing / deploy / fixes) also gets an `actor_split` with `agent_active`, `ci_wait`, and `human_wait`. This adds an actor dimension to the same additive `Story` model.

### 6.5 Human time to production

Track three distinct measures on a single timeline.

1. **`human_touch_h`** measures active human work (drafting, decisions, approval, acceptance testing). GitHub does not measure it. Use `human.touch_hours` or a default from ledger calibration (phase 3). Until then it is an **[assumption]**.
2. **`elapsed_to_prod`** is calendar time from job start to production deployment, calculated as `machine_active + ci_wait + review_wait + approval_wait + merge_to_prod`.
3. **`calendar_days`** converts (2) to workdays using `--workday` (default 8 hours). Working days and hours are configurable **[assumption]**.

| `elapsed_to_prod` component | Historical source | Available today |
|---|---|---|
| planning/spec (issue → launch) | `Pull.issue_created_at` → `agent_launch` | Yes, when there is an issue |
| machine_active | 6.4 | Yes |
| ci_wait (testing: first push → first green) | `story.py` testing stage | Yes |
| review_wait (PR open → first approval) | Review API | **No** (phase 2) |
| approval/merge wait (approval → merge) | review + `merged_at` | **Partial**. Total PR→merge is available (**[observed]** p50 13.1 / p75 53.1 / p90 401.4 min) |
| merge_to_prod (deploy + acceptance) | `Deployment`, deploy stage | Yes when deployments are available, otherwise use merge |
| approval_gate (explicit approval required before merge or deploy) | Parameter | **[assumption]** — X: 4–8 hours from `estimate.md` (manual estimate) |

### 6.6 rework_factor

Compute `list(all PR events including fixes after the first green run) / list(up to the first green run)` by cell. Flag values > 1.25 (**[assumption]** for the threshold). This month's attributed PRs accounted for 54.2% of priced usage ($1,259.01 of $2,321.11), leaving 45.8% unattributed **[observed]**. That share includes noncoding bots (automation, knowledge-work, cua) and is excluded from new-job overhead. Enter related work (snapshots, i18n, help, smoke tests) as an explicit package line (`kind: "overhead"`), as in `estimate.md`.

### 6.7 Fallback hierarchy (cold start) and shrinkage

```
Cell (repo, model, effort, fast, tier)  — n ≥ 1
  ↓ if n < 5, blend with:
(repo, model, effort, fast) normalized to the tier using a global median ratio
  ↓
(model_family, tier) across all repos
  ↓
priors.toml (author data, disclosed n=28)
```

- Weight `w = n / (n + k)`, with `k = 5` **[assumption]** to calibrate in a backtest. Blended quantile `q = w·q_cell + (1−w)·q_parent`.
- **Confidence.** `high` requires n ≥ 15, a window ≤ 45 days, the same model, and token CV < 1.0. `medium` covers n 5–14. `low` covers n 1–4 or fallback to another repo. `none` means priors only (output says "no calibration: priors only"). These thresholds are an **[assumption]** to be tested in phase 3.
- A new model, a drop in `cache_read%` of more than 5 percentage points from the profile, or an old window > 90 days lowers `confidence` one level and raises a drift flag.

### 6.8 Current calibration gaps [observed]

- **Non-Fast.** All 28 attributed PRs used Fast. The non-Fast estimate applies 0.5× list price to the same tokens (a counterfactual), so the range is marked `basis: "fast_counterfactual"` until there are ≥ 5 non-Fast PRs. Turning off Fast for cloud agents on 4 December 2026 creates a natural experiment that `calibrate` reports on as evidence accumulates.
- **Effort.** The export has 28 `grok-4.7-medium-fast` events, 61.8M tokens, and $73.78 list price without PR attribution. The what-if for `effort=medium` is therefore marked `uncalibrated`.
- **Throughput by Fast setting.** No data is available (6.4).

---

## 7. Outputs

### 7.1 Structure

Each metric is a `{p10, p50, p75, p90}` object. Money uses `*_micro` integers (as in `serialize.py`) and `*_usd` strings. Time uses `*_min`.

- **tokens** — `total`, `by_type` {`cache_read`, `input`, `cache_write`, `output`}. The types sum to total, verified by reconciliation.
- **cost** — `list` (list price), `list_non_fast`, `billed` (against the pool, see 8.3), `by_type`.
- **machine** — `active_min`, `ci_wait_min`, `wall_min`.
- **human** — `touch_h`, `elapsed_to_prod_min`, `calendar_days`, and the breakdown `planning`, `review`, `approval`, `merge_wait`, `deploy_acceptance`.
- **stages** — The five ukaf stages with `duration` and `actor_split`, integrated with `story_document`.
- **tier** — `tier_dist`, `tier_source`, `confidence`, `basis` (`cell` / `parent` / `priors` / `fast_counterfactual`).
- **risk_flags** — See 7.3.
- **assumptions** — A list of strings like `story.assumptions`, containing every **[assumption]**.

### 7.2 Example output (excerpt from the package X simulation in section 16)

```json
{
  "estimate_schema": 1,
  "job": {"id": "sz-package", "jobs": 11, "mode": "hybrid"},
  "calibration": {"hash": "sha256:…", "window": ["2026-11-04", "2026-12-03"], "cells_used": 4, "confidence": "low"},
  "tokens": {
    "total": {"p50": 262900000, "p75": 320100000, "p90": 377200000},
    "by_type_p50": {"cache_read": 252600000, "input": 8900000, "output": 1050000}
  },
  "cost": {
    "list_usd": {"p50": "$150.50", "p75": "$183.30", "p90": "$215.90"},
    "fast_on_list_usd": {"p50": "$301.00", "p75": "$366.50", "p90": "$431.90"}
  },
  "risk_flags": ["manual_estimate_gap", "large_file_context", "fast_counterfactual", "pool_exhausted"],
  "assumptions": ["tokens independent of Fast", "overhead excluded"]
}
```

The values come from the simulation in section 16 and are based on real data. The format is proposed.

### 7.3 Risk flags

| Flag | Condition | Explanation |
|---|---|---|
| `low_confidence` | confidence ≤ low | Sparse history |
| `tier_uncertain` | Probability of the most likely tier < 0.6 | Ambiguous classification |
| `wide_distribution` | p90/p50 > 2 | **[observed]** p90/p50 = 2.73 in repo-A |
| `large_file_context` | Touched file > 3,000 lines | Context or token load |
| `fast_counterfactual` | No non-Fast PRs | 6.8 |
| `effort_uncalibrated` | No cell for the effort setting | 6.8 |
| `manual_estimate_gap` | A manual estimate is supplied and differs from the tool's by more than 3× | See 16.6 |
| `pool_exhausted` / `cap_exceeded` | Insufficient pool or cap | 8.3 |
| `human_gate_policy` | `approval_gate_hours` is set | Policy governs elapsed time |
| `rework_high` | rework_factor > 1.25 | 6.6 |
| `migration` / `new_dependency` | From signals | Tend to raise the tier and human time |
| `manual_deploy` | `deploy_manual` | Manual deployment (for example, X via Chilka/RDP per `estimate.md`) |

### 7.4 Package summary

For multiple jobs, `estimate` runs deterministic Monte Carlo simulation (seed = hash of spec+calibration, 20,000 samples, independence between jobs **[assumption]**). `--correlated` gives a comonotonic upper bound. Use the simulated aggregate quantiles (see 16.3). Machine time assumes serial execution by default, with `--parallel N` for parallel execution. Human time assumes one review queue by default.

---

## 8. Dry-run semantics

### 8.1 Guarantees

1. Dry-run starts zero agents, creates zero branches or PRs, and sends zero messages.
2. Writes are limited to `--out` and the ledger when explicitly requested with `--record`.
3. Zero network access by default. GitHub is read only when `--repo` is passed (as in `report)). MCP accepts local paths only.
4. Identical spec, calibration hash, pricing hash, and `--now` produce bit-for-bit identical output.
5. Every assumption used in a calculation appears in `assumptions`.

### 8.2 Simulation inputs

- **Plan.** Break the spec into jobs and specify each tier, execution order (serial or parallel), and PR split.
- **Model.** Select `--model` from the rate card. If there is no cell, use the fallback (6.7).
- **Settings.** Fast on/off (`fast`/`non_fast` in `cursor.toml`), effort (low/medium/high when a cell exists, otherwise `uncalibrated`), and Max Mode (+20% as in `price_tokens`).
- **Pool.** `pool_list_remaining` and `on_demand_cap_remaining`.

### 8.3 Billing against the pool

```
absorbed = min(list_p, pool_remaining)
overflow = list_p - absorbed
billed   = overflow            # on-demand is billed at list price — [assumption]
if billed > on_demand_cap_remaining: flag cap_exceeded (execution may stop)
```

- **[observed]** This month's billed amount was 6.1% of list price ($141.27 of $2,321.11), reflecting the pool absorbing most of the list price. The ratio is shown for context only.
- The pool size is unpublished. `calibrate` estimates `pool_observed_list_usd` as the total list price of all `Included` rows up to the first `On-demand` row in the window. **[observed]** In earlier chat analysis, Pro+ absorbed about $1,825 in list price that month before on-demand billing started. This figure is excluded from tool constants.
- Weekly quotas (for example, Grok Bot) are absent from the CSV. The manual input `--weekly-quota-used 0.787` feeds display and flags only, with no calculation.

### 8.4 What-if table (output)

One row per scenario. Columns are `scenario`, `list p50`, `list p90`, `billed p50`, `billed p90`, `machine p50`, `Δ list vs base`, `confidence`, and `flags`.

| scenario | Source |
|---|---|
| base (as specified) | spec |
| fast=off / fast=on | `cursor.toml` ×2 |
| effort low/medium/high | Requires a cell, otherwise `uncalibrated` |
| model=… | Pricing plus fallback |
| max_mode=on | +20% in code |
| tier+1 (worst case) | Shifted `tier_dist` |
| pool=0 (all billing on-demand) | 8.3 |
| start after reset | No new pool is assumed, as explained in the output |

### 8.5 Pre-job check (`check`)

Combines `dry-run` with a gate. Exit codes are 0 / 10 over budget / 11 pool or cap / 12 confidence too low / 2 invalid input (matching the existing exit code 2).

---

## 9. Feedback loop

### 9.1 Recording

`ukaf ledger add` (or `--record`) writes one row to `estimates.jsonl` with `est_id`, `created_at` (UTC plus local time), `spec_hash`, `calibration_hash`, `pricing_hash`, outputs, and `links` (`repo`, `agent_id`, `pr`). Match actuals using `Estimate: est-…` in the PR body (like today's `Agent: bc-…`), falling back to `agent_id`.

### 9.2 Scoring

`ukaf ledger score --usage … --github-fixture|--repo …` pairs each estimate with the actual `Feature` using the same `analyze` function. It computes the following for each dimension (tokens, list, billed, machine_active, elapsed_to_prod).

- **APE** = |actual − p50| / actual. Report **MAPE**, **median APE**, and **sMAPE** (undefined when actual = 0, so skip and report those cases).
- **bias** = mean of (p50 − actual)/actual (positive means overestimation).
- **Coverage** = percentage of actuals in [p10, p90] (nominal target 80%) and [p25, p75] (50%).
- **Pinball loss** for each quantile and **tier hit-rate** (predicted tier versus measured `Feature.tier`).
- Breakdowns by tier / repo / model / mode.

### 9.3 Recalibration

`calibrate --window 60d --recency-weight 2` uses a rolling window with double weight for the second half (**[assumption]**), winsorizes at p99, and excludes `failed` PRs from the median while retaining them in `rework_factor`. The output reports the change from the previous profile. Recorded estimates retain their original values through `calibration_hash`.

### 9.4 Evidence for calibration (actual data from a manual ledger)

| Task | Agent estimate | Actual | Ratio |
|---|---|---|---|
| xAPI hub core (PR 1, run 1) | 5–6 days | 27 min | Estimate/actual ≈ 98× (midpoint 5.5 days × 8 h = 2,640 min, with 8 h per day **[assumption]**) |
| Scale rework (PR 1, run 2) | 4.5 days | 20 min | Estimate/actual ≈ 108× (4.5 × 8 h = 2,160 min, same assumption) |

These two manually estimated jobs motivate `manual_estimate_gap` and calibration from history. Measuring the tool's accuracy requires its own estimates and actuals.

---

## 10. CLI specification

```
ukaf calibrate  --usage U.csv (--github-fixture F.json | --repo owner/name ...) [--since D] [--until D]
                [--window 60d] [--recency-weight 2] [--pricing P.toml] --out cal.json [--lang en|he]
ukaf estimate   JOB.json  [--calibration cal.json | --usage U.csv --github-fixture F.json]
                [--model M] [--effort E] [--fast|--no-fast] [--max-mode] [--mode agent_only|hybrid|human_only]
                [--percentile p50|p75|p90] [--parallel N] [--correlated] [--workday 8] [--json|--md] [--out DIR] [--record]
ukaf dry-run    JOB.json  (all estimate flags) [--pool-list-remaining-usd X] [--on-demand-cap-remaining-usd Y]
                [--weekly-quota-used 0.787] [--what-if fast,effort,model,max-mode,tier+1,pool0] [--out DIR]
ukaf check      JOB.json  [--max-list-usd X] [--max-billed-usd X] [--percentile p90] [--require-confidence medium]
ukaf ledger add   --estimate est.json
ukaf ledger score --ledger estimates.jsonl --usage U.csv (--github-fixture F.json | --repo ...) [--out DIR]
```

Example

```
$ ukaf dry-run sz-package.json --calibration cal.json --pool-list-remaining-usd 0 --what-if fast
ukaf dry-run · 11 jobs · confidence: low (cells: XL n=5, L n=11, M n=9, S n=3)
                      list p50   list p90   billed p50  machine p50   human→prod p50
  base (fast=off)      $150.50    $215.90    $150.50     ~3.4 h        ~3.0 h review/merge + gates
  fast=on              $301.00    $431.90    $301.00     speedup: unknown
  flags: manual_estimate_gap, large_file_context, fast_counterfactual, pool_exhausted
ukaf <version> · sponsor the work: https://github.com/sponsors/UriBer
```

Keep the existing single sponsor line without repeated prompts.

---

## 11. MCP tool specification

All tools use `structured_output=True`, accept local paths, and return `ToolError` for invalid input, following the existing tools.

| Tool | Main inputs | Output |
|---|---|---|
| `estimate_job` | `job` (object or path), `calibration` (path) or `usage_csv`+`github_fixture`, `percentile?` | Estimate (7.1) |
| `dry_run_job` | Same as above plus `pool_list_remaining_usd?`, `on_demand_cap_remaining_usd?`, `what_if[]?` | Estimate + `what_if[]` + `plan` |
| `calibration_status` | `calibration` | Window, `cells[]` (n, confidence), `pool_observed_list_usd`, drift |
| `record_estimate` | `estimate`, `ledger` | `est_id` |
| `score_estimates` | `ledger`, `usage_csv`, `github_fixture` | MAPE, bias, coverage |

Input for `dry_run_job`

```json
{
  "job": {"id": "sz-f2", "repo": "repo-A", "tier": "L", "model": "grok-4.7", "fast": false},
  "calibration": "/abs/path/cal.json",
  "pool_list_remaining_usd": 0,
  "what_if": ["fast", "max_mode", "tier+1"]
}
```

Output excerpt

```json
{
  "estimate_schema": 1,
  "tier": {"value": "L", "source": "explicit", "dist": {"L": 1.0}},
  "confidence": "medium",
  "tokens": {"total": {"p50": 23090000}},
  "cost": {"list_usd": {"p50": "$13.22"}, "billed_usd": {"p50": "$13.22"}},
  "what_if": [
    {"scenario": "fast=on", "list_usd": {"p50": "$26.44"}, "delta_list_usd": "$13.22"},
    {"scenario": "tier+1", "list_usd": {"p50": "$13.69"}, "delta_list_usd": "$0.47"}
  ],
  "risk_flags": ["pool_exhausted", "fast_counterfactual"]
}
```

The L non-Fast p50 list price is **[observed]**, Fast ×2 comes from `cursor.toml`, and the XL p50 of $13.69 is **[observed]**.

The proposed rule in the agent skill (`skills/ukaf-cli/SKILL.md`) is “Before starting a job above tier M, call `estimate_job`. If p90 exceeds the user's budget, stop and ask.” This is advisory. Commercial Ukaf handles enforcement.

---

## 12. Data schema

### 12.1 `calibration.json`

```json
{
  "estimate_schema": 1,
  "built_at": "2026-12-04T16:00:00+02:00",
  "source": {"usage_rows": 15755, "usage_sha256": "…", "prs": 48, "attributed_prs": 45},
  "window": {"start": "2026-11-04", "end": "2026-12-03"},
  "pricing_sha256": "…",
  "token_mix": {"cache_read": 0.961, "input": 0.034, "output": 0.004},
  "pool_observed_list_usd": null,
  "cells": [{
    "key": {"repo": "repo-A", "model": "grok-4.7-high-fast", "effort": "high", "fast": true, "tier": "L"},
    "n": 11,
    "tokens": {"p10": 0, "p50": 0, "p75": 0, "p90": 0},
    "list_micro": {"p50": 0, "p90": 0},
    "non_fast_list_micro": {"p50": 0, "p90": 0},
    "agent_active_min": {"p50": 0, "p90": 0},
    "pr_to_merge_min": {"p50": 19.8, "p75": 141.5, "p90": 336.8},
    "rework_factor": {"p50": 1.0}
  }]
}
```

The zero values are schema placeholders. See table 6.3 for actual values.

### 12.2 Bundled `priors.toml`

```toml
[source]
note = "ukaf author data, grok-4.7-high-fast, 2026-11-04..2026-12-03, n=28 attributed PRs"
[token_mix]
cache_read = 0.961
input = 0.034
output = 0.004
[tier.S]   # list_usd non-Fast p50 — [observed]
list_nonfast_p50 = 7.30
[tier.M]
list_nonfast_p50 = 10.45
[tier.L]
list_nonfast_p50 = 13.22
[tier.XL]
list_nonfast_p50 = 13.69
[ratios]   # quantile ratio to p50, n=28
p10 = 0.38
p25 = 0.60
p75 = 1.55
p90 = 2.73
```

The priors contain aggregate data without customer or project names, in line with the publication policy.

### 12.3 `estimates.jsonl` (ledger)

One object per line with `est_id`, `created_at`, `spec_hash`, `calibration_hash`, `pricing_hash`, `job`, `outputs`, `links`, and `actuals`. The `score` command populates actuals in a separate `scores.json` file. The ledger is append-only.

### 12.4 Core dataclass changes

Add four fields to `Feature` (see the calibration model in section 6 and the existing code), and add `first_review_at` and `approved_at` to `Pull` (phase 2). New fields have defaults to preserve existing signatures.

---

## 13. Edge cases

1. **No history** → Use priors only, set `confidence: none`, derive the range from global p10/p90 ratios, and show an explicit message.
2. **Measured PR tier differs from the prediction** → Count it in `tier hit-rate` and retain the recorded estimate.
3. **Unlisted model** → Use `[default]` in `cursor.toml` (`used_default=true`), raise a flag, and lower `confidence`.
4. **Usage row without tokens / `Included` / `Free`** → As today, calculate list price and set billed amount to 0. The 2,431 rows without a known list price (`lp_unknown`, 177.4M tokens) **[observed]** are excluded from calibration.
5. **Two list-price totals** ($2,321.11 in the dashboard for priced usage only and $2,425.24 in `ukaf report` with default pricing for unrecognized rows) → Always show the pricing hash used for the calculation.
6. **Mixed Fast and non-Fast in a cell** → Separate by `fast` in the key. Use the counterfactual until then.
7. **PR opened before execution** (`launch_after_pr`) → Use `agent_active` in place of launch→PR.
8. **Multiple agents in one PR** → Sum `agent_active` over the union of intervals, excluding gaps in the overall span.
9. **Revert or incident** → Mark `failed`, exclude from median cost to ship, and include in `rework_factor`.
10. **Outliers** (0.2M and 121.2M in repo-A) → Winsorize only at p99 for the mean and retain raw quantiles.
11. **Unknown pool allowance** → If `pool_list_remaining_usd` is omitted, report only `list` and omit `billed`.
12. **Time zones** → Use UTC internally and display in `--tz` (default local). Omitting `--now` affects determinism only in the “start after reset” display.
13. **Max Mode** → Apply +20% in `price_tokens` without double-counting it with Fast.
14. **Hebrew RTL** → Use right-to-left text in `--lang he` output and left-to-right numbers and code, as in report output.
15. **Team token rate** → Use `--team-token-rate` as in `report`.
16. **Package with dependencies** → Order by `depends_on`. Waiting for human approval (`approval_gate_hours`) adds calendar time but no cost.

---

## 14. Testable acceptance criteria

- **AC1** Running `estimate` on `examples/usage.csv` + `examples/github.json` + an S job returns valid JSON with `p10 ≤ p50 ≤ p75 ≤ p90` for every metric.
- **AC2** `tokens.by_type` sums to `tokens.total` at every quantile (new reconciliation identity).
- **AC3** `fast_on.list = 2 × fast_off.list` for `fast`/`non_fast` pairs defined as 2× in `cursor.toml` (Grok 4.7). Other pairs use the table's rates and are marked accordingly.
- **AC4** `dry-run` writes only to `--out`, opens no sockets (test with network access blocked), and returns identical output on two runs.
- **AC5** `check` returns 0/10/11/12/2 under the specified conditions, with tests for every code.
- **AC6** With no cell, the tool returns `confidence: none`, `basis: priors`, and a message without crashing.
- **AC7** `ledger score` on 3 estimates and 3 known PRs returns MAPE, bias, and coverage that match the hand calculations in the test.
- **AC8** The same spec and calibration produce bit-identical output (stable seed).
- **AC9** All five MCP tools appear in `tools/list`, and `estimate_job` returns structured output matching the schema (test in the style of `tests/test_mcp_server.py`).
- **AC10** `--lang he` returns Hebrew labels while retaining the JSON keys.
- **AC11** For the 11-job package, aggregate p50 **exceeds** the sum of medians for a right-skewed distribution (property test on section 16 data).
- **AC12** `ruff check`, `ruff format --check`, and `pytest` pass. `dependencies = []` stays empty and MCP stays in the extra.
- **AC13** Every **[assumption]** appears in the output's `assumptions`.

---

## 15. Release phases

| Phase | Scope | Exit criteria |
|---|---|---|
| **P0 — Measurement** | Extend `Feature` (tokens by type, `agent_active_us`, non-Fast), add `ukaf calibrate` and `calibration.json`, and report calibration findings | New reconciliation identities pass and the full CSV reproduces table 6.3 |
| **P1 — Estimation** | `estimate` (single job and package), priors, confidence, flags, MCP `estimate_job` and `calibration_status` | AC1,2,6,8,9 |
| **P2 — Dry-run** | `dry-run`, what-if, pool/on-demand, `check`, exit codes, and Review API for the human-time breakdown | AC3,4,5 |
| **P3 — Feedback** | `ledger`, `score`, MAPE/bias/coverage, recalibration, improved automatic classification, and threshold calibration (k, 3,000 lines, 1.25) | AC7 and backtest on ≥ 30 PRs |
| **P4 — Commercial** | Orchestrator gate, routing across pools, scheduled calibration, and benchmarking (outside ukaf-cli) | — |

P0 validates the measurement approach. Calibrated machine-time estimates require the full data. The raw CSV is currently unavailable locally, and only derived dashboards are available.

---

## 16. Worked example — package X A+B (F1–F10 + MOS)

### 16.1 Input

11 jobs with **predicted** tiers from the manual estimates in `estimate.md). F1 XL · F2 L · F3 L · F4 M · F5 S · F6 S · F7 S · F8 M · F9 S–M · F10 S · B (repeat MOS phases 1–5) L–XL. Model `grok-4.7`, Fast off, `mode: hybrid`, repo `repo-A`. Overhead (snapshots, i18n, help, smoke tests) is **excluded** from the calculation and listed separately.

### 16.2 Cost per job (non-Fast, p50, **[observed]** in table 6.3)

| Job | tier | list p50 |
|---|---|---:|
| F1 | XL | $13.69 |
| F2, F3 | L | $13.22 each |
| F4, F8 | M | $10.45 each |
| F5, F6, F7, F10 | S | $7.30 each |
| F9 | S–M | $7.30–$10.45 |
| B | L–XL | $13.22–$13.69 |
| **Sum of medians** | | **$110.75–$114.37** |

### 16.3 Aggregate simulation

Monte Carlo uses 20,000 samples and seed 7. Each job equals the tier median price × a multiplier sampled from 28 repo-A PR-to-median ratios (**[assumption]** of independence). Use the higher tier for S–M and L–XL, so F9=M and B=XL. The simulation runs in a local prototype.

| | p10 | p50 | p75 | p90 |
|---|---:|---:|---:|---:|
| list non-Fast | $103.4 | **$150.5** | $183.3 | $215.9 |
| list Fast (×2) | $206.8 | $301.0 | $366.5 | $431.9 |
| Tokens (M) | — | 262.9 | 320.1 | 377.2 |

A right tail (mean/median = 1.36) explains the difference from the sum of medians. At aggregate p50, the token mix is 252.6M cache read · 8.9M input · 1.05M output (using the 96.1/3.4/0.4 mix).

### 16.4 Overhead and comparison with the earlier chat estimate

`estimate.md` gives a manual, uncalibrated overhead estimate of $60–180. p50 $150.5 + $60–180 = **$210–330** (midpoint ≈ $270, as stated in chat). p90 $215.9 + $180 ≈ **$396**, close to the chat estimate of “up to $400–500.” The tool reports overhead as a separate line item.

### 16.5 Time

- **Machine (serial, p50 `launch→merge` by tier, all repos).** Low 167.0 min (2.8 h) = XL 54.8 + L 27.0×2 + B(L) 27.0 + M 11.1×2 + F9(S) 1.8 + S 1.8×4. High 204.1 min (3.4 h) = ... + B(XL) 54.8 + F9(M) 11.1. Launch→merge includes human waits, so measured `agent_active` alone will be lower (P0).
- **Human PR→merge (p50, serial, one review queue).** Low 141.8 min (2.4 h) and high 181.6 min (3.0 h). Tail p90 per PR is XL 616.7 min (≈10.3 h), L 336.8 min, and M 323.7 min. Merges wait overnight or over the weekend **[observed]**. Display `elapsed_to_prod` as p50 and p90 per PR, without summing p90 values.
- **Package X policy [assumption].** `estimate.md` requires explicit approval to merge or deploy. The manual estimate of `approval_gate_hours` = 4–8 hours raises `human_gate_policy`. Uri's 18–28 hours in hybrid mode (`estimate.md`) are a **manual** estimate. `human.touch_h` remains uncalibrated.

### 16.6 Gap against the manual estimate

| | Manual (`estimate.md`) | Calibrated (tool) |
|---|---|---|
| Agent-only, A+B | 51.5–77 hours | 2.8–3.4 hours (launch→merge p50, serial) |
| Ratio | | ≈15–28× |

The tool reports `manual_estimate_gap` and shows the basis of each estimate. The manual estimate includes review cycles, CI, and smoke tests. The history covers PRs that were already well specified. `ledger score` is intended to resolve the discrepancy once the package has run once.

### 16.7 Result (dry-run with `--pool-list-remaining-usd 0`, all usage on-demand until 18 December 2026 per chat data)

| Scenario | list p50 | list p90 | billed p50 | Note |
|---|---:|---:|---:|---|
| base, non-Fast | $150.5 | $215.9 | $150.5 | Full overflow, `cap_exceeded` (on-demand $101.09 against $100 per chat) |
| Fast on | $301.0 | $431.9 | $301.0 | Speedup unknown |
| tier+1 | ≥ $150.5 | — | — | Based on `tier_dist` |
| effort=medium | — | — | — | `uncalibrated` |

The tool recommends starting after the on-demand reset (18 December 2026) with non-Fast and reports `low` confidence (S n=3, XL n=5).

---

## 17. Assumptions, risks, and open questions

**Assumptions.** k=5 for shrinkage, `idle_gap` of 10 min, threshold of 3,000 lines and +0.15 probability, rework threshold of 1.25, overflow billed at list price, independence between jobs, an 8-hour workday, an `approval_gate` of 4–8 hours for X, and unchanged token counts with Fast.

**Risks**

- The distribution is wide. p90/p50 = 2.73, so even with calibration p90 is ~3× the median.
- All observed data used Fast. Non-Fast estimates use counterfactual pricing.
- Clean machine-time measurements are currently unavailable (6.4). The raw CSV is unavailable locally.
- Tier is a weak predictor (13.1 / 18.3 / 23.9 / 23.7M). P3 may add signals such as very large files, layers, and migrations.
- Billing depends on the plan and its unpublished pool size, which requires input to predict.

**Questions for Uri.** (1) What hourly rate should convert human hours to cost? (2) Should the `approval_gate` for X be the default or apply only to certain projects? (3) Should the public package ship aggregate priors without names? (4) Should the skill expose `check` to agents by default?

**Data sources.** Cursor export from 4 November–3 December 2026 (15,755 rows, $2,321.11 priced / $141.27 billed), local dashboard (`*.json`) with attributed PRs, lead times, and sloc/tier, local `estimates-ledger.md` and `estimate.md`, `UriBer/ukaf-cli@6adf974`, and `cursor.toml` (Cursor pricing on 3 December 2026).

---

## 18. Binding decisions (Uri, 4 December 2026) — override sections 0–17

| # | Decision | Effect on the design |
|---|---|---|
| D1 | The **human hourly rate** is configurable and defaults to **$50/h** (`--human-rate`, `UKAF_HUMAN_RATE_USD`, `[check] human_rate_usd_per_hour`). | Answers question (1) in section 17. Human hours are converted to dollars in all three variants. |
| D2 | **Approval gate** in `ukaf check`. An estimate above the threshold requires approval. Default **$30 per job**. Precedence is **flag > env > config > default** (`--approval-threshold`, `UKAF_APPROVAL_THRESHOLD_USD`, `[check] approval_threshold_usd`). | The gate applies **only in store mode** (`ukaf check` without `--dry-run`). Interactive runs prompt y/N. Non-interactive runs or `--json` return exit 3 and `"approval_required": true`. With `--dry-run`, the approval gate never runs: no prompt, exit 0, and the informational field `would_require_approval`. This replaces the hours-based `approval_gate` in section 17 and resolves question (2). |
| D3 | **Estimation by induction** generalizes from completed jobs using tier, files/SLOC, repo, model, and effort, with similarity weighting and shrinkage toward global priors. It must work with zero history. | Replaces the exact-cell hierarchy in section 6.7. Instead of the cell key `(repo, model, effort, fast, tier)`, use kernel weighting over feature distance, `n_eff = Σw`, and `w = n_eff/(n_eff+k)` for blending with the prior. With zero history, use priors only and set `confidence: none`. |
| D4 | **Fast is a billing multiplier.** Token counts stay fixed and prices change. Dry-run what-if shows Fast alongside model and effort variants. | Makes the assumption in 6.2 binding. Fast and non-Fast share the same token counts for every variant. |
| D5 | **Ship three interfaces.** `ukaf check` (estimate and dry-run what-if), MCP tool **`check_estimate`** on the existing server, and agent skill `skills/ukaf-check/SKILL.md` instructing agents to run the check before work and respect the gate. | The separate `estimate` and `dry-run` commands from section 10 merge into `check` (`--what-if` for the table). The five MCP tools from section 11 are reduced to `check_estimate` at this stage. Answers question (4). |
| D6 | **`ukaf calibrate`** learns from completed ledger jobs by comparing actuals with estimates and updates parameters and priors. | The ledger (section 12.3) moves into P1. `check --store` records an estimate and rows with `actual` feed `calibrate`. |
| D7 | **Three variants for every estimate** — agent-only, human-only, and hybrid (**baseline**). | The output contains `variants.{agent_only,human_only,hybrid}`. The gate and summary use the hybrid variant. |

**First PR scope (P0+P1, per D1–D7).** `ukaf check` (estimation, what-if, and approval gate), `ukaf calibrate` (from the ledger or a completed jobs file), MCP `check_estimate`, the skill, bundled priors (aggregate data only, without names, resolving question (3) as a configurable default), tests, and a README section. The scope excludes extending the core `Feature` (tokens by type, `agent_active_us`), plan-pool billing, the Review API, automatic agent execution, and publication to PyPI or the MCP Registry. The Cursor long-context multiplier (>256k) is included in a follow-up commit in PR #6.

### Additional decisions (Uri, 4 December 2026, after PR #6)

- **The gate uses agent cost only.** Uri explicitly confirmed the existing behavior. The comparison uses baseline hybrid agent cost at `gate_quantile` (default p75) against the threshold (default $30). Human hours are excluded because at $50/h they alone would exceed $30 for almost every job. The long-context what-if reprices the same estimated tokens and shows the hypothetical threshold result.
- **Retain the aggregate spend figures** in `docs/check-design.md`.

### Long-context pricing (4 December 2026)

The long-context multiplier is included in a follow-up commit in PR #6 without a force-push. In Cursor, when Grok 4.7 **input exceeds 256,000 tokens**, the entire request costs 2× the standard list price, up to a 500k context window. Fast costs 3× standard (1.5× Fast). The rates cover input, cache reads, and output. The published 500k SKUs already use those prices. The xAI Grok API bills the entire request at 2× once the prompt reaches 200,000 tokens. ukaf prices Cursor usage using Cursor's threshold in the bundled rate card. Model-specific rules are configured in the rate card. [Cursor Grok 4.7](https://cursor.com/docs/models/grok-4-7) · [Cursor models and pricing](https://cursor.com/docs/models-and-pricing) · [xAI API pricing](https://docs.grok.com/developers/pricing)

Cursor leaves the threshold treatment of cache reads unspecified. The rate card defaults to `prompt`, which counts uncached input, cache writes, and cache reads. A custom model rule can use `input` to count uncached input and cache writes only. Aggregated CSV rows do not expose individual request context sizes. When the row's total prompt is ≤ the threshold, long-context pricing does not apply. Rows above the threshold carry `unknown` status and show a range from regular list price to long-context list price. Their listed prices feed reconciliation, and the report upper bound prices all tokens on those rows at long-context rates.

### Scope change (Uri, 4 December 2026) — no caching

Cache-ratio features and variants, cache hit-rate measurement, and integration with the Langfuse/LiteLLM POC are out of scope. The token mix, including cache reads, remains solely a pricing constant in the priors. It is excluded from inputs and what-if scenarios. The focus is a stable, tested `ukaf check` dry-run, including estimation and what-if, with Fast as a billing multiplier and the approval gate in store mode.

### Task types and runbook-compatible output (December 2026)

Requested by the first multi-agent pilot, where verification-only tasks were overestimated. `Job.task_type` (Feature, Bug, Security, Documentation, Verification, Review) is optional. It multiplies the tier token median by a bundled, uncalibrated factor from `priors.toml` and adds a mismatch distance of 0.6 to the similarity kernel, so completed jobs of the same type dominate the history weights. Calibration divides each observation by its task multiplier before fitting tier and effort medians, so Verification history never lowers the Feature baseline. Jobs without a task type produce the same numbers as before. No XS tier is added, because the runbook `complexity_tier` enum is S, M, L, XL. The additive `cost_estimate` object maps `confidence: none` to `low` and `basis` to `historical` or `heuristic`, and caps confidence at `low` when the model is unpriced or no completed job shares the task type.
