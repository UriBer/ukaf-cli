"""Bundled aggregate priors and pricing weights."""

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

TIERS = ("S", "M", "L", "XL")
EFFORTS = ("low", "medium", "high")
TASK_TYPES = ("Feature", "Bug", "Security", "Documentation", "Verification", "Review")
QUANTILE_LEVELS = {"p10": 0.10, "p25": 0.25, "p50": 0.50, "p75": 0.75, "p90": 0.90}
OUTPUT_QUANTILES = ("p10", "p50", "p75", "p90")
ACTUAL_SOURCES = ("cursor_export_ukaf_cli", "provider_reported", "not_measured")
MEASURED_SOURCES = ("cursor_export_ukaf_cli", "provider_reported")
DEFAULT_MODEL = "grok-4.7"
ALTERNATIVE_MODELS = ("grok-4.6", "composer-2.5")


@dataclass(frozen=True)
class Parameters:
    tokens_p50: dict[str, float]
    effort: dict[str, float]
    ratios: dict[str, float]
    shrinkage_k: float
    hybrid_human_hours: dict[str, float]
    task_type: dict[str, float] = field(default_factory=dict)


def load_priors():
    path = Path(__file__).resolve().parents[1] / "data" / "priors.toml"
    with path.open("rb") as handle:
        return tomllib.load(handle)


def prior_parameters(priors):
    return Parameters(
        priors["tokens_p50"],
        priors["effort"],
        priors["ratios"],
        priors["model"]["shrinkage_k"],
        {tier: priors["human_hours"][tier]["hybrid"] for tier in TIERS},
        dict(priors["task_type"]),
    )
