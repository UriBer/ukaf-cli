"""Exercise the local tools directly and through the SDK's in-memory client."""

import asyncio
import json
from pathlib import Path

from mcp import Client

from ukaf.mcp_server import build_report, cost_per_feature, dora_summary, recommendations, server

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
INPUTS = {"usage_csv": str(EXAMPLES / "usage.csv"), "github_fixture": str(EXAMPLES / "github.json")}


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

    asyncio.run(check())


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
