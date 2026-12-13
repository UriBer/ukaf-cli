---
name: ukaf-check
description: Estimate coding-agent job costs before starting, compare agent-only, human-only, and hybrid work, respect the human approval gate, and record completed jobs for calibration.
---

# ukaf-check

Explore options freely with `ukaf check --dry-run --json --tier S` or the local MCP tool `check_estimate` with `dry_run: true`. Dry-run includes a what-if table and reports the threshold result in `would_require_approval` for information. Choose the tier for the planned work, set `--task-type` (Feature, Bug, Security, Documentation, Verification, or Review) when the job is not new feature work, and include the expected files, SLOC, repository, model, effort, and Fast setting when known.

Report the agent-only, human-only, and hybrid costs and human hours. Use the hybrid estimate as the baseline and include the confidence and the agent cost used by the gate.

Before starting the job, run `ukaf check --store --json --tier S` or call `check_estimate` with `store: true` (the default), using the inputs for the chosen option. If `approval_required` is true, stop and ask the human for approval before starting. CLI exit code 3 indicates a pending or declined approval. Never pass `--approved` without explicit human approval. Resolve invalid inputs (exit 2) before proceeding.

Use the job ID from the stored estimate, or supply one with `--id JOB_ID` in the CLI. After completion, record the measured total token count with `ukaf calibrate --add-actual JOB_ID --tokens N`. Include `--human-hours H` and `--agent-cost-usd USD` when measured. Use the same ledger path for both commands if you overrode the default. You can also calibrate from completed jobs with `ukaf calibrate --jobs completed.jsonl`.
