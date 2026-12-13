"""Similarity-weighted token estimates on a logarithmic scale."""

from dataclasses import dataclass
from math import exp, log, log1p

from ukaf.check.priors import DEFAULT_MODEL, EFFORTS, OUTPUT_QUANTILES, QUANTILE_LEVELS, TASK_TYPES, TIERS
from ukaf.pricing import PriceCard

# Distance coefficients for the exponential similarity kernel.
TIER_DISTANCE = 0.8
SIZE_DISTANCE = 0.5
REPO_MISMATCH = 1.0
MODEL_MISMATCH = 0.6
EFFORT_MISMATCH = 0.5
TASK_TYPE_MISMATCH = 0.6


def optional_text(value, name):
    if value is not None and (not isinstance(value, str) or not value.strip() or not value.isprintable()):
        raise ValueError(f"{name} must be a nonempty printable string")
    return value


def count(value, name, *, minimum=0):
    if type(value) is not int or not minimum <= value < 10**18:
        raise ValueError(f"{name} must be an integer from {minimum} up to 10^18 (exclusive)")
    return value


@dataclass(frozen=True)
class Job:
    tier: str
    files: int | None = None
    sloc: int | None = None
    repo: str | None = None
    model: str = DEFAULT_MODEL
    effort: str = "medium"
    fast: bool = False
    id: str | None = None
    task_type: str | None = None

    @classmethod
    def parse(cls, values, card: PriceCard):
        if not isinstance(values, dict):
            raise ValueError("job must be an object")
        if values.keys() - cls.__dataclass_fields__.keys():
            raise ValueError("job contains unsupported fields")
        tier = values.get("tier")
        if tier not in TIERS:
            raise ValueError("tier must be S, M, L, or XL")
        effort = values.get("effort", "medium")
        if effort not in EFFORTS:
            raise ValueError("effort must be low, medium, or high")
        model = optional_text(values.get("model", DEFAULT_MODEL), "model")
        if model is None:
            raise ValueError("model must be a nonempty printable string")
        rates = card.resolve(model)
        if rates.priced_as != "default":
            model = rates.non_fast or rates.priced_as
        fast = values.get("fast", False)
        if type(fast) is not bool:
            raise ValueError("fast must be true or false")
        task_type = optional_text(values.get("task_type"), "task_type")
        if task_type is not None:
            by_name = {name.casefold(): name for name in TASK_TYPES}
            task_type = by_name.get(task_type.strip().casefold())
            if task_type is None:
                raise ValueError(f"task_type must be one of {', '.join(TASK_TYPES)}")
        sizes = {
            name: count(values[name], name) if values.get(name) is not None else None for name in ("files", "sloc")
        }
        return cls(
            tier=tier,
            **sizes,
            repo=optional_text(values.get("repo"), "repo"),
            model=model,
            effort=effort,
            fast=fast,
            id=optional_text(values.get("id"), "id"),
            task_type=task_type,
        )


@dataclass(frozen=True)
class Completed:
    job: Job
    tokens: int
    agent_cost_usd: str | None = None
    human_hours: float | None = None
    source: str | None = None


def similarity(job, other):
    distance = TIER_DISTANCE * abs(TIERS.index(job.tier) - TIERS.index(other.tier))
    for left, right in ((job.files, other.files), (job.sloc, other.sloc)):
        if left is not None and right is not None:
            distance += SIZE_DISTANCE * abs(log1p(left) - log1p(right))
    if job.repo is not None and other.repo is not None and job.repo != other.repo:
        distance += REPO_MISMATCH
    distance += MODEL_MISMATCH * (job.model != other.model)
    distance += EFFORT_MISMATCH * (job.effort != other.effort)
    if job.task_type is not None and other.task_type is not None and job.task_type != other.task_type:
        distance += TASK_TYPE_MISMATCH
    return exp(-distance)


def weighted_quantile(samples, level):
    ordered = sorted(samples)
    target = sum(weight for _, weight in ordered) * level
    cumulative = 0.0
    for value, weight in ordered:
        cumulative += weight
        if cumulative >= target:
            return value
    return ordered[-1][0]


def task_multiplier(job, parameters):
    """Token multiplier for the job's task type; jobs without a type keep the Feature-based tier median."""
    return parameters.task_type.get(job.task_type, 1.0) if job.task_type is not None else 1.0


def median_tokens(job, parameters):
    return parameters.tokens_p50[job.tier] * parameters.effort[job.effort] * task_multiplier(job, parameters)


def predict(job, history, parameters):
    prior = median_tokens(job, parameters)
    samples = [
        (log(item.tokens) - log(median_tokens(item.job, parameters)), similarity(job, item.job)) for item in history
    ]
    n_eff = sum(weight for _, weight in samples)
    weight = n_eff / (n_eff + parameters.shrinkage_k)
    confidence = "none"
    center = log(prior)
    offsets = {name: log(parameters.ratios[name]) for name in OUTPUT_QUANTILES}
    if samples:
        confidence = "low" if n_eff < 5 else "medium" if n_eff < 15 else "high"
        median_residual = weighted_quantile(samples, 0.5)
        center += weight * median_residual
        for name in offsets:
            local_offset = weighted_quantile(samples, QUANTILE_LEVELS[name]) - median_residual
            offsets[name] += weight * (local_offset - offsets[name])
    tokens = {name: max(1, round(exp(center + offset))) for name, offset in offsets.items()}
    return {
        "tokens": tokens,
        "basis": "history" if samples else "priors",
        "confidence": confidence,
        "n_eff": n_eff,
        "shrinkage_weight": weight,
    }
