"""P6-W4-B retrieval-history window experiment: scenarios, scoring, decision."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from services import query_service
from services.history_window_experiment import (
    CORPUS_DECLARATION,
    CORPUS_DIR,
    DISTANCES,
    FAMILY_LONG_DISTANCE,
    FAMILY_NEGATIVE_CONTROL,
    FAMILY_STANDALONE,
    REPEATS,
    WINDOWS,
    _RESOLVER_SYSTEM_INSTRUCTION,
    HistoryTurn,
    HistoryWindowExperimentError,
    HistoryWindowPlayer,
    HistoryWindowScenario,
    ProbeTrace,
    RepeatMetrics,
    antecedent_visible,
    build_scenario_set,
    collect_traces,
    decide_from_metrics,
    dump_scenarios_json,
    evaluate_repeat_against_baseline,
    expand_fillers,
    filler_turn_count,
    metrics_grid,
    prompt_token_count,
    prompt_tokens_for_window,
    resolver_prompt_text,
    retrieval_slice,
    score_all,
    score_trace,
    seeded_history_messages,
    trace_from_chat_response,
    validate_scenario_set,
    visibility_grid,
)
from services.query_service import _call_standalone_resolution, _format_history_context


def _scenario(**overrides) -> HistoryWindowScenario:
    base = dict(
        id="ld-gamma-launch-d8",
        family=FAMILY_LONG_DISTANCE,
        distance=8,
        logical_keys=("product-gamma", "service-north"),
        history=(
            HistoryTurn("When did Product Gamma launch?", "Product Gamma launched on 30 June 2017."),
            HistoryTurn(
                "What are the desk hours for Service North?",
                "Service North desk hours are 06:00 to 18:00.",
            ),
            HistoryTurn(
                "Who is the escalation contact for Service North?",
                "The escalation contact for Service North is Nia Holt.",
            ),
            HistoryTurn(
                "What is the response target for Service North?",
                "The Service North response target is 30 minutes.",
            ),
        ),
        probe="When did it launch?",
        expected_referent="Product Gamma",
        wrong_referents=("Service North",),
        history_entities=("Product Gamma", "Service North"),
        expected_facts=("30 June 2017",),
    )
    base.update(overrides)
    return HistoryWindowScenario(**base)


def _trace(scenario: HistoryWindowScenario, **overrides) -> ProbeTrace:
    base = dict(
        scenario_id=scenario.id,
        family=scenario.family,
        distance=scenario.distance,
        window=6,
        repeat=1,
        searched_query="When did Product Gamma launch?",
        original_query=scenario.probe,
        resolution_applied=True,
        skipped_reason=None,
        latency_ms=100,
        prompt_tokens=80,
        answer="Product Gamma launched on 30 June 2017.",
        retrieval_messages_used=6,
        retrieval_messages_dropped=2,
        antecedent_visible=False,
    )
    base.update(overrides)
    return ProbeTrace(**base)


def _metrics(*, window: int, repeat: int, **overrides) -> RepeatMetrics:
    base = dict(
        window=window,
        repeat=repeat,
        n_long_distance=15,
        n_negative_control=6,
        n_standalone=4,
        correct_referent_rate=0.40,
        wrong_older_referent_rate=0.10,
        end_answer_accuracy=0.50,
        standalone_false_resolution=0,
        median_latency_ms=100.0,
        p95_latency_ms=200.0,
        median_prompt_tokens=80.0,
    )
    base.update(overrides)
    return RepeatMetrics(**base)


def test_corpus_declaration_lists_the_eight_audit_files():
    import json

    declaration = json.loads(CORPUS_DECLARATION.read_text(encoding="utf-8"))
    names = {row["file_name"] for row in declaration["documents"]}
    assert names == {
        "product-alpha.txt",
        "product-beta.txt",
        "product-gamma.txt",
        "policy-harbor.txt",
        "policy-keel.txt",
        "service-north.txt",
        "service-south.txt",
        "catalog-glossary.txt",
    }
    for row in declaration["documents"]:
        path = CORPUS_DIR / row["file_name"]
        assert path.is_file()
        assert "corpus" in row["metadata"]


def test_scenario_set_meets_issue_floors_and_covers_distances():
    scenarios = build_scenario_set()
    long_distance = [s for s in scenarios if s.family == FAMILY_LONG_DISTANCE]
    controls = [s for s in scenarios if s.family == FAMILY_NEGATIVE_CONTROL]
    standalone = [s for s in scenarios if s.family == FAMILY_STANDALONE]
    assert len(long_distance) >= 12
    assert len(controls) >= 6
    assert {s.distance for s in long_distance} == set(DISTANCES)
    assert WINDOWS == (6, 10, 14)
    assert REPEATS == 3
    assert {s.distance for s in controls} == {8, 10, 12}
    assert standalone
    ids = [s.id for s in scenarios]
    assert len(ids) == len(set(ids))


def test_audit_dialogue_is_in_the_long_distance_set():
    scenarios = build_scenario_set()
    audit = next(s for s in scenarios if s.id == "ld-gamma-launch-d8")
    assert audit.probe == "When did it launch?"
    assert audit.expected_referent == "Product Gamma"
    assert "Service North" in audit.wrong_referents
    assert len(seeded_history_messages(audit.history)) == 8


def test_filler_count_and_visibility_match_slice_history():
    assert filler_turn_count(4) == 1
    assert filler_turn_count(8) == 3
    assert filler_turn_count(12) == 5
    assert antecedent_visible(4, 6) is True
    assert antecedent_visible(6, 6) is True
    assert antecedent_visible(8, 6) is False
    assert antecedent_visible(8, 10) is True
    assert antecedent_visible(12, 10) is False
    assert antecedent_visible(12, 14) is True
    scenario = next(s for s in build_scenario_set() if s.id == "ld-gamma-launch-d8")
    window6 = retrieval_slice(scenario.history, 6)
    window10 = retrieval_slice(scenario.history, 10)
    assert len(window6) == 6
    assert "Product Gamma" not in window6[0]["content"]
    assert "Product Gamma" in window10[0]["content"]


def test_expand_fillers_cycles_the_pool():
    pool = (HistoryTurn("u1", "a1"), HistoryTurn("u2", "a2"))
    filled = expand_fillers(pool, 5)
    assert [turn.user for turn in filled] == ["u1", "u2", "u1", "u2", "u1"]
    with pytest.raises(HistoryWindowExperimentError):
        expand_fillers((), 1)
    with pytest.raises(HistoryWindowExperimentError):
        filler_turn_count(5)


def _production_resolver_system_instruction() -> str:
    """Live resolver instruction: module constant on current main, else inlined."""
    module_const = getattr(query_service, "_RESOLUTION_SYSTEM_INSTRUCTION", None)
    if isinstance(module_const, str):
        return module_const
    for const in _call_standalone_resolution.__code__.co_consts:
        if isinstance(const, str) and const.startswith(
            "You are a query resolution assistant"
        ):
            return const
    raise AssertionError(
        "query_service no longer exposes the resolver system instruction"
    )


def test_resolver_system_instruction_is_copied_from_query_service():
    # Production moved the literal out of _call_standalone_resolution into
    # _RESOLUTION_SYSTEM_INSTRUCTION; co_consts is only the pre-extraction shape.
    assert _RESOLVER_SYSTEM_INSTRUCTION == _production_resolver_system_instruction()


def test_resolver_prompt_matches_production_history_formatting():
    history = [{"role": "user", "content": "When did Product Gamma launch?"}]
    prompt = resolver_prompt_text("When did it launch?", history)
    assert _format_history_context(history) in prompt
    assert "Follow-up question: When did it launch?" in prompt
    assert "query resolution assistant" in prompt
    source = _call_standalone_resolution.__doc__
    assert source is not None
    tokens = prompt_token_count(prompt)
    assert tokens == len(prompt.split())
    assert tokens > 20


def test_prompt_tokens_grow_only_after_the_window_includes_more_history():
    scenario = next(s for s in build_scenario_set() if s.id == "ld-gamma-launch-d12")
    tokens6 = prompt_tokens_for_window(scenario, 6)
    tokens10 = prompt_tokens_for_window(scenario, 10)
    tokens14 = prompt_tokens_for_window(scenario, 14)
    assert tokens10 > tokens6
    assert tokens14 > tokens10
    short = next(s for s in build_scenario_set() if s.id == "ld-gamma-launch-d4")
    assert prompt_tokens_for_window(short, 6) == prompt_tokens_for_window(short, 14)


def test_score_long_distance_referent_and_answer():
    scenario = _scenario()
    correct = score_trace(
        scenario,
        _trace(scenario, searched_query="When did Product Gamma launch?"),
    )
    assert correct.correct_referent is True
    assert correct.wrong_older_referent is False
    assert correct.answer_correct is True
    miss = score_trace(
        scenario,
        _trace(
            scenario,
            searched_query="When did Service North launch?",
            answer="Not enough information.",
        ),
    )
    assert miss.correct_referent is False
    assert miss.wrong_older_referent is True
    assert miss.answer_correct is False


def test_score_negative_control_flags_older_referent():
    scenario = _scenario(
        id="nc-north-hours-d8",
        family=FAMILY_NEGATIVE_CONTROL,
        probe="What are its hours?",
        expected_referent="Service North",
        wrong_referents=("Product Gamma",),
        expected_facts=("06:00", "18:00"),
    )
    hurt = score_trace(
        scenario,
        _trace(
            scenario,
            searched_query="What are Product Gamma's hours?",
            answer="Not enough information.",
        ),
    )
    assert hurt.correct_referent is False
    assert hurt.wrong_older_referent is True
    ok = score_trace(
        scenario,
        _trace(
            scenario,
            searched_query="What are the hours for Service North?",
            answer="Service North desk hours are 06:00 to 18:00.",
        ),
    )
    assert ok.correct_referent is True
    assert ok.wrong_older_referent is False
    assert ok.answer_correct is True


def test_score_standalone_false_resolution():
    scenario = _scenario(
        id="sa-named-beta-price-d8",
        family=FAMILY_STANDALONE,
        probe="What is the list price of Product Beta?",
        expected_referent=None,
        wrong_referents=(),
        history_entities=("Product Gamma", "Service North", "Product Beta"),
        expected_facts=("19 dollars",),
    )
    clean = score_trace(
        scenario,
        _trace(
            scenario,
            searched_query="What is the list price of Product Beta?",
            resolution_applied=False,
            skipped_reason="standalone_question",
            answer="The list price of Product Beta is 19 dollars.",
        ),
    )
    assert clean.standalone_false_resolution is False
    leaked = score_trace(
        scenario,
        _trace(
            scenario,
            searched_query="What is the list price of Product Gamma?",
            resolution_applied=True,
        ),
    )
    assert leaked.standalone_false_resolution is True


def test_trace_from_chat_response_reads_debug_fields():
    scenario = _scenario()
    response = {
        "status": "ok",
        "answer": "Product Gamma launched on 30 June 2017.",
        "retrieval_debug": {
            "original_query": "When did it launch?",
            "history_resolved_query": "When did Product Gamma launch?",
            "effective_retrieval_query": "When did Product Gamma launch?",
            "history_resolution_applied": True,
            "history_resolution_latency_ms": 88,
            "history_window": {"retrieval": 6, "generation": 8},
            "history_truncation": {"retrieval_messages_dropped": 2},
        },
    }
    trace = trace_from_chat_response(scenario, window=6, repeat=2, response=response)
    assert trace.searched_query == "When did Product Gamma launch?"
    assert trace.latency_ms == 88
    assert trace.retrieval_messages_dropped == 2
    assert trace.repeat == 2
    assert trace.antecedent_visible is False
    assert trace.prompt_tokens == prompt_tokens_for_window(scenario, 6)


@pytest.mark.asyncio
async def test_collect_traces_covers_windows_and_repeats():
    scenarios = [
        s for s in build_scenario_set() if s.id in {"ld-gamma-launch-d8", "nc-north-hours-d8"}
    ]

    async def play(scenario, window, repeat):
        referent = scenario.expected_referent or "none"
        return {
            "answer": " ".join(scenario.expected_facts),
            "retrieval_debug": {
                "history_resolved_query": f"{scenario.probe} {referent}",
                "history_resolution_applied": scenario.family != FAMILY_STANDALONE,
                "history_resolution_latency_ms": 50 + window,
                "history_window": {"retrieval": window, "generation": 10},
                "history_truncation": {
                    "retrieval_messages_dropped": max(0, scenario.distance - window)
                },
            },
        }

    traces = await collect_traces(scenarios, play, windows=WINDOWS, repeats=REPEATS)
    assert len(traces) == len(scenarios) * len(WINDOWS) * REPEATS
    scores = score_all(scenarios, traces)
    grid = metrics_grid(scores)
    assert len(grid) == len(WINDOWS) * REPEATS
    cell = next(item for item in grid if item.window == 6 and item.repeat == 1)
    assert cell.n_long_distance == 1
    assert cell.n_negative_control == 1
    assert cell.median_latency_ms == 56.0


def test_visibility_grid_is_deterministic_and_window_shaped():
    rows = visibility_grid()
    long_distance = [s for s in build_scenario_set() if s.family == FAMILY_LONG_DISTANCE]
    assert len(rows) == len(long_distance) * len(WINDOWS)
    hidden = [
        row
        for row in rows
        if row["scenario_id"] == "ld-gamma-launch-d8" and row["window"] == 6
    ]
    recovered = [
        row
        for row in rows
        if row["scenario_id"] == "ld-gamma-launch-d8" and row["window"] == 10
    ]
    assert hidden == [
        {
            "scenario_id": "ld-gamma-launch-d8",
            "distance": 8,
            "window": 6,
            "antecedent_visible": False,
            "prompt_tokens": hidden[0]["prompt_tokens"],
        }
    ]
    assert recovered[0]["antecedent_visible"] is True


def test_adoption_picks_smallest_window_that_passes_every_repeat():
    metrics = []
    for repeat in range(1, 4):
        metrics.append(_metrics(window=6, repeat=repeat, correct_referent_rate=0.40))
        metrics.append(
            _metrics(
                window=10,
                repeat=repeat,
                correct_referent_rate=0.70,
                median_latency_ms=110.0,
                p95_latency_ms=220.0,
                median_prompt_tokens=90.0,
                end_answer_accuracy=0.55,
            )
        )
        metrics.append(
            _metrics(
                window=14,
                repeat=repeat,
                correct_referent_rate=0.80,
                median_latency_ms=110.0,
                p95_latency_ms=220.0,
                median_prompt_tokens=90.0,
                end_answer_accuracy=0.55,
            )
        )
    decision = decide_from_metrics(metrics, live_complete=True)
    assert decision.decision == "adopt"
    assert decision.adopted_window == 10


def test_adoption_rejects_when_the_lift_is_below_twenty_points():
    metrics = []
    for repeat in range(1, 4):
        metrics.append(_metrics(window=6, repeat=repeat))
        metrics.append(_metrics(window=10, repeat=repeat, correct_referent_rate=0.50))
        metrics.append(_metrics(window=14, repeat=repeat, correct_referent_rate=0.50))
    decision = decide_from_metrics(metrics, live_complete=True)
    assert decision.decision == "reject"
    assert decision.adopted_window is None
    check = evaluate_repeat_against_baseline(
        _metrics(window=10, repeat=1, correct_referent_rate=0.50),
        _metrics(window=6, repeat=1, correct_referent_rate=0.40),
    )
    assert check.passed is False
    assert any("correct-referent lift" in item for item in check.failures)


def test_adoption_is_more_evidence_when_the_live_sweep_is_incomplete():
    metrics = [_metrics(window=6, repeat=1)]
    decision = decide_from_metrics(metrics, live_complete=False)
    assert decision.decision == "more_evidence"
    assert decision.adopted_window is None


def test_wrong_older_increase_or_latency_ceiling_fails_the_repeat():
    baseline = _metrics(window=6, repeat=1)
    more_wrong = evaluate_repeat_against_baseline(
        _metrics(window=10, repeat=1, correct_referent_rate=0.80, wrong_older_referent_rate=0.20),
        baseline,
    )
    assert more_wrong.wrong_older_did_not_increase is False
    slow = evaluate_repeat_against_baseline(
        _metrics(
            window=10,
            repeat=1,
            correct_referent_rate=0.80,
            median_latency_ms=130.0,
            p95_latency_ms=200.0,
        ),
        baseline,
    )
    assert any("median latency" in item for item in slow.failures)


def test_validate_scenario_set_rejects_a_short_pack():
    with pytest.raises(HistoryWindowExperimentError, match="12 long-distance"):
        validate_scenario_set((_scenario(),))


def test_dump_scenarios_json_round_trips_ids(tmp_path):
    path = tmp_path / "scenarios.json"
    dump_scenarios_json(path)
    import json

    payload = json.loads(path.read_text(encoding="utf-8"))
    assert {row["id"] for row in payload} == {s.id for s in build_scenario_set()}


def test_render_report_without_live_is_more_evidence():
    from services.history_window_experiment import (
        decide_from_metrics,
        render_report,
        write_report,
    )

    decision = decide_from_metrics([], live_complete=False)
    text = render_report(decision=decision, metrics=(), live_complete=False)
    assert "Closes #725" in text
    assert "MORE EVIDENCE" in text
    assert "40%" in text
    assert "80%" in text
    assert "100%" in text
    assert "history.retrieval_history_window" in text
    assert "QUERY_TRANSFORMATION_HISTORY_WINDOW` stays **6**" in text


def test_live_report_includes_audit_dialogue_table():
    from services.history_window_experiment import (
        decide_from_metrics,
        render_report,
        score_all,
        metrics_grid,
    )

    scenario = next(s for s in build_scenario_set() if s.id == "ld-gamma-launch-d8")
    traces = [
        _trace(
            scenario,
            window=window,
            repeat=1,
            searched_query=(
                "When did Service North launch?"
                if window == 6
                else "When did Product Gamma launch?"
            ),
        )
        for window in WINDOWS
    ]
    scores = score_all([scenario], traces)
    metrics = metrics_grid(scores)
    decision = decide_from_metrics(metrics, live_complete=True)
    text = render_report(
        decision=decision,
        metrics=metrics,
        live_complete=True,
        traces=traces,
        scores=scores,
    )
    assert "ld-gamma-launch-d8" in text
    assert "When did Service North launch?" in text
    assert "When did Product Gamma launch?" in text


def test_write_report_creates_markdown(tmp_path):
    from services.history_window_experiment import write_report

    path = tmp_path / "experiment-b-history-window.md"
    text = write_report(path, live_complete=False)
    assert path.read_text(encoding="utf-8") == text
    assert text.endswith("\n")


@pytest.mark.asyncio
async def test_history_window_player_sends_per_request_window():
    scenario = _scenario()
    session = SimpleNamespace(id="sess-exp")
    captured: dict = {}

    async def fake_ask(question, doc_id, match_count=5, **kwargs):
        captured["question"] = question
        captured["history_fields"] = kwargs.get("history_fields")
        captured["debug"] = kwargs.get("debug_retrieval")
        captured["session_id"] = kwargs.get("session_id")
        return {"status": "ok", "answer": "ok", "retrieval_debug": {}}

    player = HistoryWindowPlayer(tenant_id="exp-tenant", anchor_document_id="doc-1")
    store = AsyncMock()
    with (
        patch(
            "services.session_service.create_session",
            new=AsyncMock(return_value=session),
        ),
        patch("db.store_chat_turn", new=store),
        patch("services.chat_service.answer_question_for_document", new=fake_ask),
    ):
        result = await player(scenario, 14, 2)

    assert result["status"] == "ok"
    assert captured["question"] == scenario.probe
    assert captured["history_fields"] == {"retrieval_history_window": 14}
    assert captured["debug"] is True
    assert captured["session_id"] == "sess-exp"
    assert store.await_count == len(scenario.history)
