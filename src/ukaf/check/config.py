"""Resolve and validate local check settings."""

import os
import tomllib
from dataclasses import dataclass
from decimal import Decimal, DecimalException
from pathlib import Path

QUANTILES = ("p50", "p75", "p90")


def amount(value, name):
    if not isinstance(value, (str, int, float, Decimal)) or isinstance(value, bool):
        raise ValueError(f"{name} must be a finite nonnegative number")
    try:
        number = Decimal(str(value))
        if number.is_finite() and 0 <= number < Decimal("1e18"):
            return number
    except DecimalException:
        pass
    raise ValueError(f"{name} must be a finite nonnegative number below 10^18")


def path_value(value, name):
    if not isinstance(value, (Path, str)) or not str(value).strip():
        raise ValueError(f"{name} must be a nonempty path")
    try:
        return Path(value).expanduser()
    except RuntimeError as exc:
        raise ValueError(f"could not expand {name} path") from exc


@dataclass(frozen=True)
class Settings:
    approval_threshold_usd: Decimal
    human_rate_usd_per_hour: Decimal
    gate_quantile: str
    calibration: Path
    ledger: Path
    config: Path | None
    sources: dict[str, str]


def load_settings(
    *,
    config=None,
    approval_threshold_usd=None,
    human_rate_usd=None,
    gate_quantile=None,
    calibration=None,
    ledger=None,
):
    home = Path.home() / ".config" / "ukaf"
    sources = {}
    if config is not None:
        sources["config"] = "flag"
    elif "UKAF_CONFIG" in os.environ:
        config = os.environ["UKAF_CONFIG"]
        sources["config"] = "env"
    else:
        config = next((path for path in (Path("ukaf.toml"), home / "config.toml") if path.exists()), None)
        sources["config"] = "discovered" if config is not None else "default"
    section = {}
    if config is not None:
        config = path_value(config, "config")
        with config.open("rb") as handle:
            section = tomllib.load(handle).get("check", {})
        if not isinstance(section, dict):
            raise ValueError("config [check] must be a table")

    def setting(key, explicit, env, default):
        if explicit is not None:
            value, source = explicit, "flag"
        elif env and env in os.environ:
            value, source = os.environ[env], "env"
        elif key in section:
            value, source = section[key], "config"
        else:
            value, source = default, "default"
        sources[key] = source
        return value

    threshold = setting("approval_threshold_usd", approval_threshold_usd, "UKAF_APPROVAL_THRESHOLD_USD", 30)
    rate = setting("human_rate_usd_per_hour", human_rate_usd, "UKAF_HUMAN_RATE_USD", 50)
    quantile = setting("gate_quantile", gate_quantile, None, "p75")
    if quantile not in QUANTILES:
        raise ValueError("gate_quantile must be p50, p75, or p90")
    return Settings(
        approval_threshold_usd=amount(threshold, "approval threshold"),
        human_rate_usd_per_hour=amount(rate, "human rate"),
        gate_quantile=quantile,
        calibration=path_value(
            setting("calibration", calibration, "UKAF_CALIBRATION", home / "calibration.json"), "calibration"
        ),
        ledger=path_value(setting("ledger", ledger, "UKAF_LEDGER", home / "ledger.jsonl"), "ledger"),
        config=config,
        sources=sources,
    )
