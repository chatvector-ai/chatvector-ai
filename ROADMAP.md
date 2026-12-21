# ChatVector Development Roadmap

The shipped product is a backend-first RAG engine: PDF, text, Markdown, HTML, and DOCX ingestion; gated history-aware follow-ups; optional hybrid search, reranking, metadata filters, and presets; Python and TypeScript SDKs; ingestion jobs, webhooks, and horizontal API deployment. GraphRAG is experimental and off by default.

**Current focus:** Phase 6 (product truthfulness and reference UI honesty) is complete. The sections below record what shipped in each phase. Items under “Remaining” in older phases are still open follow-ups unless noted otherwise.

This document outlines the current development focus and future direction of the ChatVector project. It is intended for contributors to quickly understand priorities and pick up tasks.

---

## Phase 1 — Core Engine Stabilization (Complete)

Phase 1 focused on building and hardening the foundational RAG pipeline.

**Delivered**

- Document ingestion pipeline (PDF, text)
- Chunking strategies (fixed, paragraph)
- Embedding + vector storage via pgvector
- Retrieval + LLM answer generation with source citations
- Centralized retry utility with backoff
- Background ingestion queue
- Advanced logging and request ID middleware
- `/status` endpoint with live system metrics
- JSON-based `POST /chat` API
- LLM error handling with distinct error classification
- Upload pipeline refactored into dedicated service layer

**Outcome:** A stable, production-capable stateless RAG backend engine.

---

## Phase 2 — Capability Expansion & Developer Experience (Complete)

Phase 2 expanded flexibility, retrieval quality, and usability while maintaining backend-first design.

**Backend**

- Advanced chunking strategies (fixed, paragraph, semantic)
- Query transformations (rewrite, expand, stepback)
- Prompt tuning and system prompt configuration
- Pluggable LLM and embedding providers (Gemini, OpenAI, Ollama)
- Per-tenant rate limiting via slowapi (replaces earlier per-IP limiting)
- LLM + embedding health checks on `/status`
- Observability improvements and structured logging guide
- Production Docker Compose and GitHub Actions CI pipeline
- Security hardening (headers, CORS, upload validation, error handling)
- Python client SDK with typed models and retry handling
- Redis-backed ingestion queue (promoted to the production default during Phase 3A; the in-memory queue remains available for local development)

**Frontend Demo**

- End-to-end RAG chat interface
- Document upload + ingestion status tracking
- Source citations display
- Typing effect, light/dark theme toggle
- Responsive navbar and homepage redesign

**Outcome:** A flexible, developer-friendly RAG backend with strong defaults and a working demo.

---

## Phase 2.5 — Hardening & Consistency Layer (Complete)

A focused stabilization pass based on a backend audit conducted ahead of Phase 3.

**Delivered**

- Unified API error contract across `/chat` and `/chat/batch`
- Provider timeout standardization (LLM + embeddings)
- Embedding validation — no silent dimension fallbacks
- Logging safety improvements — no sensitive payload leakage
- Queue consistency improvements and documentation alignment
- Atomic document deletion via SQLAlchemy ORM transactions
- Expanded test coverage for core flows
- Config and `.env` alignment with runtime behavior

**Outcome:** A production-ready, internally consistent backend ready for architectural expansion.

---

## Phase 3 — Platform Evolution (Complete)

### North Star

Transform ChatVector into a **multi-tenant, session-aware document intelligence backend** while preserving a simple, plug-and-play developer experience.

**Core Principle:** Simple by default, powerful when explicitly enabled.

> **Current status:** This phase shipped. API-key authentication, tenant isolation, durable sessions, streaming, hybrid retrieval, and the Python and TypeScript SDKs are in the product. Later ingestion, retrieval-config, and deployment work is described at the top of this file.

---

### Phase 3A — Core Platform Foundation

This phase introduces the primary architectural shift. Phase 3B and 3C work builds on this foundation.

#### Completed

**Session-based chat (document-scoped)**

- Sessions provide conversation memory and document query scope
- Auto-created if no `session_id` is provided — zero config required
- Sessions bound to documents as they are queried
- Full message history persisted per session (user and assistant turns)
- Explicit session management endpoints: create, list, get, delete
- Frontend anonymous sessions and session sidebar

> **Session durability:** Both `chat_messages` and session metadata are fully persisted to PostgreSQL. Session metadata (`sessions` table) and document bindings (`session_documents` table) survive backend restarts and are shared across all API workers. Introduced by migration `007_sessions.sql`.

**Context injection for answer generation**

- Recent conversation history loaded into the LLM context window
- Retrieval operates on a clean, transformed query — not raw history
- LLM receives: top-k retrieved chunks + a bounded recent message window
- Prevents token explosion and retrieval quality degradation over long sessions

**Query transformation with session history**

- When `QUERY_TRANSFORMATION_ENABLED=true`, rewrite/expand/stepback strategies receive a bounded window of recent session messages
- History informs both query transformation and answer-generation context

**Streaming LLM responses**

- SSE endpoint at `/chat/stream` for provider token streaming
- Structured final `complete` event with citations, `latency_ms`, and `model`
- Session messages persisted after stream completes
- Ingestion progress over SSE with persistent pipeline UI in the frontend demo

**API authentication & multi-tenancy**

- Bearer API-key parsing and validation (`Authorization: Bearer <API_KEY>`)
- Secure API-key storage, lookup, and API key → tenant resolution
- Rejection of missing or invalid keys in production
- Strict tenant scoping on documents, sessions, chunks, ingestion jobs, and delete operations
- Per-tenant rate limiting on authenticated API routes (in-memory `slowapi`; Redis-backed storage deferred)
- Development/test auth bypass with automatic `DEV_TENANT_ID` tenant bootstrap on startup
- Production tenant/key creation via `python -m backend.cli create-tenant-key`

**Redis queue as production default**

- Redis-backed ingestion queue promoted to default in production environments (`APP_ENV=production`)
- In-memory queue retained as development fallback
- Documentation and configuration aligned

**Database backend standardization**

- Supabase HTTP client/RPC backend removed
- SQLAlchemy/PostgreSQL via `DATABASE_URL` is the only supported database backend in all environments
- Managed/cloud Postgres (Neon, RDS, Cloud SQL, Supabase Postgres via direct connection) supported through standard connection strings

**Migration ledger**

- Numbered SQL migrations tracked in `schema_migrations` ledger table (`008_schema_migrations.sql`)
- Startup validation ensures fresh and existing installations apply migrations consistently

**API-key CLI tooling**

- `create-tenant-key`, `list-tenant-keys`, `revoke-tenant-key`
- `rotate-tenant-key`, `set-tenant-key-expiry`, `set-tenant-key-external-user-id`

**Frontend demo chat streaming**

- Demo chat wired to `/chat/stream` with fallback to `POST /chat` when streaming is disabled

**Tenant document listing**

- `GET /documents` returns tenant-scoped document summaries for the batch demo and integrators

#### Remaining

**API-key lifecycle automation (optional follow-up)**

- HTTP/API workflows for rotation and revocation beyond the CLI commands above

**Distributed rate limiting**

- Redis-backed rate-limit storage across multiple API workers (current `slowapi` storage is in-memory per process)

---

### Phase 3B — Quality & Ecosystem

Build on the platform foundation to improve response quality and expand developer reach.

#### Completed

**Hybrid retrieval**

- PostgreSQL full-text search combined with vector similarity
- Reciprocal Rank Fusion (RRF) for result merging
- Configurable via `HYBRID_RETRIEVAL_ENABLED`

**Retrieval reranking**

- Reranker abstraction with a deterministic similarity + lexical-overlap baseline
- Configurable via `ENABLE_RERANKING` and `RERANKER_PROVIDER`
- External cross-encoder or hosted reranking providers remain future enhancements

**Scoped retrieval**

- Default behavior: retrieval scoped to session documents
- Optional `scope: "tenant"` parameter enables search across all tenant documents
- Supported on `/chat`, `/chat/stream`, and `/chat/batch`

```json
{
  "question": "What do we know about pricing?",
  "scope": "tenant"
}
```

**Configurable response personas**

- Predefined system prompt styles: `default`, `concise`, `conversational`, `academic`, `technical`
- Configured via `PROMPT_PERSONA` environment variable
- Clear precedence: custom prompt path > persona > default system prompt

**Additional provider support**

- Anthropic Claude (LLM — non-streaming and streaming generation)
- Voyage AI (embeddings — includes domain-tuned models)
- Mixed-provider configurations (e.g. Claude + Voyage, OpenAI LLM + Voyage embeddings)

**Response and citation metadata**

- Relevance scores and `score_type` on source citations (`vector`, `hybrid_rrf`, `reranked`)
- `latency_ms` and `model` fields on non-streaming `/chat` and `/chat/batch` responses
- Structured streaming `complete` events with the same metadata

**Python SDK**

- Upload, status polling, `wait_for_ready`, non-streaming chat, batch chat
- Session management (`create_session`, `list_sessions`, `delete_session`)
- Streaming chat (`stream_chat`) with typed `token` and `complete` events
- Retrieval scope options (`session` / `tenant`)
- Typed responses, structured errors, relevance scores, model/latency metadata

**TypeScript SDK (`@chatvector/sdk`)**

- Node-first typed client for upload, status polling, `waitForReady`, chat, batch chat, and sessions
- Streaming chat (`streamChat`) with typed SSE events
- Structured error hierarchy, retry controls, and AbortSignal cancellation
- Fastify server-side proxy example

**Frontend demo improvements**

- Chat with retrieval controls and retrieval inspector (including query traces and component score breakdown)
- Batch compare and batch synthesize modes
- Live system status page
- Structured API error display
- Grouped Demo and Docs navigation
- Shared components and loading skeletons
- Ingestion SSE progress (document status stream)

**Citation component scores**

- Optional per-component retrieval metadata on API sources (`vector_score`, `full_text_score`, `rrf_score`, `reranker_score`, `rerank_order`)
- Retrieval inspector displays component breakdown when the backend returns it
- Async Python SDK client (`AsyncChatVectorClient`)

#### Remaining

**Inspection and observability tooling**

- Ingestion SSE client in the TypeScript SDK (sync Python `iter_document_status` is available)
- Per-component citation score fields on SDK `ChatSource` models (API already returns them)

Phase 6 extended `retrieval_debug` (for example eligible document ids), improved the reference retrieval inspector, and documented soft-error handling. Query-transformation UX beyond the existing debug payload is still optional follow-up work.

---

### Phase 3C — Polish & Adoption

Focus on documentation, discoverability, and real-world integration patterns.

#### Documentation Site (partially shipped)

MkDocs Material site under `documentation/` with getting started, deployment summary, SDK pages, and OpenAPI export. Remaining polish: broader examples coverage and hosted deployment.

#### Live API Explorer

- Swagger UI or Scalar integration
- Try-it-out functionality for all endpoints
- Enabled in non-production environments only

#### Example Applications (partially shipped)

Reference server-side proxies exist today:

- Node.js Fastify proxy — [`sdk/typescript/examples/fastify-proxy/`](sdk/typescript/examples/fastify-proxy/)
- Python FastAPI proxy — [`sdk/python/examples/fastapi-proxy/`](sdk/python/examples/fastapi-proxy/)

Remaining work: additional patterns (streaming chat in proxies, multi-document batch demos).

---

## Still out of scope

These are not part of the current engine. Do not document them as available.

- A second hosted reranker besides Cohere (the interface can take another provider; only Cohere is implemented)
- Faithfulness or answer-quality scoring (retrieval eval covers recall, MRR, and nDCG only)
- Document version history beyond in-place replacement
- PPTX, image OCR, and remote HTML fetching
- GraphRAG as a default or production retrieval mode
- Webhook or preset administration APIs
- Billing, user accounts, and agent/workflow builders
- Domain-specific pipelines (legal, academic, code-aware)

**Ecosystem**

- React SDK
- Community showcase and integrations gallery

---

## Non-Goals

ChatVector is intentionally **not** building the following:

| Item                               | Reason                                                                                                   |
| ---------------------------------- | -------------------------------------------------------------------------------------------------------- |
| User authentication (login/signup) | Developer's responsibility at the application layer                                                      |
| Billing or subscriptions           | Out of scope for an open-source backend engine                                                           |
| Collaborative workspaces           | Different product category                                                                               |
| Admin dashboards                   | Not needed for a developer tool                                                                          |
| API-key lifecycle UI               | CLI covers create, list, revoke, rotate, expiry, and `external_user_id`; no first-party admin UI planned |
| OAuth, RBAC, or per-user login     | API-key auth only; application-layer identity is the developer's responsibility                          |
| Full SaaS product layer            | Conflicts with backend-first positioning                                                                 |
| Elasticsearch dependency           | pgvector + PostgreSQL full-text covers the same ground at this scale                                     |

---

## Phase 3 Success Criteria

Progress toward the Phase 3 north star:

- Stateful document conversations with persisted session memory
- Streaming chat and ingestion progress (SSE), including demo UI wired to `/chat/stream`
- Structured streaming `complete` events with citations, `latency_ms`, and `model`
- Hybrid retrieval, baseline reranking, and configurable retrieval scopes
- Provider flexibility across Gemini, OpenAI, Ollama, Claude, and Voyage embeddings
- Response personas, citation relevance scores/score types, and response metadata (`latency_ms`, `model`)
- Bearer API-key authentication and strict tenant isolation in production
- Python SDK with sessions, streaming, and retrieval scope support
- TypeScript SDK v0 with upload, chat, batch, sessions, and streaming
- SQLAlchemy/PostgreSQL as the only database backend (`DATABASE_URL` in all environments)
- Frontend demo: chat, batch compare/synthesize, status, retrieval controls, retrieval inspector with component scores
- Tenant document listing (`GET /documents`) for batch and integrators
- Durable Postgres-backed session metadata (sessions table + session_documents table; fully persistent)
- **Remaining:** Redis-backed distributed rate-limit storage across workers; broader examples coverage on the docs site; ingestion SSE client in the TypeScript SDK; typed per-component citation fields on SDK source models

---

## Phase 4 — Gated conversation retrieval (Complete)

Phase 4 made session follow-ups **selective instead of universal**: a deterministic gate decides when to spend an LLM call on history resolution. Standalone questions and topic switches skip resolution; ambiguous follow-ups can still resolve against recent turns.

**Delivered**

- Regex gate ahead of history-resolution LLM (`standalone_question`, `topic_switch`, `compare_skip`, and related skip reasons in `retrieval_debug`)
- Per-request `history` overrides (retrieval and generation windows, `history_aware_retrieval`)
- Chat, stream, and batch parity for history configuration and debug fields
- Brinewick conversational eval harness (`python -m backend.cli eval-conversations`) for multi-turn regression scripts
- Experimental GraphRAG prototype behind `ENABLE_GRAPH_RETRIEVAL` (default off; not required for this phase — see [backend/rfcs/graph-retrieval.md](backend/rfcs/graph-retrieval.md))

**Outcome:** Retrieval stays on a clean query while generation still receives bounded session context; follow-ups do not automatically rewrite every standalone question.

---

## Phase 5 — Product quality validation (Complete)

Structured audits against the running engine and reference UI (fresh-clone onboarding, realistic RAG Q&A, conversational robustness, and product-reality journeys). These runs produced baseline metrics and a prioritized gap list; they did not ship new product surfaces.

**Outcome:** Confirmed strong retrieval and answer quality on realistic question sets; identified documentation, demo UI, and small deterministic gaps that became Phase 6.

---

## Phase 6 — Product truthfulness and reference UI honesty (Complete)

**North star:** Make ChatVector tell the truth about itself — public copy, docs, and the reference frontend must match README behavior and the running backend. **Simple by default, powerful when explicitly enabled.**

### Delivered

**Public truthfulness and docs**

- Homepage and in-app Getting Started aligned with README (providers, formats, optional hybrid/reranking, no over-claiming correctness)
- `make quickstart` as the primary onboarding path; Ollama-from-Docker documented (`host.docker.internal`, default models, startup validation limits)
- Migration guidance without a rotting SQL file inventory ([DEVELOPMENT.md](DEVELOPMENT.md))
- Example `backend/retrieval_presets.example.json` (not enabled by default)
- API reference and SDK docs: HTTP 200 does not imply `status=ok`; `embedding_invalid_api_key` and related soft-error codes documented; examples check `status`

**Reference chat UI (`frontend-demo`)**

- Explicit **active document** per session (`sessionStorage`, one `doc_id` per request)
- **Add document** vs **Replace**; **Make active** on session rows; scope-true labels (session vs tenant)
- Tenant-scope metadata filters no longer require the chip document to match the filter
- Advanced retrieval drawer: inherited defaults from `GET /retrieval/presets`, override count, **Reset to defaults**, reset on **New chat**
- Retrieval inspector: deduplicated score rows, hide no-op sections, history window / drop diagnostics; eligible document ids in `retrieval_debug`

**Engine**

- Expanded history-gate cues (ordinals, `other <noun>`, negation/correction families) with standalone-negative regression tests and Brinewick scenario coverage
- Query-embedding auth failures return structured `embedding_invalid_api_key` on sync, stream, and batch (no new HTTP status)

**Evaluation (decision artifacts, not production defaults)**

- Checked-in conversational robustness runner: [backend/eval/phase6_conv_robust/](backend/eval/phase6_conv_robust/)
- Phase 6 experiment memos at repo root: [experiment-a-ambiguity.md](experiment-a-ambiguity.md), [experiment-b-history-window.md](experiment-b-history-window.md), [experiment-c-comparative.md](experiment-c-comparative.md), [experiment-d-persisted-trace.md](experiment-d-persisted-trace.md), [experiment-e-packed-context.md](experiment-e-packed-context.md)

| Experiment                            | Decision                                  | Production impact                                      |
| ------------------------------------- | ----------------------------------------- | ------------------------------------------------------ |
| A — ambiguity abstain                 | MORE EVIDENCE (earlier ADOPT withdrawn)   | None; flag stays off and is not authorized for enable  |
| B — larger default history window     | REJECT                                    | Keep 6-message retrieval window                        |
| C — comparative `stricter` follow-ups | Documented limitation                     | No retrieval retune in Phase 6                         |
| D — persisted retrieval debug         | ADOPT option 2 (experiment complete)      | None in Phase 6; storage change is carry-forward work  |
| E — packed-context observability      | ADOPT option 2 (experiment complete)      | None in Phase 6; `packed` flags are carry-forward work |

**Known limitation (Experiment C):** Comparative questions that name two entities but not the numeric attribute (for example “which policy is stricter?” without “annual day limit”) may miss the underlying facts even when those facts are in the corpus. Fixing that class of query is follow-up work, not a default retune.

**Explicit non-goals (unchanged):** Hybrid-by-default, GraphRAG promotion, SaaS admin UI, session-sidebar scaling, OCR/Office beyond DOCX, and production changes from experiment ADOPT rows without follow-up issues.

**Outcome:** Default path remains upload → ask → cited answer; advanced controls stay explicit. Docs and the demo describe the same product the API delivers.
