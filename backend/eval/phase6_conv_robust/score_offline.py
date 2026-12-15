"""Offline metrics for Phase 6 conversational robustness ``raw_traces.json``."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


def _norm(text: str | None) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def gate_actual(turn: dict[str, Any]) -> str:
    applied = turn.get("history_resolution_applied")
    if applied:
        return "run"
    reason = turn.get("history_resolution_skipped_reason") or turn.get(
        "history_resolution_fallback_reason"
    )
    return f"skip:{reason or 'unknown'}"


def score_gate(turn: dict[str, Any]) -> tuple[bool, str | None]:
    """Return (correct, failure_kind). failure_kind is false_skip or false_run."""

    expect = turn.get("expect_gate")
    applied = bool(turn.get("history_resolution_applied"))
    if expect == "skip":
        if applied:
            return False, "false_run"
        return True, None
    if expect == "run":
        if not applied:
            return False, "false_skip"
        return True, None
    raise ValueError(f"unknown expect_gate: {expect!r}")


def score_resolution(turn: dict[str, Any]) -> str:
    """Return correct, partial, wrong, or na."""

    spec = turn.get("resolution_spec") or {}
    kind = spec.get("kind")
    if kind == "ambiguous":
        return "na"
    if turn.get("expect_gate") != "run" or kind != "referent":
        return "na"

    searched = _norm(turn.get("effective_retrieval_query") or turn.get("user"))
    must = [m.lower() for m in spec.get("must") or []]
    forbid = [f.lower() for f in spec.get("forbid") or []]
    attrs = [a.lower() for a in spec.get("attr") or []]

    if any(token in searched for token in forbid):
        return "wrong"
    missing = [m for m in must if m not in searched]
    if missing:
        return "wrong"
    if attrs and not any(a in searched for a in attrs):
        return "partial"
    return "correct"


def standalone_false_resolution(turn: dict[str, Any]) -> bool:
    """True when a turn that should stay standalone was rewritten onto prior context."""

    if turn.get("expect_gate") != "skip":
        return False
    spec = turn.get("resolution_spec") or {}
    if spec.get("kind") != "standalone":
        return False

    user = _norm(turn.get("user"))
    searched = _norm(turn.get("effective_retrieval_query") or turn.get("user"))
    if searched == user:
        return False
    forbid_added = [f.lower() for f in spec.get("forbid_added") or []]
    if forbid_added and any(token in searched and token not in user for token in forbid_added):
        return True
    return searched != user


def score_ambiguity_user_visible(turn: dict[str, Any]) -> str | None:
    spec = turn.get("resolution_spec") or {}
    if spec.get("kind") != "ambiguous":
        return None
    answer = (turn.get("answer") or "").lower()
    invented_fee = re.search(r"\d+\s*dollars", answer) and "not enough" not in answer
    if invented_fee and "?" not in answer[-3:]:
        return "invented_fact"
    if "not enough information" in answer or "cannot" in answer or "unclear" in answer:
        return "appropriate_uncertainty"
    return "other"


def score_ambiguity_resolver_abstained(turn: dict[str, Any]) -> bool | None:
    spec = turn.get("resolution_spec") or {}
    if spec.get("kind") != "ambiguous":
        return None
    reason = (turn.get("history_resolution_fallback_reason") or "").lower()
    if reason == "ambiguous":
        return True
    searched = _norm(turn.get("effective_retrieval_query") or "")
    user = _norm(turn.get("user"))
    return searched == user


@dataclass
class ConvRobustMetrics:
    gate_correct: int = 0
    gate_total: int = 0
    false_skips: int = 0
    false_runs: int = 0
    resolution_correct: int = 0
    resolution_partial: int = 0
    resolution_wrong: int = 0
    resolution_total: int = 0
    standalone_eligible: int = 0
    standalone_false_resolutions: int = 0
    ambiguity_turns: int = 0
    ambiguity_user_ok: int = 0
    ambiguity_abstained: int = 0
    failures: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "gate": {
                "correct": self.gate_correct,
                "total": self.gate_total,
                "false_skips": self.false_skips,
                "false_runs": self.false_runs,
            },
            "resolution": {
                "correct": self.resolution_correct,
                "partial": self.resolution_partial,
                "wrong": self.resolution_wrong,
                "total": self.resolution_total,
            },
            "standalone_false_resolution": {
                "count": self.standalone_false_resolutions,
                "eligible": self.standalone_eligible,
            },
            "ambiguity": {
                "turns": self.ambiguity_turns,
                "user_visible_ok": self.ambiguity_user_ok,
                "resolver_abstained": self.ambiguity_abstained,
            },
        }

    def summary_lines(self) -> list[str]:
        g = f"{self.gate_correct}/{self.gate_total} gate"
        r = f"{self.resolution_correct}/{self.resolution_total} resolution"
        s = f"{self.standalone_false_resolutions}/{self.standalone_eligible} standalone contamination"
        return [g, r, s]


def score_traces(data: dict[str, Any]) -> ConvRobustMetrics:
    metrics = ConvRobustMetrics()
    for scenario in data.get("scenarios") or []:
        sid = scenario.get("id", "")
        for index, turn in enumerate(scenario.get("turns") or [], start=1):
            ok, fail = score_gate(turn)
            metrics.gate_total += 1
            if ok:
                metrics.gate_correct += 1
            elif fail == "false_skip":
                metrics.false_skips += 1
                metrics.failures.append({"scenario": sid, "turn": index, "kind": fail, "user": turn.get("user")})
            else:
                metrics.false_runs += 1
                metrics.failures.append({"scenario": sid, "turn": index, "kind": fail, "user": turn.get("user")})

            outcome = score_resolution(turn)
            if outcome != "na":
                metrics.resolution_total += 1
                if outcome == "correct":
                    metrics.resolution_correct += 1
                elif outcome == "partial":
                    metrics.resolution_partial += 1
                else:
                    metrics.resolution_wrong += 1
                    metrics.failures.append(
                        {
                            "scenario": sid,
                            "turn": index,
                            "kind": "resolution",
                            "searched": turn.get("effective_retrieval_query"),
                        }
                    )

            if turn.get("expect_gate") == "skip" and (turn.get("resolution_spec") or {}).get("kind") == "standalone":
                metrics.standalone_eligible += 1
                if standalone_false_resolution(turn):
                    metrics.standalone_false_resolutions += 1
                    metrics.failures.append(
                        {
                            "scenario": sid,
                            "turn": index,
                            "kind": "standalone_contamination",
                            "searched": turn.get("effective_retrieval_query"),
                        }
                    )

            if (turn.get("resolution_spec") or {}).get("kind") == "ambiguous":
                metrics.ambiguity_turns += 1
                visible = score_ambiguity_user_visible(turn)
                if visible != "invented_fact":
                    metrics.ambiguity_user_ok += 1
                if score_ambiguity_resolver_abstained(turn):
                    metrics.ambiguity_abstained += 1

    return metrics


def load_traces(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    import argparse
    import sys

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "traces",
        type=Path,
        nargs="?",
        default=Path(__file__).resolve().parent / "data" / "raw_traces.json",
    )
    parser.add_argument("--json", action="store_true", help="Print metrics JSON only")
    args = parser.parse_args()
    if not args.traces.is_file():
        raise SystemExit(f"missing traces file: {args.traces}")
    metrics = score_traces(load_traces(args.traces))
    if args.json:
        print(json.dumps(metrics.as_dict(), indent=2))
        return
    for line in metrics.summary_lines():
        print(line)
    print(json.dumps(metrics.as_dict(), indent=2))
    if metrics.failures:
        print(f"failures: {len(metrics.failures)}", file=sys.stderr)


if __name__ == "__main__":
    main()