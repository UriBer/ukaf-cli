"""Fit token and hybrid human-hours priors and evaluate predictions on completed jobs."""

import json
from dataclasses import asdict, replace
from math import exp, log
from pathlib import Path
from statistics import median
from tempfile import NamedTemporaryFile

from ukaf.check.ledger import completed_document, completed_job
from ukaf.check.model import median_tokens, predict, task_multiplier, weighted_quantile
from ukaf.check.priors import EFFORTS, QUANTILE_LEVELS, TIERS, Parameters
from ukaf.serialize import dumps_json

VERSION = 1
K_GRID = (2, 5, 10)
MIN_EFFORT_SAMPLES = 5
MIN_LOG_HOURS = 1e-6


def _fit_parameters(history, prior, k):
    effort = prior.effort.copy()

    def feature_tokens(item):
        # Express every observation as a Feature-equivalent job so task types do not bias tier medians.
        return item.tokens / task_multiplier(item.job, prior)

    medium_tiers = {
        tier: [log(feature_tokens(item)) for item in history if item.job.tier == tier and item.job.effort == "medium"]
        for tier in TIERS
    }
    medium_count = sum(len(group) for group in medium_tiers.values())
    medium_medians = {tier: median(group) for tier, group in medium_tiers.items() if group}
    for name in ("low", "high"):
        residuals = [
            log(feature_tokens(item)) - medium_medians[item.job.tier]
            for item in history
            if item.job.effort == name and item.job.tier in medium_medians
        ]
        if len(residuals) >= MIN_EFFORT_SAMPLES and medium_count >= MIN_EFFORT_SAMPLES:
            weight = len(residuals) / (len(residuals) + k)
            effort[name] = exp((1 - weight) * log(effort[name]) + weight * median(residuals))

    medians = prior.tokens_p50.copy()
    for tier in TIERS:
        normalized = [log(feature_tokens(item) / effort[item.job.effort]) for item in history if item.job.tier == tier]
        if normalized:
            weight = len(normalized) / (len(normalized) + k)
            medians[tier] = exp((1 - weight) * log(medians[tier]) + weight * median(normalized))

    parameters = replace(prior, tokens_p50=medians, effort=effort, shrinkage_k=k)
    if not history:
        return parameters
    residuals = [(log(item.tokens / median_tokens(item.job, parameters)), 1) for item in history]
    center = weighted_quantile(residuals, 0.5)
    weight = len(history) / (len(history) + k)
    ratios = {
        name: exp((1 - weight) * log(prior.ratios[name]) + weight * (weighted_quantile(residuals, level) - center))
        for name, level in QUANTILE_LEVELS.items()
    }
    return replace(parameters, ratios=ratios)


def _fit_log_hours(observations, prior_log_hours, k):
    if not observations:
        return prior_log_hours
    weight = len(observations) / (len(observations) + k)
    return prior_log_hours + weight * (median(observations) - prior_log_hours)


def fit(history, prior):
    k = prior.shrinkage_k
    baseline_error = calibrated_error = None
    if len(history) >= 2:
        baseline_error = median(abs(log(median_tokens(item.job, prior) / item.tokens)) for item in history)
        errors = {}
        for candidate in K_GRID:
            fold_errors = []
            for index, item in enumerate(history):
                training = history[:index] + history[index + 1 :]
                parameters = _fit_parameters(training, prior, candidate)
                estimate = predict(item.job, training, parameters)["tokens"]["p50"]
                fold_errors.append(abs(log(estimate / item.tokens)))
            errors[candidate] = median(fold_errors)
        k = min(K_GRID, key=lambda candidate: (errors[candidate], abs(candidate - prior.shrinkage_k)))
        calibrated_error = errors[k]

    parameters = _fit_parameters(history, prior, k)
    report = {
        "jobs": len(history),
        "metric": "median_absolute_log_error",
        "validation": "leave_one_out_used_for_k_selection",
        "priors_only_error": baseline_error,
        "calibrated_error": calibrated_error,
        "shrinkage_k": k,
    }
    hybrid_hours = prior.hybrid_human_hours.copy()
    priors_only_hours_errors = []
    calibrated_hours_errors = []
    for tier, prior_hours in prior.hybrid_human_hours.items():
        observations = [
            log(max(item.human_hours, MIN_LOG_HOURS))
            for item in history
            if item.job.tier == tier and item.human_hours is not None
        ]
        if observations:
            prior_log_hours = log(prior_hours)
            hybrid_hours[tier] = exp(_fit_log_hours(observations, prior_log_hours, k))
            for index, actual in enumerate(observations):
                training = observations[:index] + observations[index + 1 :]
                estimate = _fit_log_hours(training, prior_log_hours, k)
                priors_only_hours_errors.append(abs(prior_log_hours - actual))
                calibrated_hours_errors.append(abs(estimate - actual))
    if len(calibrated_hours_errors) >= 2:
        report["human_hours_priors_only_error"] = median(priors_only_hours_errors)
        report["human_hours_calibrated_error"] = median(calibrated_hours_errors)

    parameters = replace(parameters, hybrid_human_hours=hybrid_hours)
    return {
        "version": VERSION,
        "history": [completed_document(item) for item in history],
        "parameters": asdict(parameters),
        "fit_report": report,
    }


def load_calibration(path, card, prior):
    try:
        with path.open(encoding="utf-8") as handle:
            state = json.load(handle)
    except FileNotFoundError:
        return [], prior
    except ValueError as exc:
        raise ValueError(f"invalid calibration JSON in {path}: {exc}") from exc

    def positive(value):
        if type(value) not in (int, float) or not 1e-40 <= value <= 1e40:
            raise ValueError("calibration parameters must be finite and in the range 1e-40 to 1e40")
        return float(value)

    try:
        if not isinstance(state, dict) or type(state.get("version")) is not int or state["version"] != VERSION:
            raise ValueError("unsupported calibration version")
        if not isinstance(state["history"], list):
            raise ValueError("calibration history must be a list")
        history = [completed_job(item, card) for item in state["history"]]
        raw = state["parameters"]
        parameters = Parameters(
            {name: positive(raw["tokens_p50"][name]) for name in TIERS},
            {name: positive(raw["effort"][name]) for name in EFFORTS},
            {name: positive(raw["ratios"][name]) for name in QUANTILE_LEVELS},
            positive(raw["shrinkage_k"]),
            {tier: positive(raw["hybrid_human_hours"][tier]) for tier in TIERS}
            if "hybrid_human_hours" in raw
            else prior.hybrid_human_hours,
            {name: positive(value) for name, value in raw["task_type"].items()}
            if "task_type" in raw
            else prior.task_type,
        )
        ratios = list(parameters.ratios.values())
        if ratios != sorted(ratios) or parameters.ratios["p50"] != 1:
            raise ValueError("calibration ratios must increase and have p50 equal to 1")
        return (history, parameters) if history else ([], prior)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"invalid calibration in {path}: {exc}") from exc


def write_calibration(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(dumps_json(state))
            handle.close()
            temporary.replace(path)
        finally:
            handle.close()
            temporary.unlink(missing_ok=True)
