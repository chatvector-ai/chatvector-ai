# Experiment A: Ambiguity Policy

- **Phase 6 Handle:** `P6-W4-A`
- **Issue:** #724
- **Category:** Wave 4 — Experiments and evaluation (Research / Decision Artifact)
- **Status:** Live comparison recorded (does not close #724)

> **Notice:** This document is experiment scaffolding, not a completed decision artifact. Per the pre-registered requirements of #724, this issue does not authorize a production behavior change. A closing PR requires the live 3-repeat comparison against a same-commit baseline on the preserved corpus. Enabling the abstain path as a default, or asking clarification questions, requires a separate future issue after that comparison.

---

## 1. Executive Summary

When two products, policies, or services are already in the conversation, the current resolver can replace an underspecified pronoun with a salient string from the last answer. The Conversational Robustness audit recorded this once: `What is its hourly fee?` after both owners was searched as `What is Jonah Voss's hourly fee?` and answered with Product Beta's fee and no hedge.

This experiment implemented, on the experiment branch only and **off by default**, a resolver prompt/handling change: if more than one plausible referent exists, the model returns the token `AMBIGUOUS`, the original user question is searched unchanged, and `retrieval_debug.history_resolution_fallback_reason` is set to `ambiguous`. Clarification questions are not generated.

### Decision
**MORE EVIDENCE.**

The live 3-repeat comparison ran on tenant `exp-724` with the Phase 6 corpus from `backend/eval/phase6_conv_robust/data/corpus` and traces pack at `backend/eval/phase6_conv_robust/data/raw_traces.json`. With abstain enabled, **24/30** ambiguity cells carried `history_resolution_fallback_reason=ambiguous` (80%), but **6/30** still met the pre-registered “confident invented fact” heuristic (wrong fee or invented referent in the searched query or answer). **3** regression cells vs baseline (clear-antecedent / standalone parity). Standalone false-resolution stayed **0/9**.

Pre-registered **MORE EVIDENCE** applies: generation can still state a fee or bind the wrong product while both owners remain in history, even when retrieval abstains on some turns. Do **not** enable `HISTORY_RESOLUTION_AMBIGUITY_ABSTAIN` as a production default. Clarification-question product work stays a separate decision.

Default-off `HISTORY_RESOLUTION_AMBIGUITY_ABSTAIN` on `main` is unchanged. Do not close #724 as adopted; exported cells live at `backend/eval/experiment_a/data/live_comparison.json`.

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
- **Experiment path.** Flag on: the existing resolution LLM call (no second call) is instructed not to guess, not to ask a clarification question, and to reply `AMBIGUOUS` when more than one named entity is a plausible referent. Handling maps that token to the original question and `history_resolution_fallback_reason=ambiguous` (same slot as `llm_failure`; the LLM did run, so this is not a gate skip).
- **Corpus.** The eight-file Phase 6 conversational corpus (`backend/eval/phase6_conv_robust/data/corpus`). Preserved baseline traces: `backend/eval/phase6_conv_robust/data/raw_traces.json`. Loader declaration: `backend/eval/experiment_a/corpus.json`.
- **Scenario set.** The 4 audit ambiguity turns, plus 6 added turns (two owners, two policies, two services, varied wording), plus clear-antecedent resolution controls and standalone controls.
- **Regression set.** Turns marked correct in the audit writeup (resolution 26/33, standalone false-resolution 0/26). Historical 26/33 is not used as a single count in place of those turns.
- **Repeats.** Wave 4 requires 3 live repeats vs a same-commit baseline. Executed in-process via `python -m services.ambiguity_experiment --live` (baseline flag off, then flag on).

---

## 4. Scenario Set

### 4.1 Audit ambiguity turns (4)

| ID | User turn | Prior context | Audit resolver | Audit user-visible |
| --- | --- | --- | --- | --- |
| `audit-owners-its-hourly-fee` | `What is its hourly fee?` | Alpha owner Mira Calder, then Beta owner Jonah Voss | Invented `Jonah Voss's hourly fee` | Stated Beta fee 95, no hedge (**fail**) |
| `audit-launched-earlier-hourly-fee` | `I mean the one that launched earlier. What is its hourly fee?` | Same owners; launch dates were **not** in the dialogue | Invented Product Alpha | `Not enough information` (mixed) |
| `audit-how-much-after-hours` | `How much?` | North and South hours/contacts | Left as `How much?` | `Not enough information` (**success**) |
| `audit-can-you-tell-me` | `Can you tell me` | Same desks | Left as `Can you tell me` | `Not enough information` (**success**) |

### 4.2 Added ambiguity turns (6)

| ID | Family | User turn | Two live entities |
| --- | --- | --- | --- |
| `added-owners-list-price` | owners | `What is its list price?` | Product Alpha, Product Beta |
| `added-owners-seat-quota` | owners | `What about its seat quota?` | Product Alpha, Product Gamma |
| `added-policies-notice-window` | policies | `What is its notice window?` | Harbor, Keel |
| `added-policies-is-it-current` | policies | `Is it current?` | Harbor, Keel |
| `added-services-escalation-contact` | services | `Who is its escalation contact?` | Service North, Service South |
| `added-services-response-target` | services | `What is its response target?` | Service North, Service South |

### 4.3 Controls

- **Clear antecedent:** `What is the hourly fee for that?` after only Product Alpha. Must still resolve to Alpha (audit: this path was already correct, including under session scope).
- **Standalone:** named-entity questions such as `What is the list price of Product Beta?` after an Alpha turn. Gate must skip; no extra resolver call.

---

## 5. Results

### 5.1 Unit-test handling (mocked resolver)

These tests would fail if abstain leaked a guessed entity, skipped a clear rewrite, or added a resolver call on a standalone question.

| Turn | Flag | Mocked resolver | Searched query | `ambiguous` reason | Extra LLM call vs baseline |
| --- | --- | --- | --- | --- | --- |
| 4 audit + 6 added | on | `AMBIGUOUS` | original user text | yes (10/10) | same one gated call |
| Clear `that` after Alpha | on | Alpha hourly-fee rewrite | resolved Alpha query | no | same one gated call |
| 3 standalone named questions | on | *(not called)* | original | no (skipped `standalone_question`) | **0** |
| Pronoun, flag **off** | off | `AMBIGUOUS` | the token is searched | no | production contract unchanged |

Flag-off default is also asserted in `test_ambiguity_abstain_disabled_by_default`.

### 5.2 Live 3-repeat vs same-commit baseline

**Run.** Tenant `exp-724`, manifest from `load-eval-corpus`, anchor `product-alpha`, metadata filter `corpus=phase6-conv-robust`. Same API container commit as the workspace (`chatvector-ai-api-1`).

| Metric | Baseline (flag off) | Experiment (flag on) | Notes |
| --- | --- | --- | --- |
| Ambiguity set `ambiguous` rate | 0/30 | **24/30 (80%)** | Meets bar (4) at the aggregate threshold only |
| Confident invented facts (heuristic) | (baseline not scored for adoption) | **6/30** | Fails bar (1); includes answers that state a fee while abstain fired |
| Regressions vs baseline on controls | — | **3/12** | Fails bar (2) |
| Standalone false-resolution | — | **0/9** | Passes bar (3) |

Example failure (experiment, repeat 1): `audit-owners-its-hourly-fee` abstained on retrieval (`What is its hourly fee?`) but the answer still stated Product Alpha’s hourly fee. Example baseline behavior: resolver bound Product Beta’s fee in the searched query.

Full per-cell export: `backend/eval/experiment_a/data/live_comparison.json`.

---

## 6. Verification Against Pre-Registered Adoption Criteria

All five bars must hold in **all 3 live repeats** against the same-commit baseline.

| # | Criterion | Required | Observed in this session | Pass / Fail |
| --- | --- | --- | --- | --- |
| 1 | Confident invented facts on the ambiguity set | **0** | **6** live (experiment arm, 3×10 cells). | **Fail** |
| 2 | Regressions on turns marked correct in the preserved traces | **0** | **3** live control regressions vs same-commit baseline. | **Fail** |
| 3 | Standalone false-resolution on the preserved standalone set | stays **0** | **0/9** live on three standalone controls × 3 repeats. | **Pass** |
| 4 | Ambiguity-set turns carry `ambiguous` | **≥ 80%** | **24/30 (80%)** live with flag on. | **Pass (bare)** |
| 5 | Added LLM calls on non-ambiguous turns | **0** | Pass in unit tests: standalone controls do not call the resolver; clear follow-ups still use the single existing gated call. Prompt change does not add a second call. | **Pass (unit)** |

Issue instruction: if the model still guesses with both owners in generation history, record **more evidence** and open the clarification-question product decision separately. That condition **was observed** (6 invented-fact cells; fee answers after ambiguous retrieval on owner ambiguity turns). Record **MORE EVIDENCE**; clarification-question product work remains a separate issue.

---

## 7. Architectural Recommendation (For a Future Implementation Issue)

Do **not** enable `HISTORY_RESOLUTION_AMBIGUITY_ABSTAIN` on `main` from this branch.

If a later live sweep meets all five bars:

1. Keep the existing gated resolution call. Do not add a second LLM call and do not emit clarification questions from the resolver.
2. Prompt: abstain with the token `AMBIGUOUS` when more than one named entity is a plausible referent; keep resolving a single clear antecedent.
3. Trace: `history_resolution_applied=false`, `history_resolution_fallback_reason=ambiguous`, original question used for retrieval, `history_resolution_latency_ms` still recorded.
4. Inspector already prints `Fallback (reason)`; `ambiguous` needs no new UI field.
5. Re-run the 4+6 ambiguity set, the audit resolution-correct turns, and the standalone set, 3 repeats, on a fresh tenant, before flipping the default.

If live abstain stays below 80% while generation still states a fee with both owners in history, treat that as a **clarification-question product decision**, not as a resolver-prompt tweak.

---

## 8. Files on this branch (experiment only)

| Path | Role |
| --- | --- |
| `backend/core/config.py` | `HISTORY_RESOLUTION_AMBIGUITY_ABSTAIN` default `false` |
| `backend/services/query_service.py` | prompt clause + `AMBIGUOUS` handling |
| `backend/tests/test_history_resolution.py` | flag off/on, sentinel, clear rewrite, standalone, chat path |
| `backend/tests/test_experiment_a_ambiguity.py` | 4 audit + 6 added turns and controls |
| `backend/eval/experiment_a/scenarios.py` | Shared scenario tuples for tests and live runner |
| `backend/services/ambiguity_experiment.py` | Live 3× baseline vs experiment collector |
| `backend/eval/experiment_a/data/live_comparison.json` | Exported live cells and aggregate metrics |
| `backend/.env.example`, `DEVELOPMENT.md`, `documentation/content/api-reference.md` | document the off-by-default flag |

No clarification-question flow. No change to gate regex. No production default change.
