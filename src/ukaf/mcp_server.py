"""Local stdio tools for coding-agent spend and delivery metrics."""

from pathlib import Path
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from ukaf import __version__
from ukaf.check.config import load_settings
from ukaf.check.estimate import estimate
from ukaf.delivery import load_fixture
from ukaf.reporting import Analysis, analyze, load_events, write_report

server = MCPServer("ukaf", version=__version__)

UsageCSV = Annotated[str, Field(description="Local path to the Cursor usage CSV export.")]
GitHubFixture = Annotated[str, Field(description="Local path to the GitHub pull-request JSON fixture.")]


def _analyze(usage_csv: str, github_fixture: str | None, pricing: str | None = None) -> Analysis:
    try:
        events = load_events(Path(usage_csv), Path(pricing) if pricing is not None else None)
        pulls = load_fixture(Path(github_fixture)) if github_fixture is not None else []
        return analyze(events, pulls)
    except (OSError, ValueError, AttributeError, KeyError, TypeError) as exc:
        raise ToolError(f"Could not analyze usage and pull requests: {exc}") from exc


@server.tool(structured_output=True)
def build_report(
    usage_csv: UsageCSV,
    out_dir: Annotated[str, Field(description="Local directory for report.html, report.json, and report.md.")],
    github_fixture: GitHubFixture | None = None,
    lang: Literal["en", "he"] = "en",
    pricing: Annotated[
        str | None, Field(description="Local pricing TOML path. Defaults to the bundled rate card.")
    ] = None,
) -> dict[str, object]:
    """Write an HTML, JSON, and Markdown report and return their paths and totals.

    Without a GitHub fixture, all usage is reported as overhead.
    """
    analysis = _analyze(usage_csv, github_fixture, pricing)
    try:
        paths, document = write_report(analysis, Path(out_dir), lang=lang)
    except (OSError, ValueError) as exc:
        raise ToolError(f"Could not write report: {exc}") from exc
    return {"paths": {extension: str(path) for extension, path in paths.items()}, "totals": document["totals"]}


@server.tool(structured_output=True)
def cost_per_feature(usage_csv: UsageCSV, github_fixture: GitHubFixture) -> list[dict[str, object]]:
    """Return each PR's list and billed cost, additive stage split, and complexity tier."""
    return _analyze(usage_csv, github_fixture).document(lang="en")["features"]


@server.tool(structured_output=True)
def recommendations(usage_csv: UsageCSV, github_fixture: GitHubFixture) -> list[dict[str, object]]:
    """Return ranked recommendations with evidence and estimated monthly impact."""
    return _analyze(usage_csv, github_fixture).document(lang="en")["recommendations"]


@server.tool(structured_output=True)
def dora_summary(usage_csv: UsageCSV, github_fixture: GitHubFixture) -> dict[str, object]:
    """Return deployment frequency, median lead time, change failure rate, and time to restore."""
    return _analyze(usage_csv, github_fixture).document(lang="en")["dora"]


@server.tool(structured_output=True)
def check_estimate(
    tier: Literal["S", "M", "L", "XL"],
    files: int | None = None,
    sloc: int | None = None,
    repo: str | None = None,
    model: str | None = None,
    effort: Literal["low", "medium", "high"] = "medium",
    fast: bool = False,
    human_rate_usd: float | str | None = None,
    approval_threshold_usd: float | str | None = None,
    gate_quantile: Literal["p50", "p75", "p90"] | None = None,
    calibration: str | None = None,
    config: str | None = None,
    what_if: bool = False,
    dry_run: bool = False,
) -> dict[str, object]:
    """Estimate a job offline. Use dry_run to compare options without requiring approval."""
    try:
        settings = load_settings(
            config=config,
            calibration=calibration,
            human_rate_usd=human_rate_usd,
            approval_threshold_usd=approval_threshold_usd,
            gate_quantile=gate_quantile,
        )
        job = {"tier": tier, "files": files, "sloc": sloc, "repo": repo, "effort": effort, "fast": fast}
        if model is not None:
            job["model"] = model
        return estimate(job, settings, dry_run=dry_run, what_if=what_if)
    except (OSError, ValueError) as exc:
        raise ToolError(f"Could not estimate job: {exc}") from exc


def run() -> None:
    server.run(transport="stdio")
