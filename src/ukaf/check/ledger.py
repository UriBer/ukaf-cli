"""Read completed jobs and append estimates or actuals to a local ledger."""

import csv
import json
from dataclasses import asdict
from datetime import UTC, datetime
from os import SEEK_END

from ukaf.check.config import amount
from ukaf.check.model import Completed, Job, count
from ukaf.check.priors import MEASURED_SOURCES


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
    source = actual.get("source")
    if source is not None and source not in MEASURED_SOURCES:
        raise ValueError(f"actual source must be one of {', '.join(MEASURED_SOURCES)}")
    return Completed(
        job,
        count(actual.get("tokens"), "actual tokens", minimum=1),
        str(amount(cost, "actual agent cost")) if cost is not None else None,
        float(amount(hours, "actual human hours")) if hours is not None else None,
        source,
    )


def completed_document(item):
    actual = {
        "tokens": item.tokens,
        "agent_cost_usd": item.agent_cost_usd,
        "human_hours": item.human_hours,
    }
    if item.source is not None:
        actual["source"] = item.source
    return {"job": asdict(item.job), "actual": actual}


def is_not_measured(row):
    actual = row.get("actual") if isinstance(row, dict) else None
    return isinstance(actual, dict) and actual.get("source") == "not_measured"


def read_completed(path, card, *, skip_pending=False):
    for number, row in read_rows(path):
        if skip_pending and row.get("actual") is None:
            continue
        if is_not_measured(row):
            continue  # explicitly unmeasured work has no tokens to learn from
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


def not_measured_document(path, job_id, reason, card):
    """Record that a job's actual cost was not measured, keeping the reason for the retro."""
    job = None
    for _, row in read_rows(path):
        features = row.get("job")
        if "check_schema" in row and isinstance(features, dict) and features.get("id") == job_id:
            job = features
    if job is None:
        raise ValueError("job ID not found in the ledger")
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("--not-measured-reason is required with --actual-source not_measured")
    Job.parse(job, card)
    return {"job": job, "actual": {"tokens": None, "source": "not_measured", "not_measured_reason": reason.strip()}}


USAGE_FIELDS = {"job_id", "tokens", "agent_cost_usd", "human_hours", "source"}


def read_usage_file(path):
    """Read aggregate usage rows (job_id, tokens, optional cost, hours and source) from JSONL or CSV."""
    rows = []
    with path.open(encoding="utf-8", newline="") as handle:
        if path.suffix.lower() == ".csv":
            for number, row in enumerate(csv.DictReader(handle), 2):
                rows.append((number, {key: (value or None) for key, value in row.items() if key}))
        else:
            for number, line in enumerate(handle, 1):
                if line.strip():
                    try:
                        rows.append((number, json.loads(line)))
                    except ValueError as exc:
                        raise ValueError(f"{path}:{number}: {exc}") from exc
    result = []
    for number, row in rows:
        try:
            if not isinstance(row, dict) or row.keys() - USAGE_FIELDS:
                raise ValueError("usage rows may only contain " + ", ".join(sorted(USAGE_FIELDS)))
            if not isinstance(row.get("job_id"), str) or not row["job_id"].strip():
                raise ValueError("job_id is required")
            tokens = row.get("tokens")
            if isinstance(tokens, str):
                try:
                    tokens = int(tokens)
                except ValueError as exc:
                    raise ValueError("tokens must be an integer") from exc
            source = row.get("source") or "provider_reported"
            if source not in MEASURED_SOURCES:
                raise ValueError(f"source must be one of {', '.join(MEASURED_SOURCES)}")
            actual = {
                "tokens": tokens,
                "agent_cost_usd": row.get("agent_cost_usd"),
                "human_hours": row.get("human_hours"),
                "source": source,
            }
            result.append((row["job_id"], actual))
        except ValueError as exc:
            raise ValueError(f"{path}:{number}: {exc}") from exc
    return result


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
