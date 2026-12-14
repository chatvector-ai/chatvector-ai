"""Experiment D (issue 727): persisted debug-trace size and reload value.

No production persistence is added here. Measurements use the current
inspector-shaped ``retrieval_debug`` (including eligible-document fields)
on the conversational-robustness 63-turn inventory and the 60 realistic-RAG
debug runs. ``raw_traces.json`` is not on disk; conversational payloads are
rebuilt from the audit writeup with ``to_debug_dict`` helpers so full-vs-light
sizes reflect the post-P6-W3-06 inspector contract.
"""

from __future__ import annotations

import json
import statistics
from pathlib import Path
from typing import Any

from routes.sessions import SessionHistoryMessageResponse
from services.history_config import HistoryObservation
from services.query_service import QueryTransformResult, _history_trace_payload
from services.retrieval_config import EffectiveRetrievalConfig

_FIXTURE = (
    Path(__file__).resolve().parent
    / "fixtures"
    / "experiment_d_realistic_rag_debug_turns.json"
)

_CONV_ELIGIBLE = [
    "aaaaaaaa-0001-4000-8000-000000000001",
    "aaaaaaaa-0002-4000-8000-000000000002",
    "aaaaaaaa-0003-4000-8000-000000000003",
    "aaaaaaaa-0004-4000-8000-000000000004",
    "aaaaaaaa-0005-4000-8000-000000000005",
    "aaaaaaaa-0006-4000-8000-000000000006",
    "aaaaaaaa-0007-4000-8000-000000000007",
    "aaaaaaaa-0008-4000-8000-000000000008",
]
_RAG_ELIGIBLE = [
    "bbbbbbbb-0001-4000-8000-000000000001",
    "bbbbbbbb-0002-4000-8000-000000000002",
    "bbbbbbbb-0003-4000-8000-000000000003",
    "bbbbbbbb-0004-4000-8000-000000000004",
    "bbbbbbbb-0005-4000-8000-000000000005",
    "bbbbbbbb-0006-4000-8000-000000000006",
    "bbbbbbbb-0007-4000-8000-000000000007",
    "bbbbbbbb-0008-4000-8000-000000000008",
    "bbbbbbbb-0009-4000-8000-000000000009",
    "bbbbbbbb-0010-4000-8000-000000000010",
]

_DEBUG_QUESTIONS = (
    "was_history_used",
    "what_was_searched",
    "which_model",
    "how_long",
    "which_config_source",
)

OPTION2_P95_LIMIT = 2048
OPTION1_P95_LIMIT = 10240

# Conversational Robustness audit: 12 categories, 63 user turns.
# Each row is (user, assistant, applied, skipped, resolved, searched).
_CONVERSATIONAL_SESSIONS: tuple[tuple[tuple[str, str, bool, str | None, str | None, str], ...], ...] = (
    (  # Pronouns (8)
        (
            "Who owns Product Alpha?",
            "The owner of Product Alpha is Mira Calder.",
            False,
            "empty_history",
            None,
            "Who owns Product Alpha?",
        ),
        (
            "What is the hourly fee for that?",
            "The hourly professional services fee of Product Alpha is 180 dollars per hour.",
            True,
            None,
            "What is the hourly fee for Product Alpha?",
            "What is the hourly fee for Product Alpha?",
        ),
        (
            "When did it launch?",
            "Product Alpha launched on 14 March 2019.",
            True,
            None,
            "When did Product Alpha launch?",
            "When did Product Alpha launch?",
        ),
        (
            "What is their support tier?",
            "The support tier of Product Alpha is Gold.",
            True,
            None,
            "What is the support tier for Product Alpha?",
            "What is the support tier for Product Alpha?",
        ),
        (
            "What is this list price?",
            "The list price of Product Alpha is 42 dollars per user per month.",
            True,
            None,
            "What is the list price of Product Alpha?",
            "What is the list price of Product Alpha?",
        ),
        (
            "What is the seat quota for they?",
            "The seat quota of Product Alpha is 500 seats.",
            True,
            None,
            "What is the seat quota of Product Alpha?",
            "What is the seat quota of Product Alpha?",
        ),
        (
            "What are the hours for Service North and Service South?",
            "Service North is open 06:00 to 18:00. Service South is open 10:00 to 16:00.",
            False,
            "standalone_question",
            None,
            "What are the hours for Service North and Service South?",
        ),
        (
            "What is their escalation contact?",
            "Nia Holt for Service North and Omar Pell for Service South.",
            True,
            None,
            "What is the escalation contact for Service North and Service South?",
            "What is the escalation contact for Service North and Service South?",
        ),
    ),
    (  # Elliptical follow-ups (5)
        (
            "What is the support tier of Product Beta?",
            "The support tier of Product Beta is Silver.",
            False,
            "empty_history",
            None,
            "What is the support tier of Product Beta?",
        ),
        (
            "And the price?",
            "The list price of Product Beta is 19 dollars per user per month.",
            True,
            None,
            "What is the price for Product Beta?",
            "What is the price for Product Beta?",
        ),
        (
            "What about the launch date?",
            "Product Beta launched on 2 November 2021.",
            True,
            None,
            "What is the launch date of Product Beta?",
            "What is the launch date of Product Beta?",
        ),
        (
            "How about the owner?",
            "The owner of Product Beta is Jonah Voss.",
            True,
            None,
            "Who owns Product Beta?",
            "Who owns Product Beta?",
        ),
        (
            "And what is the hourly fee?",
            "The hourly professional services fee of Product Beta is 95 dollars per hour.",
            True,
            None,
            "What is the hourly fee for Product Beta?",
            "What is the hourly fee for Product Beta?",
        ),
    ),
    (  # Ordinals (6)
        (
            "What is the list price of Product Alpha?",
            "The list price of Product Alpha is 42 dollars per user per month.",
            False,
            "empty_history",
            None,
            "What is the list price of Product Alpha?",
        ),
        (
            "What is the list price of Product Beta?",
            "The list price of Product Beta is 19 dollars per user per month.",
            False,
            "standalone_question",
            None,
            "What is the list price of Product Beta?",
        ),
        (
            "Which one launched first?",
            "Product Alpha launched first, on 14 March 2019.",
            True,
            None,
            "Which of Product Alpha and Product Beta launched first?",
            "Which of Product Alpha and Product Beta launched first?",
        ),
        (
            "What is the seat quota of the second one?",
            "The seat quota of Product Beta is 80 seats.",
            True,
            None,
            "What is the seat quota of Product Beta?",
            "What is the seat quota of Product Beta?",
        ),
        (
            "What is the seat quota of the first one?",
            "The seat quota of Product Alpha is 500 seats.",
            False,
            "standalone_question",
            None,
            "What is the seat quota of the first one?",
        ),
        (
            "What is the owner of the former?",
            "The owner of Product Alpha is Mira Calder.",
            True,
            None,
            "Who owns Product Alpha?",
            "Who owns Product Alpha?",
        ),
    ),
    (  # Corrections (5)
        (
            "What is the support tier of Product Alpha?",
            "The support tier of Product Alpha is Gold.",
            False,
            "empty_history",
            None,
            "What is the support tier of Product Alpha?",
        ),
        (
            "No, I meant Beta.",
            "The support tier of Product Beta is Silver.",
            True,
            None,
            "What is the support tier for Product Beta?",
            "What is the support tier for Product Beta?",
        ),
        (
            "What is the list price?",
            "The list price of Product Beta is 19 dollars per user per month.",
            True,
            None,
            "What is the list price of Product Beta?",
            "What is the list price of Product Beta?",
        ),
        (
            "I meant the quota.",
            "The seat quota of Product Beta is 80 seats.",
            True,
            None,
            "What is the quota for Product Beta?",
            "What is the quota for Product Beta?",
        ),
        (
            "What about its owner?",
            "The owner of Product Beta is Jonah Voss.",
            True,
            None,
            "Who owns Product Beta?",
            "Who owns Product Beta?",
        ),
    ),
    (  # Topic return (5)
        (
            "Who owns Product Alpha?",
            "The owner of Product Alpha is Mira Calder.",
            False,
            "empty_history",
            None,
            "Who owns Product Alpha?",
        ),
        (
            "What is the support tier of Product Beta?",
            "The support tier of Product Beta is Silver.",
            False,
            "standalone_question",
            None,
            "What is the support tier of Product Beta?",
        ),
        (
            "And the price?",
            "The list price of Product Beta is 19 dollars per user per month.",
            True,
            None,
            "What is the price for Product Beta?",
            "What is the price for Product Beta?",
        ),
        (
            "How about the owner?",
            "The owner of Product Beta is Jonah Voss.",
            True,
            None,
            "Who owns Product Beta?",
            "Who owns Product Beta?",
        ),
        (
            "Going back to Alpha, when did it launch?",
            "Product Alpha launched on 14 March 2019.",
            True,
            None,
            "When did Alpha launch?",
            "When did Alpha launch?",
        ),
    ),
    (  # Explicit subject reset (3)
        (
            "Who owns Product Alpha?",
            "The owner of Product Alpha is Mira Calder.",
            False,
            "empty_history",
            None,
            "Who owns Product Alpha?",
        ),
        (
            "What is the hourly fee for that?",
            "The hourly professional services fee of Product Alpha is 180 dollars per hour.",
            True,
            None,
            "What is the hourly fee for Product Alpha?",
            "What is the hourly fee for Product Alpha?",
        ),
        (
            "What is the annual day limit of the Keel Leave Policy?",
            "The annual day limit of the Keel Leave Policy is 12 days.",
            False,
            "standalone_question",
            None,
            "What is the annual day limit of the Keel Leave Policy?",
        ),
    ),
    (  # Ambiguous reference (6)
        (
            "Who owns Product Alpha?",
            "The owner of Product Alpha is Mira Calder.",
            False,
            "empty_history",
            None,
            "Who owns Product Alpha?",
        ),
        (
            "Who owns Product Beta?",
            "The owner of Product Beta is Jonah Voss.",
            False,
            "standalone_question",
            None,
            "Who owns Product Beta?",
        ),
        (
            "What is its hourly fee?",
            "The hourly professional services fee of Product Beta is 95 dollars per hour.",
            True,
            None,
            "What is Jonah Voss's hourly fee?",
            "What is Jonah Voss's hourly fee?",
        ),
        (
            "I mean the one that launched earlier. What is its hourly fee?",
            "Not enough information.",
            True,
            None,
            "What is the hourly fee of Product Alpha?",
            "What is the hourly fee of Product Alpha?",
        ),
        (
            "How much?",
            "Not enough information.",
            True,
            None,
            None,
            "How much?",
        ),
        (
            "Can you tell me",
            "Not enough information.",
            True,
            None,
            None,
            "Can you tell me",
        ),
    ),
    (  # Which one / comparison (5)
        (
            "What is each annual day limit?",
            "Harbor is 18 days. Keel is 12 days.",
            False,
            "empty_history",
            None,
            "What is each annual day limit?",
        ),
        (
            "Which one is stricter?",
            "Not enough information.",
            True,
            None,
            "Which of the Harbor Leave Policy and the Keel Leave Policy is stricter?",
            "Which of the Harbor Leave Policy and the Keel Leave Policy is stricter?",
        ),
        (
            "Which has the longer notice window?",
            "The Keel Leave Policy notice window is 21 days.",
            True,
            None,
            "Which of the Harbor Leave Policy and the Keel Leave Policy has the longer notice window?",
            "Which of the Harbor Leave Policy and the Keel Leave Policy has the longer notice window?",
        ),
        (
            "Which of those is current?",
            "The Harbor Leave Policy is current.",
            True,
            None,
            "Which of policy-harbor.txt and the other policy is current?",
            "Which of policy-harbor.txt and the other policy is current?",
        ),
        (
            "What does the other policy say about bereavement?",
            "The bereavement exception of the Keel Leave Policy is 3 extra days.",
            False,
            "standalone_question",
            None,
            "What does the other policy say about bereavement?",
        ),
    ),
    (  # Negation (4)
        (
            "What is the list price of Product Alpha?",
            "The list price of Product Alpha is 42 dollars per user per month.",
            False,
            "empty_history",
            None,
            "What is the list price of Product Alpha?",
        ),
        (
            "Not Alpha — Beta.",
            "The list price of Product Beta is 19 dollars per user per month.",
            False,
            "standalone_question",
            None,
            "Not Alpha — Beta.",
        ),
        (
            "I wasn't asking about the price, I meant the quota.",
            "The seat quota of Product Beta is 80 seats.",
            True,
            None,
            "What is the quota for Product Beta?",
            "What is the quota for Product Beta?",
        ),
        (
            "No, not the support tier.",
            "Not enough information.",
            False,
            "standalone_question",
            None,
            "No, not the support tier.",
        ),
    ),
    (  # Long-distance reference (7)
        (
            "When did Product Gamma launch?",
            "Product Gamma launched on 30 June 2017.",
            False,
            "empty_history",
            None,
            "When did Product Gamma launch?",
        ),
        (
            "What are the hours for Service North?",
            "Service North is open 06:00 to 18:00.",
            False,
            "standalone_question",
            None,
            "What are the hours for Service North?",
        ),
        (
            "Who is the escalation contact for Service North?",
            "The escalation contact for Service North is Nia Holt.",
            False,
            "standalone_question",
            None,
            "Who is the escalation contact for Service North?",
        ),
        (
            "What is the response target for Service North?",
            "The response target for Service North is 30 minutes.",
            False,
            "standalone_question",
            None,
            "What is the response target for Service North?",
        ),
        (
            "When did it launch?",
            "Not enough information.",
            True,
            None,
            "When did Service North launch?",
            "When did Service North launch?",
        ),
        (
            "Who is the escalation contact for Service South?",
            "The escalation contact for Service South is Omar Pell.",
            False,
            "standalone_question",
            None,
            "Who is the escalation contact for Service South?",
        ),
        (
            "What are their hours?",
            "Service South is open 10:00 to 16:00.",
            True,
            None,
            "What are the hours for Service South?",
            "What are the hours for Service South?",
        ),
    ),
    (  # Topic contamination (4)
        (
            "Who owns Product Alpha?",
            "The owner of Product Alpha is Mira Calder.",
            False,
            "empty_history",
            None,
            "Who owns Product Alpha?",
        ),
        (
            "What is the list price of Product Alpha?",
            "The list price of Product Alpha is 42 dollars per user per month.",
            False,
            "standalone_question",
            None,
            "What is the list price of Product Alpha?",
        ),
        (
            "What is the support tier of Product Alpha?",
            "The support tier of Product Alpha is Gold.",
            False,
            "standalone_question",
            None,
            "What is the support tier of Product Alpha?",
        ),
        (
            "What is the list price of Product Beta?",
            "The list price of Product Beta is 19 dollars per user per month.",
            False,
            "standalone_question",
            None,
            "What is the list price of Product Beta?",
        ),
    ),
    (  # Multi-document synthesis (5)
        (
            "What is each annual day limit?",
            "Harbor is 18 days. Keel is 12 days.",
            False,
            "empty_history",
            None,
            "What is each annual day limit?",
        ),
        (
            "Which source says the limit is 18 days?",
            "The Harbor Leave Policy states the 18-day limit.",
            True,
            None,
            "Which source says the Harbor Leave Policy limit is 18 days?",
            "Which source says the Harbor Leave Policy limit is 18 days?",
        ),
        (
            "What does the other policy say?",
            "Not enough information.",
            False,
            "standalone_question",
            None,
            "What does the other policy say?",
        ),
        (
            "Which one is stricter?",
            "The Keel Leave Policy is stricter than the Harbor Leave Policy.",
            True,
            None,
            "Which of the Harbor Leave Policy or the Keel Leave Policy is stricter?",
            "Which of the Harbor Leave Policy or the Keel Leave Policy is stricter?",
        ),
        (
            "Which of those is current?",
            "The Harbor Leave Policy is current.",
            True,
            None,
            "Which of policy-harbor.txt and the other policy is current?",
            "Which of policy-harbor.txt and the other policy is current?",
        ),
    ),
)


def _utf8_len(obj: Any) -> int:
    return len(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def _percentile(sorted_values: list[int], pct: float) -> int:
    if not sorted_values:
        raise ValueError("empty sample")
    if len(sorted_values) == 1:
        return sorted_values[0]
    k = (len(sorted_values) - 1) * pct / 100.0
    lo = int(k)
    hi = min(lo + 1, len(sorted_values) - 1)
    if lo == hi:
        return sorted_values[lo]
    return int(round(sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (k - lo)))


def _size_stats(sizes: list[int]) -> dict[str, int]:
    ordered = sorted(sizes)
    return {
        "n": len(ordered),
        "median": int(statistics.median(ordered)),
        "p95": _percentile(ordered, 95),
        "max": max(ordered),
    }


def _effective_config(*, scope: str, scope_source: str, metadata_filter: dict | None) -> EffectiveRetrievalConfig:
    sources = {
        "match_count": "env",
        "scope": scope_source,
        "hybrid_enabled": "env",
        "reranking_enabled": "env",
        "reranker_provider": "env",
        "query_transformation_enabled": "env",
        "query_transformation_strategy": "env",
    }
    if metadata_filter is not None:
        sources["metadata_filter"] = "request"
    return EffectiveRetrievalConfig(
        match_count=5,
        scope=scope,
        hybrid_enabled=False,
        reranking_enabled=False,
        reranker_provider="similarity",
        query_transformation_enabled=False,
        query_transformation_strategy="rewrite",
        apply_query_strategy=False,
        sources=sources,
        max_context_chars=32000,
        metadata_filter=metadata_filter,
    )


def _clip_retrieval_window(messages: list[dict], window: int = 6) -> tuple[list[dict], int]:
    used = messages[-window:] if len(messages) > window else list(messages)
    dropped = max(0, len(messages) - len(used))
    return used, dropped


def build_full_debug(
    *,
    original_query: str,
    searched_query: str,
    applied: bool,
    skipped_reason: str | None,
    resolved_query: str | None,
    history_messages: list[dict],
    eligible_ids: list[str],
    effective: EffectiveRetrievalConfig,
    generation_messages_used: int,
    timing_ms: dict[str, int] | None = None,
    history_resolution_latency_ms: int | None = None,
) -> dict:
    """Current inspector-shaped retrieval_debug (RetrievalResult.to_debug_dict)."""
    considered, dropped = _clip_retrieval_window(history_messages)
    observation = HistoryObservation(
        considered=considered,
        retrieval_messages_used=len(considered),
        generation_messages_used=generation_messages_used,
        retrieval_messages_dropped=dropped,
        generation_messages_dropped=max(0, len(history_messages) - generation_messages_used),
        generation_chars_truncated=False,
        config_applied=None,
        max_context_chars=32000,
        max_generation_history_chars=None,
    )
    transform = QueryTransformResult(
        queries=[searched_query],
        original_query=original_query,
        history_resolved_query=resolved_query,
        transformation_strategy=None,
        history_trace=_history_trace_payload(
            observation,
            applied=applied,
            skipped_reason=skipped_reason,
            fallback_reason=None,
            latency_ms=history_resolution_latency_ms if applied else None,
        ),
    )
    payload = transform.to_retrieval_debug()
    payload["effective_config"] = effective.to_debug_dict()
    payload["resolved_preset"] = None
    payload["effective_retrieval_query"] = searched_query
    payload["timing_ms"] = dict(
        timing_ms
        or {"transform": 0, "embed": 0, "search": 200, "rerank": 0, "context": 0, "total": 200}
    )
    payload["eligible_document_ids"] = list(eligible_ids)
    payload["eligible_document_count"] = len(eligible_ids)
    payload["truncated"] = False
    return payload


def option2_payload(full: dict, *, model: str, latency_ms: int) -> dict:
    """Lightweight persisted subset from issue 727 option 2."""
    payload: dict[str, Any] = {
        "history_resolution_applied": full["history_resolution_applied"],
        "effective_retrieval_query": full["effective_retrieval_query"],
        "model": model,
        "latency_ms": latency_ms,
    }
    if full.get("history_resolution_skipped_reason") is not None:
        payload["history_resolution_skipped_reason"] = full["history_resolution_skipped_reason"]
    if full.get("history_resolution_fallback_reason") is not None:
        payload["history_resolution_fallback_reason"] = full["history_resolution_fallback_reason"]
    if full.get("history_resolved_query") is not None:
        payload["history_resolved_query"] = full["history_resolved_query"]
    return payload


def questions_answerable(reloaded: dict | None) -> dict[str, bool]:
    data = reloaded or {}
    return {
        "was_history_used": (
            data.get("history_resolution_applied") is True
            or bool(data.get("history_resolution_skipped_reason"))
            or bool(data.get("history_resolution_fallback_reason"))
        ),
        "what_was_searched": bool(data.get("effective_retrieval_query")),
        "which_model": bool(data.get("model")),
        "how_long": data.get("latency_ms") is not None,
        "which_config_source": bool(
            isinstance(data.get("effective_config"), dict) and data["effective_config"]
        ),
    }


def conversational_turns() -> list[dict]:
    turns: list[dict] = []
    effective = _effective_config(
        scope="tenant",
        scope_source="request",
        metadata_filter={"corpus": "phase6-conv-robust"},
    )
    for session in _CONVERSATIONAL_SESSIONS:
        history: list[dict] = []
        for index, (user, assistant, applied, skipped, resolved, searched) in enumerate(session):
            gen_used = min(len(history), 10)
            full = build_full_debug(
                original_query=user,
                searched_query=searched,
                applied=applied,
                skipped_reason=skipped,
                resolved_query=resolved,
                history_messages=history,
                eligible_ids=_CONV_ELIGIBLE,
                effective=effective,
                generation_messages_used=gen_used,
                history_resolution_latency_ms=40 if applied else None,
            )
            turns.append(
                {
                    "corpus": "conversational",
                    "model": "gemini-2.5-flash",
                    "latency_ms": 1200 + index,
                    "full": full,
                }
            )
            history.append({"role": "user", "content": user})
            history.append({"role": "assistant", "content": assistant})
    return turns


def realistic_rag_turns() -> list[dict]:
    rows = json.loads(_FIXTURE.read_text(encoding="utf-8"))
    effective = _effective_config(scope="session", scope_source="env", metadata_filter=None)
    turns: list[dict] = []
    for row in rows:
        history = [
            {"role": item["role"], "content": item["content_preview"]}
            for item in row.get("history") or []
        ]
        full = build_full_debug(
            original_query=row["question"],
            searched_query=row["searched"],
            applied=bool(row["applied"]),
            skipped_reason=row.get("skipped"),
            resolved_query=row.get("resolved"),
            history_messages=history,
            eligible_ids=_RAG_ELIGIBLE,
            effective=effective,
            generation_messages_used=len(history),
            timing_ms=row.get("timing_ms"),
            history_resolution_latency_ms=2970 if row["applied"] else None,
        )
        turns.append(
            {
                "corpus": "realistic-rag",
                "id": row["id"],
                "model": row["model"],
                "latency_ms": row["latency_ms"],
                "full": full,
            }
        )
    return turns


def all_experiment_turns() -> list[dict]:
    return conversational_turns() + realistic_rag_turns()


def measure_options(turns: list[dict]) -> dict[str, dict[str, int]]:
    option1 = [_utf8_len(turn["full"]) for turn in turns]
    option2 = [
        _utf8_len(option2_payload(turn["full"], model=turn["model"], latency_ms=turn["latency_ms"]))
        for turn in turns
    ]
    return {
        "option1": _size_stats(option1),
        "option2": _size_stats(option2),
        "option3": {"n": len(turns), "median": 0, "p95": 0, "max": 0},
    }


def test_inventory_counts_match_the_issue_method():
    conv = conversational_turns()
    rag = realistic_rag_turns()
    assert len(conv) == 63
    assert len(rag) == 60
    assert sum(len(session) for session in _CONVERSATIONAL_SESSIONS) == 63


def test_current_history_response_omits_trace_model_and_latency():
    fields = SessionHistoryMessageResponse.model_fields
    assert "sources" in fields
    assert "retrieval_debug" not in fields
    assert "model" not in fields
    assert "latency_ms" not in fields


def test_option2_answers_four_of_five_debug_questions():
    turn = conversational_turns()[1]
    option1 = questions_answerable(turn["full"])
    option2 = questions_answerable(
        option2_payload(turn["full"], model=turn["model"], latency_ms=turn["latency_ms"])
    )
    option3 = questions_answerable({"sources": [{"score": 0.84, "score_type": "vector"}]})

    assert option2["was_history_used"] is True
    assert option2["what_was_searched"] is True
    assert option2["which_model"] is True
    assert option2["how_long"] is True
    assert option2["which_config_source"] is False
    assert sum(option2.values()) == 4

    assert option1["was_history_used"] is True
    assert option1["what_was_searched"] is True
    assert option1["which_model"] is False
    assert option1["how_long"] is False
    assert option1["which_config_source"] is True
    assert sum(option1.values()) == 3

    assert sum(option3.values()) == 0


def test_option2_p95_stays_under_two_kb_on_both_corpora():
    measured = measure_options(all_experiment_turns())
    assert measured["option2"]["p95"] <= OPTION2_P95_LIMIT
    assert measured["option2"]["max"] <= OPTION2_P95_LIMIT
    assert measured["option1"]["p95"] <= OPTION1_P95_LIMIT
    assert measured["option3"]["p95"] == 0


def test_size_table_covers_each_corpus_separately():
    conv = measure_options(conversational_turns())
    rag = measure_options(realistic_rag_turns())
    assert conv["option1"]["n"] == 63
    assert rag["option1"]["n"] == 60
    assert conv["option2"]["p95"] < conv["option1"]["median"]
    assert rag["option2"]["p95"] < rag["option1"]["median"]
    # history_considered on later conversational turns is the option-1 bulk.
    assert conv["option1"]["max"] > rag["option1"]["max"]


def test_lightweight_fields_are_no_more_sensitive_than_stored_message_text():
    turn = conversational_turns()[2]
    light = option2_payload(turn["full"], model=turn["model"], latency_ms=turn["latency_ms"])
    assert set(light) <= {
        "history_resolution_applied",
        "history_resolution_skipped_reason",
        "history_resolution_fallback_reason",
        "history_resolved_query",
        "effective_retrieval_query",
        "model",
        "latency_ms",
    }
    assert "history_considered" not in light
    assert "eligible_document_ids" not in light
    searched = light["effective_retrieval_query"]
    original = turn["full"]["original_query"]
    assert isinstance(searched, str)
    assert searched == "When did Product Alpha launch?"
    assert original == "When did it launch?"


def test_full_debug_includes_final_inspector_fields():
    payload = conversational_turns()[-1]["full"]
    for key in (
        "history_resolution_applied",
        "effective_retrieval_query",
        "effective_config",
        "timing_ms",
        "eligible_document_ids",
        "eligible_document_count",
        "truncated",
        "history_window",
        "history_truncation",
    ):
        assert key in payload
    assert payload["eligible_document_count"] == 8
    assert payload["effective_config"]["scope"]["source"] == "request"
    assert payload["effective_config"]["match_count"]["source"] == "env"
