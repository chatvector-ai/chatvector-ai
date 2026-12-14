import {
  backendApiErrorFromResponse,
  formatBackendErrorMessage,
  isGenericBackendError,
  parseBackendErrorBody,
  type BackendErrorField,
} from "./apiErrors";
import {
  EMPTY_ADVANCED_RETRIEVAL,
  type AdvancedRetrievalState,
  type RerankerProvider,
} from "./advancedRetrieval";
import { buildChatRequestBody } from "./buildChatBody";
import {
  clampMatchCount,
  DEFAULT_MATCH_COUNT,
  type RetrievalScope,
} from "./retrievalSettings";
import {
  parseDocumentScalarMetadata,
  type DocumentScalarMetadata,
} from "./documentMetadata";
import type { DocumentIngestionError } from "./documentListDisplay";
import { getSessionId } from "./session";
import {
  buildConfigurationCompareQueryItem,
  type RetrievalOverrideDraft,
} from "./retrievalRequestOverrides";

export type { DocumentScalarMetadata } from "./documentMetadata";
import { parseSSEStream, type StreamEvent } from "./stream";

export type { StreamEvent } from "./stream";

export type { RetrievalScope } from "./retrievalSettings";
export type { BackendErrorField } from "./apiErrors";
export { BackendApiError } from "./apiErrors";

export type ChatCallOptions = {
  /** Explicit retrieval overrides for single-document chat/stream. */
  retrieval?: AdvancedRetrievalState;
  /** Batch compare still sends match count when set. */
  matchCount?: number;
  scope?: RetrievalScope;
  sessionId?: string | null;
  /** When true, request opt-in `retrieval_debug` from chat/stream (diagnostic only). */
  debugRetrieval?: boolean;
  /** Optional abort signal for cancelling the in-flight request. */
  signal?: AbortSignal;
};

export type RetrievalDiscoveryDefaults = {
  scope?: string;
  match_count?: number;
  history_aware_retrieval?: boolean;
  retrieval_history_window?: number;
  generation_history_window?: number;
  hybrid_enabled?: boolean;
  reranking_enabled?: boolean;
  reranker_provider?: string;
  query_transformation_enabled?: boolean;
  query_transformation_strategy?: string;
  max_context_chars?: number;
};

export type RetrievalDiscoveryResponse = {
  presets: string[];
  reranker_providers: RerankerProvider[];
  defaults?: RetrievalDiscoveryDefaults;
};

export function parseRetrievalDiscoveryDefaults(
  raw: unknown
): RetrievalDiscoveryDefaults | undefined {
  if (raw == null || typeof raw !== "object" || Array.isArray(raw)) {
    return undefined;
  }
  const rec = raw as Record<string, unknown>;
  const parsed: RetrievalDiscoveryDefaults = {};
  if (typeof rec.scope === "string") parsed.scope = rec.scope;
  if (typeof rec.match_count === "number" && !Number.isNaN(rec.match_count)) {
    parsed.match_count = rec.match_count;
  }
  if (typeof rec.history_aware_retrieval === "boolean") {
    parsed.history_aware_retrieval = rec.history_aware_retrieval;
  }
  if (
    typeof rec.retrieval_history_window === "number" &&
    !Number.isNaN(rec.retrieval_history_window)
  ) {
    parsed.retrieval_history_window = rec.retrieval_history_window;
  }
  if (
    typeof rec.generation_history_window === "number" &&
    !Number.isNaN(rec.generation_history_window)
  ) {
    parsed.generation_history_window = rec.generation_history_window;
  }
  if (typeof rec.hybrid_enabled === "boolean") {
    parsed.hybrid_enabled = rec.hybrid_enabled;
  }
  if (typeof rec.reranking_enabled === "boolean") {
    parsed.reranking_enabled = rec.reranking_enabled;
  }
  if (typeof rec.reranker_provider === "string") {
    parsed.reranker_provider = rec.reranker_provider;
  }
  if (typeof rec.query_transformation_enabled === "boolean") {
    parsed.query_transformation_enabled = rec.query_transformation_enabled;
  }
  if (typeof rec.query_transformation_strategy === "string") {
    parsed.query_transformation_strategy = rec.query_transformation_strategy;
  }
  if (
    typeof rec.max_context_chars === "number" &&
    !Number.isNaN(rec.max_context_chars)
  ) {
    parsed.max_context_chars = rec.max_context_chars;
  }
  return Object.keys(parsed).length > 0 ? parsed : undefined;
}

export async function fetchRetrievalDiscovery(): Promise<RetrievalDiscoveryResponse> {
  try {
    const res = await fetch(`${API_BASE}/retrieval/presets`, {
      headers: authHeaders(),
    });
    if (!res.ok) {
      return { presets: [], reranker_providers: ["similarity"] };
    }
    const data = (await res.json()) as Record<string, unknown>;
    const rawProviders = data.reranker_providers;
    const providers: RerankerProvider[] = Array.isArray(rawProviders)
      ? rawProviders.filter(
          (p): p is RerankerProvider => p === "similarity" || p === "cohere"
        )
      : ["similarity"];
    if (!providers.includes("similarity")) {
      providers.unshift("similarity");
    }
    const rawPresetNames = data.preset_names ?? data.presets;
    const presets = Array.isArray(rawPresetNames)
      ? rawPresetNames.filter((p): p is string => typeof p === "string")
      : [];
    const defaults = parseRetrievalDiscoveryDefaults(data.defaults);
    return {
      presets,
      reranker_providers: providers,
      ...(defaults !== undefined ? { defaults } : {}),
    };
  } catch {
    return { presets: [], reranker_providers: ["similarity"] };
  }
}

export const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/**
 * ChatVector API key for the frontend demo.
 *
 * This is read from NEXT_PUBLIC_CHATVECTOR_API_KEY at build time and is
 * visible to anyone who inspects the browser bundle.  It is intended only
 * for local development and demonstration purposes — do NOT use a
 * production key here.  For production deployments, proxy all API requests
 * through a server-side component or Next.js Route Handler so the key stays
 * server-side and out of the client bundle.
 *
 * When the variable is not set the frontend operates without authentication,
 * which only works when the backend is running with APP_ENV=development.
 */
const DEMO_API_KEY = process.env.NEXT_PUBLIC_CHATVECTOR_API_KEY ?? "";

export function authHeaders(): Record<string, string> {
  if (!DEMO_API_KEY) return {};
  return { Authorization: `Bearer ${DEMO_API_KEY}` };
}

export type ChatSource = {
  file_name: string;
  page_number?: number | null;
  /** Inclusive end page when a chunk spans more than one PDF page. */
  page_end?: number | null;
  chunk_index?: number | null;
  score?: number | null;
  score_type?: string | null;
  vector_score?: number | null;
  full_text_score?: number | null;
  rrf_score?: number | null;
  reranker_score?: number | null;
  rerank_order?: number | null;
};

/** Messages actually considered for history resolution, from `history_considered`. */
export type HistoryConsideredMessage = {
  role?: string;
  content_preview?: string;
};

/** Message counts actually used, from `history_window`. */
export type HistoryWindowDebug = {
  retrieval?: number;
  generation?: number;
};

/** Drop and trim diagnostics, from `history_truncation`. */
export type HistoryTruncationDebug = {
  retrieval_messages_dropped?: number;
  generation_messages_dropped?: number;
  generation_chars_truncated?: boolean;
  preview_truncated?: boolean;
  max_context_chars?: number;
  max_generation_history_chars?: number;
};

/** Opt-in retrieval debug metadata when the backend exposes it. */
export type RetrievalDebugMetadata = {
  original_query?: string;
  transformed_queries?: string[];
  transformation_strategy?: string;
  history_resolution_applied?: boolean;
  history_resolution_skipped_reason?: string;
  history_resolution_fallback_reason?: string;
  history_resolved_query?: string;
  history_resolution_latency_ms?: number;
  history_considered?: HistoryConsideredMessage[];
  history_window?: HistoryWindowDebug;
  history_truncation?: HistoryTruncationDebug;
  history_config_applied?: Record<string, unknown>;
  effective_retrieval_query?: string;
  effective_config?: Record<string, unknown>;
  resolved_preset?: string | null;
  timing_ms?: Record<string, number>;
  reranker?: Record<string, unknown>;
  eligible_document_ids?: string[];
  eligible_document_count?: number;
  truncated?: boolean;
  [key: string]: unknown;
};

/** Retain the backend debug object without stripping unknown keys. */
export function parseRetrievalDebug(
  value: unknown,
): RetrievalDebugMetadata | undefined {
  if (value == null || typeof value !== "object" || Array.isArray(value)) {
    return undefined;
  }
  return { ...(value as Record<string, unknown>) };
}

export type RetrievalInspectorData = {
  question?: string;
  retrieval_debug?: RetrievalDebugMetadata;
  sources?: ChatSource[];
  chunks?: number;
  model?: string;
  latency_ms?: number;
  request_latency_ms?: number;
  documentMap?: Record<string, string>;
};

export type Message = {
  id: number;
  /** Server id of the history row. Present on bubbles restored from a session. */
  historyId?: string;
  /**
   * Persisted chat message id used for answer feedback.
   * Set from a stream `complete` event or a history row. Absent when the
   * turn was never stored, including the local welcome message.
   */
  messageId?: string;
  sender: "user" | "ai";
  text: string;
  document_id?: string;
  question?: string;
  retrieval_debug?: RetrievalDebugMetadata;
  sources?: ChatSource[];
  chunks?: number;
  latency_ms?: number;
  request_latency_ms?: number;
  model?: string;
  error?: { code: string; message: string };
  /** True while real SSE tokens are in flight for this message. */
  isStreaming?: boolean;
};

export type ChatResponse = {
  question: string;
  chunks: number;
  answer: string;
  sources: ChatSource[];
  doc_id?: string;
  latency_ms?: number;
  model?: string;
  retrieval_debug?: RetrievalDebugMetadata;
  status?: "ok" | "error";
  error?: { code: ChatErrorCode | string; message: string };
};

export type ChatErrorCode =
  | "llm_missing_api_key"
  | "llm_invalid_api_key"
  | "llm_rate_limited"
  | "llm_timeout_or_connection"
  | "llm_unexpected";

const CHAT_ERROR_MESSAGES: Record<ChatErrorCode, string> = {
  llm_missing_api_key:
    "No API key is configured. Check your `LLM_API_KEY` environment variable.",
  llm_invalid_api_key:
    "The configured API key was rejected. Verify your `LLM_API_KEY` is correct.",
  llm_rate_limited:
    "The LLM provider is rate limiting requests. Try again in a moment.",
  llm_timeout_or_connection:
    "The LLM provider timed out. Check your network and try again.",
  llm_unexpected: "An unexpected error occurred with the LLM provider.",
};

export class ChatError extends Error {
  constructor(
    public readonly code:
      | "no_document"
      | "backend_unreachable"
      | "unexpected"
      | "api_error"
      | "rate_limited"
      | ChatErrorCode,
    message: string,
    public readonly fields?: BackendErrorField[],
    public readonly backendCode?: string
  ) {
    super(message);
    this.name = "ChatError";
  }
}

/**
 * Thrown when the backend returns 400 with `streaming_disabled`.
 * The caller should catch this and fall back to the sync `sendMessage()` path.
 */
export class StreamingDisabledError extends Error {
  readonly code = "streaming_disabled" as const;
  constructor() {
    super("Streaming responses are currently disabled.");
    this.name = "StreamingDisabledError";
  }
}

function isChatErrorCode(code: unknown): code is ChatErrorCode {
  return typeof code === "string" && code in CHAT_ERROR_MESSAGES;
}

const DOCUMENT_NOT_FOUND_MESSAGE =
  "Document not found. It may have been deleted.";
const RATE_LIMITED_MESSAGE =
  "Too many requests — please wait a moment and try again.";
const BACKEND_UNREACHABLE_MESSAGE =
  `Cannot reach the ChatVector API at \`${API_BASE}\`. Check that the backend is running.`;
const DELETE_CONFLICT_MESSAGE =
  "Can't remove while the document is queued or processing.";
const DELETE_ERROR_MESSAGE = "Could not remove the document. Try again.";

function httpErrorFallback(res: Response): string | undefined {
  if (res.status === 404) return DOCUMENT_NOT_FOUND_MESSAGE;
  if (res.status === 429) return RATE_LIMITED_MESSAGE;
  return undefined;
}

export function softFailureMessage(error?: ChatResponse["error"]): string {
  if (!error) {
    return CHAT_ERROR_MESSAGES.llm_unexpected;
  }
  if (isChatErrorCode(error.code)) {
    return CHAT_ERROR_MESSAGES[error.code];
  }
  return error.message || CHAT_ERROR_MESSAGES.llm_unexpected;
}

async function throwChatHttpError(res: Response): Promise<never> {
  const apiError = await backendApiErrorFromResponse(res, httpErrorFallback(res));
  const { parsed } = apiError;

  if (res.status === 404) {
    throw new ChatError(
      "no_document",
      apiError.message,
      parsed.fields,
      parsed.code
    );
  }
  if (res.status === 429 || parsed.code === "rate_limited") {
    throw new ChatError(
      "rate_limited",
      apiError.message,
      parsed.fields,
      parsed.code
    );
  }
  throw new ChatError(
    "api_error",
    apiError.message,
    parsed.fields,
    parsed.code
  );
}

export async function sendMessage(
  question: string,
  docId: string,
  options: ChatCallOptions = {}
): Promise<ChatResponse> {
  const sessionId =
    options.sessionId !== undefined ? options.sessionId : getSessionId();

  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...authHeaders(),
  };
  const body = buildChatRequestBody({
    question,
    docId,
    sessionId,
    debugRetrieval: options.debugRetrieval,
    retrieval: options.retrieval ?? EMPTY_ADVANCED_RETRIEVAL,
  });

  if (sessionId !== null) {
    headers["X-Session-Id"] = sessionId;
  }

  let res: Response;
  try {
    res = await fetch(`${API_BASE}/chat`, {
      method: "POST",
      headers,
      body: JSON.stringify(body),
      ...(options.signal !== undefined ? { signal: options.signal } : {}),
    });
  } catch (e) {
    if (
      options.signal?.aborted ||
      (e instanceof DOMException && e.name === "AbortError")
    ) {
      throw e;
    }
    throw new ChatError(
      "backend_unreachable",
      BACKEND_UNREACHABLE_MESSAGE
    );
  }

  if (!res.ok) {
    await throwChatHttpError(res);
  }

  const response = (await res.json()) as ChatResponse;
  return response;
}

/**
 * Send a chat question via `POST /chat/stream` and return an async generator
 * that yields SSE `StreamEvent` objects as they arrive.
 *
 * Throws `StreamingDisabledError` when the backend has streaming turned off
 * (HTTP 400, `streaming_disabled`), allowing the caller to fall back to the
 * synchronous `sendMessage()` path transparently.
 *
 * @param signal  Optional `AbortSignal` from an `AbortController` to cancel
 *                the stream (e.g. a "Stop generating" button).
 */
export async function* sendMessageStream(
  question: string,
  docId: string,
  options: ChatCallOptions = {},
  signal?: AbortSignal,
): AsyncGenerator<StreamEvent> {
  const sessionId =
    options.sessionId !== undefined ? options.sessionId : getSessionId();

  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...authHeaders(),
  };
  const body = buildChatRequestBody({
    question,
    docId,
    sessionId,
    debugRetrieval: options.debugRetrieval,
    retrieval: options.retrieval ?? EMPTY_ADVANCED_RETRIEVAL,
  });

  if (sessionId !== null) {
    headers["X-Session-Id"] = sessionId;
  }

  let res: Response;
  try {
    res = await fetch(`${API_BASE}/chat/stream`, {
      method: "POST",
      headers,
      body: JSON.stringify(body),
      signal,
    });
  } catch (e) {
    // AbortError should propagate so callers can distinguish cancellation.
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new ChatError(
      "backend_unreachable",
      BACKEND_UNREACHABLE_MESSAGE
    );
  }

  // Handle streaming_disabled: 400 with { detail: { code: "streaming_disabled" } }
  if (res.status === 400) {
    try {
      const errBody = await res.json();
      if (errBody?.detail?.code === "streaming_disabled") {
        throw new StreamingDisabledError();
      }
    } catch (e) {
      if (e instanceof StreamingDisabledError) throw e;
    }
  }

  if (!res.ok) {
    await throwChatHttpError(res);
  }

  if (!res.body) {
    throw new ChatError("unexpected", "No response body for stream.");
  }

  yield* parseSSEStream(res.body, signal);
}

export type DeleteDocumentResult =
  | { status: "gone" }
  | { status: "conflict"; message: string }
  | { status: "error"; message: string };

export type { DocumentIngestionError } from "./documentListDisplay";

export type DocumentSummary = {
  document_id: string;
  file_name: string;
  status: string;
  created_at: string | null;
  updated_at: string | null;
  metadata?: DocumentScalarMetadata;
  status_detail?: string;
  error?: DocumentIngestionError | null;
};

function parseDocumentIngestionError(
  raw: unknown
): DocumentIngestionError | null | undefined {
  if (raw === undefined) return undefined;
  if (raw === null) return null;
  if (typeof raw !== "object" || Array.isArray(raw)) return undefined;
  const record = raw as Record<string, unknown>;
  const error: DocumentIngestionError = {};
  let hasField = false;
  if (typeof record.stage === "string") {
    error.stage = record.stage;
    hasField = true;
  }
  if (typeof record.code === "string") {
    error.code = record.code;
    hasField = true;
  }
  if (typeof record.message === "string") {
    error.message = record.message;
    hasField = true;
  }
  return hasField ? error : undefined;
}

export type DocumentListResponse = {
  tenant_id: string;
  documents: DocumentSummary[];
};

export async function listDocuments(): Promise<DocumentListResponse> {
  const res = await fetch(`${API_BASE}/documents`, { headers: authHeaders() });
  if (!res.ok) {
    throw await backendApiErrorFromResponse(
      res,
      `Document list failed: ${res.status}`
    );
  }
  const data = (await res.json()) as Record<string, unknown>;
  const tenantId = typeof data.tenant_id === "string" ? data.tenant_id : "";
  const documents = Array.isArray(data.documents)
    ? data.documents
        .map((item) => {
          if (item == null || typeof item !== "object") return null;
          const record = item as Record<string, unknown>;
          const documentId = record.document_id;
          const fileName = record.file_name;
          const status = record.status;
          if (
            typeof documentId !== "string" ||
            typeof fileName !== "string" ||
            typeof status !== "string"
          ) {
            return null;
          }
          const statusDetailRaw = record.status_detail;
          const statusDetail =
            typeof statusDetailRaw === "string" && statusDetailRaw.length > 0
              ? statusDetailRaw
              : undefined;
          const metadata = parseDocumentScalarMetadata(record.metadata);
          const ingestionError = parseDocumentIngestionError(record.error);
          return {
            document_id: documentId,
            file_name: fileName,
            status,
            created_at:
              typeof record.created_at === "string" ? record.created_at : null,
            updated_at:
              typeof record.updated_at === "string" ? record.updated_at : null,
            ...(metadata !== undefined ? { metadata } : {}),
            ...(statusDetail !== undefined ? { status_detail: statusDetail } : {}),
            ...(ingestionError !== undefined ? { error: ingestionError } : {}),
          } satisfies DocumentSummary;
        })
        .filter((item): item is DocumentSummary => item !== null)
    : [];

  return { tenant_id: tenantId, documents };
}

export async function deleteDocument(
  documentId: string
): Promise<DeleteDocumentResult> {
  const res = await fetch(`${API_BASE}/documents/${documentId}`, {
    method: "DELETE",
    headers: authHeaders(),
  });
  if (res.status === 204 || res.status === 404) return { status: "gone" };
  if (res.status === 409) {
    const apiError = await backendApiErrorFromResponse(
      res,
      DELETE_CONFLICT_MESSAGE
    );
    return { status: "conflict", message: apiError.message };
  }
  const apiError = await backendApiErrorFromResponse(res, DELETE_ERROR_MESSAGE);
  return { status: "error", message: apiError.message };
}

export class DocumentNotFoundError extends Error {
  readonly code = "document_not_found" as const;
  constructor(message = "Document not found.") {
    super(message);
    this.name = "DocumentNotFoundError";
  }
}

export type AttachmentState = {
  fileName: string;
  documentId: string;
  statusEndpoint: string;
  status: "processing" | "ready" | "failed";
  stage?: string;
  chunks?: { total: number; processed: number };
  processingTime?: string;
  queue_position?: number;
  metadata?: DocumentScalarMetadata;
};

export type DocumentStatusPayload = {
  status: string;
  status_detail?: string;
  stage?: string;
  error?: { stage?: string; message?: string };
  chunks?: { total: number; processed: number } | null;
  created_at?: string | null;
  updated_at?: string | null;
  job?: {
    durations_ms?: { total?: number };
    started_at?: string;
    completed_at?: string;
    enqueued_at?: string;
    attempt?: number;
    failure_class?: string;
  } | null;
  /**
   * Live queue position reported by the backend while the document is still
   * waiting in the ingestion queue (status === "queued"). Numbered 1 = next to
   * be processed. Optional because non-queued responses omit the field.
   */
  queue_position?: number;
  /**
   * File name from the document row. Omitted when the payload has no
   * non-blank name, so the chip can fall back without treating "" as a label.
   */
  file_name?: string;
  metadata?: DocumentScalarMetadata;
};

function parseStatusFileName(raw: unknown): string | undefined {
  if (typeof raw !== "string") return undefined;
  const trimmed = raw.trim();
  return trimmed.length > 0 ? trimmed : undefined;
}

function parseChunks(raw: unknown): { total: number; processed: number } | undefined {
  if (raw == null || typeof raw !== "object") return undefined;
  const o = raw as Record<string, unknown>;
  const total = o.total;
  const processed = o.processed;
  if (typeof total !== "number" || typeof processed !== "number") return undefined;
  return { total, processed };
}

/**
 * Extract a queue position from a status payload. Only positive integers
 * count — non-numeric, negative, or zero values are dropped so the UI never
 * shows a phantom "Position 0" indicator.
 */
function parseQueuePosition(raw: unknown): number | undefined {
  if (typeof raw !== "number" || !Number.isFinite(raw)) return undefined;
  if (!Number.isInteger(raw) || raw < 1) return undefined;
  return raw;
}

export async function getDocumentStatus(
  statusEndpoint: string
): Promise<DocumentStatusPayload> {
  const res = await fetch(`${API_BASE}${statusEndpoint}`, { headers: authHeaders() });
  if (res.status === 404) {
    let body: unknown = null;
    try {
      body = await res.json();
    } catch {
      /* ignore non-JSON 404 bodies */
    }
    const parsed = parseBackendErrorBody(body);
    const message = isGenericBackendError(parsed)
      ? "Document not found."
      : formatBackendErrorMessage(parsed);
    throw new DocumentNotFoundError(message);
  }
  if (!res.ok) {
    throw await backendApiErrorFromResponse(
      res,
      `Status check failed: ${res.status}`
    );
  }
  const data = (await res.json()) as Record<string, unknown>;
  const status = String(data?.status ?? "");
  const statusDetailRaw = data?.status_detail;
  const statusDetail =
    typeof statusDetailRaw === "string" && statusDetailRaw.length > 0
      ? statusDetailRaw
      : undefined;
  const stageRaw = data?.stage;
  const stage =
    typeof stageRaw === "string" && stageRaw.length > 0 ? stageRaw : undefined;
  const chunks = parseChunks(data?.chunks);
  const errorRaw = data?.error;
  const error =
    errorRaw != null && typeof errorRaw === "object"
      ? { stage: (errorRaw as Record<string, unknown>).stage as string | undefined,
        message: (errorRaw as Record<string, unknown>).message as string | undefined
       }
      : undefined;
  const createdAt = data?.created_at as string | null | undefined;
  const updatedAt = data?.updated_at as string | null | undefined;
  const queuePosition = parseQueuePosition(data?.queue_position);
  const fileName = parseStatusFileName(data?.file_name);
  const metadata = parseDocumentScalarMetadata(data?.metadata);
  const jobRaw = data?.job;
  const job =
    jobRaw != null && typeof jobRaw === "object"
      ? (jobRaw as DocumentStatusPayload["job"])
      : undefined;
  return {
    status,
    ...(statusDetail !== undefined ? { status_detail: statusDetail } : {}),
    ...(stage !== undefined ? { stage } : {}),
    ...(error !== undefined ? { error } : {}),
    ...(chunks !== undefined ? { chunks } : {}),
    ...(createdAt !== undefined ? { created_at: createdAt } : {}),
    ...(updatedAt !== undefined ? { updated_at: updatedAt } : {}),
    ...(queuePosition !== undefined ? { queue_position: queuePosition } : {}),
    ...(fileName !== undefined ? { file_name: fileName } : {}),
    ...(metadata !== undefined ? { metadata } : {}),
    ...(job !== undefined ? { job } : {}),
  };
}

export type BatchResultItem = {
  status: "ok" | "error";
  question: string;
  doc_ids: string[];
  chunks?: number;
  answer?: string;
  sources?: ChatSource[];
  latency_ms?: number;
  model?: string;
  retrieval_debug?: RetrievalDebugMetadata;
  session_id?: string;
  error?: { code: string; message: string };
};

export type BatchChatResponse = {
  count: number;
  success_count: number;
  failure_count: number;
  results: BatchResultItem[];
};

/**
 * Query the same question against several documents in one request via
 * `POST /chat/batch`. Each document becomes its own query item, so the response
 * contains one result per document (in the same order as `docIds`).
 */
export async function sendBatchMessage(
  question: string,
  docIds: string[],
  options: ChatCallOptions = {}
): Promise<BatchChatResponse> {
  const matchCount = clampMatchCount(options.matchCount ?? DEFAULT_MATCH_COUNT);
  const scope = options.scope ?? "session";

  return postBatchChat(
    {
      scope,
      queries: docIds.map((docId) => ({
        question,
        doc_ids: [docId],
        match_count: matchCount,
      })),
    },
    options.sessionId
  );
}

/**
 * Ask one question across multiple documents in a single batch query item.
 * The backend retrieves from all `docIds` together and returns one synthesized
 * answer with citations from every contributing document.
 */
export async function sendSynthesizedBatchMessage(
  question: string,
  docIds: string[],
  options: ChatCallOptions = {}
): Promise<BatchChatResponse> {
  const matchCount = clampMatchCount(options.matchCount ?? DEFAULT_MATCH_COUNT);
  const scope = options.scope ?? "session";

  return postBatchChat(
    {
      scope,
      queries: [
        {
          question,
          doc_ids: docIds,
          match_count: matchCount,
        },
      ],
    },
    options.sessionId
  );
}

/**
 * Run the same question and document set twice with different explicit retrieval
 * overrides. Requests `debug_retrieval` for side-by-side inspection.
 */
export async function sendConfigurationCompareBatchMessage(
  question: string,
  docIds: string[],
  configA: RetrievalOverrideDraft,
  configB: RetrievalOverrideDraft,
  options: { sessionId?: string | null } = {},
): Promise<BatchChatResponse> {
  return postBatchChat(
    {
      debug_retrieval: true,
      queries: [
        buildConfigurationCompareQueryItem(question, docIds, configA),
        buildConfigurationCompareQueryItem(question, docIds, configB),
      ],
    },
    options.sessionId,
  );
}

async function postBatchChat(
  body: Record<string, unknown>,
  sessionIdOverride?: string | null
): Promise<BatchChatResponse> {
  const sessionId =
    sessionIdOverride !== undefined ? sessionIdOverride : getSessionId();

  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...authHeaders(),
  };
  if (sessionId !== null) {
    headers["X-Session-Id"] = sessionId;
  }

  const requestBody: Record<string, unknown> = { ...body };
  if (sessionId !== null) {
    requestBody.session_id = sessionId;
  }

  let res: Response;
  try {
    res = await fetch(`${API_BASE}/chat/batch`, {
      method: "POST",
      headers,
      body: JSON.stringify(requestBody),
    });
  } catch {
    throw new ChatError(
      "backend_unreachable",
      BACKEND_UNREACHABLE_MESSAGE
    );
  }

  if (!res.ok) {
    await throwChatHttpError(res);
  }

  return (await res.json()) as BatchChatResponse;
}

export async function uploadDocument(
  file: File,
  sessionIdOverride?: string | null,
  replaceDocumentId?: string | null,
  metadata?: DocumentScalarMetadata | null,
): Promise<{ documentId: string; statusEndpoint: string; queuePosition?: number }> {
  const sessionId =
    sessionIdOverride !== undefined ? sessionIdOverride : getSessionId();
  const formData = new FormData();
  formData.append("file", file);
  if (replaceDocumentId) {
    formData.append("replace_document_id", replaceDocumentId);
  }
  if (metadata != null && Object.keys(metadata).length > 0) {
    formData.append("metadata", JSON.stringify(metadata));
  }
  
  const headers: Record<string, string> = { ...authHeaders() };
  if (sessionId !== null) {
    headers["X-Session-Id"] = sessionId;
  }

  const res = await fetch(`${API_BASE}/upload`, {
    method: "POST",
    headers,
    body: formData,
  });
  
  if (!res.ok) {
    throw await backendApiErrorFromResponse(
      res,
      res.status === 429 ? RATE_LIMITED_MESSAGE : "Upload failed. Please try again."
    );
  }
  const data = await res.json();
  const documentId = data?.document_id as string | undefined;
  const statusEndpoint = data?.status_endpoint as string | undefined;
  const queuePosition =
    typeof data?.queue_position === "number" ? data.queue_position : undefined;
  if (!documentId || !statusEndpoint) {
    throw new Error("Invalid upload response from server.");
  }
  return { documentId, statusEndpoint, queuePosition };
}

export type SessionResponse = {
  id: string;
  tenant_id?: string | null;
  created_at: string;
  last_active: string;
  metadata: Record<string, unknown>;
  document_ids: string[];
  display_label: string;
};

export type SessionListResponse = {
  sessions: SessionResponse[];
};

function parseDisplayLabel(value: unknown): string {
  return typeof value === "string" && value.length > 0 ? value : "New session";
}

function parseSessionResponse(data: unknown): SessionResponse {
  if (!data || typeof data !== "object") {
    throw new ChatError("unexpected", "Invalid session response from server.");
  }
  const record = data as Record<string, unknown>;
  const id = record.id;
  const createdAt = record.created_at;
  const lastActive = record.last_active;
  if (typeof id !== "string" || typeof createdAt !== "string" || typeof lastActive !== "string") {
    throw new ChatError("unexpected", "Invalid session response from server.");
  }
  return {
    id,
    tenant_id: typeof record.tenant_id === "string" ? record.tenant_id : null,
    created_at: createdAt,
    last_active: lastActive,
    metadata:
      record.metadata && typeof record.metadata === "object" && !Array.isArray(record.metadata)
        ? (record.metadata as Record<string, unknown>)
        : {},
    document_ids: Array.isArray(record.document_ids)
      ? record.document_ids.filter((item): item is string => typeof item === "string")
      : [],
    display_label: parseDisplayLabel(record.display_label),
  };
}

async function sessionFetch(
  path: string,
  init: RequestInit
): Promise<Response> {
  try {
    return await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: {
        ...authHeaders(),
        ...(init.headers ?? {}),
      },
    });
  } catch {
    throw new ChatError(
      "backend_unreachable",
      BACKEND_UNREACHABLE_MESSAGE
    );
  }
}

export async function createSession(sessionId?: string): Promise<SessionResponse> {
  const body: Record<string, string> = {};
  if (sessionId) {
    body.session_id = sessionId;
  }

  const res = await sessionFetch("/sessions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  if (!res.ok) {
    await throwChatHttpError(res);
  }

  return parseSessionResponse(await res.json());
}

export async function listSessions(): Promise<SessionListResponse> {
  const res = await sessionFetch("/sessions", { method: "GET" });

  if (!res.ok) {
    await throwChatHttpError(res);
  }

  const data = (await res.json()) as { sessions?: unknown };
  const sessions = Array.isArray(data.sessions)
    ? data.sessions.map(parseSessionResponse)
    : [];

  return { sessions };
}

export async function getSession(sessionId: string): Promise<SessionResponse> {
  const res = await sessionFetch(
    `/sessions/${encodeURIComponent(sessionId)}`,
    { method: "GET" }
  );

  if (!res.ok) {
    await throwChatHttpError(res);
  }

  return parseSessionResponse(await res.json());
}

export async function deleteSession(sessionId: string): Promise<void> {
  const res = await sessionFetch(
    `/sessions/${encodeURIComponent(sessionId)}`,
    { method: "DELETE" }
  );

  if (res.status === 204 || res.status === 404) {
    return;
  }

  if (!res.ok) {
    await throwChatHttpError(res);
  }
}

export type SessionHistoryMessage = {
  id: string;
  role: "user" | "assistant" | string;
  content: string;
  created_at?: string | null;
  /**
   * Answer-time citation snapshot. `null` is a user row or a pre-snapshot
   * assistant row. Omitted means the payload had no `sources` field.
   */
  sources?: ChatSource[] | null;
};

export type SessionHistoryResponse = {
  messages: SessionHistoryMessage[];
};

function parseFiniteNumber(value: unknown): number | undefined {
  if (typeof value !== "number" || !Number.isFinite(value)) return undefined;
  return value;
}

const HISTORY_SOURCE_NUMBER_KEYS = [
  "page_number",
  "page_end",
  "chunk_index",
  "score",
  "vector_score",
  "full_text_score",
  "rrf_score",
  "reranker_score",
  "rerank_order",
] as const;

function parseHistorySource(value: unknown): ChatSource | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  const record = value as Record<string, unknown>;
  if (typeof record.file_name !== "string" || record.file_name.trim() === "") {
    return null;
  }

  const source: ChatSource = { file_name: record.file_name };
  for (const key of HISTORY_SOURCE_NUMBER_KEYS) {
    const parsed = parseFiniteNumber(record[key]);
    if (parsed !== undefined) source[key] = parsed;
  }
  if (typeof record.score_type === "string" && record.score_type.trim() !== "") {
    source.score_type = record.score_type;
  }
  return source;
}

/**
 * History snapshots are answer-time JSON. A missing field, null, or a
 * non-array is an empty citation, not a failed transcript.
 */
function parseHistorySources(value: unknown): ChatSource[] | null | undefined {
  if (value === undefined) return undefined;
  if (!Array.isArray(value)) return null;
  const sources: ChatSource[] = [];
  for (const item of value) {
    const source = parseHistorySource(item);
    if (source) sources.push(source);
  }
  return sources;
}

function parseSessionHistoryMessage(data: unknown): SessionHistoryMessage {
  if (!data || typeof data !== "object") {
    throw new ChatError("unexpected", "Invalid session history response from server.");
  }
  const record = data as Record<string, unknown>;
  const id = record.id;
  const role = record.role;
  const content = record.content;
  if (typeof id !== "string" || typeof role !== "string" || typeof content !== "string") {
    throw new ChatError("unexpected", "Invalid session history response from server.");
  }
  const sources = parseHistorySources(record.sources);
  return {
    id,
    role,
    content,
    created_at: typeof record.created_at === "string" ? record.created_at : null,
    ...(sources !== undefined ? { sources } : {}),
  };
}

export async function getSessionHistory(sessionId: string): Promise<SessionHistoryResponse> {
  const res = await sessionFetch(
    `/sessions/${encodeURIComponent(sessionId)}/history`,
    { method: "GET" }
  );

  if (!res.ok) {
    await throwChatHttpError(res);
  }

  const data = (await res.json()) as { messages?: unknown };
  const messages = Array.isArray(data.messages)
    ? data.messages.map(parseSessionHistoryMessage)
    : [];

  return { messages };
}

/**
 * Record thumbs on a stored assistant message.
 * An empty comment is omitted. This does not start a new retrieval.
 */
export async function submitAnswerFeedback(input: {
  sessionId: string;
  messageId: string;
  rating: 1 | -1;
  comment?: string;
}): Promise<void> {
  const comment = input.comment?.trim() ?? "";
  const body: Record<string, string | number> = {
    type: "answer",
    rating: input.rating,
    session_id: input.sessionId,
    message_id: input.messageId,
  };
  if (comment) {
    body.comment = comment;
  }

  let res: Response;
  try {
    res = await fetch(`${API_BASE}/feedback`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...authHeaders(),
      },
      body: JSON.stringify(body),
    });
  } catch {
    throw new ChatError(
      "backend_unreachable",
      BACKEND_UNREACHABLE_MESSAGE
    );
  }

  if (!res.ok) {
    await throwChatHttpError(res);
  }
}
