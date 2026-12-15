"""Tests for Phase 6 conv-robust offline scorer."""

from __future__ import annotations

from eval.phase6_conv_robust.score_offline import (
    gate_actual,
    score_gate,
    score_resolution,
    score_traces,
    standalone_false_resolution,
)


def test_gate_skip_vs_run():
    skip_turn = {"expect_gate": "skip", "history_resolution_applied": False}
    assert score_gate(skip_turn) == (True, None)
    false_run = {"expect_gate": "skip", "history_resolution_applied": True}
    assert score_gate(false_run) == (False, "false_run")
    run_turn = {"expect_gate": "run", "history_resolution_applied": True}
    assert score_gate(run_turn) == (True, None)
    false_skip = {"expect_gate": "run", "history_resolution_applied": False}
    assert score_gate(false_skip) == (False, "false_skip")


def test_resolution_referent_must_and_forbid():
    good = {
        "expect_gate": "run",
        "user": "When did it launch?",
        "effective_retrieval_query": "When did Product Alpha launch?",
        "resolution_spec": {
            "kind": "referent",
            "must": ["alpha"],
            "attr": ["launch"],
            "forbid": ["beta"],
        },
    }
    assert score_resolution(good) == "correct"
    bad = {**good, "effective_retrieval_query": "When did Product Beta launch?"}
    assert score_resolution(bad) == "wrong"


def test_standalone_contamination_detected():
    turn = {
        "expect_gate": "skip",
        "user": "What is the list price of Product Beta?",
        "effective_retrieval_query": "What is the list price of Product Alpha?",
        "resolution_spec": {"kind": "standalone", "forbid_added": ["alpha"]},
    }
    assert standalone_false_resolution(turn) is True
    clean = {**turn, "effective_retrieval_query": turn["user"]}
    assert standalone_false_resolution(clean) is False


def test_score_traces_minimal_pack():
    data = {
        "scenarios": [
            {
                "id": "s-mini",
                "turns": [
                    {
                        "user": "Who owns Product Alpha?",
                        "expect_gate": "skip",
                        "history_resolution_applied": False,
                        "effective_retrieval_query": "Who owns Product Alpha?",
                        "resolution_spec": {"kind": "standalone", "forbid_added": ["beta"]},
                    },
                    {
                        "user": "When did it launch?",
                        "expect_gate": "run",
                        "history_resolution_applied": True,
                        "effective_retrieval_query": "When did Product Alpha launch?",
                        "resolution_spec": {
                            "kind": "referent",
                            "must": ["alpha"],
                            "attr": ["launch"],
                            "forbid": [],
                        },
                    },
                ],
            }
        ]
    }
    metrics = score_traces(data)
    assert metrics.gate_correct == 2
    assert metrics.gate_total == 2
    assert metrics.resolution_correct == 1
    assert metrics.standalone_false_resolutions == 0
    assert gate_actual(data["scenarios"][0]["turns"][1]) == "run"