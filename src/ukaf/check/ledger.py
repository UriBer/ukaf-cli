"""Read completed jobs and append estimates or actuals to a local ledger."""

import json
from dataclasses import asdict
from datetime import UTC, datetime
from os import SEEK_END

from ukaf.check.config import amount
from ukaf.check.model import Completed, Job, count


def read_rows(path):
    with path.open(encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError("expected a JSON object")
            except ValueError as exc:
                raise ValueError(f"{path}:{number}: {exc}") from exc
            yield number, row


def completed_job(row, card):
    if not isinstance(row, dict):
        raise ValueError("completed job must be an object")
    features = row.get("job")
    if features is None:
        features = {name: row[name] for name in Job.__dataclass_fields__ if name in row}
    job = Job.parse(features, card)
    actual = row.get("actual")
    if not isinstance(actual, dict):
        raise ValueError("completed job must have an actual object")
    cost = actual.get("agent_cost_usd")
    hours = actual.get("human_hours")
    return Completed(
        job,
        count(actual.get("tokens"), "actual tokens", minimum=1),
        str(amount(cost, "actual agent cost")) if cost is not None else None,
        float(amount(hours, "actual human hours")) if hours is not None else None,
    )


def completed_document(item):
    return {
        "job": asdict(item.job),
        "actual": {
            "tokens": item.tokens,
            "agent_cost_usd": item.agent_cost_usd,
            "human_hours": item.human_hours,
        },
    }


def read_completed(path, card, *, skip_pending=False):
    for number, row in read_rows(path):
        if skip_pending and row.get("actual") is None:
            continue
        try:
            yield completed_job(row, card)
        except ValueError as exc:
            raise ValueError(f"{path}:{number}: {exc}") from exc


def append_row(path, row):
    stamped = {"created_at": datetime.now(UTC).isoformat(), **row}
    line = (json.dumps(stamped, ensure_ascii=False, allow_nan=False) + "\n").encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b", buffering=0) as handle:
        if handle.seek(0, SEEK_END):
            handle.seek(-1, SEEK_END)
            if handle.read(1) != b"\n":
                line = b"\n" + line
        if handle.write(line) != len(line):
            raise OSError("incomplete ledger write")


def prepare_actual(path, job_id, actual, card):
    # Repeated estimates for an ID use the most recently recorded job.
    job = None
    for _, row in read_rows(path):
        features = row.get("job")
        if "check_schema" in row and isinstance(features, dict) and features.get("id") == job_id:
            job = features
    if job is None:
        raise ValueError("job ID not found in the ledger")
    return completed_job({"job": job, "actual": actual}, card)


def unique_jobs(history):
    """Keep one actual per supplied ID, with the last observation taking precedence."""
    identified = {}
    anonymous = []
    for item in history:
        if item.job.id is None:
            anonymous.append(item)
        else:
            identified[item.job.id] = item
    return [*identified.values(), *anonymous]


def distinct_paths(output, *inputs):
    for path in inputs:
        if path is None:
            continue
        if output.resolve() == path.resolve() or (output.exists() and path.exists() and output.samefile(path)):
            raise ValueError("output path must differ from input paths")
