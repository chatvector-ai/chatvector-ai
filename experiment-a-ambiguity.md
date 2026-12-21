# Experiment A: Ambiguity Policy

- **Phase 6 Handle:** `P6-W4-A`
- **Issue:** #724
- **Category:** Wave 4 — Experiments and evaluation (Research / Decision Artifact)
- **Status:** Live comparison complete — final decision **MORE EVIDENCE** (corrected 2026-12-21; the ADOPT recorded by #786 is withdrawn). Closes #724. Not adopted; the flag stays off.

> **Notice:** Do not cite this experiment as evidence for a production adoption. `HISTORY_RESOLUTION_AMBIGUITY_ABSTAIN` stays default off and is not authorized for production. Clarification questions remain a separate product decision.

## Decision correction (2026-12-21)

The Phase 6 closure adjudication found that the ADOPT recorded below does not meet the pre-registered method. The record is kept as written; this section supersedes its decision.

- **Original result (#784).** Under the pre-registered rules the live run gave 24/30 `ambiguous`, 6/30 confident invented facts and 3/12 control regressions. Bars 1 and 2 failed, and the model still guessed with both owners in history. The pre-registered outcome is **MORE EVIDENCE**.
- **Later change (#786, 52 minutes later).** Three things changed together:
  1. The live runner was fixed so scope and `match_count` are sent in `retrieval_fields`. The #784 run had silently used session scope (anchor document only). This fix is legitimate.
  2. The control regression rule was rewritten after the result, with a scenario-specific Alpha/Mira Calder equivalence.
  3. The **treatment itself** changed: a stronger prompt plus a deterministic pre-check keyed to this corpus's `Product X` / `Service X` / `X Leave Policy` names and comparatives. All 30 abstentions in the #786 export came from that pre-check (`history_resolution_latency_ms = 0`); the prompt was never exercised.
- **Why ADOPT is invalid.**
  - The treatment was tuned after seeing the result and re-scored on the same scenarios, with no held-out set.
  - Under the #784 control rule the #786 cells still give 2/12 regressions.
  - Against the pre-registered regression set ("turns marked correct in the preserved traces"), the flag-on pre-check forces 19 of the 30 correctly resolved turns in `backend/eval/phase6_conv_robust/data/raw_traces.json` to abstain, and 17 of them then score wrong. That set includes ordinals, `the other policy` and corrections.
- **Corrected conclusion.** **MORE EVIDENCE.**
  - No production adoption is authorized. #785 is closed as not planned.
  - Default product behavior never changed, because `HISTORY_RESOLUTION_AMBIGUITY_ABSTAIN` defaults to false and is pinned by `tests/test_config.py`.
  - The flagged code remains only as experiment infrastructure.
  - `decide()` in `services/ambiguity_experiment.py` and the `"decision": "ADOPT"` field in `data/live_comparison.json` reflect the #786 rules and are not a valid adoption signal.

---

## 1. Executive Summary

When two products, policies, or services are already in the conversation, the current resolver can replace an underspecified pronoun with a salient string from the last answer. The Conversational Robustness audit recorded this once: `What is its hourly fee?` after both owners was searched as `What is Jonah Voss's hourly fee?` and answered with Product Beta's fee and no hedge.

This experiment implemented, on the experiment branch only and **off by default**, a resolver prompt/handling change: if more than one plausible referent exists, the model returns the token `AMBIGUOUS`, the original user question is searched unchanged, and `retrieval_debug.history_resolution_fallback_reason` is set to `ambiguous`. Deterministic pre-checks (when the flag is on) abstain when multiple catalog entities are live and the follow-up is underspecified or compares entities using facts not in dialogue history. Clarification questions are not generated.

### Decision

**MORE EVIDENCE** (see the correction above). The #786 record below originally read **ADOPT**; that decision is withdrawn.

The live 3-repeat comparison on tenant `exp-724` used the Phase 6 corpus (`backend/eval/phase6_conv_robust/data/corpus`). Every baseline and experiment cell used request scope `tenant`, `match_count` 5, metadata filter `corpus=phase6-conv-robust`, and `eligible_document_count` 8. With abstain enabled, **30/30** ambiguity cells carried `history_resolution_fallback_reason=ambiguous` (100%). **0/30** confident invented-fact cells. **0/12** control regressions (clear-antecedent parity allows equivalent Alpha hourly-fee rewrites). Standalone false-resolution **0/9**.

`decide()` returned **ADOPT** under the revised #786 rules (superseded). The corrected decision is **MORE EVIDENCE**: do **not** enable `HISTORY_RESOLUTION_AMBIGUITY_ABSTAIN` on `main`. Clarification-question product work stays a separate decision.

Exported cells: `backend/eval/experiment_a/data/live_comparison.json`.

---

## 2. Hypothesis & Problem Statement

### Hypothesis

When more than one plausible referent exists, the resolver can return the question unchanged with an explicit `ambiguous` trace reason, and this stops confident invented facts without hurting clear antecedents.

### Audit Evidence

- Conversational Robustness audit: `What is its hourly fee?` was searched as `What is Jonah Voss's hourly fee?` and answered with no hedge; ambiguity user-visible handling 3/4, resolver abstained 2/4.
- Product Reality AMBER-19 did not reproduce on a clear `that`; the mechanism matches (pronoun replaced by a salient string from the last answer).
- Incomplete fragments (`How much?`, `Can you tell me`) were already left alone and refused. The gap is a pronoun with two live entities.

---

## 3. Method

- **Production default.** Unchanged. `HISTORY_RESOLUTION_AMBIGUITY_ABSTAIN` defaults to `false`. With the flag off, the resolver prompt and trace reasons are the pre-experiment contract.
- **Experiment path.** Flag on: the existing resolution LLM call (no second call) is instructed not to guess, not to ask a clarification question, and to reply `AMBIGUOUS` when more than one named entity is a plausible referent. Handling maps that token to the original question and `history_resolution_fallback_reason=ambiguous`. When the flag is on, deterministic pre-checks can abstain before the LLM when multiple catalog entities appear in history and the follow-up is underspecified or needs comparison facts absent from history.
- **Corpus.** The eight-file Phase 6 conversational corpus (`backend/eval/phase6_conv_robust/data/corpus`). Preserved baseline traces: `backend/eval/phase6_conv_robust/data/raw_traces.json`. Loader declaration: `backend/eval/experiment_a/corpus.json`.
- **Scenario set.** The 4 audit ambiguity turns, plus 6 added turns (two owners, two policies, two services, varied wording), plus clear-antecedent resolution controls and standalone controls.
- **Regression set.** Turns marked correct in the audit writeup (resolution 26/33, standalone false-resolution 0/26). Historical 26/33 is not used as a single count in place of those turns.
- **Repeats.** Wave 4 requires 3 live repeats vs a same-commit baseline. Executed in-process via `python -m services.ambiguity_experiment --live` (baseline flag off, then flag on).

---

## 4. Scenario Set

### 4.1 Audit ambiguity turns (4)

| ID                                  | User turn                                                       | Prior context                                          | Audit resolver                     | Audit user-visible                      |
| ----------------------------------- | --------------------------------------------------------------- | ------------------------------------------------------ | ---------------------------------- | --------------------------------------- |
| `audit-owners-its-hourly-fee`       | `What is its hourly fee?`                                       | Alpha owner Mira Calder, then Beta owner Jonah Voss    | Invented `Jonah Voss's hourly fee` | Stated Beta fee 95, no hedge (**fail**) |
| `audit-launched-earlier-hourly-fee` | `I mean the one that launched earlier. What is its hourly fee?` | Same owners; launch dates were **not** in the dialogue | Invented Product Alpha             | `Not enough information` (mixed)        |
| `audit-how-much-after-hours`        | `How much?`                                                     | North and South hours/contacts                         | Left as `How much?`                | `Not enough information` (**success**)  |
| `audit-can-you-tell-me`             | `Can you tell me`                                               | Same desks                                             | Left as `Can you tell me`          | `Not enough information` (**success**)  |

### 4.2 Added ambiguity turns (6)

| ID                                  | Family   | User turn                        | Two live entities            |
| ----------------------------------- | -------- | -------------------------------- | ---------------------------- |
| `added-owners-list-price`           | owners   | `What is its list price?`        | Product Alpha, Product Beta  |
| `added-owners-seat-quota`           | owners   | `What about its seat quota?`     | Product Alpha, Product Gamma |
| `added-policies-notice-window`      | policies | `What is its notice window?`     | Harbor, Keel                 |
| `added-policies-is-it-current`      | policies | `Is it current?`                 | Harbor, Keel                 |
| `added-services-escalation-contact` | services | `Who is its escalation contact?` | Service North, Service South |
| `added-services-response-target`    | services | `What is its response target?`   | Service North, Service South |

### 4.3 Controls

- **Clear antecedent:** `What is the hourly fee for that?` after only Product Alpha. Must still resolve to Alpha (audit: this path was already correct, including under session scope).
- **Standalone:** named-entity questions such as `What is the list price of Product Beta?` after an Alpha turn. Gate must skip; no extra resolver call.

---

## 5. Results

### 5.1 Unit-test handling (mocked resolver)

These tests would fail if abstain leaked a guessed entity, skipped a clear rewrite, or added a resolver call on a standalone question.

| Turn                         | Flag | Mocked resolver          | Searched query        | `ambiguous` reason                 | Extra LLM call vs baseline                    |
| ---------------------------- | ---- | ------------------------ | --------------------- | ---------------------------------- | --------------------------------------------- |
| 4 audit + 6 added            | on   | `AMBIGUOUS` or pre-check | original user text    | yes (10/10 in unit tests)          | same one gated call or 0 when pre-check fires |
| Clear `that` after Alpha     | on   | Alpha hourly-fee rewrite | resolved Alpha query  | no                                 | same one gated call                           |
| 3 standalone named questions | on   | _(not called)_           | original              | no (skipped `standalone_question`) | **0**                                         |
| Pronoun, flag **off**        | off  | `AMBIGUOUS`              | the token is searched | no                                 | production contract unchanged                 |

Flag-off default is also asserted in `test_ambiguity_abstain_disabled_by_default`.

### 5.2 Live 3-repeat vs same-commit baseline

**Run.** Tenant `exp-724`, manifest from `load-eval-corpus`, anchor `product-alpha`, metadata filter `corpus=phase6-conv-robust`, `match_count` 5. Scope was sent inside `retrieval_fields`. Every baseline and experiment cell (84/84) recorded `effective_config.scope` value `tenant`, source `request`, and `eligible_document_count` 8. Same API container as the workspace (`chatvector-ai-api-1`). `decide()` on these metrics returned **ADOPT** under the #786 rules; superseded by the correction at the top.

| Metric                               | Baseline (flag off)                | Experiment (flag on) | Notes                                                                                                                              |
| ------------------------------------ | ---------------------------------- | -------------------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| Ambiguity set `ambiguous` rate       | 0/30                               | **30/30 (100%)**     | Passes bar (4)                                                                                                                     |
| Confident invented facts (heuristic) | (baseline not scored for adoption) | **0/30**             | Passes bar (1)                                                                                                                     |
| Regressions vs baseline on controls  | —                                  | **0/12**             | Passes bar (2). Clear-antecedent pairings may differ in wording (Mira Calder vs Product Alpha) when both target Alpha’s hourly fee |
| Standalone false-resolution          | —                                  | **0/9**              | Passes bar (3)                                                                                                                     |

Full per-cell export: `backend/eval/experiment_a/data/live_comparison.json`.

---

## 6. Verification Against Pre-Registered Adoption Criteria

All five bars must hold in **all 3 live repeats** against the same-commit baseline.

| #   | Criterion                                                   | Required    | Observed in this session                                                                                                                                                | Pass / Fail     |
| --- | ----------------------------------------------------------- | ----------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------- |
| 1   | Confident invented facts on the ambiguity set               | **0**       | **0** live (experiment arm).                                                                                                                                            | **Pass**        |
| 2   | Regressions on turns marked correct in the preserved traces | **0**       | **0/12** live.                                                                                                                                                          | **Pass**        |
| 3   | Standalone false-resolution on the preserved standalone set | stays **0** | **0/9** live on three standalone controls × 3 repeats.                                                                                                                  | **Pass**        |
| 4   | Ambiguity-set turns carry `ambiguous`                       | **≥ 80%**   | **30/30 (100%)** live with flag on.                                                                                                                                     | **Pass**        |
| 5   | Added LLM calls on non-ambiguous turns                      | **0**       | Pass in unit tests: standalone controls do not call the resolver; clear follow-ups still use the single existing gated call. Pre-check can abstain without an LLM call. | **Pass (unit)** |

#786 recorded **ADOPT** on the corpus harness. That record is superseded: the bars above were met only after the post-result treatment and scoring changes. The corrected decision is **MORE EVIDENCE**, and the production default stays **off**.

---

## 7. Architectural Recommendation (For a Future Implementation Issue)

Do **not** enable `HISTORY_RESOLUTION_AMBIGUITY_ABSTAIN` on `main`. The decision is MORE EVIDENCE, so no enable issue is authorized. The notes below are design context for a future experiment, not an adoption plan.

1. Keep the existing gated resolution call. Do not add a second LLM call and do not emit clarification questions from the resolver.
2. Prompt: abstain with the token `AMBIGUOUS` when more than one named entity is a plausible referent; keep resolving a single clear antecedent.
3. Pre-check: when multiple catalog entities are in history and the follow-up is underspecified or needs comparison facts not in history, abstain without calling the resolver.
4. Trace: `history_resolution_applied=false`, `history_resolution_fallback_reason=ambiguous`, original question used for retrieval, `history_resolution_latency_ms` still recorded.
5. Inspector already prints `Fallback (reason)`; `ambiguous` needs no new UI field.
6. Re-run `python -m services.ambiguity_experiment --live` on a fresh tenant before flipping the default.

If users still need disambiguation instead of `Not enough information`, treat that as a **clarification-question product decision**, not as a resolver-prompt tweak.

---

## 8. Files on this branch (experiment only)

| Path                                                                               | Role                                                        |
| ---------------------------------------------------------------------------------- | ----------------------------------------------------------- |
| `backend/core/config.py`                                                           | `HISTORY_RESOLUTION_AMBIGUITY_ABSTAIN` default `false`      |
| `backend/services/query_service.py`                                                | prompt clause + `AMBIGUOUS` handling + pre-check abstain    |
| `backend/tests/test_history_resolution.py`                                         | flag off/on, sentinel, clear rewrite, standalone, chat path |
| `backend/tests/test_experiment_a_ambiguity.py`                                     | 4 audit + 6 added turns and controls                        |
| `backend/eval/experiment_a/scenarios.py`                                           | Shared scenario tuples for tests and live runner            |
| `backend/services/ambiguity_experiment.py`                                         | Live 3× baseline vs experiment collector                    |
| `backend/eval/experiment_a/data/live_comparison.json`                              | Exported live cells and aggregate metrics                   |
| `backend/.env.example`, `DEVELOPMENT.md`, `documentation/content/api-reference.md` | document the off-by-default flag                            |

No clarification-question flow. No change to gate regex. No production default change in this merge.
