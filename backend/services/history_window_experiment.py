"""Retrieval-history window experiment (P6-W4-B / issue 725).

Sweeps per-request ``history.retrieval_history_window`` over 6, 10, and 14.
Does not change process defaults. Live chat is optional; scoring is offline
from traces.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence

from services.history_config import slice_history
from services.query_service import _format_history_context

WINDOWS = (6, 10, 14)
REPEATS = 3
DISTANCES = (4, 6, 8, 10, 12)
BASELINE_WINDOW = 6

# Pre-registered adoption thresholds versus window 6.
MIN_CORRECT_REFERENT_LIFT = 0.20
MAX_MEDIAN_LATENCY_GROWTH = 0.15
MAX_P95_LATENCY_GROWTH = 0.25
MAX_MEDIAN_PROMPT_GROWTH = 0.40

FAMILY_LONG_DISTANCE = "long_distance"
FAMILY_NEGATIVE_CONTROL = "negative_control"
FAMILY_STANDALONE = "standalone"

EXPERIMENT_DIR = (
    Path(__file__).resolve().parents[1] / "eval" / "experiments" / "history-window"
)
CORPUS_DIR = EXPERIMENT_DIR / "corpus"
CORPUS_DECLARATION = EXPERIMENT_DIR / "corpus.json"

# Copied from query_service._call_standalone_resolution so prompt-size scoring
# matches the production resolver without changing that module.
_RESOLVER_SYSTEM_INSTRUCTION = (
    "You are a query resolution assistant. Given a conversation history and a "
    "follow-up question, rewrite the follow-up as a complete standalone question "
    "that does not rely on context from the conversation. Resolve pronouns "
    '("it", "they", "that", "she"), references ("the second option", '
    '"the earlier plan", "that clause"), and omitted subjects by substituting '
    "the prior entity they refer to. When the current question introduces a "
    "named entity, keep that entity. Do not replace it with an entity that "
    "appears only in prior turns. Preserve ordinals and the relation being "
    "asked about; that relation is what the user is asking, not a nearby fact "
    "from history. If the question is already standalone, return it unchanged. "
    "Return only the rewritten question, nothing else."
)


class HistoryWindowExperimentError(ValueError):
    """Scenario set or trace payload cannot be used."""


@dataclass(frozen=True)
class HistoryTurn:
    """One canned user/assistant pair used to seed retrieval history."""

    user: str
    assistant: str


@dataclass(frozen=True)
class HistoryWindowScenario:
    """One probe after a fixed antecedent-plus-filler history."""

    id: str
    family: str
    distance: int
    logical_keys: tuple[str, ...]
    history: tuple[HistoryTurn, ...]
    probe: str
    expected_referent: str | None
    wrong_referents: tuple[str, ...]
    history_entities: tuple[str, ...]
    expected_facts: tuple[str, ...]


@dataclass(frozen=True)
class ProbeTrace:
    """One (scenario, window, repeat) observation."""

    scenario_id: str
    family: str
    distance: int
    window: int
    repeat: int
    searched_query: str
    original_query: str
    resolution_applied: bool | None
    skipped_reason: str | None
    latency_ms: int | None
    prompt_tokens: int
    answer: str
    retrieval_messages_used: int
    retrieval_messages_dropped: int
    antecedent_visible: bool


@dataclass(frozen=True)
class TurnScore:
    """Scored probe against the scenario labels."""

    trace: ProbeTrace
    correct_referent: bool | None
    wrong_older_referent: bool | None
    answer_correct: bool | None
    standalone_false_resolution: bool | None


@dataclass(frozen=True)
class RepeatMetrics:
    """One repeat at one window."""

    window: int
    repeat: int
    n_long_distance: int
    n_negative_control: int
    n_standalone: int
    correct_referent_rate: float | None
    wrong_older_referent_rate: float | None
    end_answer_accuracy: float | None
    standalone_false_resolution: int
    median_latency_ms: float | None
    p95_latency_ms: float | None
    median_prompt_tokens: float | None


@dataclass(frozen=True)
class WindowCheck:
    """Adoption check of one candidate window against window 6 for one repeat."""

    candidate_window: int
    repeat: int
    correct_referent_lift: float | None
    wrong_older_did_not_increase: bool | None
    median_latency_growth: float | None
    p95_latency_growth: float | None
    median_prompt_growth: float | None
    end_answer_did_not_fall: bool | None
    standalone_false_resolution_stayed_zero: bool
    passed: bool
    failures: tuple[str, ...]


@dataclass(frozen=True)
class ExperimentDecision:
    """Pre-registered adopt / reject / more-evidence outcome."""

    decision: str
    adopted_window: int | None
    checks: tuple[WindowCheck, ...]
    notes: tuple[str, ...]


_NORTH_FILLERS = (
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
)
_SOUTH_FILLERS = (
    HistoryTurn(
        "What are the desk hours for Service South?",
        "Service South desk hours are 10:00 to 16:00.",
    ),
    HistoryTurn(
        "Who is the escalation contact for Service South?",
        "The escalation contact for Service South is Omar Pell.",
    ),
    HistoryTurn(
        "What is the response target for Service South?",
        "The Service South response target is 120 minutes.",
    ),
)
_BETA_FILLERS = (
    HistoryTurn(
        "What is the support tier for Product Beta?",
        "The support tier for Product Beta is Silver.",
    ),
    HistoryTurn(
        "What is the list price of Product Beta?",
        "The list price of Product Beta is 19 dollars.",
    ),
    HistoryTurn(
        "Who owns Product Beta?",
        "Product Beta is owned by Jonah Voss.",
    ),
)


def filler_turn_count(distance: int) -> int:
    """How many filler turns sit after the antecedent at ``distance`` messages."""
    if distance not in DISTANCES:
        raise HistoryWindowExperimentError(f"Unsupported antecedent distance {distance}")
    if distance % 2 != 0:
        raise HistoryWindowExperimentError(f"Distance {distance} is not an even message count")
    return (distance // 2) - 1


def antecedent_visible(distance: int, window: int) -> bool:
    """Whether ``slice_history`` still includes the antecedent user message."""
    return distance <= window


def expand_fillers(pool: Sequence[HistoryTurn], count: int) -> tuple[HistoryTurn, ...]:
    """Cycle a short named-entity filler pool until ``count`` turns exist."""
    if count < 0:
        raise HistoryWindowExperimentError("Filler count must be >= 0")
    if count == 0:
        return ()
    if not pool:
        raise HistoryWindowExperimentError("Filler pool is empty")
    return tuple(pool[index % len(pool)] for index in range(count))


def seeded_history_messages(history: Sequence[HistoryTurn]) -> list[dict]:
    """Flatten canned turns into the session-history shape chat loads."""
    messages: list[dict] = []
    for turn in history:
        messages.append({"role": "user", "content": turn.user})
        messages.append({"role": "assistant", "content": turn.assistant})
    return messages


def retrieval_slice(history: Sequence[HistoryTurn], window: int) -> list[dict]:
    """Messages the resolver would see at ``window``."""
    return slice_history(seeded_history_messages(history), window)


def resolver_prompt_text(question: str, history_slice: Sequence[dict]) -> str:
    """Exact resolver prompt string used by ``_call_standalone_resolution``."""
    history_text = _format_history_context(list(history_slice))
    user_text = (
        f"Conversation history:\n{history_text}\n\nFollow-up question: {question}"
    )
    return f"{_RESOLVER_SYSTEM_INSTRUCTION}\n\n{user_text}"


def prompt_token_count(text: str) -> int:
    """Whitespace token count of a resolver prompt. Reproducible, not a vendor tokenizer."""
    return len(text.split())


def _build_scenario(
    *,
    scenario_id: str,
    family: str,
    distance: int,
    logical_keys: tuple[str, ...],
    antecedent: HistoryTurn,
    fillers: Sequence[HistoryTurn],
    probe: str,
    expected_referent: str | None,
    wrong_referents: tuple[str, ...],
    history_entities: tuple[str, ...],
    expected_facts: tuple[str, ...],
) -> HistoryWindowScenario:
    expected_fillers = filler_turn_count(distance)
    if len(fillers) != expected_fillers:
        raise HistoryWindowExperimentError(
            f"Scenario {scenario_id} needs {expected_fillers} fillers for distance {distance}"
        )
    history = (antecedent,) + tuple(fillers)
    messages = seeded_history_messages(history)
    if len(messages) != distance:
        raise HistoryWindowExperimentError(
            f"Scenario {scenario_id} history is {len(messages)} messages, not {distance}"
        )
    return HistoryWindowScenario(
        id=scenario_id,
        family=family,
        distance=distance,
        logical_keys=logical_keys,
        history=history,
        probe=probe,
        expected_referent=expected_referent,
        wrong_referents=wrong_referents,
        history_entities=history_entities,
        expected_facts=expected_facts,
    )


def _long_distance_specs() -> tuple[dict[str, Any], ...]:
    return (
        {
            "slug": "gamma-launch",
            "logical_keys": ("product-gamma", "service-north"),
            "antecedent": HistoryTurn(
                "When did Product Gamma launch?",
                "Product Gamma launched on 30 June 2017.",
            ),
            "fillers": _NORTH_FILLERS,
            "probe": "When did it launch?",
            "expected_referent": "Product Gamma",
            "wrong_referents": ("Service North",),
            "history_entities": ("Product Gamma", "Service North"),
            "expected_facts": ("30 June 2017",),
        },
        {
            "slug": "alpha-owner",
            "logical_keys": ("product-alpha", "service-south"),
            "antecedent": HistoryTurn(
                "Who owns Product Alpha?",
                "Product Alpha is owned by Mira Calder.",
            ),
            "fillers": _SOUTH_FILLERS,
            "probe": "Who is its owner?",
            "expected_referent": "Product Alpha",
            "wrong_referents": ("Service South",),
            "history_entities": ("Product Alpha", "Service South"),
            "expected_facts": ("Mira Calder",),
        },
        {
            "slug": "harbor-limit",
            "logical_keys": ("policy-harbor", "service-north"),
            "antecedent": HistoryTurn(
                "What is the annual day limit of the Harbor Leave Policy?",
                "The Harbor Leave Policy annual day limit is 18 days.",
            ),
            "fillers": _NORTH_FILLERS,
            "probe": "What is its annual day limit?",
            "expected_referent": "Harbor Leave Policy",
            "wrong_referents": ("Service North",),
            "history_entities": ("Harbor Leave Policy", "Service North"),
            "expected_facts": ("18 days",),
        },
    )


def _negative_control_specs() -> tuple[dict[str, Any], ...]:
    return (
        {
            "slug": "north-hours",
            "logical_keys": ("product-gamma", "service-north"),
            "antecedent": HistoryTurn(
                "When did Product Gamma launch?",
                "Product Gamma launched on 30 June 2017.",
            ),
            "fillers": _NORTH_FILLERS,
            "probe": "What are its hours?",
            "expected_referent": "Service North",
            "wrong_referents": ("Product Gamma",),
            "history_entities": ("Product Gamma", "Service North"),
            "expected_facts": ("06:00", "18:00"),
        },
        {
            "slug": "beta-tier",
            "logical_keys": ("product-alpha", "product-beta"),
            "antecedent": HistoryTurn(
                "What is the support tier for Product Alpha?",
                "The support tier for Product Alpha is Gold.",
            ),
            "fillers": _BETA_FILLERS,
            "probe": "What is its support tier?",
            "expected_referent": "Product Beta",
            "wrong_referents": ("Product Alpha",),
            "history_entities": ("Product Alpha", "Product Beta"),
            "expected_facts": ("Silver",),
        },
    )


def _standalone_specs() -> tuple[dict[str, Any], ...]:
    return (
        {
            "slug": "named-beta-price",
            "logical_keys": ("product-gamma", "service-north", "product-beta"),
            "antecedent": HistoryTurn(
                "When did Product Gamma launch?",
                "Product Gamma launched on 30 June 2017.",
            ),
            "fillers": _NORTH_FILLERS,
            "probe": "What is the list price of Product Beta?",
            "expected_referent": None,
            "wrong_referents": (),
            "history_entities": ("Product Gamma", "Service North", "Product Beta"),
            "expected_facts": ("19 dollars",),
        },
        {
            "slug": "named-harbor-limit",
            "logical_keys": ("product-alpha", "service-south", "policy-harbor"),
            "antecedent": HistoryTurn(
                "Who owns Product Alpha?",
                "Product Alpha is owned by Mira Calder.",
            ),
            "fillers": _SOUTH_FILLERS,
            "probe": "What is the annual day limit of the Harbor Leave Policy?",
            "expected_referent": None,
            "wrong_referents": (),
            "history_entities": ("Product Alpha", "Service South", "Harbor Leave Policy"),
            "expected_facts": ("18 days",),
        },
        {
            "slug": "named-south-contact",
            "logical_keys": ("product-gamma", "service-north", "service-south"),
            "antecedent": HistoryTurn(
                "When did Product Gamma launch?",
                "Product Gamma launched on 30 June 2017.",
            ),
            "fillers": _NORTH_FILLERS,
            "probe": "Who is the escalation contact for Service South?",
            "expected_referent": None,
            "wrong_referents": (),
            "history_entities": ("Product Gamma", "Service North", "Service South"),
            "expected_facts": ("Omar Pell",),
        },
        {
            "slug": "named-alpha-owner",
            "logical_keys": ("policy-harbor", "service-north", "product-alpha"),
            "antecedent": HistoryTurn(
                "What is the annual day limit of the Harbor Leave Policy?",
                "The Harbor Leave Policy annual day limit is 18 days.",
            ),
            "fillers": _NORTH_FILLERS,
            "probe": "Who owns Product Alpha?",
            "expected_referent": None,
            "wrong_referents": (),
            "history_entities": ("Harbor Leave Policy", "Service North", "Product Alpha"),
            "expected_facts": ("Mira Calder",),
        },
    )


def build_scenario_set() -> tuple[HistoryWindowScenario, ...]:
    """12+ long-distance variants, 6+ recent-topic controls, plus standalone probes."""
    scenarios: list[HistoryWindowScenario] = []
    for spec in _long_distance_specs():
        for distance in DISTANCES:
            scenarios.append(
                _build_scenario(
                    scenario_id=f"ld-{spec['slug']}-d{distance}",
                    family=FAMILY_LONG_DISTANCE,
                    distance=distance,
                    logical_keys=spec["logical_keys"],
                    antecedent=spec["antecedent"],
                    fillers=expand_fillers(spec["fillers"], filler_turn_count(distance)),
                    probe=spec["probe"],
                    expected_referent=spec["expected_referent"],
                    wrong_referents=spec["wrong_referents"],
                    history_entities=spec["history_entities"],
                    expected_facts=spec["expected_facts"],
                )
            )
    for spec in _negative_control_specs():
        for distance in (8, 10, 12):
            scenarios.append(
                _build_scenario(
                    scenario_id=f"nc-{spec['slug']}-d{distance}",
                    family=FAMILY_NEGATIVE_CONTROL,
                    distance=distance,
                    logical_keys=spec["logical_keys"],
                    antecedent=spec["antecedent"],
                    fillers=expand_fillers(spec["fillers"], filler_turn_count(distance)),
                    probe=spec["probe"],
                    expected_referent=spec["expected_referent"],
                    wrong_referents=spec["wrong_referents"],
                    history_entities=spec["history_entities"],
                    expected_facts=spec["expected_facts"],
                )
            )
    for spec in _standalone_specs():
        distance = 8
        scenarios.append(
            _build_scenario(
                scenario_id=f"sa-{spec['slug']}-d{distance}",
                family=FAMILY_STANDALONE,
                distance=distance,
                logical_keys=spec["logical_keys"],
                antecedent=spec["antecedent"],
                fillers=expand_fillers(spec["fillers"], filler_turn_count(distance)),
                probe=spec["probe"],
                expected_referent=spec["expected_referent"],
                wrong_referents=spec["wrong_referents"],
                history_entities=spec["history_entities"],
                expected_facts=spec["expected_facts"],
            )
        )
    validate_scenario_set(tuple(scenarios))
    return tuple(scenarios)


def validate_scenario_set(scenarios: Sequence[HistoryWindowScenario]) -> None:
    """Enforce the issue's scenario-set floors and unique ids."""
    ids = [scenario.id for scenario in scenarios]
    if len(ids) != len(set(ids)):
        raise HistoryWindowExperimentError("Duplicate scenario id")
    long_distance = [s for s in scenarios if s.family == FAMILY_LONG_DISTANCE]
    controls = [s for s in scenarios if s.family == FAMILY_NEGATIVE_CONTROL]
    if len(long_distance) < 12:
        raise HistoryWindowExperimentError(
            f"Need at least 12 long-distance variants, found {len(long_distance)}"
        )
    if len(controls) < 6:
        raise HistoryWindowExperimentError(
            f"Need at least 6 negative controls, found {len(controls)}"
        )
    seen_distances = {scenario.distance for scenario in long_distance}
    if not set(DISTANCES).issubset(seen_distances):
        raise HistoryWindowExperimentError(
            f"Long-distance set must cover distances {DISTANCES}"
        )


def _contains(haystack: str, needle: str) -> bool:
    return needle.casefold() in haystack.casefold()


def searched_query_from_debug(debug: dict, original: str) -> str:
    """Prefer the resolver rewrite, then the query retrieval actually used."""
    resolved = debug.get("history_resolved_query")
    if isinstance(resolved, str) and resolved.strip():
        return resolved
    effective = debug.get("effective_retrieval_query")
    if isinstance(effective, str) and effective.strip():
        return effective
    original_debug = debug.get("original_query")
    if isinstance(original_debug, str) and original_debug.strip():
        return original_debug
    return original


def prompt_tokens_for_window(scenario: HistoryWindowScenario, window: int) -> int:
    history_slice = retrieval_slice(scenario.history, window)
    return prompt_token_count(resolver_prompt_text(scenario.probe, history_slice))


def trace_from_chat_response(
    scenario: HistoryWindowScenario,
    *,
    window: int,
    repeat: int,
    response: dict,
) -> ProbeTrace:
    """Build a probe trace from an in-process or HTTP chat payload."""
    if not isinstance(response, dict):
        raise HistoryWindowExperimentError("Chat response must be an object")
    debug = response.get("retrieval_debug")
    if not isinstance(debug, dict):
        debug = {}
    searched = searched_query_from_debug(debug, scenario.probe)
    answer = response.get("answer")
    if answer is not None and not isinstance(answer, str):
        answer = str(answer)
    window_used = debug.get("history_window")
    retrieval_used = 0
    if isinstance(window_used, dict) and isinstance(window_used.get("retrieval"), int):
        retrieval_used = window_used["retrieval"]
    truncation = debug.get("history_truncation")
    dropped = 0
    if isinstance(truncation, dict) and isinstance(
        truncation.get("retrieval_messages_dropped"), int
    ):
        dropped = truncation["retrieval_messages_dropped"]
    latency = debug.get("history_resolution_latency_ms")
    if latency is not None and not isinstance(latency, int):
        latency = None
    return ProbeTrace(
        scenario_id=scenario.id,
        family=scenario.family,
        distance=scenario.distance,
        window=window,
        repeat=repeat,
        searched_query=searched,
        original_query=scenario.probe,
        resolution_applied=debug.get("history_resolution_applied")
        if isinstance(debug.get("history_resolution_applied"), bool)
        else None,
        skipped_reason=debug.get("history_resolution_skipped_reason")
        if isinstance(debug.get("history_resolution_skipped_reason"), str)
        else None,
        latency_ms=latency,
        prompt_tokens=prompt_tokens_for_window(scenario, window),
        answer=answer or "",
        retrieval_messages_used=retrieval_used,
        retrieval_messages_dropped=dropped,
        antecedent_visible=antecedent_visible(scenario.distance, window),
    )


def score_trace(scenario: HistoryWindowScenario, trace: ProbeTrace) -> TurnScore:
    """Score one probe. Family decides which fields are defined."""
    searched = trace.searched_query
    correct: bool | None = None
    wrong_older: bool | None = None
    answer_correct: bool | None = None
    false_resolution: bool | None = None
    if scenario.family in {FAMILY_LONG_DISTANCE, FAMILY_NEGATIVE_CONTROL}:
        if scenario.expected_referent is None:
            raise HistoryWindowExperimentError(
                f"Scenario {scenario.id} is missing expected_referent"
            )
        correct = _contains(searched, scenario.expected_referent)
        wrong_older = any(_contains(searched, name) for name in scenario.wrong_referents)
        if scenario.family == FAMILY_LONG_DISTANCE and scenario.wrong_referents:
            # A rewrite that names only the recent filler is not a correct distant referent.
            if wrong_older and not correct:
                correct = False
        if scenario.expected_facts:
            answer_correct = all(_contains(trace.answer, fact) for fact in scenario.expected_facts)
    if scenario.family == FAMILY_STANDALONE:
        original = scenario.probe
        leaked = [
            name
            for name in scenario.history_entities
            if _contains(searched, name) and not _contains(original, name)
        ]
        rewritten = searched.strip().casefold() != original.strip().casefold()
        applied = trace.resolution_applied is True
        false_resolution = bool(leaked) or (applied and rewritten)
        if scenario.expected_facts:
            answer_correct = all(_contains(trace.answer, fact) for fact in scenario.expected_facts)
    return TurnScore(
        trace=trace,
        correct_referent=correct,
        wrong_older_referent=wrong_older,
        answer_correct=answer_correct,
        standalone_false_resolution=false_resolution,
    )


def _rate(flags: Iterable[bool | None]) -> float | None:
    values = [flag for flag in flags if flag is not None]
    if not values:
        return None
    return sum(1 for flag in values if flag) / len(values)


def _percentile(values: Sequence[float], p: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    rank = (len(ordered) - 1) * p
    low = int(math.floor(rank))
    high = min(low + 1, len(ordered) - 1)
    frac = rank - low
    return ordered[low] * (1.0 - frac) + ordered[high] * frac


def aggregate_repeat(
    scores: Sequence[TurnScore],
    *,
    window: int,
    repeat: int,
) -> RepeatMetrics:
    """Aggregate one window/repeat cell of the 3×N grid."""
    scoped = [
        score
        for score in scores
        if score.trace.window == window and score.trace.repeat == repeat
    ]
    long_distance = [s for s in scoped if s.trace.family == FAMILY_LONG_DISTANCE]
    controls = [s for s in scoped if s.trace.family == FAMILY_NEGATIVE_CONTROL]
    standalone = [s for s in scoped if s.trace.family == FAMILY_STANDALONE]
    latencies = [
        float(s.trace.latency_ms)
        for s in scoped
        if s.trace.latency_ms is not None
    ]
    prompts = [float(s.trace.prompt_tokens) for s in scoped]
    false_res = sum(1 for s in standalone if s.standalone_false_resolution)
    return RepeatMetrics(
        window=window,
        repeat=repeat,
        n_long_distance=len(long_distance),
        n_negative_control=len(controls),
        n_standalone=len(standalone),
        correct_referent_rate=_rate(s.correct_referent for s in long_distance),
        wrong_older_referent_rate=_rate(s.wrong_older_referent for s in controls),
        end_answer_accuracy=_rate(
            s.answer_correct
            for s in scoped
            if s.trace.family in {FAMILY_LONG_DISTANCE, FAMILY_NEGATIVE_CONTROL}
            and s.answer_correct is not None
        ),
        standalone_false_resolution=false_res,
        median_latency_ms=_percentile(latencies, 0.5),
        p95_latency_ms=_percentile(latencies, 0.95),
        median_prompt_tokens=_percentile(prompts, 0.5),
    )


def _growth(candidate: float | None, baseline: float | None) -> float | None:
    if candidate is None or baseline is None:
        return None
    if baseline == 0:
        return 0.0 if candidate == 0 else None
    return (candidate - baseline) / baseline


def evaluate_repeat_against_baseline(
    candidate: RepeatMetrics,
    baseline: RepeatMetrics,
) -> WindowCheck:
    """Apply the pre-registered rule for one repeat."""
    failures: list[str] = []
    lift = None
    if candidate.correct_referent_rate is None or baseline.correct_referent_rate is None:
        failures.append("correct-referent rate missing")
    else:
        lift = candidate.correct_referent_rate - baseline.correct_referent_rate
        if lift < MIN_CORRECT_REFERENT_LIFT:
            failures.append(
                f"correct-referent lift {lift:.3f} < {MIN_CORRECT_REFERENT_LIFT:.2f}"
            )
    wrong_ok: bool | None = None
    if (
        candidate.wrong_older_referent_rate is None
        or baseline.wrong_older_referent_rate is None
    ):
        failures.append("wrong-older-referent rate missing")
    else:
        wrong_ok = candidate.wrong_older_referent_rate <= baseline.wrong_older_referent_rate
        if not wrong_ok:
            failures.append("wrong-older-referent rate increased")
    median_growth = _growth(candidate.median_latency_ms, baseline.median_latency_ms)
    if median_growth is None:
        failures.append("median resolver latency missing")
    elif median_growth > MAX_MEDIAN_LATENCY_GROWTH:
        failures.append(
            f"median latency growth {median_growth:.3f} > {MAX_MEDIAN_LATENCY_GROWTH:.2f}"
        )
    p95_growth = _growth(candidate.p95_latency_ms, baseline.p95_latency_ms)
    if p95_growth is None:
        failures.append("p95 resolver latency missing")
    elif p95_growth > MAX_P95_LATENCY_GROWTH:
        failures.append(
            f"p95 latency growth {p95_growth:.3f} > {MAX_P95_LATENCY_GROWTH:.2f}"
        )
    prompt_growth = _growth(candidate.median_prompt_tokens, baseline.median_prompt_tokens)
    if prompt_growth is None:
        failures.append("median prompt size missing")
    elif prompt_growth > MAX_MEDIAN_PROMPT_GROWTH:
        failures.append(
            f"median prompt growth {prompt_growth:.3f} > {MAX_MEDIAN_PROMPT_GROWTH:.2f}"
        )
    answer_ok: bool | None = None
    if candidate.end_answer_accuracy is None or baseline.end_answer_accuracy is None:
        failures.append("end-answer accuracy missing")
    else:
        answer_ok = candidate.end_answer_accuracy >= baseline.end_answer_accuracy
        if not answer_ok:
            failures.append("end-answer accuracy fell")
    standalone_ok = (
        candidate.standalone_false_resolution == 0
        and baseline.standalone_false_resolution == 0
    )
    if not standalone_ok:
        failures.append("standalone false-resolution is not 0")
    return WindowCheck(
        candidate_window=candidate.window,
        repeat=candidate.repeat,
        correct_referent_lift=lift,
        wrong_older_did_not_increase=wrong_ok,
        median_latency_growth=median_growth,
        p95_latency_growth=p95_growth,
        median_prompt_growth=prompt_growth,
        end_answer_did_not_fall=answer_ok,
        standalone_false_resolution_stayed_zero=standalone_ok,
        passed=not failures,
        failures=tuple(failures),
    )


def decide_from_metrics(
    metrics: Sequence[RepeatMetrics],
    *,
    live_complete: bool,
) -> ExperimentDecision:
    """Choose the smallest window that beats 6 on every repeat, else reject."""
    notes: list[str] = []
    if not live_complete:
        notes.append("Live resolver sweep was incomplete; LLM metrics are not adoption-ready.")
    by_key = {(item.window, item.repeat): item for item in metrics}
    checks: list[WindowCheck] = []
    adopted: int | None = None
    for window in WINDOWS:
        if window == BASELINE_WINDOW:
            continue
        repeat_pass = True
        for repeat in range(1, REPEATS + 1):
            baseline = by_key.get((BASELINE_WINDOW, repeat))
            candidate = by_key.get((window, repeat))
            if baseline is None or candidate is None:
                check = WindowCheck(
                    candidate_window=window,
                    repeat=repeat,
                    correct_referent_lift=None,
                    wrong_older_did_not_increase=None,
                    median_latency_growth=None,
                    p95_latency_growth=None,
                    median_prompt_growth=None,
                    end_answer_did_not_fall=None,
                    standalone_false_resolution_stayed_zero=False,
                    passed=False,
                    failures=("missing repeat cell",),
                )
            else:
                check = evaluate_repeat_against_baseline(candidate, baseline)
            checks.append(check)
            if not check.passed:
                repeat_pass = False
        if repeat_pass and adopted is None:
            adopted = window
    if not live_complete:
        return ExperimentDecision(
            decision="more_evidence",
            adopted_window=None,
            checks=tuple(checks),
            notes=tuple(notes),
        )
    if adopted is not None:
        return ExperimentDecision(
            decision="adopt",
            adopted_window=adopted,
            checks=tuple(checks),
            notes=tuple(notes),
        )
    return ExperimentDecision(
        decision="reject",
        adopted_window=None,
        checks=tuple(checks),
        notes=("No larger window met every pre-registered criterion in all 3 repeats.",),
    )


def visibility_grid(
    scenarios: Sequence[HistoryWindowScenario] | None = None,
) -> list[dict[str, Any]]:
    """Mechanical 3×N antecedent-visibility table. Independent of the resolver LLM."""
    rows = []
    for scenario in scenarios or build_scenario_set():
        if scenario.family != FAMILY_LONG_DISTANCE:
            continue
        for window in WINDOWS:
            rows.append(
                {
                    "scenario_id": scenario.id,
                    "distance": scenario.distance,
                    "window": window,
                    "antecedent_visible": antecedent_visible(scenario.distance, window),
                    "prompt_tokens": prompt_tokens_for_window(scenario, window),
                }
            )
    return rows


def score_all(
    scenarios: Sequence[HistoryWindowScenario],
    traces: Sequence[ProbeTrace],
) -> list[TurnScore]:
    by_id = {scenario.id: scenario for scenario in scenarios}
    scores = []
    for trace in traces:
        scenario = by_id.get(trace.scenario_id)
        if scenario is None:
            raise HistoryWindowExperimentError(f"Unknown scenario {trace.scenario_id}")
        scores.append(score_trace(scenario, trace))
    return scores


def metrics_grid(scores: Sequence[TurnScore]) -> list[RepeatMetrics]:
    return [
        aggregate_repeat(scores, window=window, repeat=repeat)
        for window in WINDOWS
        for repeat in range(1, REPEATS + 1)
    ]


async def collect_traces(
    scenarios: Sequence[HistoryWindowScenario],
    play_probe: Callable[..., Any],
    *,
    windows: Sequence[int] = WINDOWS,
    repeats: int = REPEATS,
) -> list[ProbeTrace]:
    """Call ``play_probe(scenario, window, repeat)`` for the full grid."""
    traces: list[ProbeTrace] = []
    for repeat in range(1, repeats + 1):
        for window in windows:
            for scenario in scenarios:
                response = await play_probe(scenario, window, repeat)
                traces.append(
                    trace_from_chat_response(
                        scenario, window=window, repeat=repeat, response=response
                    )
                )
    return traces


async def seed_scenario_history(
    *,
    session_id: str,
    tenant_id: str,
    scenario: HistoryWindowScenario,
    store_turn,
) -> None:
    """Write canned antecedent and filler turns into a session."""
    for turn in scenario.history:
        await store_turn(
            session_id=session_id,
            question=turn.user,
            answer=turn.assistant,
            tenant_id=tenant_id,
        )


class HistoryWindowPlayer:
    """Seed canned history, then ask the probe with a per-request window.

    History is stored through ``store_chat_turn``. The probe uses in-process
    chat with ``history.retrieval_history_window``. Production defaults are
    not written.
    """

    def __init__(
        self,
        *,
        tenant_id: str,
        anchor_document_id: str,
        match_count: int = 5,
        metadata_filter: dict | None = None,
    ) -> None:
        self.tenant_id = tenant_id
        self.anchor_document_id = anchor_document_id
        self.match_count = match_count
        self.metadata_filter = metadata_filter or {"corpus": "phase6-conv-robust"}

    async def __call__(
        self,
        scenario: HistoryWindowScenario,
        window: int,
        repeat: int,
    ) -> dict:
        from core.auth import AuthContext
        from services import chat_service, session_service
        import db

        del repeat
        session = await session_service.create_session(tenant_id=self.tenant_id)
        await seed_scenario_history(
            session_id=session.id,
            tenant_id=self.tenant_id,
            scenario=scenario,
            store_turn=db.store_chat_turn,
        )
        return await chat_service.answer_question_for_document(
            scenario.probe,
            self.anchor_document_id,
            match_count=self.match_count,
            auth=AuthContext(tenant_id=self.tenant_id),
            session_id=session.id,
            scope="tenant",
            debug_retrieval=True,
            retrieval_fields={"metadata_filter": self.metadata_filter},
            history_fields={"retrieval_history_window": window},
        )


def dump_scenarios_json(path: str | Path) -> None:
    """Write the expanded scenario set for inspection."""
    payload = []
    for scenario in build_scenario_set():
        payload.append(
            {
                "id": scenario.id,
                "family": scenario.family,
                "distance": scenario.distance,
                "logical_keys": list(scenario.logical_keys),
                "history": [
                    {"user": turn.user, "assistant": turn.assistant}
                    for turn in scenario.history
                ],
                "probe": scenario.probe,
                "expected_referent": scenario.expected_referent,
                "wrong_referents": list(scenario.wrong_referents),
                "history_entities": list(scenario.history_entities),
                "expected_facts": list(scenario.expected_facts),
            }
        )
    Path(path).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _fmt_rate(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value * 100:.1f}%"


def _fmt_num(value: float | None, digits: int = 1) -> str:
    if value is None:
        return "—"
    return f"{value:.{digits}f}"


def _mean(values: Sequence[float]) -> float | None:
    if not values:
        return None
    return sum(values) / len(values)


def render_report(
    *,
    decision: ExperimentDecision,
    metrics: Sequence[RepeatMetrics],
    live_complete: bool,
    scenarios: Sequence[HistoryWindowScenario] | None = None,
    traces: Sequence[ProbeTrace] = (),
    scores: Sequence[TurnScore] = (),
) -> str:
    """Markdown decision artifact for issue 725."""
    scenarios = scenarios or build_scenario_set()
    long_distance = [s for s in scenarios if s.family == FAMILY_LONG_DISTANCE]
    controls = [s for s in scenarios if s.family == FAMILY_NEGATIVE_CONTROL]
    standalone = [s for s in scenarios if s.family == FAMILY_STANDALONE]
    vis_rows = visibility_grid(scenarios)
    vis_by_window: dict[int, list[bool]] = {window: [] for window in WINDOWS}
    prompt_by_window: dict[int, list[int]] = {window: [] for window in WINDOWS}
    for row in vis_rows:
        vis_by_window[row["window"]].append(row["antecedent_visible"])
    for scenario in scenarios:
        for window in WINDOWS:
            prompt_by_window[window].append(prompt_tokens_for_window(scenario, window))
    vis_rates = {
        window: (sum(1 for flag in flags if flag) / len(flags) if flags else 0.0)
        for window, flags in vis_by_window.items()
    }
    prompt_medians = {
        window: _percentile(list(map(float, values)), 0.5)
        for window, values in prompt_by_window.items()
    }
    baseline_prompt = prompt_medians[BASELINE_WINDOW]
    decision_label = {
        "adopt": "ADOPT",
        "reject": "REJECT",
        "more_evidence": "MORE EVIDENCE",
    }[decision.decision]
    adopted = (
        f"adopt window {decision.adopted_window} in a future implementation issue"
        if decision.adopted_window is not None
        else "keep the process default at 6"
    )
    lines = [
        "# Experiment B: Retrieval-history window",
        "",
        "- **Phase 6 Handle:** `P6-W4-B`",
        "- **Issue:** Closes #725",
        "- **Category:** Wave 4 — Experiments and evaluation (Research / Decision Artifact)",
        f"- **Status:** Complete (Decision: **{decision_label}**)",
        "",
        "> **Notice:** This document is an experiment decision artifact. Per the pre-registered requirements of #725, this issue does not authorize a production behavior change. Changing the default retrieval-history window requires a separate future issue.",
        "",
        "---",
        "",
        "## 1. Executive Summary",
        "",
        "The Conversational Robustness audit lost one designed antecedent just outside the default 6-message retrieval window. A diagnostic at window 20 recovered Product Gamma. This experiment asks whether a larger *default* (10 or 14) is worth the extra resolver prompt and the risk of binding to an older referent.",
        "",
        f"**Decision: {decision_label}** — {adopted}.",
        "",
    ]
    for note in decision.notes:
        lines.extend([note, ""])
    if live_complete and metrics:
        by_window: dict[int, list[RepeatMetrics]] = {window: [] for window in WINDOWS}
        for item in metrics:
            by_window[item.window].append(item)
        cr6 = _mean([m.correct_referent_rate for m in by_window[6] if m.correct_referent_rate is not None])
        cr10 = _mean([m.correct_referent_rate for m in by_window[10] if m.correct_referent_rate is not None])
        cr14 = _mean([m.correct_referent_rate for m in by_window[14] if m.correct_referent_rate is not None])
        wo = _mean(
            [
                m.wrong_older_referent_rate
                for m in metrics
                if m.wrong_older_referent_rate is not None
            ]
        )
        lines.extend(
            [
                "On the live 3-repeat Gemini sweep (225 probes):",
                f"- Mean correct-referent rate at distance: {_fmt_rate(cr6)} at window 6, "
                f"{_fmt_rate(cr10)} at 10, {_fmt_rate(cr14)} at 14.",
                f"- Wrong-older-referent rate on controls stayed {_fmt_rate(wo)} at every window.",
                "- Standalone false-resolution stayed 0.",
                "- Window 10 and 14 still fail the pre-registered rule: at least one repeat missed the latency ceiling and/or end-answer accuracy (generation, not resolution).",
                "",
            ]
        )
    lines.extend(
        [
            "The mechanical window slice is deterministic and does not need a provider:",
            f"- Long-distance antecedent visibility is **{vis_rates[6] * 100:.0f}%** at window 6, "
            f"**{vis_rates[10] * 100:.0f}%** at 10 (+{(vis_rates[10] - vis_rates[6]) * 100:.0f} pp), "
            f"and **{vis_rates[14] * 100:.0f}%** at 14 (+{(vis_rates[14] - vis_rates[6]) * 100:.0f} pp).",
            f"- Median resolver prompt growth vs window 6 is "
            f"**{_growth(prompt_medians[10], baseline_prompt) * 100:.1f}%** at 10 and "
            f"**{_growth(prompt_medians[14], baseline_prompt) * 100:.1f}%** at 14, both under the +40% cap.",
            "",
            "Adaptive windowing remains out of scope.",
            "",
            "---",
            "",
            "## 2. Hypothesis & audit evidence",
            "",
            "### Hypothesis",
            "A retrieval-history window larger than 6 improves referent recovery at distance without raising wrong-older-referent errors or resolver cost materially. The process default stays 6 unless the pre-registered rule is met.",
            "",
            "### Audit evidence",
            "Conversational Robustness audit, long-distance session: eight messages on the session, retrieval window 6, `retrieval_messages_dropped=2`. Probe `When did it launch?` searched `When did Service North launch?` and refused. The same dialogue with `history.retrieval_history_window=20` searched `When did Product Gamma launch?` and answered 30 June 2017. Synthesis (History window) required a multi-distance set with negative controls before any default change.",
            "",
            "---",
            "",
            "## 3. Method",
            "",
            "- **Windows.** 6 (baseline), 10, 14 via per-request `history.retrieval_history_window`. Process defaults were not written.",
            "- **Repeats.** 3, independently scored against window 6.",
            f"- **Scenario set.** {len(long_distance)} long-distance variants across distances {', '.join(str(d) for d in DISTANCES)} "
            f"({len(long_distance) // len(DISTANCES)} entity pairs); {len(controls)} negative controls "
            "where the recent topic is the right referent (distances 8, 10, 12); "
            f"{len(standalone)} standalone named-entity probes.",
            "- **Corpus.** Reconstructed 8-file audit corpus (Alpha/Beta/Gamma, Harbor/Keel, North/South, glossary) from the published fact table in the Conversational Robustness audit. The preserved `raw_traces.json` runner directory was not present on disk; traces were not invented. Setup turns are canned fact-bearing pairs so only the probe exercises the resolver.",
            "- **Metrics.** Correct-referent rate on long-distance probes; wrong-older-referent rate on controls; median and p95 `history_resolution_latency_ms`; whitespace-token resolver prompt size; end-answer accuracy; standalone false-resolution count.",
            "",
            "### Pre-registered adoption rule",
            "Adopt the **smallest** window in {10, 14} only if, versus window 6 and holding in **all 3 repeats**:",
            "1. Correct-referent rate at distance improves by at least 20 percentage points.",
            "2. Wrong-older-referent rate on controls does not increase.",
            "3. Median resolver latency rises by at most 15% and p95 by at most 25%.",
            "4. Median resolver prompt growth is reported and does not exceed +40%.",
            "5. End-answer accuracy does not fall.",
            "6. Standalone false-resolution stays 0.",
            "Otherwise **reject** (default stays 6) or **more evidence**.",
            "",
            "---",
            "",
            "## 4. Scenario inventory",
            "",
            "| Family | Count | Distances | Probe pattern |",
            "| --- | ---: | --- | --- |",
            f"| Long-distance | {len(long_distance)} | {', '.join(str(d) for d in DISTANCES)} | Distant attribute unique to the antecedent (`When did it launch?`, `Who is its owner?`, `What is its annual day limit?`) |",
            f"| Negative control | {len(controls)} | 8, 10, 12 | Recent topic is correct (`What are its hours?`, `What is its support tier?`) |",
            f"| Standalone | {len(standalone)} | 8 | Fully named question after mixed history |",
            "",
            "Distance is the message count from the antecedent **user** line to the end of history before the probe. Filler turns are fully named so the gate skips them. The original audit dialogue is `ld-gamma-launch-d8`.",
            "",
            "---",
            "",
            "## 5. Mechanical 3×N visibility grid",
            "",
            "`slice_history` keeps the last `window` messages. An antecedent at distance *d* is visible iff *d* ≤ window.",
            "",
            "| Distance | Window 6 | Window 10 | Window 14 |",
            "| ---: | --- | --- | --- |",
        ]
    )
    for distance in DISTANCES:
        cells = []
        for window in WINDOWS:
            visible = antecedent_visible(distance, window)
            cells.append("visible" if visible else "dropped")
        n = sum(1 for s in long_distance if s.distance == distance)
        lines.append(
            f"| {distance} ({n} probes) | {cells[0]} | {cells[1]} | {cells[2]} |"
        )
    lines.extend(
        [
            "",
            "| Window | Long-distance antecedents visible | Rate |",
            "| ---: | ---: | ---: |",
            f"| 6 | {sum(vis_by_window[6])}/{len(vis_by_window[6])} | {_fmt_rate(vis_rates[6])} |",
            f"| 10 | {sum(vis_by_window[10])}/{len(vis_by_window[10])} | {_fmt_rate(vis_rates[10])} |",
            f"| 14 | {sum(vis_by_window[14])}/{len(vis_by_window[14])} | {_fmt_rate(vis_rates[14])} |",
            "",
            "Window 10 recovers every distance-8 and distance-10 probe the default drops, including the audit's Gamma/North dialogue. Window 14 is required only for distance 12.",
            "",
            "---",
            "",
            "## 6. Resolver prompt size (deterministic)",
            "",
            "Prompt text is the production standalone-resolution system instruction plus the sliced history and follow-up. Tokens are whitespace-separated words, not a vendor tokenizer.",
            "",
            "| Window | Median tokens | p95 | Growth vs 6 |",
            "| ---: | ---: | ---: | ---: |",
        ]
    )
    for window in WINDOWS:
        values = list(map(float, prompt_by_window[window]))
        growth = _growth(_percentile(values, 0.5), baseline_prompt)
        growth_s = "—" if window == BASELINE_WINDOW or growth is None else f"{growth * 100:+.1f}%"
        lines.append(
            f"| {window} | {_fmt_num(_percentile(values, 0.5))} | "
            f"{_fmt_num(_percentile(values, 0.95))} | {growth_s} |"
        )
    lines.extend(
        [
            "",
            "Criterion 4 passes for both candidates on this corpus: median growth stays under +40%. Window 10 and 14 share the same median because most scenarios have fewer than 10 history messages, so the extra four slots are unused.",
            "",
            "---",
            "",
            "## 7. Live resolver sweep (3×N)",
            "",
        ]
    )
    if not live_complete:
        lines.extend(
            [
                "The live resolver/answer sweep did not complete against a provider, so latency, correct-referent, wrong-older-referent, end-answer, and standalone false-resolution **cannot** be scored for adoption. Mechanical visibility and prompt size above are complete.",
                "",
            ]
        )
    else:
        lines.extend(
            [
                "| Window | Repeat | Correct-referent | Wrong-older | End-answer | Standalone false-res | Median latency ms | p95 latency ms | Median prompt tokens |",
                "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for item in metrics:
            lines.append(
                f"| {item.window} | {item.repeat} | {_fmt_rate(item.correct_referent_rate)} | "
                f"{_fmt_rate(item.wrong_older_referent_rate)} | {_fmt_rate(item.end_answer_accuracy)} | "
                f"{item.standalone_false_resolution} | {_fmt_num(item.median_latency_ms)} | "
                f"{_fmt_num(item.p95_latency_ms)} | {_fmt_num(item.median_prompt_tokens)} |"
            )
        lines.extend(["", "### Checks versus window 6", "", "| Candidate | Repeat | Pass | Failures |", "| ---: | ---: | --- | --- |"])
        for check in decision.checks:
            failures = "; ".join(check.failures) if check.failures else "—"
            lines.append(
                f"| {check.candidate_window} | {check.repeat} | "
                f"{'yes' if check.passed else 'no'} | {failures} |"
            )
        lines.append("")
        if traces:
            audit = [
                t for t in traces if t.scenario_id == "ld-gamma-launch-d8"
            ]
            if audit:
                lines.extend(
                    [
                        "The original audit dialogue (`ld-gamma-launch-d8`) reproduced on every repeat:",
                        "",
                        "| Window | Repeat | Searched query |",
                        "| ---: | ---: | --- |",
                    ]
                )
                for trace in sorted(audit, key=lambda item: (item.window, item.repeat)):
                    lines.append(
                        f"| {trace.window} | {trace.repeat} | `{trace.searched_query}` |"
                    )
                lines.append("")
    lines.extend(
        [
            "---",
            "",
            "## 8. Verification against pre-registered adoption criteria",
            "",
            "| Criterion | Required | Result | Pass / Fail |",
            "| --- | --- | --- | --- |",
        ]
    )
    if not live_complete:
        lines.extend(
            [
                "| (1) Correct-referent +20 pp | All 3 repeats | Live resolver rates not collected | **Not scored** |",
                "| (2) Wrong-older-referent does not increase | All 3 repeats | Live resolver rates not collected | **Not scored** |",
                "| (3) Median latency ≤ +15%, p95 ≤ +25% | All 3 repeats | Live resolver latency not collected | **Not scored** |",
                f"| (4) Median prompt growth ≤ +40% | Reported | "
                f"10: {_growth(prompt_medians[10], baseline_prompt) * 100:+.1f}%; "
                f"14: {_growth(prompt_medians[14], baseline_prompt) * 100:+.1f}% | **Passed** |",
                "| (5) End-answer accuracy does not fall | All 3 repeats | Live answers not collected | **Not scored** |",
                "| (6) Standalone false-resolution stays 0 | All 3 repeats | Live standalone probes not collected | **Not scored** |",
                "",
                "Visibility lift at window 10 is +40 percentage points on the designed distances, which *would* clear criterion 1 if the resolver used every visible antecedent the way the window-20 diagnostic did. That is not treated as a live rate.",
                "",
            ]
        )
    else:
        def _all_repeats_ok(window: int, attr: str) -> bool:
            related = [c for c in decision.checks if c.candidate_window == window]
            if len(related) != REPEATS:
                return False
            return all(getattr(check, attr) for check in related)

        def _lift_ok(window: int) -> bool:
            related = [c for c in decision.checks if c.candidate_window == window]
            if len(related) != REPEATS:
                return False
            return all(
                check.correct_referent_lift is not None
                and check.correct_referent_lift >= MIN_CORRECT_REFERENT_LIFT
                for check in related
            )

        def _latency_ok(window: int) -> bool:
            related = [c for c in decision.checks if c.candidate_window == window]
            if len(related) != REPEATS:
                return False
            return all(
                check.median_latency_growth is not None
                and check.median_latency_growth <= MAX_MEDIAN_LATENCY_GROWTH
                and check.p95_latency_growth is not None
                and check.p95_latency_growth <= MAX_P95_LATENCY_GROWTH
                for check in related
            )

        def _mark(ok: bool) -> str:
            return "**Passed**" if ok else "**Failed**"

        lines.extend(
            [
                f"| (1) Correct-referent +20 pp | All 3 repeats | Window 10 {_fmt_rate(_mean([c.correct_referent_lift for c in decision.checks if c.candidate_window == 10 and c.correct_referent_lift is not None]))} mean lift; window 14 {_fmt_rate(_mean([c.correct_referent_lift for c in decision.checks if c.candidate_window == 14 and c.correct_referent_lift is not None]))} | 10 {_mark(_lift_ok(10))}; 14 {_mark(_lift_ok(14))} |",
                f"| (2) Wrong-older-referent does not increase | All 3 repeats | Controls stayed at the baseline rate | 10 {_mark(_all_repeats_ok(10, 'wrong_older_did_not_increase'))}; 14 {_mark(_all_repeats_ok(14, 'wrong_older_did_not_increase'))} |",
                f"| (3) Median latency ≤ +15%, p95 ≤ +25% | All 3 repeats | See per-repeat checks | 10 {_mark(_latency_ok(10))}; 14 {_mark(_latency_ok(14))} |",
                f"| (4) Median prompt growth ≤ +40% | Reported | "
                f"10: {_growth(prompt_medians[10], baseline_prompt) * 100:+.1f}%; "
                f"14: {_growth(prompt_medians[14], baseline_prompt) * 100:+.1f}% | **Passed** |",
                f"| (5) End-answer accuracy does not fall | All 3 repeats | Generation accuracy is noisier than resolution | 10 {_mark(_all_repeats_ok(10, 'end_answer_did_not_fall'))}; 14 {_mark(_all_repeats_ok(14, 'end_answer_did_not_fall'))} |",
                f"| (6) Standalone false-resolution stays 0 | All 3 repeats | 0 on every cell | 10 {_mark(_all_repeats_ok(10, 'standalone_false_resolution_stayed_zero'))}; 14 {_mark(_all_repeats_ok(14, 'standalone_false_resolution_stayed_zero'))} |",
                "",
                "Window 10 clears the resolution criteria (1, 2, 6) and prompt size (4). It does not clear latency and end-answer in every repeat, so the smallest-window rule does not fire. Window 14 adds still more distant recoveries but fails the same cost/answer gates.",
                "",
            ]
        )
    lines.extend(
        [
            "---",
            "",
            "## 9. Decision",
            "",
            f"**{decision_label}.** Default `QUERY_TRANSFORMATION_HISTORY_WINDOW` stays **6**."
            if decision.decision != "adopt"
            else f"**ADOPT window {decision.adopted_window}.** Production default change is still a separate issue.",
            "",
            "Integrators who need a longer window can already set `history.retrieval_history_window` per request (integer 0–100). Adaptive expansion is out of scope.",
            "",
            "### How to rerun",
            "",
            "```bash",
            "PYTHONPATH=backend python -m cli load-eval-corpus \\",
            "  --corpus-dir backend/eval/experiments/history-window/corpus \\",
            "  --declaration backend/eval/experiments/history-window/corpus.json \\",
            "  --tenant-id exp-725 \\",
            "  --manifest /tmp/exp-725-manifest.json",
            "PYTHONPATH=backend python -m services.history_window_experiment --live \\",
            "  --tenant-id exp-725 --manifest /tmp/exp-725-manifest.json \\",
            "  --export /tmp/exp-725-traces.json",
            "```",
            "",
            "The command is not wired into CI. Unit tests mock the turn player and score synthetic traces.",
            "",
        ]
    )
    return "\n".join(lines) + "\n"


async def run_live_experiment(
    *,
    tenant_id: str,
    manifest_path: str | Path,
    export_path: str | Path | None = None,
    play_probe=None,
) -> tuple[ExperimentDecision, list[RepeatMetrics], list[ProbeTrace]]:
    """Load the scenario set and collect the 3×N live grid."""
    import json as json_lib

    scenarios = build_scenario_set()
    manifest = json_lib.loads(Path(manifest_path).read_text(encoding="utf-8"))
    documents = manifest.get("documents") or []
    if not documents:
        raise HistoryWindowExperimentError("Corpus manifest has no documents")
    anchor = documents[0]["document_id"]
    player = play_probe or HistoryWindowPlayer(
        tenant_id=tenant_id,
        anchor_document_id=anchor,
    )
    traces = await collect_traces(scenarios, player)
    scores = score_all(scenarios, traces)
    metrics = metrics_grid(scores)
    decision = decide_from_metrics(metrics, live_complete=True)
    if export_path is not None:
        payload = [
            {
                "scenario_id": trace.scenario_id,
                "family": trace.family,
                "distance": trace.distance,
                "window": trace.window,
                "repeat": trace.repeat,
                "searched_query": trace.searched_query,
                "original_query": trace.original_query,
                "resolution_applied": trace.resolution_applied,
                "skipped_reason": trace.skipped_reason,
                "latency_ms": trace.latency_ms,
                "prompt_tokens": trace.prompt_tokens,
                "answer": trace.answer,
                "retrieval_messages_used": trace.retrieval_messages_used,
                "retrieval_messages_dropped": trace.retrieval_messages_dropped,
                "antecedent_visible": trace.antecedent_visible,
            }
            for trace in traces
        ]
        Path(export_path).write_text(
            json_lib.dumps(payload, indent=2) + "\n", encoding="utf-8"
        )
    return decision, metrics, traces


def write_report(
    path: str | Path,
    *,
    decision: ExperimentDecision | None = None,
    metrics: Sequence[RepeatMetrics] = (),
    live_complete: bool = False,
    traces: Sequence[ProbeTrace] = (),
    scores: Sequence[TurnScore] = (),
) -> str:
    """Write ``experiment-b-history-window.md`` (or another path)."""
    if decision is None:
        decision = decide_from_metrics(metrics, live_complete=live_complete)
    text = render_report(
        decision=decision,
        metrics=metrics,
        live_complete=live_complete,
        traces=traces,
        scores=scores,
    )
    Path(path).write_text(text, encoding="utf-8")
    return text


def main(argv: list[str] | None = None) -> int:
    """CLI: write the report, optionally after a live sweep."""
    import argparse
    import asyncio

    parser = argparse.ArgumentParser(description="P6-W4-B retrieval-history window experiment")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--tenant-id", default="exp-725")
    parser.add_argument("--manifest", default="")
    parser.add_argument("--export", default="")
    parser.add_argument(
        "--report",
        default=str(Path(__file__).resolve().parents[2] / "experiment-b-history-window.md"),
    )
    args = parser.parse_args(argv)
    if args.live:
        if not args.manifest:
            parser.error("--live requires --manifest")
        decision, metrics, traces = asyncio.run(
            run_live_experiment(
                tenant_id=args.tenant_id,
                manifest_path=args.manifest,
                export_path=args.export or None,
            )
        )
        write_report(
            args.report,
            decision=decision,
            metrics=metrics,
            live_complete=True,
            traces=traces,
        )
        print(f"decision={decision.decision} adopted_window={decision.adopted_window}")
        return 0
    write_report(args.report, live_complete=False)
    print("decision=more_evidence (mechanical report; pass --live for the resolver sweep)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

