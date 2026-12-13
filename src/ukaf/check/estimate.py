"""Build the shared CLI and MCP estimate document."""

from dataclasses import asdict, replace
from decimal import Decimal, DecimalException

from ukaf import __version__
from ukaf.check.calibrate import load_calibration
from ukaf.check.model import (
    EFFORT_MISMATCH,
    MODEL_MISMATCH,
    REPO_MISMATCH,
    SIZE_DISTANCE,
    TIER_DISTANCE,
    Job,
    optional_text,
    predict,
)
from ukaf.check.priors import ALTERNATIVE_MODELS, EFFORTS, OUTPUT_QUANTILES, load_priors, prior_parameters
from ukaf.money import MICRO, money, usd_to_micro
from ukaf.pricing import load_pricing


def _pricing_model(card, model, fast):
    if not fast:
        return model
    return next((name for name, row in card.models.items() if row.get("fast") and row.get("non_fast") == model), None)


def _price(rates, mix, tokens, *, long_context=False):
    usd_per_token = rates.token_cost(mix, long_context=long_context) / sum(mix.values())
    try:
        return {quantile: usd_to_micro(Decimal(count) * usd_per_token) for quantile, count in tokens.items()}
    except DecimalException as exc:
        raise ValueError("estimated cost exceeds supported precision") from exc


def _variant(agent, hours, rate):
    human = usd_to_micro(Decimal(str(hours)) * rate)
    total = {name: cost + human for name, cost in agent.items()}
    return {
        "human_hours": hours,
        "human_cost_micro": human,
        "human_cost_usd": money(human),
        "agent_cost_micro": agent,
        "agent_cost_usd": {name: money(cost) for name, cost in agent.items()},
        "total_cost_micro": total,
        "total_cost_usd": {name: money(cost) for name, cost in total.items()},
    }


def runbook_cost_estimate(job, prediction, agent_cost_micro, rates, history):
    """Map the estimate onto the DI2OPS runbook cost_estimate record (low/medium/high, fixed basis values)."""
    notes = []
    priced_as = rates.priced_as
    confidence = prediction["confidence"]
    if confidence == "none":
        confidence = "low"
        notes.append("No similar completed jobs: bundled priors only.")
    if job.task_type is not None and not any(item.job.task_type == job.task_type for item in history):
        confidence = "low"
        notes.append(
            f"No completed {job.task_type} jobs in the history: the task-type multiplier is an uncalibrated assumption."
        )
    if priced_as == "default":
        confidence = "low"
        notes.append(f"{job.model} is not in the rate card: cost uses the default list price.")
    notes.append("Cost is the hybrid-baseline agent p50 at list price; actual cost source is recorded separately.")
    record = {
        "estimated_tokens": prediction["tokens"]["p50"],
        "estimated_cost_usd": float(Decimal(agent_cost_micro) / MICRO),
        "confidence": confidence,
        "basis": "historical" if prediction["basis"] == "history" else "heuristic",
        "estimator": "ukaf-cli",
        "estimator_version": __version__,
        "assumed_model": job.model,
        "complexity_tier": job.tier,
    }
    if rates.vendor is not None:
        record["assumed_vendor"] = rates.vendor
        notes.append(
            f"List price from {rates.vendor}'s public pricing page ({rates.source}, captured {rates.captured})."
        )
    if job.task_type is not None:
        record["task_type"] = job.task_type
    record["note"] = " ".join(notes)
    return record


def estimate(values, settings, *, dry_run=False, what_if=False, what_if_models=None, pricing=None):
    card = load_pricing(pricing)
    job = Job.parse(values, card)
    priors = load_priors()
    history, parameters = load_calibration(settings.calibration, card, prior_parameters(priors))
    mix = {key: Decimal(str(value)) for key, value in priors["token_mix"].items()}
    hours = priors["human_hours"][job.tier]
    rate_micro = usd_to_micro(settings.human_rate_usd_per_hour)
    threshold_micro = usd_to_micro(settings.approval_threshold_usd)
    rate = Decimal(rate_micro) / MICRO
    quantile = settings.gate_quantile

    prediction = predict(job, history, parameters)
    name = _pricing_model(card, job.model, job.fast)
    if name is None:
        raise ValueError(f"the rate card has no Fast pricing for {job.model}")
    rates = card.resolve(name)
    priced_as = rates.priced_as
    costs = _price(rates, mix, prediction["tokens"])
    variants = {
        "agent_only": _variant(costs, hours["agent_only"], rate),
        "human_only": _variant(dict.fromkeys(OUTPUT_QUANTILES, 0), hours["human_only"], rate),
        "hybrid": _variant(costs, parameters.hybrid_human_hours[job.tier], rate),
    }
    hybrid = variants["hybrid"]
    rows = []
    assumptions = [
        f"Bundled tier token medians: {priors['tokens_p50']}.",
        f"Bundled token quantile ratios: {priors['ratios']}.",
        f"Fixed pricing weights normalized to sum to one: {priors['token_mix']}.",
        f"Bundled agent-only and human-only hours for tier {job.tier}: "
        f"{hours['agent_only']} and {hours['human_only']}.",
        f"Effective hybrid human hours for tier {job.tier}: {hybrid['human_hours']} (bundled prior {hours['hybrid']}).",
        f"Bundled uncalibrated effort multipliers: {priors['effort']}.",
        f"Effective effort multipliers: {parameters.effort}.",
        f"Effective shrinkage k={parameters.shrinkage_k} (bundled default {priors['model']['shrinkage_k']}).",
        f"Exponential kernel on tier distance ({TIER_DISTANCE}), log(1 + size) distance per known "
        f"files/SLOC pair ({SIZE_DISTANCE}), and repo ({REPO_MISMATCH}), model ({MODEL_MISMATCH}), "
        f"and effort ({EFFORT_MISMATCH}) mismatches.",
        "Size and repository distances apply only when both jobs provide the feature.",
        "Confidence uses effective history weights, with medium starting at 5 and high at 15.",
        "Agent cost uses the selected rate card's list price. Fast changes pricing only.",
        "The approval gate uses the baseline hybrid agent cost at the configured quantile, excluding human cost.",
    ]
    if history:
        assumptions.extend(
            [
                f"Calibrated tier token medians: {parameters.tokens_p50}.",
                f"Calibrated token quantile ratios: {parameters.ratios}.",
            ]
        )
    if priced_as == "default":
        assumptions.append(f"The rate card's default pricing applies to {job.model}.")
    if job.task_type is not None:
        assumptions.append(
            f"Task type {job.task_type} scales the tier token median by "
            f"{parameters.task_type.get(job.task_type, 1.0)} (bundled multipliers are uncalibrated: {priors['task_type']})."
        )

    long_context = None
    rule = rates.long_context
    if rule and not rates.long_context_applied:
        agent = _price(rates, mix, prediction["tokens"], long_context=True)
        long_context = {
            "threshold_tokens": rule.threshold_tokens,
            "threshold_basis": rule.threshold_basis,
            "multipliers": {kind: float(multiplier) for kind, multiplier in rule.multipliers.items()},
            "priced_as": priced_as,
            "tokens": prediction["tokens"],
            **_variant(agent, hybrid["human_hours"], rate),
            "would_require_approval": agent[quantile] > threshold_micro,
        }
        assumptions.extend(
            [
                f"The baseline assumes each request stays at or below {rule.threshold_tokens:,} "
                f"tokens on the {rule.threshold_basis} threshold basis.",
                rule.assumption,
                "The long-context scenario prices the same job tokens at long-context rates throughout.",
            ]
        )

    if dry_run or what_if or what_if_models:
        alternatives = what_if_models if what_if_models else ALTERNATIVE_MODELS
        models = [job.model]
        for name in alternatives:
            optional_text(name, "what-if model")
            resolved = card.resolve(name)
            models.append(resolved.non_fast or (name if resolved.priced_as == "default" else resolved.priced_as))
        for model in dict.fromkeys(models):
            fast_modes = (False, True) if _pricing_model(card, model, True) else (False,)
            if fast_modes == (False,):
                assumptions.append(f"The rate card has no Fast price for {model}.")
            if card.resolve(model).priced_as == "default" and model != job.model:
                assumptions.append(f"The rate card's default pricing applies to {model}.")
            for effort in EFFORTS:
                variant = replace(job, model=model, effort=effort)
                tokens = predict(variant, history, parameters)["tokens"]
                for fast in fast_modes:
                    row_rates = card.resolve(_pricing_model(card, model, fast))
                    scenarios = ["listed"]
                    if (
                        model == job.model
                        and effort == job.effort
                        and row_rates.long_context
                        and not row_rates.long_context_applied
                    ):
                        scenarios.append("long context")
                    for scenario in scenarios:
                        agent = _price(row_rates, mix, tokens, long_context=scenario == "long context")
                        total = agent["p50"] + hybrid["human_cost_micro"]
                        rows.append(
                            {
                                "model": model,
                                "priced_as": row_rates.priced_as,
                                "scenario": scenario,
                                "effort": effort,
                                "fast": fast,
                                "tokens_p50": tokens["p50"],
                                "agent_cost_micro": {key: agent[key] for key in ("p50", "p90")},
                                "agent_cost_usd": {key: money(agent[key]) for key in ("p50", "p90")},
                                "hybrid_total_p50_micro": total,
                                "hybrid_total_p50_usd": money(total),
                                "would_require_approval": agent[quantile] > threshold_micro,
                            }
                        )

    would_require_approval = costs[quantile] > threshold_micro
    return {
        "check_schema": 1,
        "mode": "dry-run" if dry_run else "store",
        "job": asdict(job),
        "baseline": "hybrid",
        "estimate": {**prediction, "priced_as": priced_as, **hybrid},
        "variants": variants,
        "long_context": long_context,
        "settings": {
            "approval_threshold_micro": threshold_micro,
            "approval_threshold_usd": money(threshold_micro),
            "human_rate_micro_per_hour": rate_micro,
            "human_rate_usd_per_hour": money(rate_micro),
            "gate_quantile": quantile,
            "calibration": str(settings.calibration),
            "ledger": str(settings.ledger),
            "config": str(settings.config) if settings.config is not None else None,
            "sources": settings.sources,
        },
        "gate": {
            "quantile": quantile,
            "agent_cost_micro": costs[quantile],
            "agent_cost_usd": money(costs[quantile]),
        },
        "pricing": {
            "priced_as": priced_as,
            "vendor": rates.vendor,
            "source": rates.source,
            "captured": rates.captured,
        },
        "cost_estimate": runbook_cost_estimate(job, prediction, costs["p50"], rates, history),
        "approval_required": not dry_run and would_require_approval,
        "would_require_approval": would_require_approval,
        "approved": False,
        "what_if": rows,
        "assumptions": assumptions,
    }
