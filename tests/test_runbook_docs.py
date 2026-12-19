"""Keep the runbook integration docs and the retro table example honest."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "examples" / "retro_table.py"
DOC = (ROOT / "docs" / "runbook-integration.md").read_text(encoding="utf-8")

SCORECARD_TASK_FIELDS = {
    "task_id",
    "task_type",
    "complexity_tier",
    "vendor",
    "model",
    "estimated_cost_usd",
    "actual_cost_usd",
    "cost_variance_pct",
    "estimated_tokens",
    "actual_tokens",
    "token_variance_pct",
    "actual_source",
    "variance_cause",
    "note",
}


@pytest.fixture
def home(tmp_path):
    return tmp_path


def ukaf(home, *args):
    env = {"HOME": str(home), "USERPROFILE": str(home), "PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin"}
    result = subprocess.run(
        [sys.executable, "-m", "ukaf", *args], capture_output=True, text=True, env=env, cwd=home, check=False
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def run_documented_workflow(home):
    estimate = json.loads(
        ukaf(
            home,
            "check",
            "--store",
            "--tier",
            "S",
            "--task-type",
            "Verification",
            "--id",
            "REQ-DEMO-1",
            "--runbook-json",
        )
    )
    ukaf(home, "check", "--store", "--tier", "M", "--task-type", "Feature", "--id", "REQ-DEMO-2", "--runbook-json")
    actual = json.loads(
        ukaf(
            home,
            "calibrate",
            "--add-actual",
            "REQ-DEMO-1",
            "--tokens",
            "4600000",
            "--agent-cost-usd",
            "2.60",
            "--actual-source",
            "provider_reported",
            "--json",
        )
    )["actual_cost"]
    missing = json.loads(
        ukaf(
            home,
            "calibrate",
            "--add-actual",
            "REQ-DEMO-2",
            "--actual-source",
            "not_measured",
            "--not-measured-reason",
            "local run, no usage export",
            "--json",
        )
    )["actual_cost"]
    return estimate, actual, missing


def test_documented_json_examples_match_the_cli(home):
    estimate, actual, missing = run_documented_workflow(home)
    blocks = re.findall(r"```json\n(.*?)```", DOC, re.S)
    documented = [json.loads(block) for block in blocks]
    assert estimate in documented
    assert actual in documented
    assert missing in documented


def test_documented_retro_table_matches_the_script(home):
    run_documented_workflow(home)
    table = subprocess.run(
        [sys.executable, str(SCRIPT), str(home / ".config/ukaf/ledger.jsonl")],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert table.strip() in DOC


def test_scorecard_json_uses_only_runbook_fields(home):
    run_documented_workflow(home)
    output = subprocess.run(
        [sys.executable, str(SCRIPT), "--json", str(home / ".config/ukaf/ledger.jsonl")],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    report = json.loads(output)
    assert {task["task_id"] for task in report["tasks"]} == {"REQ-DEMO-1", "REQ-DEMO-2"}
    for task in report["tasks"]:
        assert set(task) <= SCORECARD_TASK_FIELDS
        assert task["actual_source"] in {"cursor_export_ukaf_cli", "provider_reported", "not_measured"}
    measured = report["tasks"][0]
    assert measured["cost_variance_pct"] == 15.44
    assert measured["token_variance_pct"] == 17.05
    assert report["share_within_25_pct"] == 1.0
    assert report["tasks"][1]["actual_cost_usd"] is None


def ledger_row(task_id, estimate=None, actual=None):
    row = {"job": {"id": task_id}}
    if estimate is not None:
        row["cost_estimate"] = {"complexity_tier": "S", "assumed_model": "m", "task_type": "Feature", **estimate}
    if actual is not None:
        row["actual"] = actual
    return json.dumps(row)


MEASURED_A = [
    ledger_row("A", {"estimated_cost_usd": 2.0, "estimated_tokens": 1000}),
    ledger_row("A", actual={"source": "provider_reported", "agent_cost_usd": 2.5, "tokens": 1200}),
]


def run_retro_table(home, rows, *args):
    ledger = home / "ledger.jsonl"
    ledger.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args, str(ledger)], capture_output=True, text=True, check=False
    )


def test_null_estimated_cost_with_measured_row_keeps_totals(home):
    rows = MEASURED_A + [
        ledger_row("B", {"estimated_cost_usd": None, "estimated_tokens": 1000}),
        ledger_row("B", actual={"source": "provider_reported", "agent_cost_usd": 3.0, "tokens": 900}),
    ]
    result = run_retro_table(home, rows, "--json")
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    task_b = next(task for task in report["tasks"] if task["task_id"] == "B")
    assert task_b["estimated_cost_usd"] is None
    assert task_b["cost_variance_pct"] is None
    # B has no estimate, so it is left out of both totals; A alone gives (2.5 - 2.0) / 2.0.
    assert report["total_estimated_cost_usd"] == 2.0
    assert report["total_actual_cost_usd"] == 2.5
    assert report["cost_variance_pct"] == 25.0
    assert report["median_absolute_pct_error"] == 25.0
    table = run_retro_table(home, rows)
    assert table.returncode == 0, table.stderr
    assert "| B | Feature | S |  | 3.00 |  | 1,000 | 900 | provider_reported |" in table.stdout


def test_null_estimated_cost_with_not_measured_row(home):
    rows = MEASURED_A + [
        ledger_row("B", {"estimated_cost_usd": None, "estimated_tokens": 1000}),
        ledger_row("B", actual={"source": "not_measured", "not_measured_reason": "local run"}),
    ]
    result = run_retro_table(home, rows, "--json")
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["total_estimated_cost_usd"] == 2.0
    assert report["total_actual_cost_usd"] == 2.5
    table = run_retro_table(home, rows)
    assert table.returncode == 0, table.stderr
    assert "| B | Feature | S |  |  |  | 1,000 |  | not_measured |" in table.stdout
    assert "Not measured: B (local run)" in table.stdout


def test_null_token_fields_render_as_empty_cells(home):
    rows = MEASURED_A + [
        ledger_row("B", {"estimated_cost_usd": 1.0, "estimated_tokens": None}),
        ledger_row("B", actual={"source": "provider_reported", "agent_cost_usd": 1.1, "tokens": None}),
    ]
    result = run_retro_table(home, rows, "--json")
    assert result.returncode == 0, result.stderr
    task_b = next(task for task in json.loads(result.stdout)["tasks"] if task["task_id"] == "B")
    assert task_b["token_variance_pct"] is None
    table = run_retro_table(home, rows)
    assert table.returncode == 0, table.stderr
    assert "| B | Feature | S | 1.00 | 1.10 | +10.0 |  |  | provider_reported |" in table.stdout


def test_all_estimates_null_gives_no_totals(home):
    rows = [
        ledger_row("B", {"estimated_cost_usd": None, "estimated_tokens": None}),
        ledger_row("B", actual={"source": "provider_reported", "agent_cost_usd": 3.0, "tokens": 900}),
    ]
    result = run_retro_table(home, rows, "--json")
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["total_estimated_cost_usd"] is None
    assert report["total_actual_cost_usd"] is None
    assert "cost_variance_pct" not in report
    table = run_retro_table(home, rows)
    assert table.returncode == 0, table.stderr
