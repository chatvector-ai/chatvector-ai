"""Verify offline scorer reproduces the committed baseline v2 metrics."""

from __future__ import annotations

import json
from pathlib import Path

from eval.phase6_conv_robust.score_offline import score_traces

_BASE = Path(__file__).resolve().parents[1] / "eval" / "phase6_conv_robust" / "data"
_TRACES = _BASE / "raw_traces.json"
_BASELINE = _BASE / "baseline.json"


def test_baseline_v2_offline_scorer_matches_recorded_metrics():
    if not _TRACES.is_file() or not _BASELINE.is_file():
        return
    expected = json.loads(_BASELINE.read_text(encoding="utf-8"))["metrics"]
    actual = score_traces(json.loads(_TRACES.read_text(encoding="utf-8"))).as_dict()
    assert actual["gate"] == expected["gate"]
    assert actual["resolution"] == expected["resolution"]
    assert actual["standalone_false_resolution"] == expected["standalone_false_resolution"]