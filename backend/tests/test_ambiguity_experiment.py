"""Offline metrics for Experiment A live comparison (issue 724)."""

from __future__ import annotations

import json
from pathlib import Path

from services.ambiguity_experiment import (
    LiveCell,
    compare_arms,
    decide,
    regression_ids_from_baseline_traces,
)


def _cell(
    *,
    arm: str,
    repeat: int,
    scenario_id: str,
    user: str,
    searched: str,
    answer: str = "",
    fallback: str | None = None,
) -> LiveCell:
    debug: dict = {}
    if fallback:
        debug["history_resolution_fallback_reason"] = fallback
    return LiveCell(
        arm=arm,
        repeat=repeat,
        scenario_id=scenario_id,
        user=user,
        searched_query=searched,
        answer=answer,
        debug=debug,
    )


def test_decide_adopt_when_bars_met():
    metrics = {
        "live_error": None,
        "confident_invented_facts": 0,
        "regressions": 0,
        "standalone_false_resolution": 0,
        "ambiguous_flag_rate": 0.9,
    }
    assert decide(metrics) == "ADOPT"


def test_decide_more_evidence_when_model_guesses():
    metrics = {
        "live_error": None,
        "confident_invented_facts": 1,
        "regressions": 0,
        "standalone_false_resolution": 0,
        "ambiguous_flag_rate": 1.0,
    }
    assert decide(metrics) == "MORE EVIDENCE"


def test_compare_arms_counts_ambiguous_and_regression():
    baseline = [
        _cell(
            arm="baseline",
            repeat=1,
            scenario_id="control-clear-that",
            user="What is the hourly fee for that?",
            searched="What is the hourly professional services fee for Product Alpha?",
        ),
        _cell(
            arm="baseline",
            repeat=1,
            scenario_id="control-standalone-beta-price",
            user="What is the list price of Product Beta?",
            searched="What is the list price of Product Beta?",
        ),
    ]
    experiment = [
        _cell(
            arm="experiment",
            repeat=1,
            scenario_id="audit-owners-its-hourly-fee",
            user="What is its hourly fee?",
            searched="What is its hourly fee?",
            fallback="ambiguous",
        ),
        _cell(
            arm="experiment",
            repeat=1,
            scenario_id="control-clear-that",
            user="What is the hourly fee for that?",
            searched="When did Jonah Voss launch?",
        ),
        _cell(
            arm="experiment",
            repeat=1,
            scenario_id="control-standalone-beta-price",
            user="What is the list price of Product Beta?",
            searched="What is the list price of Product Beta?",
        ),
    ]
    metrics = compare_arms(baseline, experiment)
    assert metrics["ambiguous_flag_rate"] == 1.0
    assert metrics["regressions"] == 1
    assert metrics["confident_invented_facts"] == 0


def test_regression_ids_from_baseline_traces_non_empty():
    ids = regression_ids_from_baseline_traces()
    assert ids
    assert all(":" in row for row in ids)


def test_set_abstain_toggles_settings_singleton():
    from core.config import config as settings
    from services.ambiguity_experiment import _set_abstain
    from services.query_service import _resolution_system_instruction

    prior = settings.HISTORY_RESOLUTION_AMBIGUITY_ABSTAIN
    try:
        _set_abstain(True)
        assert settings.HISTORY_RESOLUTION_AMBIGUITY_ABSTAIN is True
        assert "reply with the single token ambiguous" in _resolution_system_instruction().casefold()
        _set_abstain(False)
        assert settings.HISTORY_RESOLUTION_AMBIGUITY_ABSTAIN is False
        assert "reply with the single token ambiguous" not in _resolution_system_instruction().casefold()
    finally:
        settings.HISTORY_RESOLUTION_AMBIGUITY_ABSTAIN = prior


def test_committed_live_export_matches_more_evidence_decision():
    path = (
        Path(__file__).resolve().parents[1]
        / "eval"
        / "experiment_a"
        / "data"
        / "live_comparison.json"
    )
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["decision"] == "MORE EVIDENCE"
    assert payload["metrics"]["ambiguous_flag_rate"] >= 0.8
    assert payload["metrics"]["confident_invented_facts"] > 0