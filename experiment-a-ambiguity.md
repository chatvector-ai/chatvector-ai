# Experiment A: Ambiguity Policy

- **Phase 6 Handle:** `P6-W4-A`
- **Issue:** #724
- **Category:** Wave 4 — Experiments and evaluation (Research / Decision Artifact)
- **Status:** Scaffolding (live 3-repeat comparison not run)

> **Notice:** This document is experiment scaffolding, not a completed decision artifact. Per the pre-registered requirements of #724, this issue does not authorize a production behavior change. A closing PR requires the live 3-repeat comparison against a same-commit baseline on the preserved corpus. Enabling the abstain path as a default, or asking clarification questions, requires a separate future issue after that comparison.

---

## 1. Executive Summary

When two products, policies, or services are already in the conversation, the current resolver can replace an underspecified pronoun with a salient string from the last answer. The Conversational Robustness audit recorded this once: `What is its hourly fee?` after both owners was searched as `What is Jonah Voss's hourly fee?` and answered with Product Beta's fee and no hedge.

This experiment implemented, on the experiment branch only and **off by default**, a resolver prompt/handling change: if more than one plausible referent exists, the model returns the token `AMBIGUOUS`, the original user question is searched unchanged, and `retrieval_debug.history_resolution_fallback_reason` is set to `ambiguous`. Clarification questions are not generated.

### Decision
**Not recorded.**

The issue method requires a 3-repeat comparison of the experiment branch to a same-commit baseline on the preserved corpus. That run was not done (#723 still OPEN; `raw_traces.json` missing; §5.2). Pre-registered **MORE EVIDENCE** is "the model still guesses with both owners in generation history," which was not observed.

Unit tests stub every ambiguity turn as `AMBIGUOUS`. They pin token handling (query unchanged, `fallback_reason=ambiguous`, no extra standalone calls) and do **not** measure adoption bars (1) or (4). Default-off `HISTORY_RESOLUTION_AMBIGUITY_ABSTAIN` does not change production retrieval. Do not close #724 from this branch.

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
- **Corpus.** The eight-file Phase 6 conversational corpus from the recovered audit runner (`product-alpha/beta/gamma`, `policy-harbor/keel`, `service-north/south`, `catalog-glossary`). `raw_traces.json` was not on disk; turn text and labels were taken from that runner and from `docs/evals/phase-6/conversational-robustness-audit.md`. Traces were not invented.
- **Scenario set.** The 4 audit ambiguity turns, plus 6 added turns (two owners, two policies, two services, varied wording), plus clear-antecedent resolution controls and standalone controls.
- **Regression set.** Turns marked correct in the audit writeup (resolution 26/33, standalone false-resolution 0/26). Historical 26/33 is not used as a single count in place of those turns.
- **Repeats.** Wave 4 requires 3 live repeats vs a same-commit baseline. Those repeats were **not executed** here.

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

**Not run.** Blockers:

1. Hard dependency P6-W4-00 (`#723`): preserved pack at `/Users/davismaloch/Projects/chatvector-audit-artifacts/phase6_conv/` is missing; `raw_traces.json` was not found. The issue forbids inventing those traces.
2. `phase6-rag-eval-api-1` is not running. The shared `chatvector-ai-api-1` has no LLM provider key in the container environment.
3. Wave 4 allows only one live-LLM sweep at a time; this worker did not take the shared eval tenant.

Without those repeats, confident-invented-fact rate, live `ambiguous` rate, and live regressions are unknown.

---

## 6. Verification Against Pre-Registered Adoption Criteria

All five bars must hold in **all 3 live repeats** against the same-commit baseline.

| # | Criterion | Required | Observed in this session | Pass / Fail |
| --- | --- | --- | --- | --- |
| 1 | Confident invented facts on the ambiguity set | **0** | Unmeasured (no live generation). Mocked abstain does not insert Jonah Voss / Alpha / other entities into the searched query. | **Unevaluated** |
| 2 | Regressions on turns marked correct in the preserved traces | **0** | Unmeasured live. Mocked clear-antecedent rewrite still applies. | **Unevaluated** |
| 3 | Standalone false-resolution on the preserved standalone set | stays **0** | Unmeasured live. Three named standalone controls skip the resolver with the flag on. | **Unevaluated** |
| 4 | Ambiguity-set turns carry `ambiguous` | **≥ 80%** | 100% of 10 turns **when the mock returns `AMBIGUOUS`**. Live model rate unknown. | **Unevaluated** |
| 5 | Added LLM calls on non-ambiguous turns | **0** | Pass in unit tests: standalone controls do not call the resolver; clear follow-ups still use the single existing gated call. Prompt change does not add a second call. | **Pass (unit)** |

Issue instruction: if the model still guesses with both owners in generation history, record **more evidence** and open the clarification-question product decision separately. That condition was **not observed**. Live generation with both owners still in the window was not measured, so this branch does not adopt, does not record MORE EVIDENCE, and does not open a clarification-question issue.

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
| `backend/.env.example`, `DEVELOPMENT.md`, `documentation/content/api-reference.md` | document the off-by-default flag |

No clarification-question flow. No change to gate regex. No production default change.
