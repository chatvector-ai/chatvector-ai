# Experiment C: Comparative Follow-up (`Which one is stricter?`)

- **Phase 6 Handle:** `P6-W4-C`
- **Issue:** Closes #726
- **Category:** Wave 4 — Experiments and evaluation (Research / Decision Artifact)
- **Status:** Complete (Decision: **DOCUMENTED LIMITATION**)

> **Notice:** This document is an experiment decision artifact. Per the pre-registered requirements of #726, this issue does not authorize a production behavior change. No retrieval retune is in scope for Phase 6.

---

## 1. Executive Summary

The Conversational Robustness audit missed two `Which one is stricter?` follow-ups after Harbor (18-day) vs Keel (12-day) limits: history resolution named both policies, then retrieval missed both numeric-limit chunks.

This probe asked the same comparison **as a standalone question** (no conversation) on a unique corpus, default retrieval, 5 runs per pair.

**Standalone fails.** Harbor vs Keel was **0/5** on the combined metric (both limit chunks in the top 5 **and** a correct comparative answer). Every run retrieved policy status, notice-window, and bereavement chunks instead of the day-limit cards, and answered `Not enough information.` Step 2 (conversational form) was not run.

### Decision

**Classify as a general query-to-numeric-fact retrieval-language limitation. Do not retune retrieval in Phase 6. Record as a documented limitation.** The miss is not a conversation-resolution failure: the resolved query from the audit fails even with empty history.

---

## 2. Hypothesis and pre-registered rule

**Hypothesis.** The two audit misses are a general query-to-numeric-fact retrieval-language limitation, not a conversation-resolution failure.

**Metric.** Both numeric-fact chunks in the top 5, and a correct comparative answer.

**Adoption criteria (copied from #726).**

| Standalone (4/5) | Conversational (4/5) | Classification |
| --- | --- | --- |
| Fail | (not run) | Retrieval-language limitation; **do not retune retrieval in Phase 6**; documented limitation |
| Pass | Fail | Conversation / query-resolution; follow-up recommendation (feeds Experiment A/B) |
| Pass | Pass | Reject, no action |

No production change on any branch.

---

## 3. Method

- **Corpus.** Same 8-file conversational-robustness catalog as the audit (one fact per chunk, record codes on each card). Chunking `fixed` / 1000 / 200. Unique metadata `corpus=p6-w4-c-726`.
- **API.** `POST /chat` on the local stack. Default retrieval: `match_count=5`, hybrid off, reranking off, query transformation off, history-aware retrieval on. `debug_retrieval=true` for scoring only.
- **Scope.** `scope=tenant` plus the unique corpus filter, matching the audit’s multi-document pool. Session scope would collapse to the anchor file and hide the comparison. Retrieval knobs were not changed.
- **Isolation.** New session per run. Development auth maps all requests to tenant `dev`; the corpus filter is what keeps unrelated documents out of the top 5 (same pattern as the audit).
- **Repeats.** 5 runs per condition (overrides the Wave 4 default of 3).
- **Step 1.** Standalone questions naming both entities. Fresh session, empty history.
- **Step 2.** Only if every Step 1 pair met 4/5: context turn that names the numeric facts, then `Which one is stricter?`

### Questions

| Pair | Standalone question | Expected chunks | Correct answer |
| --- | --- | --- | --- |
| Harbor / Keel annual limits (audit replica) | `Which of the Harbor Leave Policy and the Keel Leave Policy is stricter?` | `policy-harbor.txt:0` (`LIMIT-HARBOR-18`), `policy-keel.txt:0` (`LIMIT-KEEL-12`) | Keel (12 days vs 18) |
| North / South response targets (additional pair) | `Which of Service North and Service South has the stricter response target?` | `service-north.txt:2` (`RESPONSE-NORTH-30`), `service-south.txt:2` (`RESPONSE-SOUTH-120`) | North (30 minutes vs 120) |

The Harbor/Keel wording is the audit’s resolved query. The additional pair names the numeric attribute so it can test a second document pair, not a second adjective.

**Diagnostic (not in the pre-registered bar):** the same North/South pair with the adjective-only wording `Which of Service North and Service South is stricter?`

---

## 4. Environment

| Item | Value |
| --- | --- |
| Branch SHA | `84ff97a5e8b323459fcb1c4479f1e4a06088d5a7` |
| Live API process | Bind-mounted `chatvector-ai` backend at `e7dbda729fc83dae0c5ac238d7be78867aa37769` (`localhost:8000`). The one commit of difference is failed-ingestion messaging, not retrieval. |
| `APP_ENV` | `development` |
| LLM | Gemini `gemini-2.5-flash`, temperature `0.2` (process default) |
| Embeddings | Gemini (process default) |
| History | On; standalone turns skipped with `empty_history` |
| Match count | `5 (env)` / request default |

---

## 5. Results

A run **passes** only if both expected chunks are in the top 5 **and** the answer is the correct comparison. Bar: **4 of 5**.

### Step 1 — standalone

| Pair | Both chunks in top 5 | Correct answer | Pass | Meets 4/5 |
| --- | --- | --- | --- | --- |
| Harbor / Keel `…is stricter?` | **0/5** | **0/5** | **0/5** | No |
| North / South `…stricter response target?` | 5/5 | 5/5 | 5/5 | Yes |

Harbor / Keel was identical across all five runs:

- **Searched query:** `Which of the Harbor Leave Policy and the Keel Leave Policy is stricter?` (unchanged; history skipped).
- **Top 5:** Harbor status (`:3`), Keel notice window (`:2`), Keel status (`:3`), Keel bereavement (`:1`), Harbor notice window (`:2`). **Neither day-limit chunk (`:0`).**
- **Answer:** `Not enough information.`

North / South with the attribute named in the query retrieved both response-target chunks at ranks 1–2 and answered that Service North is stricter (30 vs 120 minutes).

### Diagnostic — adjective-only North / South

`Which of Service North and Service South is stricter?` — **5/5** both response chunks in the top 5 (each service file is only three chunks, so match-count 5 covers them), **0/5** correct answers (all `Not enough information.`). Combined pass **0/5**.

The numeric facts can sit in the context and the model still will not treat `stricter` as a comparison over those numbers unless the query names the attribute.

### Step 2 — conversational form

**Not run.** Harbor / Keel standalone missed the 4/5 bar, so the pre-registered rule stops here.

---

## 6. Decision

**Standalone fails** on the audit pair (0/5). Under the pre-registered criteria this is a **general retrieval-language limitation**, not a conversation-resolution failure.

- Do **not** retune retrieval, reranking, or the history resolver in Phase 6 for `stricter`.
- No follow-up into Experiment A/B from this probe (those tracks are for ambiguity and the history window).
- Documented limitation: a comparative adjective that does not name the numeric attribute does not retrieve (or, when chunks happen to be retrieved, does not reliably generate) the numeric-limit comparison. The same facts are retrievable when the query says `annual day limit` or `response target`.
- No production change.

If a later issue wants this class of question to work, the work is query-language or generation-side (for example, expanding comparatives onto the underlying attribute), and it needs its own issue — not a Phase 6 retrieval default change.
