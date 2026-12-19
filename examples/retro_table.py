"""Join ukaf check estimates with calibrate actuals into the DI2OPS retro Part C cost table.

Usage: python3 examples/retro_table.py [--json] [ledger.jsonl]

Reads the ukaf ledger (default ~/.config/ukaf/ledger.jsonl). Prints a markdown table, or with --json the
cost_estimation object of the runbook agent retro scorecard. Aggregate numbers only: the ledger holds
no prompt content. Jobs recorded as not_measured are kept with their reason and left out of the
accuracy measures. Accuracy measures use cost variance, for jobs that have an actual cost.
"""

import json
import statistics
import sys
from pathlib import Path


def variance_pct(actual, estimated):
    if actual is None or not estimated:
        return None
    return round((actual - estimated) / estimated * 100, 2)


def build(rows):
    estimates = {}
    for row in rows:
        if "cost_estimate" in row:
            estimates[row["job"]["id"]] = row["cost_estimate"]  # the last estimate for an ID wins
    tasks = []
    for row in rows:
        actual = row.get("actual")
        record = estimates.get(row["job"]["id"])
        if not actual or record is None:
            continue
        task = {
            "task_id": row["job"]["id"],
            "complexity_tier": record["complexity_tier"],
            "model": record["assumed_model"],
            "estimated_cost_usd": record["estimated_cost_usd"],
            "estimated_tokens": record["estimated_tokens"],
            "actual_source": actual.get("source", "provider_reported"),
        }
        for key in ("task_type", "assumed_vendor"):
            if key in record:
                task[key.replace("assumed_", "")] = record[key]
        if actual.get("source") == "not_measured":
            task.update(actual_cost_usd=None, actual_tokens=None, note=actual.get("not_measured_reason", ""))
        else:
            cost = float(actual["agent_cost_usd"]) if actual.get("agent_cost_usd") is not None else None
            tokens = actual.get("tokens")
            task.update(
                actual_cost_usd=cost,
                actual_tokens=tokens,
                cost_variance_pct=None if cost is None else variance_pct(cost, task["estimated_cost_usd"]),
                token_variance_pct=variance_pct(tokens, task["estimated_tokens"]),
            )
        tasks.append(task)
    errors = [task["cost_variance_pct"] for task in tasks if task.get("cost_variance_pct") is not None]
    measured = [task for task in tasks if task.get("actual_cost_usd") is not None]
    # Totals compare like with like: a measured task without an estimate is left out of both totals.
    compared = [task for task in measured if task["estimated_cost_usd"] is not None]
    totals = {
        "total_estimated_cost_usd": round(sum(task["estimated_cost_usd"] for task in compared), 6)
        if compared
        else None,
        "total_actual_cost_usd": round(sum(task["actual_cost_usd"] for task in compared), 6) if compared else None,
        "median_absolute_pct_error": round(statistics.median(abs(error) for error in errors), 2) if errors else None,
        "share_within_25_pct": sum(abs(error) <= 25 for error in errors) / len(errors) if errors else None,
    }
    if compared and totals["total_estimated_cost_usd"]:
        totals["cost_variance_pct"] = variance_pct(totals["total_actual_cost_usd"], totals["total_estimated_cost_usd"])
    return {"tasks": tasks, **totals}


def render(report):
    print(
        "| Task | Type | Tier | Estimated USD | Actual USD | Cost variance % | Estimated tokens | Actual tokens | Source |"
    )
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for task in report["tasks"]:
        estimated_cost = task["estimated_cost_usd"]
        actual_cost, variance = task["actual_cost_usd"], task.get("cost_variance_pct")
        estimated_tokens, actual_tokens = task["estimated_tokens"], task["actual_tokens"]
        print(
            f"| {task['task_id']} | {task.get('task_type', '')} | {task['complexity_tier']} "
            f"| {'' if estimated_cost is None else f'{estimated_cost:.2f}'} "
            f"| {'' if actual_cost is None else f'{actual_cost:.2f}'} "
            f"| {'' if variance is None else f'{variance:+.1f}'} "
            f"| {'' if estimated_tokens is None else f'{estimated_tokens:,}'} "
            f"| {'' if actual_tokens is None else f'{actual_tokens:,}'} | {task['actual_source']} |"
        )
    for task in report["tasks"]:
        if task["actual_source"] == "not_measured":
            print(f"\nNot measured: {task['task_id']} ({task['note']})")
    if report["median_absolute_pct_error"] is not None:
        print(
            f"\nMdAPE {report['median_absolute_pct_error']:.1f}% · within +/-25%: "
            f"{report['share_within_25_pct']:.0%} · total variance {report.get('cost_variance_pct', 0):+.1f}%"
        )


def main(argv):
    as_json = "--json" in argv
    paths = [arg for arg in argv if arg != "--json"]
    path = Path(paths[0]) if paths else Path.home() / ".config/ukaf/ledger.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    report = build(rows)
    if as_json:
        print(json.dumps(report, indent=2))
    else:
        render(report)


if __name__ == "__main__":
    main(sys.argv[1:])
