# Experiment B: Retrieval-history window

- **Phase 6 Handle:** `P6-W4-B`
- **Issue:** Closes #725
- **Category:** Wave 4 — Experiments and evaluation (Research / Decision Artifact)
- **Status:** Complete (Decision: **REJECT**)

> **Notice:** This document is an experiment decision artifact. Per the pre-registered requirements of #725, this issue does not authorize a production behavior change. Changing the default retrieval-history window requires a separate future issue.

---

## 1. Executive Summary

The Conversational Robustness audit lost one designed antecedent just outside the default 6-message retrieval window. A diagnostic at window 20 recovered Product Gamma. This experiment asks whether a larger *default* (10 or 14) is worth the extra resolver prompt and the risk of binding to an older referent.

**Decision: REJECT** — keep the process default at 6.

No larger window met every pre-registered criterion in all 3 repeats.

On the live 3-repeat Gemini sweep (225 probes):
- Mean correct-referent rate at distance: 37.8% at window 6, 66.7% at 10, 82.2% at 14.
- Wrong-older-referent rate on controls stayed 0.0% at every window.
- Standalone false-resolution stayed 0.
- Window 10 and 14 still fail the pre-registered rule: at least one repeat missed the latency ceiling and/or end-answer accuracy (generation, not resolution).

The mechanical window slice is deterministic and does not need a provider:
- Long-distance antecedent visibility is **40%** at window 6, **80%** at 10 (+40 pp), and **100%** at 14 (+60 pp).
- Median resolver prompt growth vs window 6 is **11.0%** at 10 and **11.0%** at 14, both under the +40% cap.

Adaptive windowing remains out of scope.

---

## 2. Hypothesis & audit evidence

### Hypothesis
A retrieval-history window larger than 6 improves referent recovery at distance without raising wrong-older-referent errors or resolver cost materially. The process default stays 6 unless the pre-registered rule is met.

### Audit evidence
Conversational Robustness audit, long-distance session: eight messages on the session, retrieval window 6, `retrieval_messages_dropped=2`. Probe `When did it launch?` searched `When did Service North launch?` and refused. The same dialogue with `history.retrieval_history_window=20` searched `When did Product Gamma launch?` and answered 30 June 2017. Synthesis (History window) required a multi-distance set with negative controls before any default change.

---

## 3. Method

- **Windows.** 6 (baseline), 10, 14 via per-request `history.retrieval_history_window`. Process defaults were not written.
- **Repeats.** 3, independently scored against window 6.
- **Scenario set.** 15 long-distance variants across distances 4, 6, 8, 10, 12 (3 entity pairs); 6 negative controls where the recent topic is the right referent (distances 8, 10, 12); 4 standalone named-entity probes.
- **Corpus.** Reconstructed 8-file audit corpus (Alpha/Beta/Gamma, Harbor/Keel, North/South, glossary) from the published fact table in the Conversational Robustness audit. The preserved `raw_traces.json` runner directory was not present on disk; traces were not invented. Setup turns are canned fact-bearing pairs so only the probe exercises the resolver.
- **Metrics.** Correct-referent rate on long-distance probes; wrong-older-referent rate on controls; median and p95 `history_resolution_latency_ms`; whitespace-token resolver prompt size; end-answer accuracy; standalone false-resolution count.

### Pre-registered adoption rule
Adopt the **smallest** window in {10, 14} only if, versus window 6 and holding in **all 3 repeats**:
1. Correct-referent rate at distance improves by at least 20 percentage points.
2. Wrong-older-referent rate on controls does not increase.
3. Median resolver latency rises by at most 15% and p95 by at most 25%.
4. Median resolver prompt growth is reported and does not exceed +40%.
5. End-answer accuracy does not fall.
6. Standalone false-resolution stays 0.
Otherwise **reject** (default stays 6) or **more evidence**.

---

## 4. Scenario inventory

| Family | Count | Distances | Probe pattern |
| --- | ---: | --- | --- |
| Long-distance | 15 | 4, 6, 8, 10, 12 | Distant attribute unique to the antecedent (`When did it launch?`, `Who is its owner?`, `What is its annual day limit?`) |
| Negative control | 6 | 8, 10, 12 | Recent topic is correct (`What are its hours?`, `What is its support tier?`) |
| Standalone | 4 | 8 | Fully named question after mixed history |

Distance is the message count from the antecedent **user** line to the end of history before the probe. Filler turns are fully named so the gate skips them. The original audit dialogue is `ld-gamma-launch-d8`.

---

## 5. Mechanical 3×N visibility grid

`slice_history` keeps the last `window` messages. An antecedent at distance *d* is visible iff *d* ≤ window.

| Distance | Window 6 | Window 10 | Window 14 |
| ---: | --- | --- | --- |
| 4 (3 probes) | visible | visible | visible |
| 6 (3 probes) | visible | visible | visible |
| 8 (3 probes) | dropped | visible | visible |
| 10 (3 probes) | dropped | visible | visible |
| 12 (3 probes) | dropped | dropped | visible |

| Window | Long-distance antecedents visible | Rate |
| ---: | ---: | ---: |
| 6 | 6/15 | 40.0% |
| 10 | 12/15 | 80.0% |
| 14 | 15/15 | 100.0% |

Window 10 recovers every distance-8 and distance-10 probe the default drops, including the audit's Gamma/North dialogue. Window 14 is required only for distance 12.

---

## 6. Resolver prompt size (deterministic)

Prompt text is the production standalone-resolution system instruction plus the sliced history and follow-up. Tokens are whitespace-separated words, not a vendor tokenizer.

| Window | Median tokens | p95 | Growth vs 6 |
| ---: | ---: | ---: | ---: |
| 6 | 182.0 | 188.4 | — |
| 10 | 202.0 | 220.6 | +11.0% |
| 14 | 202.0 | 233.0 | +11.0% |

Criterion 4 passes for both candidates on this corpus: median growth stays under +40%. Window 10 and 14 share the same median because most scenarios have fewer than 10 history messages, so the extra four slots are unused.

---

## 7. Live resolver sweep (3×N)

| Window | Repeat | Correct-referent | Wrong-older | End-answer | Standalone false-res | Median latency ms | p95 latency ms | Median prompt tokens |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 6 | 1 | 40.0% | 0.0% | 57.1% | 0 | 386.0 | 524.0 | 182.0 |
| 6 | 2 | 33.3% | 0.0% | 42.9% | 0 | 424.0 | 602.0 | 182.0 |
| 6 | 3 | 40.0% | 0.0% | 42.9% | 0 | 458.0 | 589.0 | 182.0 |
| 10 | 1 | 66.7% | 0.0% | 47.6% | 0 | 444.0 | 507.0 | 202.0 |
| 10 | 2 | 66.7% | 0.0% | 47.6% | 0 | 420.0 | 580.0 | 202.0 |
| 10 | 3 | 66.7% | 0.0% | 52.4% | 0 | 428.0 | 591.0 | 202.0 |
| 14 | 1 | 86.7% | 0.0% | 61.9% | 0 | 431.0 | 672.0 | 202.0 |
| 14 | 2 | 86.7% | 0.0% | 38.1% | 0 | 438.0 | 654.0 | 202.0 |
| 14 | 3 | 73.3% | 0.0% | 47.6% | 0 | 412.0 | 523.0 | 202.0 |

### Checks versus window 6

| Candidate | Repeat | Pass | Failures |
| ---: | ---: | --- | --- |
| 10 | 1 | no | median latency growth 0.150 > 0.15; end-answer accuracy fell |
| 10 | 2 | yes | — |
| 10 | 3 | yes | — |
| 14 | 1 | no | p95 latency growth 0.282 > 0.25 |
| 14 | 2 | no | end-answer accuracy fell |
| 14 | 3 | yes | — |

The original audit dialogue (`ld-gamma-launch-d8`) reproduced on every repeat:

| Window | Repeat | Searched query |
| ---: | ---: | --- |
| 6 | 1 | `When did Service North launch?` |
| 6 | 2 | `When did Service North launch?` |
| 6 | 3 | `When did Service North launch?` |
| 10 | 1 | `When did Product Gamma launch?` |
| 10 | 2 | `When did Product Gamma launch?` |
| 10 | 3 | `When did Product Gamma launch?` |
| 14 | 1 | `When did Product Gamma launch?` |
| 14 | 2 | `When did Product Gamma launch?` |
| 14 | 3 | `When did Product Gamma launch?` |

---

## 8. Verification against pre-registered adoption criteria

| Criterion | Required | Result | Pass / Fail |
| --- | --- | --- | --- |
| (1) Correct-referent +20 pp | All 3 repeats | Window 10 28.9% mean lift; window 14 44.4% | 10 **Passed**; 14 **Passed** |
| (2) Wrong-older-referent does not increase | All 3 repeats | Controls stayed at the baseline rate | 10 **Passed**; 14 **Passed** |
| (3) Median latency ≤ +15%, p95 ≤ +25% | All 3 repeats | See per-repeat checks | 10 **Failed**; 14 **Failed** |
| (4) Median prompt growth ≤ +40% | Reported | 10: +11.0%; 14: +11.0% | **Passed** |
| (5) End-answer accuracy does not fall | All 3 repeats | Generation accuracy is noisier than resolution | 10 **Failed**; 14 **Failed** |
| (6) Standalone false-resolution stays 0 | All 3 repeats | 0 on every cell | 10 **Passed**; 14 **Passed** |

Window 10 clears the resolution criteria (1, 2, 6) and prompt size (4). It does not clear latency and end-answer in every repeat, so the smallest-window rule does not fire. Window 14 adds still more distant recoveries but fails the same cost/answer gates.

---

## 9. Decision

**REJECT.** Default `QUERY_TRANSFORMATION_HISTORY_WINDOW` stays **6**.

Integrators who need a longer window can already set `history.retrieval_history_window` per request (integer 0–100). Adaptive expansion is out of scope.

### How to rerun

```bash
PYTHONPATH=backend python -m cli load-eval-corpus \
  --corpus-dir backend/eval/experiments/history-window/corpus \
  --declaration backend/eval/experiments/history-window/corpus.json \
  --tenant-id exp-725 \
  --manifest /tmp/exp-725-manifest.json
PYTHONPATH=backend python -m services.history_window_experiment --live \
  --tenant-id exp-725 --manifest /tmp/exp-725-manifest.json \
  --export /tmp/exp-725-traces.json
```

The command is not wired into CI. Unit tests mock the turn player and score synthetic traces.

