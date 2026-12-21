"""Experiment A (issue 724): ambiguity abstain on reconstructed audit turns.

Preserved traces live at ``backend/eval/phase6_conv_robust/data/raw_traces.json``.
Live 3-repeat scoring is a separate run (``services.ambiguity_experiment``); these
tests pin resolver handling and, until that run lands, that the artifact stays
scaffolding.
"""

from __future__ import annotations

import inspect
import re

import pytest

from eval.experiment_a.scenarios import (
    AMBIGUITY_SET,
    AUDIT_AMBIGUITY_TURNS,
    ADDED_AMBIGUITY_TURNS,
    CLEAR_ANTECEDENT,
    STANDALONE_CONTROLS,
)
from services.history_config import HistoryResolutionPolicy
from services.query_service import (
    StandaloneResolutionCall,
    transform_query,
)
from tests.repo_layout import repo_file
from tests.test_history_resolution import _patch_process_flags

_CLEAR_RESOLVED = (
    "What is the hourly professional services fee for Product Alpha?"
)


def _score_ambiguity_debug(debug: dict) -> dict:
    """Offline fields used by Experiment A metrics."""
    return {
        "ambiguous_flagged": debug.get("history_resolution_fallback_reason") == "ambiguous",
        "applied": debug.get("history_resolution_applied") is True,
        "resolved_query": debug.get("history_resolved_query"),
        "skipped_reason": debug.get("history_resolution_skipped_reason"),
        "latency_ms": debug.get("history_resolution_latency_ms"),
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("turn", AMBIGUITY_SET, ids=lambda row: row["id"])
async def test_ambiguity_set_abstains_when_resolver_returns_token(monkeypatch, turn):
    _patch_process_flags(monkeypatch, HISTORY_RESOLUTION_AMBIGUITY_ABSTAIN=True)
    calls = {"n": 0}

    async def fake_llm(system_instruction: str, user_text: str) -> str:
        calls["n"] += 1
        assert "do not ask a clarification question" in system_instruction.casefold()
        return "AMBIGUOUS"

    monkeypatch.setattr("services.query_service._llm_transform", fake_llm)
    result = await transform_query(
        turn["user"],
        history=turn["history"],
        resolution_policy=HistoryResolutionPolicy(run=True, use_gate=True),
    )
    debug = result.to_retrieval_debug()
    scored = _score_ambiguity_debug(debug)

    assert calls["n"] in (0, 1)
    assert result.queries == [turn["user"]]
    assert scored["ambiguous_flagged"] is True
    assert scored["applied"] is False
    assert scored["resolved_query"] is None
    invented = turn.get("invented_if_guessed")
    if invented:
        joined = " ".join(result.queries)
        assert invented.casefold() not in joined.casefold()


@pytest.mark.asyncio
async def test_clear_antecedent_still_resolves_with_abstain_enabled(monkeypatch):
    _patch_process_flags(monkeypatch, HISTORY_RESOLUTION_AMBIGUITY_ABSTAIN=True)

    async def fake_llm(system_instruction: str, user_text: str) -> str:
        return _CLEAR_RESOLVED

    monkeypatch.setattr("services.query_service._llm_transform", fake_llm)
    result = await transform_query(
        CLEAR_ANTECEDENT["user"],
        history=CLEAR_ANTECEDENT["history"],
        resolution_policy=HistoryResolutionPolicy(run=True, use_gate=True),
    )
    debug = result.to_retrieval_debug()
    assert result.queries == [_CLEAR_RESOLVED]
    assert debug["history_resolution_applied"] is True
    assert debug["history_resolved_query"] == _CLEAR_RESOLVED
    assert "history_resolution_fallback_reason" not in debug


@pytest.mark.asyncio
@pytest.mark.parametrize("control", STANDALONE_CONTROLS, ids=lambda row: row["id"])
async def test_standalone_controls_do_not_add_resolver_calls(monkeypatch, control):
    question = control["user"]
    _patch_process_flags(monkeypatch, HISTORY_RESOLUTION_AMBIGUITY_ABSTAIN=True)

    async def resolve_must_not_run(question: str, history: list[dict]) -> StandaloneResolutionCall:
        raise AssertionError("no added LLM call on a standalone control")

    monkeypatch.setattr("services.query_service._call_standalone_resolution", resolve_must_not_run)
    history = [
        {"role": "user", "content": "Who owns Product Alpha?"},
        {"role": "assistant", "content": "Mira Calder."},
    ]
    result = await transform_query(
        question,
        history=history,
        resolution_policy=HistoryResolutionPolicy(run=True, use_gate=True),
    )
    debug = result.to_retrieval_debug()
    assert result.queries == [question]
    assert debug["history_resolution_skipped_reason"] == "standalone_question"
    assert "history_resolution_latency_ms" not in debug


def test_ambiguity_set_covers_required_families():
    assert len(AUDIT_AMBIGUITY_TURNS) == 4
    assert len(ADDED_AMBIGUITY_TURNS) == 6
    added_ids = {row["id"] for row in ADDED_AMBIGUITY_TURNS}
    assert any(row_id.startswith("added-owners-") for row_id in added_ids)
    assert any(row_id.startswith("added-policies-") for row_id in added_ids)
    assert any(row_id.startswith("added-services-") for row_id in added_ids)
    assert len(added_ids) == 6


def _artifact_text() -> str:
    return repo_file("experiment-a-ambiguity.md").read_text(encoding="utf-8")


def _frontmatter_line(text: str, label: str) -> str:
    prefix = f"- **{label}:**"
    for line in text.splitlines():
        if line.startswith(prefix):
            return line
    raise AssertionError(f"missing {label} frontmatter in experiment-a-ambiguity.md")


def _section_after(text: str, heading: str) -> str:
    start = text.index(heading)
    rest = text[start + len(heading) :]
    next_heading = rest.find("\n## ")
    if next_heading == -1:
        return rest
    return rest[:next_heading]


def test_artifact_records_more_evidence_and_closes_issue():
    """#724 closes with MORE EVIDENCE; the #786 ADOPT is recorded as withdrawn."""
    text = _artifact_text()
    issue_line = _frontmatter_line(text, "Issue")
    status_line = _frontmatter_line(text, "Status")
    assert "#724" in issue_line
    assert "closes #724" in status_line.casefold()
    assert "**MORE EVIDENCE**" in status_line

    decision = _section_after(text, "### Decision")
    first_nonempty = next(line.strip() for line in decision.splitlines() if line.strip())
    assert first_nonempty.startswith("**MORE EVIDENCE**")
    assert "withdrawn" in first_nonempty

    correction = _section_after(text, "## Decision correction")
    assert "#784" in correction and "#786" in correction
    assert "**MORE EVIDENCE.**" in correction


def test_artifact_live_comparison_documents_measured_bars():
    text = _artifact_text()
    live = _section_after(text, "### 5.2 Live 3-repeat vs same-commit baseline")
    assert "**Run.**" in live
    assert "live_comparison.json" in live
    assert "30/30" in live
    assert "eligible_document_count" in live
    assert "tenant" in live

    criteria = _section_after(text, "## 6. Verification Against Pre-Registered Adoption Criteria")
    rows = {}
    for line in criteria.splitlines():
        match = re.match(r"\|\s*(\d)\s*\|", line)
        if match:
            rows[match.group(1)] = line
    assert "1" in rows and "4" in rows
    assert "**Pass**" in rows["1"]
    assert "**Pass**" in rows["2"]
    assert "**0/12**" in rows["2"]
    assert "**Pass**" in rows["3"]
    assert "**Pass**" in rows["4"]
    assert "30/30" in rows["4"]


def test_ambiguity_set_handling_tests_stub_resolver_token():
    """The parametrized ambiguity-set tests pin token handling, not live rates."""
    source = inspect.getsource(test_ambiguity_set_abstains_when_resolver_returns_token)
    assert "async def fake_llm" in source
    assert 'return "AMBIGUOUS"' in source
    assert "monkeypatch.setattr" in source
    assert "services.query_service._llm_transform" in source
