"""Text tables for a check document."""

from decimal import Decimal

from ukaf.money import MICRO


def _dollars(micro):
    return f"${Decimal(micro) / MICRO:.2f}"


def render_check(document):
    estimate = document["estimate"]
    job = document["job"]
    settings = document["settings"]
    lines = [
        f"Tier {job['tier']}{' · ' + job['task_type'] if job.get('task_type') else ''} · {job['model']} · "
        f"{job['effort']} effort · Fast {'on' if job['fast'] else 'off'}",
        f"Confidence {estimate['confidence']} · {estimate['basis']} · n_eff {estimate['n_eff']:.2f}",
        "",
        f"{'Quantile':<10}{'Tokens':>15}{'Agent list':>16}{'Hybrid total':>16}",
    ]
    for name, tokens in estimate["tokens"].items():
        agent = _dollars(estimate["agent_cost_micro"][name])
        total = _dollars(estimate["total_cost_micro"][name])
        lines.append(f"{name:<10}{tokens:>15,}{agent:>16}{total:>16}")

    lines.extend(["", f"{'Variant':<15}{'Human hours':>12}{'Human cost':>16}{'Agent p50':>16}{'Total p50':>16}"])
    for name, variant in document["variants"].items():
        lines.append(
            f"{name:<15}{variant['human_hours']:>12g}{_dollars(variant['human_cost_micro']):>16}"
            f"{_dollars(variant['agent_cost_micro']['p50']):>16}{_dollars(variant['total_cost_micro']['p50']):>16}"
        )

    gate_column = "Would trip" if document["mode"] == "dry-run" else "Gate"
    if document["what_if"]:
        lines.extend(
            [
                "",
                f"{'Model':<24}{'Effort':<8}{'Fast':<6}{'Pricing':<14}{'Tokens p50':>14}{'Agent p50':>14}"
                f"{'Agent p90':>14}{'Hybrid p50':>14}{gate_column:>12}",
            ]
        )
    for row in document["what_if"]:
        lines.append(
            f"{row['model']:<24}{row['effort']:<8}{'on' if row['fast'] else 'off':<6}"
            f"{row['scenario']:<14}{row['tokens_p50']:>14,}"
            f"{_dollars(row['agent_cost_micro']['p50']):>14}{_dollars(row['agent_cost_micro']['p90']):>14}"
            f"{_dollars(row['hybrid_total_p50_micro']):>14}{'yes' if row['would_require_approval'] else 'no':>12}"
        )

    gate = document["gate"]
    agent_cost = _dollars(gate["agent_cost_micro"])
    threshold = _dollars(settings["approval_threshold_micro"])
    gate_cost = f"hybrid agent {gate['quantile']} {agent_cost}"
    if document["mode"] == "dry-run":
        would_require = document["would_require_approval"]
        decision = "would require approval" if would_require else "would not require approval"
        comparison = ">" if would_require else "≤"
        approval = f"Dry run: --store {decision} ({gate_cost} {comparison} threshold {threshold})"
    else:
        status = "approved" if document["approved"] else "required" if document["approval_required"] else "not required"
        approval = f"Approval {status} · {gate_cost} · threshold {threshold}"
    setting_values = {
        **settings,
        "approval_threshold_usd": threshold,
        "human_rate_usd_per_hour": _dollars(settings["human_rate_micro_per_hour"]),
    }
    lines.extend(
        [
            "",
            approval,
            "",
            "Settings",
            *[f"  {key} = {setting_values[key]} ({source})" for key, source in settings["sources"].items()],
            "",
            "Assumptions",
            *[f"  - {item}" for item in document["assumptions"]],
        ]
    )
    if job["id"] is not None:
        lines.insert(1, f"Job ID {job['id']}")
    return "\n".join(lines)
