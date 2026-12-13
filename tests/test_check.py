"""Exercise the offline check, approval gate, and calibration workflow."""

import json
import random
import re
import sys
from decimal import Decimal

import pytest

from ukaf.check.model import Completed, Job, predict
from ukaf.check.priors import load_priors, prior_parameters
from ukaf.cli import main
from ukaf.money import usd_to_micro
from ukaf.pricing import TOKEN_TYPES, load_pricing


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    for key in ("UKAF_CONFIG", "UKAF_APPROVAL_THRESHOLD_USD", "UKAF_HUMAN_RATE_USD", "UKAF_CALIBRATION", "UKAF_LEDGER"):
        monkeypatch.delenv(key, raising=False)


def check(capsys, *args):
    code = main(["check", "--json", *map(str, args)])
    output = capsys.readouterr()
    assert not output.err
    return code, json.loads(output.out)


def test_setting_precedence(tmp_path, monkeypatch, capsys):
    config = tmp_path / "settings.toml"
    config.write_text("[check]\napproval_threshold_usd = 40\nhuman_rate_usd_per_hour = 60\ngate_quantile = 'p90'\n")
    _, default = check(capsys, "--tier", "S")
    _, configured = check(capsys, "--tier", "S", "--config", config)
    monkeypatch.setenv("UKAF_CONFIG", str(config))
    monkeypatch.setenv("UKAF_APPROVAL_THRESHOLD_USD", "45")
    monkeypatch.setenv("UKAF_HUMAN_RATE_USD", "65")
    _, environment = check(capsys, "--tier", "S")
    _, explicit = check(capsys, "--tier", "S", "--human-rate", 70, "--approval-threshold", 55)
    for document, threshold, rate, source in (
        (default, 30, 50, "default"),
        (configured, 40, 60, "config"),
        (environment, 45, 65, "env"),
        (explicit, 55, 70, "flag"),
    ):
        settings = document["settings"]
        assert settings["approval_threshold_micro"] == threshold * 1_000_000
        assert settings["human_rate_micro_per_hour"] == rate * 1_000_000
        assert settings["sources"]["approval_threshold_usd"] == source
        assert settings["sources"]["human_rate_usd_per_hour"] == source
    assert default["gate"]["quantile"] == "p75"
    assert configured["gate"]["quantile"] == "p90"


def test_config_discovery_and_path_precedence(tmp_path, monkeypatch, capsys):
    user_config = tmp_path / ".config/ukaf/config.toml"
    user_config.parent.mkdir(parents=True)
    user_config.write_text("[check]\nhuman_rate_usd_per_hour = 72\n")
    assert check(capsys, "--tier", "S")[1]["settings"]["config"] == str(user_config)
    (tmp_path / "ukaf.toml").write_text("[check]\nledger = 'local.jsonl'\ncalibration = 'local.json'\n")
    settings = check(capsys, "--tier", "S")[1]["settings"]
    assert settings["config"] == "ukaf.toml"
    assert settings["ledger"] == "local.jsonl"
    assert settings["calibration"] == "local.json"
    monkeypatch.setenv("UKAF_LEDGER", "environment.jsonl")
    monkeypatch.setenv("UKAF_CALIBRATION", "environment.json")
    settings = check(capsys, "--tier", "S", "--calibration", "explicit.json")[1]["settings"]
    assert settings["ledger"] == "environment.jsonl"
    assert settings["calibration"] == "explicit.json"
    assert settings["sources"]["ledger"] == "env"
    assert settings["sources"]["calibration"] == "flag"


def test_non_interactive_gate(monkeypatch, capsys):
    def fail_if_prompted(_):
        pytest.fail("unexpected approval prompt")

    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", fail_if_prompted)
    args = ("--tier", "S", "--approval-threshold", "0")
    code, doc = check(capsys, *args, "--non-interactive")
    assert code == 3 and doc["approval_required"] and not doc["approved"]
    assert doc["mode"] == "store" and doc["would_require_approval"] is True
    assert check(capsys, *args)[0] == 3
    assert main(["check", *args, "--non-interactive"]) == 3
    assert "Approval required" in capsys.readouterr().out
    code, approved = check(capsys, *args, "--approved")
    assert code == 0 and approved["approval_required"] and approved["approved"]

    equal = Decimal(doc["gate"]["agent_cost_micro"]) / 1_000_000
    code, below = check(capsys, "--tier", "S", "--approval-threshold", equal)
    assert code == 0 and not below["approval_required"]
    assert below["estimate"]["total_cost_micro"]["p75"] > below["gate"]["agent_cost_micro"]


@pytest.mark.parametrize(("threshold", "would_require"), [("0", True), ("100000", False)])
def test_dry_run_json(capsys, threshold, would_require):
    code, document = check(capsys, "--tier", "S", "--dry-run", "--approval-threshold", threshold)
    assert code == 0
    assert document["mode"] == "dry-run"
    assert document["approval_required"] is False
    assert document["would_require_approval"] is would_require
    rows = {
        row["fast"]: row
        for row in document["what_if"]
        if row["model"] == document["job"]["model"] and row["effort"] == document["job"]["effort"]
    }
    assert set(rows) == {False, True}
    assert rows[False]["tokens_p50"] == rows[True]["tokens_p50"]
    assert rows[False]["would_require_approval"] is would_require
    assert all("approval_required" not in row for row in document["what_if"])
    assert re.fullmatch(r"\$\d+\.\d{6}", document["gate"]["agent_cost_usd"])


@pytest.mark.parametrize(("threshold", "decision"), [("0", "would require"), ("100000", "would not require")])
def test_dry_run_never_prompts(monkeypatch, capsys, threshold, decision):
    def fail_if_prompted(_):
        pytest.fail("unexpected approval prompt")

    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", fail_if_prompted)
    assert main(["check", "--tier", "S", "--dry-run", "--approval-threshold", threshold]) == 0
    output = capsys.readouterr().out
    assert f"Dry run: --store {decision} approval (hybrid agent p75 $" in output
    amounts = re.findall(r"\$\d+\.\d+", output)
    assert amounts and all(re.fullmatch(r"\$\d+\.\d{2}", amount) for amount in amounts)


@pytest.mark.parametrize("flag", ["--approved", "--store", "--record"])
def test_dry_run_rejects_approval_and_recording(capsys, flag):
    assert main(["check", "--tier", "S", "--dry-run", flag]) == 2
    output = capsys.readouterr()
    assert not output.out
    assert output.err.startswith("ukaf: --dry-run cannot be combined")
    assert ("--store" if flag == "--record" else flag) in output.err


@pytest.mark.parametrize(("answer", "code"), [("y", 0), ("n", 3), ("", 3)])
def test_interactive_gate(monkeypatch, capsys, answer, code):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    prompts = []

    def respond(prompt):
        prompts.append(prompt)
        return answer

    monkeypatch.setattr("builtins.input", respond)
    assert main(["check", "--tier", "S", "--approval-threshold", "0"]) == code
    assert prompts == ["Approve? [y/N] "]
    assert ("Approved." if not code else "Approval not granted.") in capsys.readouterr().out


def test_job_files_and_flag_overrides(tmp_path, capsys):
    for suffix, contents in (
        ("json", '{"tier":"L","files":5,"fast":true,"effort":"high","id":"example"}'),
        ("toml", 'tier = "L"\nfiles = 5\nfast = true\neffort = "high"\nid = "example"\n'),
    ):
        spec = tmp_path / f"job.{suffix}"
        spec.write_text(contents)
        _, doc = check(capsys, "--job", spec, "--tier", "M", "--files", 0, "--no-fast", "--id", "override")
        assert doc["job"] == {
            "tier": "M",
            "files": 0,
            "sloc": None,
            "repo": None,
            "model": "grok-4.7",
            "effort": "high",
            "fast": False,
            "id": "override",
            "task_type": None,
        }


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["--tier", "Z"],
        ["--tier", "S", "--files", "-1"],
        ["--tier", "S", "--human-rate", "NaN"],
        ["--tier", "S", "--approval-threshold", "-1"],
        ["--tier", "S", "--fast", "--model", "gemini-2.5-flash"],
    ],
)
def test_invalid_check_inputs(capsys, args):
    assert main(["check", *args]) == 2
    error = capsys.readouterr()
    assert not error.out
    assert "ukaf:" in error.err


@pytest.mark.parametrize(
    ("tier", "median"), [("S", 13_100_000), ("M", 18_300_000), ("L", 23_900_000), ("XL", 23_700_000)]
)
def test_cold_start_priors(capsys, tier, median):
    _, doc = check(capsys, "--tier", tier)
    estimate = doc["estimate"]
    assert doc["check_schema"] == 1
    assert estimate["confidence"] == "none"
    assert estimate["basis"] == "priors"
    assert estimate["n_eff"] == 0
    assert estimate["tokens"] == {
        name: round(median * ratio) for name, ratio in (("p10", 0.38), ("p50", 1), ("p75", 1.55), ("p90", 2.73))
    }
    assert list(estimate["tokens"].values()) == sorted(estimate["tokens"].values())
    assert list(estimate["agent_cost_micro"].values()) == sorted(estimate["agent_cost_micro"].values())
    rates = load_pricing().resolve("grok-4.7")
    numerator = Decimal(".961") * rates.cache_read + Decimal(".034") * rates.input + Decimal(".004") * rates.output
    assert estimate["agent_cost_micro"]["p50"] == usd_to_micro(median * numerator / Decimal(".999") / 1_000_000)


def test_fast_and_what_if(capsys):
    _, off = check(capsys, "--tier", "M", "--what-if", "--what-if-model", "grok-4.6", "--what-if-model", "composer-2.5")
    _, on = check(capsys, "--tier", "M", "--fast")
    rates = load_pricing()
    multiplier = rates.resolve("grok-4.7-fast").input / rates.resolve("grok-4.7").input
    assert on["estimate"]["tokens"] == off["estimate"]["tokens"]
    for quantile, cost in off["estimate"]["agent_cost_micro"].items():
        assert on["estimate"]["agent_cost_micro"][quantile] == pytest.approx(float(multiplier) * cost, abs=1)
    rows = off["what_if"]
    assert len(rows) == 20
    long_rows = [row for row in rows if row["scenario"] == "long context"]
    assert {(row["model"], row["effort"], row["fast"]) for row in long_rows} == {
        ("grok-4.7", "medium", False),
        ("grok-4.7", "medium", True),
    }
    rows = [row for row in rows if row["scenario"] == "listed"]
    assert {row["model"] for row in rows} == {"grok-4.7", "grok-4.6", "composer-2.5"}
    assert {row["effort"] for row in rows} == {"low", "medium", "high"}
    assert {row["fast"] for row in rows} == {False, True}
    assert all("cache" not in key for row in rows for key in row)
    by_variant = {(row["model"], row["effort"], row["fast"]): row for row in rows}
    row_off = by_variant["grok-4.7", "medium", False]
    row_on = by_variant["grok-4.7", "medium", True]
    assert row_off["tokens_p50"] == row_on["tokens_p50"]
    assert row_on["agent_cost_micro"]["p50"] == on["estimate"]["agent_cost_micro"]["p50"]
    assert row_on["agent_cost_micro"]["p90"] == pytest.approx(
        float(multiplier) * row_off["agent_cost_micro"]["p90"], abs=1
    )
    assert row_on["would_require_approval"] == on["approval_required"]


def test_long_context_estimate_uses_same_tokens_and_baseline_gate(capsys):
    args = ("--tier", "S", "--model", "grok-4.7")
    _, baseline = check(capsys, *args)
    costs = baseline["estimate"]["agent_cost_micro"]
    rates = load_pricing().resolve("grok-4.7")
    mix = {kind: Decimal(str(share)) for kind, share in load_priors()["token_mix"].items()}
    standard_usd_per_million = sum(getattr(rates, kind) * share for kind, share in mix.items()) / sum(mix.values())
    assert costs == {
        quantile: usd_to_micro(standard_usd_per_million * count / 1_000_000)
        for quantile, count in baseline["estimate"]["tokens"].items()
    }

    threshold = Decimal(costs["p75"]) * Decimal("1.5") / 1_000_000
    for flags in (("--dry-run",), ("--what-if",)):
        code, doc = check(capsys, *args, "--approval-threshold", threshold, *flags)
        assert code == 0
        assert doc["approval_required"] is False
        assert doc["would_require_approval"] is False
        assert doc["gate"]["agent_cost_micro"] == costs["p75"]
        scenario = doc["long_context"]
        assert scenario["threshold_tokens"] == 256_000
        assert scenario["threshold_basis"] == "prompt"
        assert scenario["priced_as"] == "grok-4.7"
        assert scenario["multipliers"] == dict.fromkeys(TOKEN_TYPES, 2)
        assert scenario["tokens"] == doc["estimate"]["tokens"]
        assert scenario["would_require_approval"] is True
        for quantile, cost in costs.items():
            assert scenario["agent_cost_micro"][quantile] == pytest.approx(2 * cost, abs=1)
            assert scenario["total_cost_micro"][quantile] == (
                scenario["agent_cost_micro"][quantile] + doc["estimate"]["human_cost_micro"]
            )
        for row in [row for row in doc["what_if"] if row["scenario"] == "long context"]:
            assert row["tokens_p50"] == scenario["tokens"]["p50"]
            assert row["agent_cost_micro"]["p50"] == pytest.approx((3 if row["fast"] else 2) * costs["p50"], abs=2)

    _, fast = check(capsys, *args, "--fast")
    assert fast["long_context"]["agent_cost_micro"]["p75"] == pytest.approx(3 * costs["p75"], abs=2)
    assert fast["long_context"]["multipliers"] == dict.fromkeys(TOKEN_TYPES, 1.5)


def test_check_with_custom_long_context_card(capsys, tmp_path):
    pricing = tmp_path / "pricing.toml"
    pricing.write_text(
        """
[default]
input = 1
cache_read = 1
output = 1

[models.custom]
input = 1
cache_read = 1
output = 1

[models.custom.long_context]
threshold_tokens = 100
threshold_basis = "input"
input = 3
cache_write = 3
cache_read = 3
output = 3
"""
    )
    code, doc = check(capsys, "--tier", "S", "--model", "custom", "--pricing", pricing, "--dry-run")
    assert code == 0
    scenario = doc["long_context"]
    assert scenario["threshold_tokens"] == 100
    assert scenario["threshold_basis"] == "input"
    assert scenario["agent_cost_micro"]["p75"] == 3 * doc["estimate"]["agent_cost_micro"]["p75"]


def test_variants_and_human_rate(capsys):
    _, doc = check(capsys, "--tier", "S")
    _, double = check(capsys, "--tier", "S", "--human-rate", "100")
    assert set(doc["variants"]) == {"agent_only", "human_only", "hybrid"}
    assert doc["baseline"] == "hybrid"
    assert set(doc["variants"]["human_only"]["agent_cost_micro"].values()) == {0}
    for name, variant in doc["variants"].items():
        assert double["variants"][name]["human_cost_micro"] == 2 * variant["human_cost_micro"]
    hybrid = doc["variants"]["hybrid"]
    assert hybrid["total_cost_micro"] == doc["estimate"]["total_cost_micro"]
    assert hybrid["agent_cost_micro"]["p75"] == doc["gate"]["agent_cost_micro"]


def test_similarity_and_shrinkage():
    prior = prior_parameters(load_priors())
    job = Job("S", files=2, sloc=30, repo="example")
    similar = Completed(job, 40_000_000)
    distant = Completed(Job("XL", files=80, sloc=4000, repo="other", model="grok-4.6", effort="high"), similar.tokens)
    near = predict(job, [similar], prior)
    far = predict(job, [distant], prior)
    more = predict(job, [similar] * 6, prior)
    assert near["tokens"]["p50"] > far["tokens"]["p50"] > prior.tokens_p50["S"]
    assert more["shrinkage_weight"] > near["shrinkage_weight"] > far["shrinkage_weight"]
    assert more["confidence"] == "medium"
    assert predict(job, [similar] * 15, prior)["confidence"] == "high"


def test_zero_history_prediction_uses_original_priors():
    prior = prior_parameters(load_priors())
    assert predict(Job("S"), [], prior) == {
        "tokens": {"p10": 4_978_000, "p50": 13_100_000, "p75": 20_305_000, "p90": 35_763_000},
        "basis": "priors",
        "confidence": "none",
        "n_eff": 0,
        "shrinkage_weight": 0,
    }


def test_history_transfers_relative_overruns_across_tiers():
    prior = prior_parameters(load_priors())
    large = Job("L")
    history = [Completed(large, 2 * prior.tokens_p50["L"])] * 8
    small_ratio = predict(Job("S"), history, prior)["tokens"]["p50"] / prior.tokens_p50["S"]
    large_ratio = predict(large, history, prior)["tokens"]["p50"] / prior.tokens_p50["L"]
    assert 1 < small_ratio < large_ratio < 2
    on_prior = [Completed(large, prior.tokens_p50["L"])]
    assert predict(Job("S"), on_prior, prior)["tokens"]["p50"] == prior.tokens_p50["S"]


def test_prediction_without_history_uses_bundled_priors():
    prior = prior_parameters(load_priors())
    assert predict(Job("S", effort="high"), [], prior) == {
        "tokens": {"p10": 6_222_500, "p50": 16_375_000, "p75": 25_381_250, "p90": 44_703_750},
        "basis": "priors",
        "confidence": "none",
        "n_eff": 0,
        "shrinkage_weight": 0,
    }


def test_calibrate_reduces_loo_error(tmp_path, capsys):
    rng = random.Random(242)
    jobs = tmp_path / "completed.jsonl"
    calibration = tmp_path / "calibration.json"
    medians = {"S": 35_000_000, "M": 45_000_000, "L": 60_000_000, "XL": 75_000_000}
    rows = [
        {
            "tier": tier,
            "files": i + 10,
            "repo": "synthetic",
            "actual": {"tokens": round(middle * rng.uniform(0.9, 1.1)), "human_hours": 6 if tier == "L" else None},
        }
        for tier, middle in medians.items()
        for i in range(8)
    ]
    jobs.write_text("\n".join(map(json.dumps, rows)))
    assert main(["calibrate", "--jobs", str(jobs), "--calibration", str(calibration), "--json"]) == 0
    report = json.loads(capsys.readouterr().out)["fit_report"]
    assert report["jobs"] == len(rows)
    assert report["calibrated_error"] < report["priors_only_error"]
    state = json.loads(calibration.read_text())
    assert report["human_hours_calibrated_error"] < report["human_hours_priors_only_error"]
    assert state["version"] == 1
    assert len(state["history"]) == len(rows)
    assert state["parameters"]["tokens_p50"]["L"] > 23_900_000
    _, doc = check(capsys, "--tier", "L", "--repo", "synthetic", "--calibration", calibration)
    assert doc["estimate"]["basis"] == "history"
    hours = doc["estimate"]["human_hours"]
    assert hours == state["parameters"]["hybrid_human_hours"]["L"]
    weight = 8 / (8 + report["shrinkage_k"])
    assert hours == pytest.approx(3.25 * (6 / 3.25) ** weight)
    assert doc["variants"]["agent_only"]["human_hours"] == 0.25
    assert doc["variants"]["human_only"]["human_hours"] == 8.0
    assert doc["estimate"]["human_cost_micro"] == usd_to_micro(Decimal(str(hours)) * 50)
    assert abs(doc["estimate"]["tokens"]["p50"] - medians["L"]) < medians["L"] - 23_900_000

    del state["parameters"]["hybrid_human_hours"]
    calibration.write_text(json.dumps(state))
    _, legacy = check(capsys, "--tier", "L", "--repo", "synthetic", "--calibration", calibration)
    assert legacy["estimate"]["human_hours"] == 3.25
    assert legacy["estimate"]["tokens"] == doc["estimate"]["tokens"]


def test_record_and_add_actual(tmp_path, capsys):
    ledger = tmp_path / "ledger.jsonl"
    calibration = tmp_path / "cal.json"
    record = ("--record", "--ledger", ledger, "--approval-threshold", "0")
    assert check(capsys, "--tier", "S", "--id", "one", *record)[0] == 3
    assert check(capsys, "--tier", "M", "--id", "two", *record, "--approved")[0] == 0
    rows = [json.loads(row) for row in ledger.read_text().splitlines()]
    assert [row["job"]["id"] for row in rows] == ["one", "two"]
    assert rows[0]["created_at"].endswith("+00:00")
    assert not rows[0]["approved"] and rows[1]["approved"]
    args = ["calibrate", "--ledger", str(ledger), "--calibration", str(calibration)]
    for tokens in ("40000000", "42000000"):
        assert main([*args, "--add-actual", "two", "--tokens", tokens, "--human-hours", "2.5"]) == 0
    state = json.loads(calibration.read_text())
    assert len(state["history"]) == 1
    item = state["history"][0]
    assert item["job"]["tier"] == "M"
    assert item["actual"] == {"tokens": 42_000_000, "agent_cost_usd": None, "human_hours": 2.5}
    assert len(ledger.read_text().splitlines()) == 4


def test_dry_run_is_reproducible_and_offline(tmp_path, monkeypatch, capsys):
    def forbidden_socket(*args, **kwargs):
        pytest.fail("dry run opened a socket")

    monkeypatch.setattr("socket.socket", forbidden_socket)
    args = ("--tier", "L", "--model", "grok-4.7-high-fast", "--dry-run", "--no-fast")
    assert check(capsys, *args) == check(capsys, *args)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("flags", [(), ("--store",), ("--record",)])
def test_store_modes(tmp_path, capsys, flags):
    ledger = tmp_path / "ledger.jsonl"
    args = ("--tier", "S", "--ledger", ledger, "--approval-threshold", "0")
    code, document = check(capsys, *args, *flags)
    assert code == 3
    assert document["mode"] == "store"
    assert document["job"]["id"]
    assert document["approval_required"] is document["would_require_approval"] is True
    assert not document["what_if"]
    saved = ledger.read_bytes()
    row = json.loads(saved)
    assert row.pop("created_at")
    assert row == document
    code, dry_run = check(capsys, *args, "--dry-run")
    assert code == 0 and dry_run["what_if"]
    assert ledger.read_bytes() == saved


def test_check_help_hides_record_alias(capsys):
    with pytest.raises(SystemExit) as error:
        main(["check", "--help"])
    assert error.value.code == 0
    output = capsys.readouterr().out
    assert "--dry-run" in output and "--store" in output and "--record" not in output


RUNBOOK_CONFIDENCE = {"low", "medium", "high"}
RUNBOOK_BASIS = {"historical", "heuristic", "vendor_quote", "manual", "not_estimated"}
RUNBOOK_FIELDS = {
    "estimated_tokens",
    "estimated_cost_usd",
    "confidence",
    "basis",
    "estimator",
    "estimator_version",
    "assumed_vendor",
    "assumed_model",
    "task_type",
    "complexity_tier",
    "estimated_at",
    "note",
}


def assert_runbook_record(record):
    assert set(record) <= RUNBOOK_FIELDS
    assert {"estimated_tokens", "estimated_cost_usd", "confidence", "basis"} <= set(record)
    assert type(record["estimated_tokens"]) is int and record["estimated_tokens"] >= 0
    assert type(record["estimated_cost_usd"]) is float and record["estimated_cost_usd"] >= 0
    assert record["confidence"] in RUNBOOK_CONFIDENCE
    assert record["basis"] in RUNBOOK_BASIS
    assert record["complexity_tier"] in {"S", "M", "L", "XL"}
    assert record["estimator"] == "ukaf-cli"


def test_job_without_task_type_is_unchanged(capsys):
    _, plain = check(capsys, "--tier", "M")
    assert plain["job"]["task_type"] is None
    assert plain["estimate"]["tokens"]["p50"] == 18_300_000
    assert "task_type" not in plain["cost_estimate"]


@pytest.mark.parametrize("name", ["verification", "VERIFICATION", "Verification"])
def test_task_type_is_case_insensitive(capsys, name):
    _, doc = check(capsys, "--tier", "S", "--task-type", name)
    assert doc["job"]["task_type"] == "Verification"
    assert doc["estimate"]["tokens"]["p50"] == round(13_100_000 * 0.3)
    assert doc["cost_estimate"]["task_type"] == "Verification"


def test_task_types_are_ordered_and_cheaper_than_feature(capsys):
    tokens = {
        name: check(capsys, "--tier", "M", "--task-type", name)[1]["estimate"]["tokens"]["p50"]
        for name in ("Feature", "Bug", "Security", "Documentation", "Verification", "Review")
    }
    assert tokens["Feature"] == 18_300_000
    assert tokens["Review"] < tokens["Verification"] < tokens["Documentation"] < tokens["Bug"] < tokens["Feature"]


def test_invalid_task_type(capsys):
    assert main(["check", "--json", "--tier", "S", "--task-type", "Chore"]) == 2
    assert "task_type must be one of" in capsys.readouterr().err


@pytest.mark.parametrize("tier", ["S", "M", "L", "XL"])
@pytest.mark.parametrize("task_type", [None, "Feature", "Bug", "Security", "Documentation", "Verification", "Review"])
def test_cost_estimate_matches_runbook_schema(capsys, tier, task_type):
    args = ["--tier", tier] + (["--task-type", task_type] if task_type else [])
    _, doc = check(capsys, *args)
    record = doc["cost_estimate"]
    assert_runbook_record(record)
    # Raw output keeps "none" and "priors"; the runbook record maps them.
    assert doc["estimate"]["confidence"] == "none"
    assert record["confidence"] == "low"
    assert record["basis"] == "heuristic"
    assert record["estimated_tokens"] == doc["estimate"]["tokens"]["p50"]
    assert record["estimated_cost_usd"] == doc["estimate"]["agent_cost_micro"]["p50"] / 1_000_000
    assert record["assumed_model"] == "grok-4.7"
    assert record["complexity_tier"] == tier


def test_runbook_json_flag_prints_only_the_record(capsys):
    assert main(["check", "--dry-run", "--runbook-json", "--tier", "S", "--task-type", "Bug"]) == 0
    record = json.loads(capsys.readouterr().out)
    assert_runbook_record(record)
    assert record["task_type"] == "Bug"


def test_unpriced_model_caps_confidence_at_low(capsys):
    _, doc = check(capsys, "--tier", "S", "--model", "some-other-vendor-model")
    assert doc["cost_estimate"]["confidence"] == "low"
    assert "not in the rate card" in doc["cost_estimate"]["note"]


def test_task_type_history_raises_confidence_and_basis(tmp_path, capsys):
    jobs = tmp_path / "jobs.jsonl"
    rows = [
        {"job": {"tier": "S", "task_type": "Verification"}, "actual": {"tokens": 3_000_000 + i * 100_000}}
        for i in range(15)
    ]
    jobs.write_text("".join(json.dumps(row) + "\n" for row in rows))
    calibration = tmp_path / "cal.json"
    assert main(["calibrate", "--jobs", str(jobs), "--calibration", str(calibration)]) == 0
    capsys.readouterr()
    _, verified = check(capsys, "--tier", "S", "--task-type", "Verification", "--calibration", calibration)
    _, feature = check(capsys, "--tier", "S", "--task-type", "Feature", "--calibration", calibration)
    assert verified["cost_estimate"]["basis"] == "historical"
    assert verified["cost_estimate"]["confidence"] == "high"
    assert verified["estimate"]["tokens"]["p50"] == pytest.approx(3_700_000, rel=0.1)
    # Feature has no completed jobs of its own type, so confidence stays capped at low.
    assert feature["cost_estimate"]["confidence"] == "low"
    # Verification history must not drag the Feature tier median down.
    state = json.loads(calibration.read_text())
    assert state["parameters"]["task_type"]["Verification"] == 0.3
    assert state["parameters"]["tokens_p50"]["S"] > 0.9 * 13_100_000 * 0.9


def test_task_type_similarity_and_prior_multiplier():
    prior = prior_parameters(load_priors())
    assert prior.task_type["Feature"] == 1.0
    review = Job("S", task_type="Review")
    assert predict(review, [], prior)["tokens"]["p50"] == round(prior.tokens_p50["S"] * 0.25)
    history = [Completed(Job("S", task_type="Review"), 10_000_000)] * 6
    same = predict(review, history, prior)["tokens"]["p50"]
    other = predict(Job("S", task_type="Feature"), history, prior)
    assert same > predict(review, [], prior)["tokens"]["p50"]
    assert other["n_eff"] < predict(review, history, prior)["n_eff"]


def test_calibration_file_without_task_types_still_loads(tmp_path, capsys):
    jobs = tmp_path / "jobs.jsonl"
    jobs.write_text('{"job":{"tier":"M"},"actual":{"tokens":20000000}}\n')
    calibration = tmp_path / "cal.json"
    assert main(["calibrate", "--jobs", str(jobs), "--calibration", str(calibration)]) == 0
    state = json.loads(calibration.read_text())
    capsys.readouterr()
    del state["parameters"]["task_type"]
    calibration.write_text(json.dumps(state))
    _, doc = check(capsys, "--tier", "M", "--task-type", "Bug", "--calibration", calibration)
    assert_runbook_record(doc["cost_estimate"])


RUNBOOK_SOURCES = {"cursor_export_ukaf_cli", "provider_reported", "not_measured"}


def calibrate_json(capsys, *args):
    code = main(["calibrate", "--json", *map(str, args)])
    output = capsys.readouterr()
    return code, (json.loads(output.out) if output.out.strip() else None), output.err


def stored_job(capsys, ledger, job_id, *extra):
    code, doc = check(capsys, "--tier", "M", "--id", job_id, "--ledger", ledger, "--store", *extra)
    assert code == 0
    return doc


def test_vendor_rate_card_rows_are_cited_and_do_not_override_cursor():
    import tomllib

    from ukaf.pricing import PACKAGE_PRICING, VENDOR_PRICING

    with VENDOR_PRICING.open("rb") as handle:
        vendors = tomllib.load(handle)["models"]
    with PACKAGE_PRICING.open("rb") as handle:
        cursor = tomllib.load(handle)["models"]
    assert vendors
    assert not set(vendors) & set(cursor)
    for name, row in vendors.items():
        assert row["vendor"] in {"OpenAI", "Anthropic", "Google"}, name
        assert row["source"].startswith("https://"), name
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", row["captured"]), name
        assert all(row[kind] > 0 for kind in TOKEN_TYPES), name
    card = load_pricing()
    rates = card.resolve("gpt-6.2-sol")
    assert (rates.priced_as, rates.vendor) == ("gpt-6.2-sol", "OpenAI")
    assert card.resolve("grok-4.7").vendor is None
    assert card.resolve("claude-sonnet-5.5").priced_as == "claude-sonnet-5.5"


def test_vendor_priced_check_reports_vendor_and_source(capsys):
    _, doc = check(capsys, "--tier", "S", "--model", "gpt-6.2-sol")
    record = doc["cost_estimate"]
    assert record["assumed_vendor"] == "OpenAI"
    assert record["assumed_model"] == "gpt-6.2-sol"
    assert "not in the rate card" not in record["note"]
    assert doc["pricing"]["priced_as"] == "gpt-6.2-sol"
    assert doc["pricing"]["source"].startswith("https://")
    assert doc["pricing"]["captured"] == "2026-12-13"
    rates = load_pricing().resolve("gpt-6.2-sol")
    mix = {key: Decimal(str(value)) for key, value in load_priors()["token_mix"].items()}
    expected = rates.token_cost(mix, long_context=False) / sum(mix.values()) * 13_100_000
    assert doc["estimate"]["agent_cost_micro"]["p50"] == usd_to_micro(expected)
    _, cursor = check(capsys, "--tier", "S")
    assert "assumed_vendor" not in cursor["cost_estimate"]
    assert cursor["pricing"]["vendor"] is None


def test_unknown_model_stays_default_priced_and_low_confidence(capsys):
    _, doc = check(capsys, "--tier", "S", "--model", "gpt-9-imaginary")
    assert doc["pricing"]["priced_as"] == "default"
    assert doc["cost_estimate"]["confidence"] == "low"
    assert "assumed_vendor" not in doc["cost_estimate"]


def test_custom_pricing_card_replaces_bundled_vendor_rows(capsys, tmp_path):
    card = tmp_path / "card.toml"
    card.write_text("[default]\ninput = 1\ncache_write = 1\ncache_read = 0.1\noutput = 2\n")
    _, doc = check(capsys, "--tier", "S", "--model", "gpt-6.2-sol", "--pricing", card, "--dry-run")
    assert doc["pricing"]["priced_as"] == "default"


def test_add_actual_records_source_and_reports_runbook_actual(tmp_path, capsys):
    ledger, calibration = tmp_path / "ledger.jsonl", tmp_path / "cal.json"
    stored_job(capsys, ledger, "one")
    args = ["--ledger", ledger, "--calibration", calibration]
    code, doc, _ = calibrate_json(
        capsys,
        *args,
        "--add-actual",
        "one",
        "--tokens",
        9_000_000,
        "--agent-cost-usd",
        "4.25",
        "--actual-source",
        "provider_reported",
    )
    assert code == 0
    assert doc["actual_cost"] == {"actual_tokens": 9_000_000, "actual_cost_usd": 4.25, "source": "provider_reported"}
    assert doc["actual_cost"]["source"] in RUNBOOK_SOURCES
    rows = [json.loads(line) for line in ledger.read_text().splitlines()]
    assert rows[-1]["actual"]["source"] == "provider_reported"
    state = json.loads(calibration.read_text())
    assert state["history"][0]["actual"]["source"] == "provider_reported"
    assert doc["fit_report"]["sources"] == {"provider_reported": 1}
    assert doc["fit_report"]["models"] == {"grok-4.7": 1}


def test_actual_source_is_validated(tmp_path, capsys):
    assert main(["calibrate", "--add-actual", "x", "--tokens", "1", "--actual-source", "guess"]) == 2
    assert "invalid choice" in capsys.readouterr().err
    assert main(["calibrate", "--tokens", "5", "--actual-source", "provider_reported"]) == 2
    assert "--actual-source requires --add-actual" in capsys.readouterr().err
    rows = tmp_path / "jobs.jsonl"
    rows.write_text('{"job":{"tier":"S"},"actual":{"tokens":5,"source":"made_up"}}\n')
    assert main(["calibrate", "--jobs", str(rows), "--calibration", str(tmp_path / "c.json")]) == 2
    assert "actual source must be one of" in capsys.readouterr().err


def test_not_measured_actual_is_recorded_without_tokens(tmp_path, capsys):
    ledger, calibration = tmp_path / "ledger.jsonl", tmp_path / "cal.json"
    stored_job(capsys, ledger, "one")
    stored_job(capsys, ledger, "two")
    args = ["--ledger", ledger, "--calibration", calibration]
    assert calibrate_json(capsys, *args, "--add-actual", "one", "--tokens", 8_000_000)[0] == 0
    code, _, error = calibrate_json(capsys, *args, "--add-actual", "two", "--actual-source", "not_measured")
    assert code == 2 and "--not-measured-reason" in error
    code, doc, _ = calibrate_json(
        capsys,
        *args,
        "--add-actual",
        "two",
        "--actual-source",
        "not_measured",
        "--not-measured-reason",
        "local agent run, no usage export",
    )
    assert code == 0
    assert doc["actual_cost"] == {
        "actual_tokens": None,
        "actual_cost_usd": None,
        "source": "not_measured",
        "not_measured_reason": "local agent run, no usage export",
    }
    assert doc["fit_report"]["jobs"] == 1
    last = json.loads(ledger.read_text().splitlines()[-1])
    assert last["actual"]["source"] == "not_measured"
    # Later runs skip the unmeasured row instead of failing.
    assert calibrate_json(capsys, *args)[1]["fit_report"]["jobs"] == 1


@pytest.mark.parametrize("suffix", ["jsonl", "csv"])
def test_usage_file_import(tmp_path, capsys, suffix):
    ledger, calibration = tmp_path / "ledger.jsonl", tmp_path / "cal.json"
    for job_id in ("a", "b"):
        stored_job(capsys, ledger, job_id)
    usage = tmp_path / f"usage.{suffix}"
    if suffix == "csv":
        usage.write_text("job_id,tokens,agent_cost_usd,source\na,7000000,3.10,\nb,9000000,,cursor_export_ukaf_cli\n")
    else:
        usage.write_text(
            '{"job_id":"a","tokens":7000000,"agent_cost_usd":"3.10"}\n'
            '{"job_id":"b","tokens":9000000,"source":"cursor_export_ukaf_cli"}\n'
        )
    code, doc, _ = calibrate_json(capsys, "--ledger", ledger, "--calibration", calibration, "--usage-file", usage)
    assert code == 0
    assert doc["fit_report"]["jobs"] == 2
    assert doc["fit_report"]["sources"] == {"provider_reported": 1, "cursor_export_ukaf_cli": 1}
    rows = [json.loads(line) for line in ledger.read_text().splitlines()]
    assert [row["actual"]["source"] for row in rows if row.get("actual")] == [
        "provider_reported",
        "cursor_export_ukaf_cli",
    ]
    assert rows[-2]["actual"]["agent_cost_usd"] == "3.10"


@pytest.mark.parametrize(
    "line",
    [
        '{"job_id":"missing","tokens":5}',
        '{"job_id":"a","tokens":5,"prompt":"secret"}',
        '{"job_id":"a","tokens":5,"source":"not_measured"}',
    ],
)
def test_usage_file_errors_leave_ledger_untouched(tmp_path, capsys, line):
    ledger = tmp_path / "ledger.jsonl"
    stored_job(capsys, ledger, "a")
    before = ledger.read_bytes()
    usage = tmp_path / "usage.jsonl"
    usage.write_text('{"job_id":"a","tokens":5}\n' + line + "\n")
    code, _, error = calibrate_json(
        capsys, "--ledger", ledger, "--calibration", tmp_path / "c.json", "--usage-file", usage
    )
    assert code == 2 and error.startswith("ukaf:")
    assert ledger.read_bytes() == before


def test_only_source_filters_the_fit(tmp_path, capsys):
    jobs = tmp_path / "jobs.jsonl"
    rows = [
        {"job": {"tier": "S"}, "actual": {"tokens": 6_000_000, "source": "provider_reported"}},
        {"job": {"tier": "S"}, "actual": {"tokens": 6_500_000, "source": "provider_reported"}},
        {"job": {"tier": "S"}, "actual": {"tokens": 30_000_000, "source": "cursor_export_ukaf_cli"}},
        {"job": {"tier": "S"}, "actual": {"tokens": 7_000_000}},
    ]
    jobs.write_text("".join(json.dumps(row) + "\n" for row in rows))
    calibration = tmp_path / "cal.json"
    _, everything, _ = calibrate_json(capsys, "--jobs", jobs, "--calibration", calibration)
    assert everything["fit_report"]["sources"] == {
        "provider_reported": 2,
        "cursor_export_ukaf_cli": 1,
        "unspecified": 1,
    }
    _, only, _ = calibrate_json(
        capsys, "--jobs", jobs, "--calibration", calibration, "--only-source", "provider_reported"
    )
    assert only["fit_report"]["jobs"] == 2
    assert only["fit_report"]["only_source"] == "provider_reported"
    assert everything["fit_report"]["only_source"] is None
