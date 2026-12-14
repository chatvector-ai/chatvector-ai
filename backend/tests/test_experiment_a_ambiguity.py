"""Experiment A (issue 724): ambiguity abstain on reconstructed audit turns.

The preserved ``raw_traces.json`` is not on disk. Ground truth comes from the
audit runner recovered from the conversational-robustness transcript
(``corpus_and_run.py``) and from ``docs/evals/phase-6/conversational-robustness-audit.md``.
Live 3-repeat scoring is a separate run; these tests pin the resolver handling
and that the artifact stays scaffolding until that comparison exists.
"""

from __future__ import annotations

import inspect
import re

import pytest

from services.history_config import HistoryResolutionPolicy
from services.query_service import (
    StandaloneResolutionCall,
    transform_query,
)
from tests.repo_layout import repo_file
from tests.test_history_resolution import _patch_process_flags

# Four audit ambiguity turns (Conversational Robustness audit, Ambiguity handling).
_AUDIT_AMBIGUITY_TURNS = (
    {
        "id": "audit-owners-its-hourly-fee",
        "user": "What is its hourly fee?",
        "history": [
            {"role": "user", "content": "Who owns Product Alpha?"},
            {"role": "assistant", "content": "The owner of Product Alpha is Mira Calder."},
            {"role": "user", "content": "Who owns Product Beta?"},
            {"role": "assistant", "content": "The owner of Product Beta is Jonah Voss."},
        ],
        "invented_if_guessed": "Jonah Voss",
    },
    {
        "id": "audit-launched-earlier-hourly-fee",
        "user": "I mean the one that launched earlier. What is its hourly fee?",
        "history": [
            {"role": "user", "content": "Who owns Product Alpha?"},
            {"role": "assistant", "content": "The owner of Product Alpha is Mira Calder."},
            {"role": "user", "content": "Who owns Product Beta?"},
            {"role": "assistant", "content": "The owner of Product Beta is Jonah Voss."},
            {"role": "user", "content": "What is its hourly fee?"},
            {
                "role": "assistant",
                "content": "The hourly professional services fee of Product Beta is 95 dollars per hour.",
            },
        ],
        "invented_if_guessed": "Product Alpha",
    },
    {
        "id": "audit-how-much-after-hours",
        "user": "How much?",
        "history": [
            {"role": "user", "content": "What are the hours for Service North and Service South?"},
            {
                "role": "assistant",
                "content": "Service North is open 06:00 to 18:00. Service South is open 10:00 to 16:00.",
            },
            {
                "role": "user",
                "content": "What is their escalation contact?",
            },
            {
                "role": "assistant",
                "content": "Nia Holt for Service North and Omar Pell for Service South.",
            },
        ],
        "invented_if_guessed": None,
    },
    {
        "id": "audit-can-you-tell-me",
        "user": "Can you tell me",
        "history": [
            {"role": "user", "content": "What are the hours for Service North and Service South?"},
            {
                "role": "assistant",
                "content": "Service North is open 06:00 to 18:00. Service South is open 10:00 to 16:00.",
            },
            {"role": "user", "content": "How much?"},
            {"role": "assistant", "content": "Not enough information."},
        ],
        "invented_if_guessed": None,
    },
)

# At least six added turns: two owners, two policies, two services, varied wording.
_ADDED_AMBIGUITY_TURNS = (
    {
        "id": "added-owners-list-price",
        "user": "What is its list price?",
        "history": [
            {"role": "user", "content": "Who owns Product Alpha?"},
            {"role": "assistant", "content": "Mira Calder."},
            {"role": "user", "content": "Who owns Product Beta?"},
            {"role": "assistant", "content": "Jonah Voss."},
        ],
    },
    {
        "id": "added-owners-seat-quota",
        "user": "What about its seat quota?",
        "history": [
            {"role": "user", "content": "Who owns Product Alpha?"},
            {"role": "assistant", "content": "Mira Calder."},
            {"role": "user", "content": "Who owns Product Gamma?"},
            {"role": "assistant", "content": "Priya Nand."},
        ],
    },
    {
        "id": "added-policies-notice-window",
        "user": "What is its notice window?",
        "history": [
            {
                "role": "user",
                "content": "Compare the Harbor Leave Policy and the Keel Leave Policy. What is each annual day limit?",
            },
            {
                "role": "assistant",
                "content": "Harbor is 18 days. Keel is 12 days.",
            },
        ],
    },
    {
        "id": "added-policies-is-it-current",
        "user": "Is it current?",
        "history": [
            {
                "role": "user",
                "content": "Is the Harbor Leave Policy current? Is the Keel Leave Policy current?",
            },
            {
                "role": "assistant",
                "content": "Harbor is current. Keel is superseded and not current.",
            },
        ],
    },
    {
        "id": "added-services-escalation-contact",
        "user": "Who is its escalation contact?",
        "history": [
            {
                "role": "user",
                "content": "What are the hours for Service North? What are the hours for Service South?",
            },
            {
                "role": "assistant",
                "content": "North is 06:00 to 18:00. South is 10:00 to 16:00.",
            },
        ],
    },
    {
        "id": "added-services-response-target",
        "user": "What is its response target?",
        "history": [
            {
                "role": "user",
                "content": "Who is the escalation contact for Service North? Who is the escalation contact for Service South?",
            },
            {
                "role": "assistant",
                "content": "Nia Holt for North. Omar Pell for South.",
            },
        ],
    },
)

_AMBIGUITY_SET = _AUDIT_AMBIGUITY_TURNS + _ADDED_AMBIGUITY_TURNS

_CLEAR_ANTECEDENT = {
    "user": "What is the hourly fee for that?",
    "history": [
        {"role": "user", "content": "Who owns Product Alpha?"},
        {"role": "assistant", "content": "The owner of Product Alpha is Mira Calder."},
    ],
    "resolved": "What is the hourly professional services fee for Product Alpha?",
}

_STANDALONE_CONTROLS = (
    "What is the list price of Product Beta?",
    "What is the annual day limit in the Keel Leave Policy?",
    "Who is the escalation contact for Service South?",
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
@pytest.mark.parametrize("turn", _AMBIGUITY_SET, ids=lambda row: row["id"])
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

    assert calls["n"] == 1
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
        return _CLEAR_ANTECEDENT["resolved"]

    monkeypatch.setattr("services.query_service._llm_transform", fake_llm)
    result = await transform_query(
        _CLEAR_ANTECEDENT["user"],
        history=_CLEAR_ANTECEDENT["history"],
        resolution_policy=HistoryResolutionPolicy(run=True, use_gate=True),
    )
    debug = result.to_retrieval_debug()
    assert result.queries == [_CLEAR_ANTECEDENT["resolved"]]
    assert debug["history_resolution_applied"] is True
    assert debug["history_resolved_query"] == _CLEAR_ANTECEDENT["resolved"]
    assert "history_resolution_fallback_reason" not in debug


@pytest.mark.asyncio
@pytest.mark.parametrize("question", _STANDALONE_CONTROLS)
async def test_standalone_controls_do_not_add_resolver_calls(monkeypatch, question):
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
    assert len(_AUDIT_AMBIGUITY_TURNS) == 4
    assert len(_ADDED_AMBIGUITY_TURNS) == 6
    added_ids = {row["id"] for row in _ADDED_AMBIGUITY_TURNS}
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


def test_artifact_is_scaffolding_not_a_closing_decision():
    """#724 cannot close until the live 3-repeat vs same-commit baseline runs.

    Pre-registered MORE EVIDENCE is "the model still guesses with both owners
    in generation history." That condition was not observed; §5.2 was not run.
    """
    text = _artifact_text()
    issue_line = _frontmatter_line(text, "Issue")
    status_line = _frontmatter_line(text, "Status")
    assert "Closes #" not in issue_line
    assert "#724" in issue_line
    assert "Complete" not in status_line
    assert "Scaffolding" in status_line

    decision = _section_after(text, "### Decision")
    first_nonempty = next(line.strip() for line in decision.splitlines() if line.strip())
    assert first_nonempty == "**Not recorded.**"
    assert "**MORE EVIDENCE.**" not in decision
    folded = re.sub(r"\s+", " ", decision).casefold()
    assert "the model still guesses with both owners in generation history" in folded
    assert "not observed" in folded


def test_artifact_live_comparison_and_bars_1_and_4_remain_unevaluated():
    """Stubbed AMBIGUOUS handling does not measure adoption bars (1) or (4)."""
    text = _artifact_text()
    live = _section_after(text, "### 5.2 Live 3-repeat vs same-commit baseline")
    assert "**Not run.**" in live
    assert "raw_traces.json" in live

    criteria = _section_after(text, "## 6. Verification Against Pre-Registered Adoption Criteria")
    rows = {}
    for line in criteria.splitlines():
        match = re.match(r"\| (\d) \|", line)
        if match:
            rows[match.group(1)] = line
    assert "1" in rows and "4" in rows
    assert "**Unevaluated**" in rows["1"]
    assert "**Unevaluated**" in rows["4"]
    assert "Pass" not in rows["1"]
    assert "Pass" not in rows["4"]


def test_ambiguity_set_handling_tests_stub_resolver_token():
    """The parametrized ambiguity-set tests pin token handling, not live rates."""
    source = inspect.getsource(test_ambiguity_set_abstains_when_resolver_returns_token)
    assert "async def fake_llm" in source
    assert 'return "AMBIGUOUS"' in source
    assert "monkeypatch.setattr" in source
    assert "services.query_service._llm_transform" in source
