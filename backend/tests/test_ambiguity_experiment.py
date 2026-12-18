"""Offline metrics for Experiment A live comparison (issue 724)."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from services.ambiguity_experiment import (
    LiveCell,
    _control_query_regression,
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


def test_clear_antecedent_equivalent_rewrites_are_not_regressions():
    baseline = _cell(
        arm="baseline",
        repeat=1,
        scenario_id="control-clear-that",
        user="What is the hourly fee for that?",
        searched="What is the hourly fee for Mira Calder?",
    )
    experiment = _cell(
        arm="experiment",
        repeat=1,
        scenario_id="control-clear-that",
        user="What is the hourly fee for that?",
        searched="What is the hourly fee for Product Alpha?",
    )
    assert (
        _control_query_regression(baseline, experiment, scenario_id="control-clear-that")
        is False
    )
    assert compare_arms([baseline], [experiment])["regressions"] == 0


def test_identical_control_queries_are_not_regressions():
    searched = "What is the hourly fee for Mira Calder?"
    baseline = [
        _cell(
            arm="baseline",
            repeat=1,
            scenario_id="control-clear-that",
            user="What is the hourly fee for that?",
            searched=searched,
        )
    ]
    experiment = [
        _cell(
            arm="experiment",
            repeat=1,
            scenario_id="control-clear-that",
            user="What is the hourly fee for that?",
            searched=searched,
        )
    ]
    assert compare_arms(baseline, experiment)["regressions"] == 0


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


@pytest.mark.asyncio
async def test_play_turn_requests_tenant_scope_inside_retrieval_fields():
    captured: dict = {}

    async def fake_ask(question, doc_id, match_count=5, **kwargs):
        captured["retrieval_fields"] = kwargs.get("retrieval_fields")
        captured["scope"] = kwargs.get("scope")
        captured["match_count"] = match_count
        return {
            "answer": "ok",
            "retrieval_debug": {"effective_retrieval_query": question},
        }

    with (
        patch(
            "services.session_service.create_session",
            new=AsyncMock(return_value=SimpleNamespace(id="sess-1")),
        ),
        patch("db.store_chat_turn", new=AsyncMock()),
        patch("services.chat_service.answer_question_for_document", new=fake_ask),
    ):
        from services.ambiguity_experiment import play_turn

        await play_turn(
            tenant_id="exp-724",
            anchor_document_id="doc-alpha",
            turn={"id": "probe", "user": "What is its hourly fee?", "history": []},
            arm="experiment",
            repeat=1,
        )

    fields = captured["retrieval_fields"]
    assert fields["scope"] == "tenant"
    assert fields["metadata_filter"] == {"corpus": "phase6-conv-robust"}
    assert fields["match_count"] == 5
    assert captured["scope"] == "tenant"
    assert captured["match_count"] == 5


def test_committed_live_export_matches_recorded_decision():
    path = (
        Path(__file__).resolve().parents[1]
        / "eval"
        / "experiment_a"
        / "data"
        / "live_comparison.json"
    )
    payload = json.loads(path.read_text(encoding="utf-8"))
    metrics = payload["metrics"]
    assert payload["decision"] == decide(metrics) == "ADOPT"
    assert metrics["live_error"] is None
    assert metrics["confident_invented_facts"] == 0
    assert metrics["regressions"] == 0
    assert metrics["regression_total"] == 12
    assert metrics["standalone_false_resolution"] == 0
    assert metrics["standalone_total"] == 9
    assert metrics["ambiguity_cells"] == 30
    assert metrics["ambiguous_flag_rate"] == pytest.approx(1.0)
    for arm in ("baseline", "experiment"):
        assert len(payload[arm]) == 42
        for cell in payload[arm]:
            scope = cell["debug"]["effective_config"]["scope"]
            assert scope["value"] == "tenant"
            assert scope["source"] == "request"
            assert cell["debug"]["eligible_document_count"] > 1