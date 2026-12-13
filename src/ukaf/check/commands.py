"""Argument parsing and local I/O for check and calibrate."""

import argparse
import json
import sys
import tomllib
from pathlib import Path
from uuid import uuid4

from ukaf.check.calibrate import fit, write_calibration
from ukaf.check.config import QUANTILES, load_settings
from ukaf.check.estimate import estimate
from ukaf.check.ledger import (
    append_row,
    completed_document,
    distinct_paths,
    prepare_actual,
    read_completed,
    unique_jobs,
)
from ukaf.check.model import Job
from ukaf.check.priors import DEFAULT_MODEL, EFFORTS, TASK_TYPES, TIERS, load_priors, prior_parameters
from ukaf.check.render import render_check
from ukaf.pricing import load_pricing
from ukaf.serialize import dumps_json


def add_commands(sub):
    check = sub.add_parser(
        "check",
        help="estimate a job: --store (default) records it and applies the gate; --dry-run explores without storing",
    )
    calibrate = sub.add_parser("calibrate", help="fit token and hybrid human-hours estimates from completed jobs")
    for parser in (check, calibrate):
        parser.add_argument(
            "--config", type=Path, help="TOML config (UKAF_CONFIG, then ./ukaf.toml or ~/.config/ukaf/config.toml)"
        )
        parser.add_argument("--ledger", type=Path, help="job ledger (UKAF_LEDGER, default ~/.config/ukaf/ledger.jsonl)")
        parser.add_argument(
            "--calibration",
            type=Path,
            help="calibration file (UKAF_CALIBRATION, default ~/.config/ukaf/calibration.json)",
        )
        parser.add_argument("--json", action="store_true", help="write JSON output")
    check.set_defaults(handler=run_check)
    check.add_argument("--tier", choices=TIERS, help="job size tier (required unless set in the job file)")
    check.add_argument(
        "--task-type",
        dest="task_type",
        help=f"task type, case-insensitive ({', '.join(TASK_TYPES)}); omit to keep tier-only estimates",
    )
    check.add_argument("--files", type=int, help="expected number of changed files")
    check.add_argument("--sloc", type=int, help="expected changed lines of source code")
    check.add_argument("--repo", help="repository identifier")
    check.add_argument("--model", help=f"agent model (default {DEFAULT_MODEL})")
    check.add_argument("--effort", choices=EFFORTS, help="agent effort (default medium)")
    check.add_argument(
        "--fast", action=argparse.BooleanOptionalAction, help="enable or disable Fast pricing (default off)"
    )
    check.add_argument("--pricing", type=Path, help="use a custom pricing TOML file")
    check.add_argument("--job", type=Path, help="read job inputs from a JSON or TOML file")
    check.add_argument("--id", help="job ID (generated in --store mode if omitted)")
    check.add_argument("--human-rate", help="human hourly rate in USD (UKAF_HUMAN_RATE_USD, default 50)")
    check.add_argument(
        "--approval-threshold", help="agent cost threshold in USD (UKAF_APPROVAL_THRESHOLD_USD, default 30)"
    )
    check.add_argument("--gate-quantile", choices=QUANTILES, help="agent cost quantile used by the gate (default p75)")
    check.add_argument(
        "--dry-run", action="store_true", help="explore options without storing anything or requiring approval"
    )
    check.add_argument(
        "--what-if", action="store_true", help="compare models, effort, and Fast pricing (on in dry-run)"
    )
    check.add_argument("--what-if-model", action="append", help="choose an alternative model (repeatable)")
    check.add_argument(
        "--runbook-json",
        action="store_true",
        help="print only the DI2OPS runbook cost_estimate object as JSON (implies --json)",
    )
    check.add_argument("--non-interactive", action="store_true", help="skip the approval prompt")
    check.add_argument("--approved", action="store_true", help="indicate explicit human approval")
    check.add_argument("--store", action="store_true", help="record the estimate and apply the approval gate (default)")
    check.add_argument("--record", dest="store", action="store_true", help=argparse.SUPPRESS)
    calibrate.set_defaults(handler=run_calibrate)
    calibrate.add_argument(
        "--jobs", type=Path, help="read completed jobs from a JSONL file (default source is the ledger)"
    )
    calibrate.add_argument("--add-actual", metavar="JOB_ID", help="record actuals for an estimate in the ledger")
    calibrate.add_argument("--tokens", type=int, help="actual total tokens (required with --add-actual)")
    calibrate.add_argument("--human-hours", help="actual human hours for --add-actual")
    calibrate.add_argument("--agent-cost-usd", help="actual agent cost in USD for --add-actual")


def _read_job(path):
    if path is None:
        return {}
    if path.suffix.lower() == ".toml":
        with path.open("rb") as handle:
            return tomllib.load(handle)
    with path.open(encoding="utf-8") as handle:
        document = json.load(handle)
    if not isinstance(document, dict):
        raise ValueError("job must be an object")
    return document


def run_check(args):
    if args.dry_run and args.store:
        raise ValueError("--dry-run cannot be combined with --store")
    if args.dry_run and args.approved:
        raise ValueError("--dry-run cannot be combined with --approved; use --store for approval")
    store_mode = not args.dry_run
    settings = load_settings(
        config=args.config,
        ledger=args.ledger,
        calibration=args.calibration,
        approval_threshold_usd=args.approval_threshold,
        human_rate_usd=args.human_rate,
        gate_quantile=args.gate_quantile,
    )
    job = _read_job(args.job)
    job.update({name: getattr(args, name) for name in Job.__dataclass_fields__ if getattr(args, name) is not None})
    if store_mode and job.get("id") is None:
        job["id"] = uuid4().hex
    if store_mode:
        distinct_paths(settings.ledger, settings.config, settings.calibration, args.job, args.pricing)
    document = estimate(
        job,
        settings,
        dry_run=args.dry_run,
        what_if=args.what_if,
        what_if_models=args.what_if_model,
        pricing=args.pricing,
    )
    document["approved"] = args.approved
    prompt = (
        document["approval_required"]
        and not args.approved
        and not args.json
        and not args.runbook_json
        and not args.non_interactive
        and sys.stdin.isatty()
        and sys.stdout.isatty()
    )
    if prompt:
        print(render_check(document))
        try:
            document["approved"] = input("Approve? [y/N] ").strip().lower() in {"y", "yes"}
        except (EOFError, KeyboardInterrupt):
            print()
        print("Approved." if document["approved"] else "Approval not granted.")
    if store_mode:
        append_row(settings.ledger, document)
    if not prompt:
        if args.runbook_json:
            print(dumps_json(document["cost_estimate"]), end="")
        elif args.json:
            print(dumps_json(document), end="")
        else:
            print(render_check(document))
    return 3 if document["approval_required"] and not document["approved"] else 0


def run_calibrate(args):
    settings = load_settings(config=args.config, ledger=args.ledger, calibration=args.calibration)
    distinct_paths(settings.calibration, settings.ledger, settings.config, args.jobs)
    card = load_pricing()
    prior = prior_parameters(load_priors())
    history = []
    ledger_selected = settings.sources["ledger"] != "default"
    if args.jobs is None or ledger_selected or args.add_actual is not None:
        if settings.ledger.exists() or ledger_selected or args.add_actual is not None:
            history.extend(read_completed(settings.ledger, card, skip_pending=True))
    if args.jobs is not None:
        history.extend(read_completed(args.jobs, card))

    added = None
    if args.add_actual is not None:
        distinct_paths(settings.ledger, settings.config, args.jobs)
        added = prepare_actual(
            settings.ledger,
            args.add_actual,
            {
                "tokens": args.tokens,
                "human_hours": args.human_hours,
                "agent_cost_usd": args.agent_cost_usd,
            },
            card,
        )
        history.append(added)
    elif any(value is not None for value in (args.tokens, args.human_hours, args.agent_cost_usd)):
        raise ValueError("--tokens, --human-hours, and --agent-cost-usd require --add-actual")

    state = fit(unique_jobs(history), prior)
    if added is not None:
        append_row(settings.ledger, completed_document(added))
    write_calibration(settings.calibration, state)
    report = state["fit_report"]
    result = {"calibration": str(settings.calibration), "fit_report": report}
    if args.json:
        print(dumps_json(result), end="")
    else:
        print(f"Wrote {settings.calibration} using {report['jobs']} completed jobs (k={report['shrinkage_k']}).")
        if report["calibrated_error"] is None:
            print("Leave-one-out evaluation requires at least two completed jobs.")
        else:
            print("Leave-one-out median absolute log error (used to select k)")
            print(f"  Priors only {report['priors_only_error']:.4f} · calibrated {report['calibrated_error']:.4f}")
        if "human_hours_calibrated_error" in report:
            print("Hybrid human-hours leave-one-out median absolute log error")
            print(
                f"  Priors only {report['human_hours_priors_only_error']:.4f}"
                f" · calibrated {report['human_hours_calibrated_error']:.4f}"
            )
    return 0
