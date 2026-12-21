# Experiment D: Persisted Debug Trace

- **Phase 6 Handle:** `P6-W4-D`
- **Issue:** Closes #727
- **Category:** Wave 4 — Experiments and evaluation (Research / Decision Artifact)
- **Status:** Complete (Decision: **ADOPT OPTION 2**)

> **Notice:** This document is an experiment decision artifact. Per the pre-registered requirements of #727, this issue does not authorize a production behavior change. Implementation of the recommended storage contract requires a separate future issue. No migration is committed from this experiment.

> **Phase 6 closure status (2026-12-21):** The experiment is **complete**. Phase 6 required no production implementation from it, and the product correctly persists no trace. Implementing option 2 is carry-forward work for a later phase; no follow-up issue has been filed yet. Method note: the 63 conversational turns were reconstructed from the audit inventory because no trace pack was on disk on 2026-12-13. Sizes depend on field lengths, so the decision is not sensitive to that reconstruction.

---

## 1. Executive Summary

After reload, the assistant row keeps citation `sources` (including scores). The opt-in `retrieval_debug` trace, the generation `model`, and `latency_ms` are not stored. The debug checkbox is React state on `/chat` and resets on reload (Wave 0 Check 3).

This experiment compared three persistence options on **123** inspector-shaped debug turns (63 conversational-robustness turns + 60 realistic-RAG debug runs):

1. **Option 1** — persist the full current `retrieval_debug` object.
2. **Option 2** — persist a lightweight subset: history decision, resolved query, searched query, plus `model` and `latency_ms`.
3. **Option 3** — persist nothing more (status quo).

### Decision

**ADOPT OPTION 2.**

- Combined option 2 p95 added size is **265 B** per assistant message (max 315 B), under the **2 KB** bar.
- A future change is one additive, idempotent migration after `019` with **no backfill** (existing rows stay NULL).
- Stored query text is a rewrite of user/assistant text already in `chat_messages.content`; it is not more sensitive than message content already stored.
- Reloaded option 2 data answers **4 of 5** fixed debug questions (misses only “which config source applied?”).
- Option 1 answers only **3 of 5** because `model` and generation `latency_ms` live on `ChatResponse`, not inside `retrieval_debug`. Option 1 is not selected: option 2 already meets the 4-of-5 bar.

---

## 2. Hypothesis and evidence

**Hypothesis.** A lightweight persisted subset of the trace (history decision, resolved query, searched query) delivers most of the debugging value at a small fraction of the storage and privacy cost of the full trace. Scores already persist; this experiment is not about scores.

**Wave 0 Check 3.** Three UI reloads (non-streaming, streaming, streaming with debug on) restored scores from `sources` every time. Stored history had no trace, no model, and no latency. `SessionHistoryMessageResponse` is `id, role, content, created_at, sources`. `store_chat_turn` writes `sources` on the assistant row only. The debug checkbox is `useState(false)` on the chat page and is not mounted from history.

---

## 3. Options evaluated

### Option 1 — Full `retrieval_debug`

Persist the current inspector payload from `RetrievalResult.to_debug_dict()`: query transform fields, history window/truncation/`history_considered` previews, `effective_config` (value + source), `resolved_preset`, `timing_ms` (retrieval stages), `eligible_document_ids` / `eligible_document_count` / `truncated`, and `effective_retrieval_query`.

Does **not** by itself persist generation `model` or `latency_ms`.

### Option 2 — Lightweight subset plus model and latency

Persist only:

| Field | Role |
| --- | --- |
| `history_resolution_applied` | History ran or not |
| `history_resolution_skipped_reason` | Skip reason when present |
| `history_resolution_fallback_reason` | Fallback reason when present |
| `history_resolved_query` | Resolved query when it differs |
| `effective_retrieval_query` | Searched query |
| `model` | Generation model |
| `latency_ms` | Generation latency |

Omit `history_considered`, `effective_config`, eligible-document lists, retrieval stage timings, and transformed-query lists.

### Option 3 — No additional persistence

Keep storing `sources` only. After reload the five debug questions are unanswerable from history.

---

## 4. Method

- **Inspector shape.** Payloads are built with the current `to_retrieval_debug` / `EffectiveRetrievalConfig.to_debug_dict` / eligible-document fields so full-vs-light sizes match the post-P6-W3-06 inspector, not the Wave 0 SHA.
- **Conversational 63.** `raw_traces.json` is not on disk (the preserved pack at `chatvector-audit-artifacts/phase6_conv/` is missing). Turns were reconstructed from the Conversational Robustness audit inventory (12 categories, 63 user turns, 8-file corpus, tenant scope + `corpus=phase6-conv-robust`, window 6/10). History previews use the live `HISTORY_PREVIEW_CHARS=160` clip. Traces were not invented beyond that inventory and the current debug helpers.
- **Realistic-RAG 60.** Compact records from `docs/evals/phase-6/runs/default-results.jsonl` (questions, model, `latency_ms`, history decision, searched/resolved query, `timing_ms`). Rebuilt with current eligible-document fields (10 collection ids). Three follow-up pairs (`A20`, `B20`, `C20`) keep the recorded two-message history.
- **Size.** UTF-8 JSON with compact separators. Option 3 added size is 0. Option 1 is `len(json.dumps(retrieval_debug))`. Option 2 is `len(json.dumps(lightweight))`.
- **Debug questions**, answered from the reloaded blob only (not from live UI state):
  1. Was history used?
  2. What was searched?
  3. Which model?
  4. How long did it take? (generation `latency_ms`, the field Wave 0 lost)
  5. Which config source applied?

Pinned in `backend/tests/test_experiment_d_persisted_trace.py`.

---

## 5. Size table

Bytes **added per assistant message** relative to option 3 (status quo).

### Table 1 — Conversational robustness (63 turns)

| Option | Median | p95 | Max |
| --- | ---: | ---: | ---: |
| 1. Full `retrieval_debug` | 1,904 B | 2,101 B | 2,205 B |
| 2. Lightweight + model + latency | 209 B | 271 B | 315 B |
| 3. No extra persistence | 0 B | 0 B | 0 B |

Option 1 grows with `history_considered` (up to 6 previews) and eight eligible document ids.

### Table 2 — Realistic-RAG debug runs (60 turns)

| Option | Median | p95 | Max |
| --- | ---: | ---: | ---: |
| 1. Full `retrieval_debug` | 1,593 B | 1,741 B | 1,843 B |
| 2. Lightweight + model + latency | 219 B | 258 B | 273 B |
| 3. No extra persistence | 0 B | 0 B | 0 B |

Most realistic-RAG turns are standalone (`empty_history`). Eligible-document ids (current inspector field) account for most of the option 1 gap versus the original jsonl (~1.1 KB without those ids).

### Table 3 — Combined (123 turns)

| Option | n | Median | p95 | Max |
| --- | ---: | ---: | ---: | ---: |
| 1. Full `retrieval_debug` | 123 | 1,662 B | 2,068 B | 2,205 B |
| 2. Lightweight + model + latency | 123 | 213 B | **265 B** | 315 B |
| 3. No extra persistence | 123 | 0 B | 0 B | 0 B |

---

## 6. Five debug questions from reloaded data

| Question | Option 1 (full debug only) | Option 2 | Option 3 |
| --- | --- | --- | --- |
| Was history used? | Yes (`history_resolution_applied` / skip / fallback) | Yes | No |
| What was searched? | Yes (`effective_retrieval_query`) | Yes | No |
| Which model? | **No** (not in `retrieval_debug`) | Yes | No |
| How long did it take? | **No** (retrieval `timing_ms` ≠ generation `latency_ms`) | Yes | No |
| Which config source applied? | Yes (`effective_config.*.source`) | **No** | No |
| **Answerable** | **3 / 5** | **4 / 5** | **0 / 5** |

Scores remain available on all three options from stored `sources`. Model and latency persistence is judged here: they belong with option 2, not with a full-trace dump.

Persisting the trace does **not** persist the debug checkbox. A future implementation issue should decide whether history always returns the light fields or only when inspect is on. That is UI, not the storage decision.

---

## 7. Schema sketch (not committed)

Next numbered file after `019_document_chunks_page_end.sql`. Additive, idempotent, no backfill. Existing assistant rows stay NULL and mean “captured before this column existed,” matching `sources` in `018`.

```sql
-- 020_chat_message_retrieval_trace.sql  (sketch only — do not apply from this issue)

BEGIN;

ALTER TABLE chat_messages
  ADD COLUMN IF NOT EXISTS retrieval_trace JSONB,
  ADD COLUMN IF NOT EXISTS model TEXT,
  ADD COLUMN IF NOT EXISTS latency_ms INTEGER;

INSERT INTO public.schema_migrations (filename)
VALUES ('020_chat_message_retrieval_trace.sql')
ON CONFLICT (filename) DO NOTHING;

COMMIT;
```

`retrieval_trace` holds the option 2 JSON (history decision + resolved/searched query). `model` and `latency_ms` are the ChatResponse fields Wave 0 lost. User rows stay NULL on all three.

**ORM (`ChatMessage`):** nullable `retrieval_trace = Column(JSONB)`, `model = Column(String)`, `latency_ms = Column(Integer)`.

**`store_chat_turn`:** write those fields on the assistant insert only, alongside `sources`.

**`SessionHistoryMessageResponse`:** additive optional `retrieval_trace`, `model`, `latency_ms`. Pydantic will omit them today; adding them later is non-breaking for clients that ignore unknown JSON, and explicit optional fields keep the OpenAPI contract honest.

**Indexes.** Filter/query of these columns is not required for history-by-session (already keyed on `session_id` + `tenant_id`). Do not index the JSONB unless a later issue searches traces.

**Complexity.** Single additive migration. No rewrite of `sources`. No backfill.

---

## 8. Privacy, isolation, deletion, retention

Resolved and searched query text is derived from the user question and may include entity names copied from earlier assistant answers (hence from documents). That is the same class of data as `chat_messages.content`, which already stores the user question and the answer.

| Concern | Option 2 | Option 1 |
| --- | --- | --- |
| Query text | Rewrite of text already on the user/assistant rows | Same, plus `original_query` / `transformed_queries` duplicates |
| `history_considered` | Not stored | Extra previews of other messages (already in the table as rows) |
| Eligible document ids | Not stored | Internal ids; not in message content |
| `effective_config` | Not stored | Process/request knobs, not document text |
| Tenant isolation | Same as messages: `get_session_history` filters `tenant_id` | Same |
| Deletion cascade | `delete_session_record` already deletes `chat_messages` for that session+tenant; new columns die with the row | Same |
| Retention | No separate TTL; same lifetime as the session messages | Same |
| Debug checkbox | Not a stored secret; in-memory UI state | Same |

Option 2 is **no more sensitive** than message content already stored. Option 1 adds document-id lists and redundant history previews without answering more of the five questions than option 2 (it answers fewer, because it omits model and generation latency).

---

## 9. Verification against pre-registered adoption criteria

| Criterion | Required | Observed | Pass / Fail |
| --- | --- | --- | --- |
| Option 2 p95 added size | ≤ **2 KB** / assistant message | **265 B** combined (conv 271 B, RAG 258 B) | **Pass** |
| Migration | Single idempotent additive DDL, no backfill | Sketch is `ADD COLUMN IF NOT EXISTS` after `019`; NULL means pre-trace | **Pass** |
| Privacy | Stored fields no more sensitive than message content | Option 2 is query rewrite + model name + integer latency | **Pass** |
| Debug value | Reloaded data answers ≥ **4 of 5** questions | **4 / 5** | **Pass** |
| Option 1 fallback | Adopt option 1 only if option 2 answers fewer than 4 of 5 **and** option 1 p95 stays under 10 KB | Option 2 already answers 4/5; option 1 is 3/5 and 2,068 B p95 | **Not selected** |
| Else reject / more evidence | If option 2 fails size, privacy, migration, or questions | Option 2 meets all four bars | **Not applicable** |

---

## 10. Recommendation for a future implementation issue

Adopt option 2. Do not persist full `retrieval_debug` from this finding.

When a later issue implements it:

1. Add `020_chat_message_retrieval_trace.sql` as sketched. Do not backfill.
2. Extend `ChatMessage`, `store_chat_turn`, `get_session_history`, and `SessionHistoryMessageResponse` with nullable `retrieval_trace`, `model`, and `latency_ms`.
3. Populate only on assistant rows, and only when `debug_retrieval` was on for that turn (the live payload already exists only then). Turns sent with debug off stay NULL — same as today.
4. Keep tenant isolation and session-delete behavior unchanged.
5. Decide in that issue whether the frontend always renders the light inspector from history or still requires the debug checkbox. Storage can land without changing checkbox lifetime.
6. Do not persist `effective_config` unless a follow-up shows “which config source applied?” is worth the extra JSON. It is the one missed question and is not required by the pre-registered bar.

No production behavior change on this branch.
