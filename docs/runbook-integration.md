# Using ukaf-cli with the DI2OPS runbook cost records

This page maps `ukaf check` and `ukaf calibrate` output to the pre-task `cost_estimate` record and the retro scorecard cost table used by the DI2OPS multi-agent Scrum runbook. Every example below runs as written with synthetic data.

## Scope, honestly

- ukaf-cli estimates in tokens and USD from bundled priors and from the completed jobs you record. It does not read prompts or code.
- The Cursor usage export is read by `ukaf report`. Actuals for other vendors come from the provider's own usage report and are recorded with `ukaf calibrate`.
- `estimated_cost_usd` is the agent cost at **list price** (the hybrid baseline, p50). A provider's billed cost can differ from list price (discounts, plan pools, cache behavior), so compare token variance first when billed and list cost disagree.
- Actual tokens must be the total (input, cache reads and writes, output), because the priors were fitted on totals.
- The bundled task-type multipliers are uncalibrated until completed jobs of that type are recorded. The record says so in `note` and caps confidence at `low`.

## 1. Pre-task estimate: `cost_estimate`

Run the check before work starts and store it, with the task's own ID:

```bash
ukaf check --store --tier S --task-type Verification --id REQ-DEMO-1 --runbook-json
```

`--runbook-json` prints only the `cost_estimate` object. The same object is under `cost_estimate` in `ukaf check --json` and in the MCP `check_estimate` result. Example output:

```json
{
  "estimated_tokens": 3930000,
  "estimated_cost_usd": 2.252177,
  "confidence": "low",
  "basis": "heuristic",
  "estimator": "ukaf-cli",
  "estimator_version": "0.1.0",
  "assumed_model": "grok-4.7",
  "complexity_tier": "S",
  "task_type": "Verification",
  "note": "No similar completed jobs: bundled priors only. No completed Verification jobs in the history: the task-type multiplier is an uncalibrated assumption. Cost is the hybrid-baseline agent p50 at list price; actual cost source is recorded separately."
}
```

| Runbook field | ukaf-cli source | Notes |
| --- | --- | --- |
| `estimated_tokens` | `estimate.tokens.p50` | Total tokens, integer |
| `estimated_cost_usd` | `estimate.agent_cost_micro.p50` / 1,000,000 | Agent list price at p50, a number. Human hours are not included |
| `confidence` | `estimate.confidence` | `none` is reported as `low`. Also capped at `low` when the model has no rate-card row or no completed job shares the task type. `medium` and `high` need at least 5 and 15 similar completed jobs |
| `basis` | `estimate.basis` | `history` becomes `historical`, `priors` becomes `heuristic`. ukaf-cli never emits `vendor_quote`, `manual` or `not_estimated`: use those yourself when you did not run ukaf-cli |
| `estimator`, `estimator_version` | fixed `ukaf-cli`, package version | |
| `assumed_model` | `job.model` | Default `grok-4.7` |
| `assumed_vendor` | rate-card row | Present only when a bundled vendor row priced the model (OpenAI, Anthropic, Google). For Cursor-table models add the vendor yourself |
| `task_type` | `job.task_type` | Feature, Bug, Security, Documentation, Verification, Review |
| `complexity_tier` | `job.tier` | S, M, L, XL (there is no XS) |
| `estimated_at` | not produced | The CLI is deterministic and offline: add the timestamp when you attach the record |
| `note` | generated | Lists the caveats above that apply |

The estimate is made before work and is not revised to fit the result. Run `ukaf check` again only when scope changes, and keep both records.

## 2. Actuals: `actual_cost` and `actual_source`

After the work, record the actual against the same ID:

```bash
ukaf calibrate --add-actual REQ-DEMO-1 --tokens 4600000 --agent-cost-usd 2.60 --actual-source provider_reported --json
```

The JSON result has an `actual_cost` object in the runbook shape:

```json
{"actual_tokens": 4600000, "actual_cost_usd": 2.6, "source": "provider_reported"}
```

| `--actual-source` value | Use it when | What ukaf-cli does |
| --- | --- | --- |
| `cursor_export_ukaf_cli` | The numbers come from a Cursor usage export read with ukaf-cli | Recorded and used for calibration |
| `provider_reported` | The numbers come from the provider's own usage report (any vendor) | Recorded and used for calibration |
| `not_measured` | No usage data exists | Recorded with the reason and no tokens; calibration skips it |

```bash
ukaf calibrate --add-actual REQ-DEMO-2 --actual-source not_measured --not-measured-reason "local run, no usage export" --json
```

```json
{"actual_tokens": null, "actual_cost_usd": null, "source": "not_measured", "not_measured_reason": "local run, no usage export"}
```

For a whole sprint, put one row per task in a JSONL or CSV file (`job_id`, `tokens`, optional `agent_cost_usd`, `human_hours`, `source`; no other fields) and run `ukaf calibrate --usage-file provider-usage.csv`. A missing job ID or invalid row rejects the whole file and leaves the ledger untouched.

## 3. Retro cost table (scorecard Part C)

`examples/retro_table.py` joins the stored estimates and the actuals in your ledger and prints the Part C table:

```bash
python3 examples/retro_table.py
```

```text
| Task | Type | Tier | Estimated USD | Actual USD | Cost variance % | Estimated tokens | Actual tokens | Source |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| REQ-DEMO-1 | Verification | S | 2.25 | 2.60 | +15.4 | 3,930,000 | 4,600,000 | provider_reported |
| REQ-DEMO-2 | Feature | M | 10.49 |  |  | 18,300,000 |  | not_measured |

Not measured: REQ-DEMO-2 (local run, no usage export)

MdAPE 15.4% · within +/-25%: 100% · total variance +15.4%
```

`python3 examples/retro_table.py --json` prints the `cost_estimation` object of the runbook agent retro scorecard instead:

| Scorecard field | Computed as |
| --- | --- |
| `tasks[].task_id` | the `--id` of the check |
| `tasks[].task_type`, `complexity_tier`, `vendor`, `model` | from `cost_estimate` (`assumed_vendor` becomes `vendor`) |
| `tasks[].estimated_cost_usd`, `estimated_tokens` | from `cost_estimate` |
| `tasks[].actual_cost_usd`, `actual_tokens` | from the actual; `null` when not measured |
| `tasks[].actual_source` | the `--actual-source` value (`provider_reported` for older rows without one) |
| `tasks[].cost_variance_pct` | (actual cost − estimated cost) / estimated cost × 100; positive means over the estimate |
| `tasks[].token_variance_pct` | the same formula on tokens |
| `total_estimated_cost_usd`, `total_actual_cost_usd`, `cost_variance_pct` | over tasks that have an actual cost |
| `median_absolute_pct_error` | median of the absolute cost variances |
| `share_within_25_pct` | share of tasks with absolute cost variance of at most 25, from 0 to 1 |

The script leaves `variance_cause` and `calibration_findings` to the Retro, because attributing an error to the estimate or to the execution needs rework, loop and scope-change evidence that is not in the ledger. Findings need at least three tasks in a group, so group by `task_type`, `complexity_tier` and `model` before proposing an adjustment.

## 4. Closing the loop

Recorded actuals feed `ukaf calibrate`, which refits the tier, effort and token ratios and the task-type similarity weights. The next `ukaf check` then raises confidence as similar completed jobs accumulate. `ukaf calibrate --only-source provider_reported` fits on one source only, so Cursor-export and provider-reported rows can be compared fairly. The calibration file and ledger default to `~/.config/ukaf/`.
