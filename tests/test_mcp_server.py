"""Exercise the local tools directly and through the SDK's in-memory client."""

import asyncio
import json
from pathlib import Path

from mcp import Client

from ukaf.mcp_server import build_report, cost_per_feature, dora_summary, recommendations, server

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
INPUTS = {"usage_csv": str(EXAMPLES / "usage.csv"), "github_fixture": str(EXAMPLES / "github.json")}


def _run_client_test(test):
    async def run():
        task = asyncio.create_task(test())
        try:
            async with asyncio.timeout(10):
                while not task.done():
                    # Keep the loop waking up in sandboxes that suppress its
                    # socket-based notifications from the SDK's worker threads.
                    await asyncio.wait({task}, timeout=0.02)
                return task.result()
        finally:
            if not task.done():
                task.cancel()

    asyncio.run(run())


def test_tools_match_report(tmp_path):
    result = build_report(**INPUTS, out_dir=str(tmp_path))
    assert result["paths"] == {suffix: str(tmp_path / f"report.{suffix}") for suffix in ("html", "json", "md")}
    assert all(Path(path).stat().st_size for path in result["paths"].values())
    document = json.loads(Path(result["paths"]["json"]).read_text(encoding="utf-8"))
    assert document["reconciliation"]["ok"]
    assert result["totals"] == document["totals"]
    features = cost_per_feature(**INPUTS)
    assert features and features == document["features"]
    for feature in features:
        assert feature["list_micro"] == sum(stage["list_micro"] for stage in feature["stages"])
        assert feature["billed_micro"] == sum(stage["billed_micro"] for stage in feature["stages"])
        assert feature["tier"] in {"S", "M", "L", "XL"}
    recs = recommendations(**INPUTS)
    assert recs and recs == document["recommendations"]
    assert all(rec["evidence"] and rec["impact"] for rec in recs)
    dora = dora_summary(**INPUTS)
    assert dora == document["dora"]
    assert dora["lead_time_us"] > 0


def test_report_without_fixture(tmp_path):
    build_report(INPUTS["usage_csv"], str(tmp_path), lang="he")
    document = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert document["language"] == "he"
    assert document["features"] == []
    assert document["overhead"]["list_micro"] == document["totals"]["list_micro"]


def test_mcp_client_session(tmp_path):
    async def check():
        async with Client(server, read_timeout_seconds=2) as client:
            tools = await client.list_tools()
            assert {tool.name for tool in tools.tools} == {
                "build_report",
                "cost_per_feature",
                "recommendations",
                "dora_summary",
                "check_estimate",
            }
            for name in ("cost_per_feature", "recommendations", "dora_summary"):
                result = await client.call_tool(name, INPUTS)
                assert not result.is_error, result.content
                assert result.structured_content
            report = await client.call_tool("build_report", {**INPUTS, "out_dir": str(tmp_path / "output")})
            assert not report.is_error, report.content
            assert report.structured_content["totals"]["events"] > 0
            missing = await client.call_tool("dora_summary", {**INPUTS, "usage_csv": str(tmp_path / "missing.csv")})
            assert missing.is_error
            assert "missing.csv" in missing.content[0].text

    _run_client_test(check)


def test_mcp_cli_without_extra(monkeypatch, capsys):
    from ukaf.cli import main

    original_import = __import__

    def import_without_mcp(name, *args, **kwargs):
        if name == "ukaf.mcp_server":
            raise ModuleNotFoundError("No module named 'mcp'", name="mcp")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr("builtins.__import__", import_without_mcp)
    assert main(["mcp"]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert 'pip install "ukaf-cli[mcp]"' in captured.err


def test_mcp_check_estimate(tmp_path, monkeypatch, capsys):
    from ukaf.cli import main

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    for key in ("UKAF_CONFIG", "UKAF_APPROVAL_THRESHOLD_USD", "UKAF_HUMAN_RATE_USD", "UKAF_CALIBRATION", "UKAF_LEDGER"):
        monkeypatch.delenv(key, raising=False)

    def forbidden_prompt(*args):
        raise AssertionError("MCP must never prompt")

    monkeypatch.setattr("builtins.input", forbidden_prompt)
    ledger = tmp_path / "mcp-ledger.jsonl"
    monkeypatch.setenv("UKAF_LEDGER", str(ledger))
    assert main(["check", "--tier", "XL", "--approval-threshold", "1", "--json", "--what-if"]) == 3
    expected = json.loads(capsys.readouterr().out)
    ledger.unlink()
    assert main(["check", "--tier", "XL", "--approval-threshold", "1", "--json", "--dry-run"]) == 0
    expected_dry_run = json.loads(capsys.readouterr().out)

    async def check():
        async with Client(server, read_timeout_seconds=2) as client:
            documents = []
            for mode in ({}, {"store": True}):
                result = await client.call_tool(
                    "check_estimate", {"tier": "XL", "approval_threshold_usd": "1", "what_if": True, **mode}
                )
                assert not result.is_error, result.content
                document = result.structured_content
                assert document["mode"] == "store"
                assert document["approval_required"]
                assert not document["approved"]
                assert document["job"]["id"]
                documents.append(document)
                assert document == {**expected, "job": {**expected["job"], "id": document["job"]["id"]}}
            rows = [json.loads(row) for row in ledger.read_text().splitlines()]
            for row in rows:
                assert row.pop("created_at")
            assert rows == documents
            saved = ledger.read_bytes()
            dry_run = await client.call_tool(
                "check_estimate", {"tier": "XL", "approval_threshold_usd": "1", "dry_run": True}
            )
            assert not dry_run.is_error, dry_run.content
            assert dry_run.structured_content == expected_dry_run
            assert dry_run.structured_content["mode"] == "dry-run"
            assert dry_run.structured_content["approval_required"] is False
            assert dry_run.structured_content["would_require_approval"] is True
            assert dry_run.structured_content["what_if"]
            conflict = await client.call_tool("check_estimate", {"tier": "S", "dry_run": True, "store": True})
            assert conflict.is_error
            assert "dry_run cannot be combined with store" in conflict.content[0].text
            missing = await client.call_tool("check_estimate", {"tier": "S", "store": False})
            assert missing.is_error
            assert "set dry_run or store" in missing.content[0].text
            assert ledger.read_bytes() == saved
            invalid = await client.call_tool("check_estimate", {"tier": "S", "files": -1})
            assert invalid.is_error
            assert "files must be an integer" in invalid.content[0].text

    _run_client_test(check)


def test_mcp_check_estimate_task_type(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    for key in ("UKAF_CONFIG", "UKAF_CALIBRATION", "UKAF_LEDGER"):
        monkeypatch.delenv(key, raising=False)

    async def check():
        async with Client(server, read_timeout_seconds=2) as client:
            result = await client.call_tool(
                "check_estimate", {"tier": "S", "dry_run": True, "task_type": "Verification"}
            )
            assert not result.is_error, result.content
            document = result.structured_content
            assert document["job"]["task_type"] == "Verification"
            assert document["cost_estimate"]["task_type"] == "Verification"
            assert document["cost_estimate"]["confidence"] == "low"
            invalid = await client.call_tool("check_estimate", {"tier": "S", "dry_run": True, "task_type": "Chore"})
            assert invalid.is_error

    asyncio.run(check())
