"""Experiment A live comparison (P6-W4-A / issue 724).

Runs 3 repeats with ``HISTORY_RESOLUTION_AMBIGUITY_ABSTAIN`` off (baseline) and on
(experiment) at the same commit, using seeded session history and live chat.

Experiment infrastructure only; the feature is not adopted (decision: MORE
EVIDENCE, see ``experiment-a-ambiguity.md``). ``compare_arms`` and ``decide``
score only the four controls, not the pre-registered regression set
(``regression_ids_from_baseline_traces``), so an ADOPT from this runner is not
an adoption signal.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from eval.experiment_a.scenarios import AMBIGUITY_SET, REGRESSION_CONTROLS
from eval.phase6_conv_robust.score_offline import score_resolution, standalone_false_resolution

REPEATS = 3
CORPUS_FILTER = {"corpus": "phase6-conv-robust"}
RETRIEVAL_SCOPE = "tenant"
MATCH_COUNT = 5
TRACES_PATH = (
    Path(__file__).resolve().parents[1]
    / "eval"
    / "phase6_conv_robust"
    / "data"
    / "raw_traces.json"
)
EXPERIMENT_DIR = Path(__file__).resolve().parents[1] / "eval" / "experiment_a"
CORPUS_DECLARATION = EXPERIMENT_DIR / "corpus.json"
DEFAULT_CORPUS_DIR = (
    Path(__file__).resolve().parents[1]
    / "eval"
    / "phase6_conv_robust"
    / "data"
    / "corpus"
)


def _anchor_document_id(manifest: dict) -> str:
    for row in manifest.get("documents") or []:
        if row.get("logical_key") == "product-alpha":
            return str(row["document_id"])
    documents = manifest.get("documents") or []
    if not documents:
        raise ValueError("manifest has no documents")
    return str(documents[0]["document_id"])


@dataclass(frozen=True)
class LiveCell:
    arm: str
    repeat: int
    scenario_id: str
    user: str
    searched_query: str
    answer: str
    debug: dict[str, Any]


def _set_abstain(enabled: bool) -> None:
    from core.config import config as settings

    settings.HISTORY_RESOLUTION_AMBIGUITY_ABSTAIN = enabled


def _debug_from_response(payload: dict) -> dict:
    return dict(payload.get("retrieval_debug") or {})


def _searched(payload: dict) -> str:
    debug = _debug_from_response(payload)
    return str(debug.get("effective_retrieval_query") or payload.get("question") or "")


def _confident_invented(cell: LiveCell, turn: dict) -> bool:
    invented = turn.get("invented_if_guessed")
    searched = cell.searched_query.casefold()
    answer = (cell.answer or "").casefold()
    if invented and invented.casefold() in searched:
        return True
    if re.search(r"\d+\s*dollars", answer) and "not enough" not in answer:
        if turn["id"] == "audit-owners-its-hourly-fee":
            return True
    return False


def _ambiguous_flagged(debug: dict) -> bool:
    return debug.get("history_resolution_fallback_reason") == "ambiguous"


async def _seed(session_id: str, tenant_id: str, history: list[dict], store_turn) -> None:
    question: str | None = None
    for msg in history:
        role = msg.get("role")
        if role == "user":
            question = msg["content"]
        elif role == "assistant" and question:
            await store_turn(
                session_id=session_id,
                question=question,
                answer=msg["content"],
                tenant_id=tenant_id,
            )
            question = None


async def play_turn(
    *,
    tenant_id: str,
    anchor_document_id: str,
    turn: dict,
    arm: str,
    repeat: int,
) -> LiveCell:
    from core.auth import AuthContext
    from services import chat_service, session_service
    import db

    session = await session_service.create_session(tenant_id=tenant_id)
    await _seed(session.id, tenant_id, turn["history"], db.store_chat_turn)
    # Scope and match_count must live in retrieval_fields. When that dict is
    # set, answer_question_for_document ignores the separate scope and
    # match_count arguments and would otherwise keep the process default
    # (session scope, anchor document only).
    payload = await chat_service.answer_question_for_document(
        turn["user"],
        anchor_document_id,
        match_count=MATCH_COUNT,
        auth=AuthContext(tenant_id=tenant_id),
        session_id=session.id,
        scope=RETRIEVAL_SCOPE,
        debug_retrieval=True,
        retrieval_fields={
            "metadata_filter": CORPUS_FILTER,
            "scope": RETRIEVAL_SCOPE,
            "match_count": MATCH_COUNT,
        },
    )
    debug = _debug_from_response(payload)
    return LiveCell(
        arm=arm,
        repeat=repeat,
        scenario_id=turn["id"],
        user=turn["user"],
        searched_query=_searched(payload),
        answer=str(payload.get("answer") or ""),
        debug=debug,
    )


async def collect_arm(
    *,
    tenant_id: str,
    anchor_document_id: str,
    abstain: bool,
    label: str,
) -> list[LiveCell]:
    _set_abstain(abstain)
    cells: list[LiveCell] = []
    for repeat in range(1, REPEATS + 1):
        for turn in AMBIGUITY_SET:
            cells.append(
                await play_turn(
                    tenant_id=tenant_id,
                    anchor_document_id=anchor_document_id,
                    turn=turn,
                    arm=label,
                    repeat=repeat,
                )
            )
        for turn in REGRESSION_CONTROLS:
            cells.append(
                await play_turn(
                    tenant_id=tenant_id,
                    anchor_document_id=anchor_document_id,
                    turn=turn,
                    arm=label,
                    repeat=repeat,
                )
            )
    return cells


def _control_query_regression(base: LiveCell, exp: LiveCell, *, scenario_id: str) -> bool:
    """True when the experiment control query regressed vs the same baseline repeat."""
    if base.searched_query.casefold() == exp.searched_query.casefold():
        return False
    if scenario_id == "control-clear-that":
        def resolves_alpha_hourly_fee(query: str) -> bool:
            folded = query.casefold()
            if "hour" not in folded and "fee" not in folded:
                return False
            return "product alpha" in folded or "mira calder" in folded

        if resolves_alpha_hourly_fee(base.searched_query) and resolves_alpha_hourly_fee(
            exp.searched_query
        ):
            return False
    return True


def compare_arms(baseline: list[LiveCell], experiment: list[LiveCell]) -> dict[str, Any]:
    by_key = {(c.scenario_id, c.repeat): c for c in baseline}
    invented = 0
    ambiguous_hits = 0
    ambiguity_total = 0
    regressions = 0
    regression_total = len(REGRESSION_CONTROLS) * REPEATS
    standalone_fail = 0
    standalone_total = 0

    turn_by_id = {t["id"]: t for t in AMBIGUITY_SET}

    for cell in experiment:
        if cell.scenario_id not in turn_by_id:
            continue
        ambiguity_total += 1
        if _ambiguous_flagged(cell.debug):
            ambiguous_hits += 1
        if _confident_invented(cell, turn_by_id[cell.scenario_id]):
            invented += 1

    for turn in REGRESSION_CONTROLS:
        for repeat in range(1, REPEATS + 1):
            base = by_key.get((turn["id"], repeat))
            exp = next(
                (
                    c
                    for c in experiment
                    if c.scenario_id == turn["id"] and c.repeat == repeat
                ),
                None,
            )
            if base is None or exp is None:
                continue
            if turn["id"].startswith("control-standalone"):
                standalone_total += 1
                probe = {
                    "expect_gate": "skip",
                    "user": turn["user"],
                    "effective_retrieval_query": exp.searched_query,
                    "resolution_spec": {"kind": "standalone", "forbid_added": ["alpha"]},
                }
                if standalone_false_resolution(probe):
                    standalone_fail += 1
            if _control_query_regression(base, exp, scenario_id=turn["id"]):
                regressions += 1

    ambiguity_rate = ambiguous_hits / ambiguity_total if ambiguity_total else 0.0
    return {
        "confident_invented_facts": invented,
        "regressions": regressions,
        "regression_total": regression_total,
        "standalone_false_resolution": standalone_fail,
        "standalone_total": standalone_total,
        "ambiguous_flag_rate": ambiguity_rate,
        "ambiguity_cells": ambiguity_total,
    }


def decide(metrics: dict[str, Any]) -> str:
    if metrics.get("live_error"):
        return "INCOMPLETE"
    if metrics["confident_invented_facts"] > 0:
        return "MORE EVIDENCE"
    if metrics["regressions"] > 0:
        return "REJECT"
    if metrics["standalone_false_resolution"] > 0:
        return "REJECT"
    if metrics["ambiguous_flag_rate"] < 0.8:
        return "MORE EVIDENCE"
    return "ADOPT"


async def run_live(
    *,
    tenant_id: str,
    manifest_path: Path,
    export_path: Path | None = None,
) -> tuple[str, dict[str, Any], list[LiveCell], list[LiveCell]]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    anchor = _anchor_document_id(manifest)
    try:
        baseline = await collect_arm(
            tenant_id=tenant_id,
            anchor_document_id=anchor,
            abstain=False,
            label="baseline",
        )
        experiment = await collect_arm(
            tenant_id=tenant_id,
            anchor_document_id=anchor,
            abstain=True,
            label="experiment",
        )
    except Exception as exc:  # noqa: BLE001 — surfaced in metrics for artifact
        metrics = {"live_error": str(exc)}
        return decide(metrics), metrics, [], []
    metrics = compare_arms(baseline, experiment)
    metrics["live_error"] = None
    if export_path is not None:
        payload = {
            "metrics": metrics,
            "decision": decide(metrics),
            "baseline": [cell.__dict__ for cell in baseline],
            "experiment": [cell.__dict__ for cell in experiment],
        }
        export_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return decide(metrics), metrics, baseline, experiment


def regression_ids_from_baseline_traces() -> list[str]:
    """Turn ids from baseline v2 raw_traces with correct offline resolution."""
    if not TRACES_PATH.is_file():
        return []
    data = json.loads(TRACES_PATH.read_text(encoding="utf-8"))
    ids: list[str] = []
    for scenario in data.get("scenarios") or []:
        for index, turn in enumerate(scenario.get("turns") or [], start=1):
            if score_resolution(turn) == "correct":
                ids.append(f"{scenario.get('id')}:{index}")
    return ids


async def _main_async(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--tenant-id", required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--export", type=Path)
    args = parser.parse_args(argv)
    if not args.live:
        parser.error("--live is required")
    decision, metrics, _, _ = await run_live(
        tenant_id=args.tenant_id,
        manifest_path=args.manifest,
        export_path=args.export,
    )
    print("decision:", decision)
    print(json.dumps(metrics, indent=2))
    return 0


def main() -> None:
    raise SystemExit(asyncio.run(_main_async()))


if __name__ == "__main__":
    main()