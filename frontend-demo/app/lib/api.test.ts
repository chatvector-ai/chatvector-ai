import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import {
  sendMessage,
  sendMessageStream,
  parseRetrievalDebug,
  sendBatchMessage,
  sendConfigurationCompareBatchMessage,
  sendSynthesizedBatchMessage,
  fetchRetrievalDiscovery,
  parseRetrievalDiscoveryDefaults,
  ChatError,
  StreamingDisabledError,
  getDocumentStatus,
  uploadDocument,
  listDocuments,
  deleteDocument,
  createSession,
  listSessions,
  deleteSession,
  getSessionHistory,
  getSession,
  submitAnswerFeedback,
  API_BASE,
} from "./api";
import { BackendApiError } from "./apiErrors";

const MOCK_RESPONSE = {
  question: "What is RAG?",
  chunks: 3,
  answer: "RAG stands for Retrieval-Augmented Generation.",
  sources: [
    { file_name: "doc.pdf", page_number: 1, chunk_index: 0, score: 0.91 },
  ],
  latency_ms: 2100,
  model: "gemini-2.5-flash",
  doc_id: "doc-123",
};

vi.mock("./session", () => ({ getSessionId: () => "test-session-id" }));

describe("fetchRetrievalDiscovery", () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("parses preset_names and reranker_providers from GET /retrieval/presets", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          preset_names: ["alpha", "beta"],
          reranker_providers: ["similarity"],
        }),
        { status: 200 }
      )
    );

    await expect(fetchRetrievalDiscovery()).resolves.toEqual({
      presets: ["alpha", "beta"],
      reranker_providers: ["similarity"],
    });
    expect(globalThis.fetch).toHaveBeenCalledWith(
      expect.stringContaining("/retrieval/presets"),
      expect.objectContaining({ headers: expect.any(Object) })
    );
  });

  it("accepts legacy presets key when preset_names is absent", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          presets: ["gamma"],
          reranker_providers: ["cohere", "similarity"],
        }),
        { status: 200 }
      )
    );

    await expect(fetchRetrievalDiscovery()).resolves.toEqual({
      presets: ["gamma"],
      reranker_providers: ["cohere", "similarity"],
    });
  });

  it("parses defaults object when present in discovery response", async () => {
    const defaults = {
      scope: "session",
      match_count: 5,
      history_aware_retrieval: true,
      retrieval_history_window: 6,
      generation_history_window: 10,
      hybrid_enabled: false,
      reranking_enabled: false,
      reranker_provider: "similarity",
      query_transformation_enabled: false,
      query_transformation_strategy: "rewrite",
      max_context_chars: 8000,
    };
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          preset_names: ["eval_hybrid"],
          reranker_providers: ["similarity"],
          defaults,
        }),
        { status: 200 }
      )
    );

    await expect(fetchRetrievalDiscovery()).resolves.toEqual({
      presets: ["eval_hybrid"],
      reranker_providers: ["similarity"],
      defaults,
    });
  });

  it("tolerates absence of defaults (older backend)", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          preset_names: ["eval_hybrid"],
          reranker_providers: ["similarity"],
        }),
        { status: 200 }
      )
    );

    const result = await fetchRetrievalDiscovery();
    expect(result.presets).toEqual(["eval_hybrid"]);
    expect(result.reranker_providers).toEqual(["similarity"]);
    expect(result.defaults).toBeUndefined();
  });

  it("tolerates malformed defaults (non-object or empty)", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          preset_names: ["eval_hybrid"],
          reranker_providers: ["similarity"],
          defaults: "invalid",
        }),
        { status: 200 }
      )
    );

    const result = await fetchRetrievalDiscovery();
    expect(result.presets).toEqual(["eval_hybrid"]);
    expect(result.defaults).toBeUndefined();
  });

  it("falls back when the request fails", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(null, { status: 503 })
    );

    await expect(fetchRetrievalDiscovery()).resolves.toEqual({
      presets: [],
      reranker_providers: ["similarity"],
    });
  });
});

describe("parseRetrievalDiscoveryDefaults", () => {
  it("returns parsed fields when valid object with properties is passed", () => {
    const raw = {
      scope: "session",
      match_count: 5,
      history_aware_retrieval: true,
      retrieval_history_window: 4,
      generation_history_window: 8,
      hybrid_enabled: true,
      reranking_enabled: false,
      reranker_provider: "similarity",
      query_transformation_enabled: false,
      query_transformation_strategy: "rewrite",
      max_context_chars: 16000,
    };
    expect(parseRetrievalDiscoveryDefaults(raw)).toEqual(raw);
  });

  it("returns undefined for absent, null, primitive, or array input", () => {
    expect(parseRetrievalDiscoveryDefaults(undefined)).toBeUndefined();
    expect(parseRetrievalDiscoveryDefaults(null)).toBeUndefined();
    expect(parseRetrievalDiscoveryDefaults("string")).toBeUndefined();
    expect(parseRetrievalDiscoveryDefaults(123)).toBeUndefined();
    expect(parseRetrievalDiscoveryDefaults([1, 2, 3])).toBeUndefined();
    expect(parseRetrievalDiscoveryDefaults({})).toBeUndefined();
  });

  it("filters out invalid property types while retaining valid ones", () => {
    const raw = {
      history_aware_retrieval: "not a boolean",
      retrieval_history_window: 3,
      generation_history_window: "not a number",
    };
    expect(parseRetrievalDiscoveryDefaults(raw)).toEqual({
      retrieval_history_window: 3,
    });
  });
});

describe("sendMessage", () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("returns parsed response on success", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(JSON.stringify(MOCK_RESPONSE), { status: 200 })
    );

    const result = await sendMessage("What is RAG?", "doc-123");

    expect(result).toEqual(MOCK_RESPONSE);
    expect(globalThis.fetch).toHaveBeenCalledWith(
      expect.stringContaining("/chat"),
      expect.objectContaining({
        method: "POST",
        headers: { 
          "Content-Type": "application/json",
          "X-Session-Id": "test-session-id",
        },
        body: JSON.stringify({
          question: "What is RAG?",
          doc_id: "doc-123",
          session_id: "test-session-id",
        }),
      })
    );
  });

  it("omits debug_retrieval when debugRetrieval is not enabled", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(JSON.stringify(MOCK_RESPONSE), { status: 200 })
    );

    await sendMessage("q", "doc-123");

    const call = vi.mocked(globalThis.fetch).mock.calls[0];
    const body = JSON.parse((call[1] as RequestInit).body as string) as Record<
      string,
      unknown
    >;
    expect(body).not.toHaveProperty("debug_retrieval");
  });

  it("sends debug_retrieval when debugRetrieval is true", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(JSON.stringify(MOCK_RESPONSE), { status: 200 })
    );

    await sendMessage("q", "doc-123", {
      debugRetrieval: true,
      retrieval: { explicit: { matchCount: 7, scope: "tenant" } },
    });

    expect(globalThis.fetch).toHaveBeenCalledWith(
      expect.stringContaining("/chat"),
      expect.objectContaining({
        body: JSON.stringify({
          question: "q",
          doc_id: "doc-123",
          session_id: "test-session-id",
          scope: "tenant",
          match_count: 7,
          debug_retrieval: true,
        }),
      })
    );
  });

  it("sends a nested retrieval preset without implicit overrides", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(JSON.stringify(MOCK_RESPONSE), { status: 200 })
    );

    await sendMessage("q", "doc-123", {
      retrieval: { explicit: { preset: "alpha" } },
    });

    expect(globalThis.fetch).toHaveBeenCalledWith(
      expect.stringContaining("/chat"),
      expect.objectContaining({
        body: JSON.stringify({
          question: "q",
          doc_id: "doc-123",
          session_id: "test-session-id",
          retrieval: { preset: "alpha" },
        }),
      })
    );
  });

  it("surfaces preset_not_found as a ChatError message", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          detail: {
            code: "preset_not_found",
            message: "Unknown retrieval preset 'missing'.",
          },
        }),
        { status: 400 }
      )
    );

    await expect(sendMessage("q", "doc-123", {
      retrieval: { explicit: { preset: "missing" } },
    })).rejects.toMatchObject({
      code: "api_error",
      backendCode: "preset_not_found",
      message: "Unknown retrieval preset 'missing'.",
    });
  });

  it("passes custom scope and match_count when provided", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(JSON.stringify(MOCK_RESPONSE), { status: 200 })
    );

    await sendMessage("What is RAG?", "doc-123", {
      retrieval: { explicit: { matchCount: 12, scope: "tenant" } },
    });

    expect(globalThis.fetch).toHaveBeenCalledWith(
      expect.stringContaining("/chat"),
      expect.objectContaining({
        body: JSON.stringify({
          question: "What is RAG?",
          doc_id: "doc-123",
          session_id: "test-session-id",
          scope: "tenant",
          match_count: 12,
        }),
      })
    );
  });

  it("clamps out-of-range match_count before sending", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(JSON.stringify(MOCK_RESPONSE), { status: 200 })
    );

    await sendMessage("q", "doc-123", {
      retrieval: { explicit: { matchCount: 99 } },
    });

    expect(globalThis.fetch).toHaveBeenCalledWith(
      expect.any(String),
      expect.objectContaining({
        body: JSON.stringify({
          question: "q",
          doc_id: "doc-123",
          session_id: "test-session-id",
          match_count: 20,
        }),
      })
    );
  });

  it.each([
    [
      "llm_missing_api_key",
      "No API key is configured. Check your `LLM_API_KEY` environment variable.",
    ],
    [
      "llm_invalid_api_key",
      "The configured API key was rejected. Verify your `LLM_API_KEY` is correct.",
    ],
    [
      "llm_rate_limited",
      "The LLM provider is rate limiting requests. Try again in a moment.",
    ],
    [
      "llm_timeout_or_connection",
      "The LLM provider timed out. Check your network and try again.",
    ],
    [
      "llm_unexpected",
      "An unexpected error occurred with the LLM provider.",
    ],
  ])("returns full response for %s soft failures", async (code) => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          ...MOCK_RESPONSE,
          status: "error",
          error: { code, message: "Backend provider error." },
        }),
        { status: 200 }
      )
    );

    const result = await sendMessage("q", "doc-123");

    expect(result.status).toBe("error");
    expect(result.error).toEqual({ code, message: "Backend provider error." });
    expect(result.answer).toBe(MOCK_RESPONSE.answer);
    expect(result.sources).toEqual(MOCK_RESPONSE.sources);
    expect(result.chunks).toBe(MOCK_RESPONSE.chunks);
    expect(result.latency_ms).toBe(MOCK_RESPONSE.latency_ms);
    expect(result.model).toBe(MOCK_RESPONSE.model);
  });

  it("falls back to the generic LLM message for unknown soft failure codes", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          ...MOCK_RESPONSE,
          status: "error",
          error: { code: "llm_error", message: "Provider failed." },
        }),
        { status: 200 }
      )
    );

    const result = await sendMessage("q", "doc-123");

    expect(result.status).toBe("error");
    expect(result.error).toEqual({ code: "llm_error", message: "Provider failed." });
    expect(result.answer).toBe(MOCK_RESPONSE.answer);
  });

  it("throws no_document on 404 with structured backend detail", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          detail: {
            code: "document_not_found",
            message: "Document not found.",
          },
        }),
        { status: 404 }
      )
    );

    await expect(sendMessage("q", "bad-id")).rejects.toMatchObject({
      code: "no_document",
      message: "Document not found.",
      backendCode: "document_not_found",
    });
  });

  it("throws no_document with a friendly fallback on bodyless 404", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(null, { status: 404 })
    );

    await expect(sendMessage("q", "bad-id")).rejects.toMatchObject({
      code: "no_document",
      message: "Document not found. It may have been deleted.",
    });
  });

  it("throws api_error with validation field hints on 422", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          detail: {
            code: "validation_error",
            message: "Request validation failed",
            fields: [
              {
                loc: ["body", "question"],
                msg: "ensure this value has at most 2000 characters",
              },
            ],
          },
        }),
        { status: 422 }
      )
    );

    await expect(sendMessage("q", "bad-id")).rejects.toMatchObject({
      code: "api_error",
      backendCode: "validation_error",
      message:
        "Request validation failed\nquestion: ensure this value has at most 2000 characters",
      fields: [
        {
          loc: ["body", "question"],
          msg: "ensure this value has at most 2000 characters",
        },
      ],
    });
  });

  it("throws backend_unreachable on network failure", async () => {
    vi.mocked(globalThis.fetch).mockRejectedValue(new TypeError("fetch failed"));

    await expect(sendMessage("q", "doc-123")).rejects.toThrow(ChatError);
    await expect(sendMessage("q", "doc-123")).rejects.toMatchObject({
      code: "backend_unreachable",
    });
  });

  it("throws api_error with a fallback message on 500", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(null, { status: 500 })
    );

    await expect(sendMessage("q", "doc-123")).rejects.toMatchObject({
      code: "api_error",
      message: "Server error (500). Please try again.",
    });
  });

  it("passes AbortSignal to fetch and rethrows AbortError without wrapping", async () => {
    const controller = new AbortController();
    vi.mocked(globalThis.fetch).mockImplementation((_url, init) => {
      expect(init).toEqual(
        expect.objectContaining({ signal: controller.signal }),
      );
      return Promise.reject(new DOMException("Aborted", "AbortError"));
    });

    controller.abort();

    await expect(
      sendMessage("q", "doc-123", { signal: controller.signal }),
    ).rejects.toMatchObject({ name: "AbortError" });
  });
});

describe("sendBatchMessage", () => {
  const originalFetch = globalThis.fetch;

  const BATCH_RESPONSE = {
    count: 2,
    success_count: 1,
    failure_count: 1,
    results: [
      {
        status: "ok",
        question: "Summary?",
        doc_ids: ["doc-1"],
        chunks: 2,
        answer: "First summary.",
        sources: [{ file_name: "a.pdf", page_number: 1, chunk_index: 0, score: 0.77 }],
        latency_ms: 1800,
        model: "gemini-2.5-flash",
        session_id: "sess-1",
      },
      {
        status: "error",
        question: "Summary?",
        doc_ids: ["doc-2"],
        chunks: 1,
        answer: "Partial answer.",
        sources: [{ file_name: "b.pdf", page_number: 3, chunk_index: 2, score: 0.64 }],
        latency_ms: 2200,
        model: "gemini-2.5-flash",
        error: { code: "llm_rate_limited", message: "Slow down." },
      },
    ],
  };

  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("sends one query item per document and returns parsed results", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(JSON.stringify(BATCH_RESPONSE), { status: 200 })
    );

    const result = await sendBatchMessage("Summary?", ["doc-1", "doc-2"]);

    expect(result).toEqual(BATCH_RESPONSE);
    expect(globalThis.fetch).toHaveBeenCalledWith(
      expect.stringContaining("/chat/batch"),
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          scope: "session",
          queries: [
            { question: "Summary?", doc_ids: ["doc-1"], match_count: 5 },
            { question: "Summary?", doc_ids: ["doc-2"], match_count: 5 },
          ],
          session_id: "test-session-id",
        }),
      })
    );
  });

  it("sends batch-level scope when provided", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(JSON.stringify(BATCH_RESPONSE), { status: 200 })
    );

    await sendBatchMessage("Summary?", ["doc-1"], {
      matchCount: 8,
      scope: "tenant",
    });

    expect(globalThis.fetch).toHaveBeenCalledWith(
      expect.stringContaining("/chat/batch"),
      expect.objectContaining({
        body: JSON.stringify({
          scope: "tenant",
          queries: [
            { question: "Summary?", doc_ids: ["doc-1"], match_count: 8 },
          ],
          session_id: "test-session-id",
        }),
      })
    );
  });

  it("throws backend_unreachable on network failure", async () => {
    vi.mocked(globalThis.fetch).mockRejectedValue(new TypeError("fetch failed"));

    await expect(sendBatchMessage("q", ["doc-1"])).rejects.toMatchObject({
      name: "ChatError",
      code: "backend_unreachable",
    });
  });

  it("throws rate_limited with the backend message on 429", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          detail: {
            code: "rate_limited",
            message: "Too many requests. Please slow down.",
          },
        }),
        { status: 429 }
      )
    );

    await expect(sendBatchMessage("q", ["doc-1"])).rejects.toMatchObject({
      name: "ChatError",
      code: "rate_limited",
      message: "Too many requests. Please slow down.",
      backendCode: "rate_limited",
    });
  });

  it("throws rate_limited with a friendly fallback on bodyless 429", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(null, { status: 429 })
    );

    await expect(sendBatchMessage("q", ["doc-1"])).rejects.toMatchObject({
      code: "rate_limited",
      message: "Too many requests — please wait a moment and try again.",
    });
  });

  it("throws api_error with a fallback message on a 500 response", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(new Response(null, { status: 500 }));

    await expect(sendBatchMessage("q", ["doc-1"])).rejects.toMatchObject({
      name: "ChatError",
      code: "api_error",
      message: "Server error (500). Please try again.",
    });
  });
});

describe("sendSynthesizedBatchMessage", () => {
  const originalFetch = globalThis.fetch;

  const SYNTHESIZED_RESPONSE = {
    count: 1,
    success_count: 1,
    failure_count: 0,
    results: [
      {
        status: "ok",
        question: "Cross-doc question?",
        doc_ids: ["doc-1", "doc-2", "doc-3"],
        chunks: 5,
        answer: "Combined synthesized answer.",
        sources: [
          { file_name: "a.pdf", page_number: 1, chunk_index: 0, score: 0.88 },
          { file_name: "b.pdf", page_number: 2, chunk_index: 1, score: 0.74 },
        ],
        latency_ms: 2400,
        model: "gemini-2.5-flash",
        session_id: "sess-1",
      },
    ],
  };

  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("sends one query item with all doc_ids and returns parsed results", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(JSON.stringify(SYNTHESIZED_RESPONSE), { status: 200 })
    );

    const result = await sendSynthesizedBatchMessage("Cross-doc question?", [
      "doc-1",
      "doc-2",
      "doc-3",
    ]);

    expect(result).toEqual(SYNTHESIZED_RESPONSE);
    expect(globalThis.fetch).toHaveBeenCalledWith(
      expect.stringContaining("/chat/batch"),
      expect.objectContaining({
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Session-Id": "test-session-id",
        },
        body: JSON.stringify({
          scope: "session",
          queries: [
            {
              question: "Cross-doc question?",
              doc_ids: ["doc-1", "doc-2", "doc-3"],
              match_count: 5,
            },
          ],
          session_id: "test-session-id",
        }),
      })
    );
  });
});

describe("sendConfigurationCompareBatchMessage", () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("sends two query items with debug_retrieval and sparse overrides", async () => {
    const response = {
      count: 2,
      success_count: 2,
      failure_count: 0,
      results: [
        {
          status: "ok",
          question: "Q?",
          doc_ids: ["doc-1"],
          answer: "A",
        },
        {
          status: "ok",
          question: "Q?",
          doc_ids: ["doc-1"],
          answer: "B",
        },
      ],
    };
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(JSON.stringify(response), { status: 200 }),
    );

    const {
      createEmptyRetrievalOverrideDraft,
      setRetrievalOverride,
    } = await import("./retrievalRequestOverrides");

    let configA = createEmptyRetrievalOverrideDraft();
    configA = setRetrievalOverride(configA, "hybrid_enabled", true);
    let configB = createEmptyRetrievalOverrideDraft();
    configB = setRetrievalOverride(configB, "match_count", 9);

    await sendConfigurationCompareBatchMessage("Q?", ["doc-1"], configA, configB);

    expect(globalThis.fetch).toHaveBeenCalledWith(
      expect.stringContaining("/chat/batch"),
      expect.objectContaining({
        body: JSON.stringify({
          debug_retrieval: true,
          queries: [
            {
              question: "Q?",
              doc_ids: ["doc-1"],
              hybrid_enabled: true,
            },
            {
              question: "Q?",
              doc_ids: ["doc-1"],
              match_count: 9,
            },
          ],
          session_id: "test-session-id",
        }),
      }),
    );
  });
});

describe("uploadDocument", () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("throws BackendApiError with structured backend detail", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          detail: {
            code: "unsupported_file_type",
            message: "Only PDF and TXT files are supported.",
          },
        }),
        { status: 422 }
      )
    );

    const file = new File(["content"], "test.exe", {
      type: "application/octet-stream",
    });

    await expect(uploadDocument(file)).rejects.toMatchObject({
      name: "BackendApiError",
      message: "Only PDF and TXT files are supported.",
      httpStatus: 422,
      parsed: {
        code: "unsupported_file_type",
        message: "Only PDF and TXT files are supported.",
      },
    });
    await expect(uploadDocument(file)).rejects.toBeInstanceOf(BackendApiError);
  });

  it("throws rate_limited with a friendly fallback on bodyless 429", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(null, { status: 429 })
    );

    const file = new File(["content"], "test.pdf", { type: "application/pdf" });

    await expect(uploadDocument(file)).rejects.toMatchObject({
      name: "BackendApiError",
      message: "Too many requests — please wait a moment and try again.",
      httpStatus: 429,
    });
  });

  it("sends X-Session-Id when a session override is provided", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          document_id: "doc-1",
          status_endpoint: "/documents/doc-1/status",
        }),
        { status: 202 }
      )
    );

    const file = new File(["content"], "test.pdf", { type: "application/pdf" });
    await uploadDocument(file, "sess-123");

    expect(globalThis.fetch).toHaveBeenCalledWith(
      expect.stringContaining("/upload"),
      expect.objectContaining({
        headers: expect.objectContaining({
          "X-Session-Id": "sess-123",
        }),
      })
    );
  });

  it("appends replace_document_id to FormData when replaceDocumentId is provided", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          document_id: "doc-2",
          status_endpoint: "/documents/doc-2/status",
        }),
        { status: 202 }
      )
    );

    const file = new File(["content"], "replacement.pdf", {
      type: "application/pdf",
    });
    await uploadDocument(file, "sess-123", "doc-1");

    const [, init] = vi.mocked(globalThis.fetch).mock.calls[0];
    const formData = init?.body as FormData;
    expect(formData).toBeInstanceOf(FormData);
    expect(formData.get("replace_document_id")).toBe("doc-1");
    expect(formData.get("file")).toBeInstanceOf(File);
  });

  it("omits metadata from FormData when metadata is not provided", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          document_id: "doc-1",
          status_endpoint: "/documents/doc-1/status",
        }),
        { status: 202 }
      )
    );

    const file = new File(["content"], "initial.pdf", {
      type: "application/pdf",
    });
    await uploadDocument(file, "sess-123");

    const [, init] = vi.mocked(globalThis.fetch).mock.calls[0];
    const formData = init?.body as FormData;
    expect(formData.get("metadata")).toBeNull();
  });

  it("sends metadata as a JSON multipart field when provided", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          document_id: "doc-1",
          status_endpoint: "/documents/doc-1/status",
        }),
        { status: 202 }
      )
    );

    const file = new File(["content"], "legal.pdf", { type: "application/pdf" });
    await uploadDocument(file, "sess-123", null, { department: "legal" });

    const [, init] = vi.mocked(globalThis.fetch).mock.calls[0];
    const formData = init?.body as FormData;
    expect(formData.get("metadata")).toBe(JSON.stringify({ department: "legal" }));
  });

  it("omits replace_document_id from FormData when replaceDocumentId is not provided", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          document_id: "doc-1",
          status_endpoint: "/documents/doc-1/status",
        }),
        { status: 202 }
      )
    );

    const file = new File(["content"], "initial.pdf", {
      type: "application/pdf",
    });
    await uploadDocument(file, "sess-123");

    const [, init] = vi.mocked(globalThis.fetch).mock.calls[0];
    const formData = init?.body as FormData;
    expect(formData).toBeInstanceOf(FormData);
    expect(formData.get("replace_document_id")).toBeNull();
  });
});

describe("listDocuments", () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("returns tenant-scoped document summaries", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          tenant_id: "dev",
          documents: [
            {
              document_id: "doc-1",
              file_name: "japan.txt",
              status: "completed",
              created_at: "2026-01-01T00:00:00",
              updated_at: "2026-01-01T00:01:00",
            },
          ],
        }),
        { status: 200 }
      )
    );

    await expect(listDocuments()).resolves.toEqual({
      tenant_id: "dev",
      documents: [
        {
          document_id: "doc-1",
          file_name: "japan.txt",
          status: "completed",
          created_at: "2026-01-01T00:00:00",
          updated_at: "2026-01-01T00:01:00",
        },
      ],
    });

    expect(globalThis.fetch).toHaveBeenCalledWith(
      expect.stringContaining("/documents"),
      expect.objectContaining({ headers: expect.any(Object) })
    );
  });

  it("throws BackendApiError on non-OK response", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(JSON.stringify({ detail: "Unauthorized" }), { status: 401 })
    );

    await expect(listDocuments()).rejects.toBeInstanceOf(BackendApiError);
  });

  it("keeps metadata and status_detail from document summaries", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          tenant_id: "dev",
          documents: [
            {
              document_id: "doc-1",
              file_name: "japan.txt",
              status: "completed",
              metadata: { department: "legal", year: 2026 },
              status_detail: "replacement_in_progress",
            },
          ],
        }),
        { status: 200 }
      )
    );

    await expect(listDocuments()).resolves.toEqual({
      tenant_id: "dev",
      documents: [
        {
          document_id: "doc-1",
          file_name: "japan.txt",
          status: "completed",
          created_at: null,
          updated_at: null,
          metadata: { department: "legal", year: 2026 },
          status_detail: "replacement_in_progress",
        },
      ],
    });
  });

  it("keeps error on document summaries without dropping metadata", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          tenant_id: "dev",
          documents: [
            {
              document_id: "doc-1",
              file_name: "bad.txt",
              status: "failed",
              metadata: { dept: "legal" },
              error: { stage: "parse", message: "invalid" },
            },
          ],
        }),
        { status: 200 }
      )
    );

    await expect(listDocuments()).resolves.toEqual({
      tenant_id: "dev",
      documents: [
        {
          document_id: "doc-1",
          file_name: "bad.txt",
          status: "failed",
          created_at: null,
          updated_at: null,
          metadata: { dept: "legal" },
          error: { stage: "parse", message: "invalid" },
        },
      ],
    });
  });
});

describe("deleteDocument", () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("returns gone for 204 and 404 responses", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValueOnce(
      new Response(null, { status: 204 })
    );
    await expect(deleteDocument("doc-1")).resolves.toEqual({ status: "gone" });

    vi.mocked(globalThis.fetch).mockResolvedValueOnce(
      new Response(null, { status: 404 })
    );
    await expect(deleteDocument("doc-1")).resolves.toEqual({ status: "gone" });
  });

  it("returns conflict with structured backend detail on 409", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          detail: {
            code: "document_in_use",
            message: "Document cannot be deleted while in 'processing' state.",
          },
        }),
        { status: 409 }
      )
    );

    await expect(deleteDocument("doc-1")).resolves.toEqual({
      status: "conflict",
      message: "Document cannot be deleted while in 'processing' state.",
    });
  });

  it("returns error with a fallback message on unexpected failures", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(null, { status: 500 })
    );

    await expect(deleteDocument("doc-1")).resolves.toEqual({
      status: "error",
      message: "Could not remove the document. Try again.",
    });
  });
});

describe("getDocumentStatus", () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("throws DocumentNotFoundError with a friendly fallback on bodyless 404", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(null, { status: 404 })
    );

    await expect(getDocumentStatus("/documents/doc-123/status")).rejects.toMatchObject({
      name: "DocumentNotFoundError",
      message: "Document not found.",
    });
  });

  it("returns numeric chunk progress from polling responses", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          status: "embedding",
          stage: "embedding",
          chunks: { processed: 0, total: 24 },
        }),
        { status: 200 }
      )
    );

    await expect(getDocumentStatus("/documents/doc-123/status")).resolves.toEqual({
      status: "embedding",
      stage: "embedding",
      chunks: { processed: 0, total: 24 },
    });
  });

  it("drops malformed chunk progress instead of passing it to the UI", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          status: "embedding",
          stage: "embedding",
          chunks: { processed: "0", total: "24" },
        }),
        { status: 200 }
      )
    );

    await expect(getDocumentStatus("/documents/doc-123/status")).resolves.toEqual({
      status: "embedding",
      stage: "embedding",
    });
  });

  it("parses queue_position from queued status responses", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          status: "queued",
          stage: "queued",
          queue_position: 3,
        }),
        { status: 200 }
      )
    );

    await expect(getDocumentStatus("/documents/doc-123/status")).resolves.toEqual({
      status: "queued",
      stage: "queued",
      queue_position: 3,
    });
  });

  it("returns file_name when the status payload includes one", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          status: "completed",
          file_name: "notes.txt",
          chunks: { processed: 1, total: 1 },
        }),
        { status: 200 }
      )
    );

    await expect(getDocumentStatus("/documents/doc-123/status")).resolves.toEqual({
      status: "completed",
      file_name: "notes.txt",
      chunks: { processed: 1, total: 1 },
    });
  });

  it("parses scalar metadata from status responses", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          status: "completed",
          file_name: "notes.txt",
          metadata: { department: "legal", year: 2026, active: true },
        }),
        { status: 200 }
      )
    );

    await expect(getDocumentStatus("/documents/doc-123/status")).resolves.toEqual({
      status: "completed",
      file_name: "notes.txt",
      metadata: { department: "legal", year: 2026, active: true },
    });
  });

  it("drops non-scalar metadata from status responses", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          status: "completed",
          metadata: { nested: { bad: true } },
        }),
        { status: 200 }
      )
    );

    const result = await getDocumentStatus("/documents/doc-123/status");
    expect(result.metadata).toBeUndefined();
  });

  it("omits a missing or blank file_name", async () => {
    for (const fileName of [undefined, "", "   "]) {
      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(
          JSON.stringify({
            status: "embedding",
            stage: "embedding",
            ...(fileName === undefined ? {} : { file_name: fileName }),
          }),
          { status: 200 }
        )
      );

      const result = await getDocumentStatus("/documents/doc-123/status");
      expect(result.file_name).toBeUndefined();
      expect(result.status).toBe("embedding");
    }
  });

  it("drops queue_position when absent so non-queued responses stay clean", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          status: "embedding",
          stage: "embedding",
        }),
        { status: 200 }
      )
    );

    await expect(getDocumentStatus("/documents/doc-123/status")).resolves.toEqual({
      status: "embedding",
      stage: "embedding",
    });
  });

  it("drops malformed queue_position values", async () => {
    for (const bad of [0, -1, 1.5, "3", null, true]) {
      vi.mocked(globalThis.fetch).mockResolvedValue(
        new Response(
          JSON.stringify({
            status: "queued",
            stage: "queued",
            queue_position: bad,
          }),
          { status: 200 }
        )
      );

      const result = await getDocumentStatus("/documents/doc-123/status");
      expect(result.queue_position).toBeUndefined();
    }
  });

  it("surfaces a queue_position that drops from 3 to 1 across polls", async () => {
    // First poll: upload returned position 3, still queued.
    vi.mocked(globalThis.fetch).mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          status: "queued",
          stage: "queued",
          queue_position: 3,
        }),
        { status: 200 }
      )
    );
    await expect(getDocumentStatus("/documents/doc-123/status")).resolves.toEqual({
      status: "queued",
      stage: "queued",
      queue_position: 3,
    });

    // Second poll: queue has advanced, position is now 1.
    vi.mocked(globalThis.fetch).mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          status: "queued",
          stage: "queued",
          queue_position: 1,
        }),
        { status: 200 }
      )
    );
    await expect(getDocumentStatus("/documents/doc-123/status")).resolves.toEqual({
      status: "queued",
      stage: "queued",
      queue_position: 1,
    });
  });

  it("preserves status_detail and error during and after in-place replacement", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          status: "completed",
          status_detail: "replacement_in_progress",
          queue_position: 2,
        }),
        { status: 200 }
      )
    );
    await expect(getDocumentStatus("/documents/doc-123/status")).resolves.toEqual({
      status: "completed",
      status_detail: "replacement_in_progress",
      queue_position: 2,
    });

    vi.mocked(globalThis.fetch).mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          status: "completed",
          status_detail: "replacement_failed",
          error: { stage: "embedding", message: "Embedding provider failed" },
        }),
        { status: 200 }
      )
    );
    await expect(getDocumentStatus("/documents/doc-123/status")).resolves.toEqual({
      status: "completed",
      status_detail: "replacement_failed",
      error: { stage: "embedding", message: "Embedding provider failed" },
    });
  });
});

// ---------------------------------------------------------------------------
// sendMessageStream
// ---------------------------------------------------------------------------

/** Create a ReadableStream that emits raw SSE text. */
function createSSEStream(events: string): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      controller.enqueue(encoder.encode(events));
      controller.close();
    },
  });
}

describe("parseRetrievalDebug", () => {
  it("retains unknown backend keys", () => {
    const parsed = parseRetrievalDebug({
      original_query: "q",
      history_resolution_skipped_reason: "standalone",
      effective_retrieval_query: "resolved q",
      timing_ms: { retrieval: 12 },
      reranker: { fallback_reason: "quota" },
      future_backend_key: { nested: true },
    });
    expect(parsed).toEqual({
      original_query: "q",
      history_resolution_skipped_reason: "standalone",
      effective_retrieval_query: "resolved q",
      timing_ms: { retrieval: 12 },
      reranker: { fallback_reason: "quota" },
      future_backend_key: { nested: true },
    });
  });

  it("retains history window and truncation diagnostics", () => {
    const parsed = parseRetrievalDebug({
      history_resolution_applied: true,
      history_resolution_latency_ms: 42,
      history_considered: [{ role: "user", content_preview: "prior turn" }],
      history_window: { retrieval: 2, generation: 4 },
      history_truncation: {
        retrieval_messages_dropped: 6,
        generation_messages_dropped: 2,
        generation_chars_truncated: false,
        preview_truncated: true,
        max_context_chars: 8000,
      },
      history_config_applied: {
        retrieval_history_window: { value: 2, source: "request" },
      },
    });
    expect(parsed?.history_window).toEqual({ retrieval: 2, generation: 4 });
    expect(parsed?.history_truncation).toEqual({
      retrieval_messages_dropped: 6,
      generation_messages_dropped: 2,
      generation_chars_truncated: false,
      preview_truncated: true,
      max_context_chars: 8000,
    });
    expect(parsed?.history_resolution_latency_ms).toBe(42);
    expect(parsed?.history_considered).toEqual([
      { role: "user", content_preview: "prior turn" },
    ]);
    expect(parsed?.history_config_applied).toEqual({
      retrieval_history_window: { value: 2, source: "request" },
    });
  });

  it("returns undefined for non-objects", () => {
    expect(parseRetrievalDebug(null)).toBeUndefined();
    expect(parseRetrievalDebug([])).toBeUndefined();
  });
});

describe("sendMessageStream", () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("yields token, complete, and done events from a successful stream", async () => {
    const sseBody = [
      'event: token\ndata: "Hello"\n\n',
      'event: token\ndata: " world"\n\n',
      'event: complete\ndata: {"type":"complete","sources":[],"latency_ms":200,"model":"m"}\n\n',
      'event: done\ndata: [DONE]\n\n',
    ].join("");

    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(createSSEStream(sseBody), {
        status: 200,
        headers: { "Content-Type": "text/event-stream" },
      })
    );

    const events = [];
    for await (const event of sendMessageStream("q", "doc-123")) {
      events.push(event);
    }

    expect(events).toEqual([
      { type: "token", text: "Hello" },
      { type: "token", text: " world" },
      {
        type: "complete",
        sources: [],
        latency_ms: 200,
        model: "m",
        _raw: { type: "complete", sources: [], latency_ms: 200, model: "m" },
      },
      { type: "done" },
    ]);
  });

  it("sends correct headers and body", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(createSSEStream("event: done\ndata: [DONE]\n\n"), {
        status: 200,
      })
    );

    // eslint-disable-next-line @typescript-eslint/no-unused-vars
    for await (const _ of sendMessageStream("What is RAG?", "doc-123")) {
      // consume
    }

    expect(globalThis.fetch).toHaveBeenCalledWith(
      expect.stringContaining("/chat/stream"),
      expect.objectContaining({
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Session-Id": "test-session-id",
        },
        body: JSON.stringify({
          question: "What is RAG?",
          doc_id: "doc-123",
          session_id: "test-session-id",
        }),
      })
    );
  });

  it("sends debug_retrieval when debugRetrieval is true", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(createSSEStream("event: done\ndata: [DONE]\n\n"), {
        status: 200,
      })
    );

    // eslint-disable-next-line @typescript-eslint/no-unused-vars
    for await (const _ of sendMessageStream("q", "doc-123", { debugRetrieval: true })) {
      // consume
    }

    expect(globalThis.fetch).toHaveBeenCalledWith(
      expect.stringContaining("/chat/stream"),
      expect.objectContaining({
        body: JSON.stringify({
          question: "q",
          doc_id: "doc-123",
          session_id: "test-session-id",
          debug_retrieval: true,
        }),
      })
    );
  });

  it("throws StreamingDisabledError on 400 with streaming_disabled", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          detail: { code: "streaming_disabled", message: "Streaming disabled." },
        }),
        { status: 400 }
      )
    );

    const gen = sendMessageStream("q", "doc-123");
    await expect(gen.next()).rejects.toThrow(StreamingDisabledError);
  });

  it("throws ChatError no_document on 404", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(null, { status: 404 })
    );

    const gen = sendMessageStream("q", "bad-id");
    await expect(gen.next()).rejects.toThrow(ChatError);
    const gen2 = sendMessageStream("q", "bad-id");
    await expect(gen2.next()).rejects.toMatchObject({ code: "no_document" });
  });

  it("throws ChatError backend_unreachable on network failure", async () => {
    vi.mocked(globalThis.fetch).mockRejectedValue(new TypeError("fetch failed"));

    const gen = sendMessageStream("q", "doc-123");
    await expect(gen.next()).rejects.toThrow(ChatError);
    const gen2 = sendMessageStream("q", "doc-123");
    await expect(gen2.next()).rejects.toMatchObject({ code: "backend_unreachable" });
  });

  it("throws ChatError unexpected on 500", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(null, { status: 500 })
    );

    const gen = sendMessageStream("q", "doc-123");
    await expect(gen.next()).rejects.toThrow(ChatError);
  });
});

describe("session API", () => {
  const originalFetch = globalThis.fetch;

  const SESSION_PAYLOAD = {
    id: "session-abc",
    tenant_id: "dev",
    created_at: "2026-01-01T00:00:00Z",
    last_active: "2026-01-01T00:00:00Z",
    metadata: {},
    document_ids: [],
    display_label: "Who approves expenses?",
  };

  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  it("createSession posts to /sessions and returns parsed session", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(JSON.stringify(SESSION_PAYLOAD), { status: 201 })
    );

    const result = await createSession();

    expect(result).toEqual(SESSION_PAYLOAD);
    expect(globalThis.fetch).toHaveBeenCalledWith(
      expect.stringContaining("/sessions"),
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({}),
      })
    );
  });

  it("defaults a missing display_label to New session", async () => {
    const withoutLabel = Object.fromEntries(
      Object.entries(SESSION_PAYLOAD).filter(([key]) => key !== "display_label")
    );
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(JSON.stringify(withoutLabel), { status: 200 })
    );

    const result = await getSession("session-abc");

    expect(result.display_label).toBe("New session");
  });

  it("listSessions returns parsed sessions array", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(JSON.stringify({ sessions: [SESSION_PAYLOAD] }), { status: 200 })
    );

    const result = await listSessions();

    expect(result).toEqual({ sessions: [SESSION_PAYLOAD] });
    expect(globalThis.fetch).toHaveBeenCalledWith(
      expect.stringContaining("/sessions"),
      expect.objectContaining({ method: "GET" })
    );
  });

  it("deleteSession succeeds on 204 and 404", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValueOnce(
      new Response(null, { status: 204 })
    );
    await expect(deleteSession("session-abc")).resolves.toBeUndefined();

    vi.mocked(globalThis.fetch).mockResolvedValueOnce(
      new Response(null, { status: 404 })
    );
    await expect(deleteSession("missing")).resolves.toBeUndefined();
  });

  it("throws backend_unreachable on network failure", async () => {
    vi.mocked(globalThis.fetch).mockRejectedValue(new TypeError("fetch failed"));

    await expect(listSessions()).rejects.toMatchObject({
      code: "backend_unreachable",
    });
  });

  it("getSessionHistory returns parsed messages", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          messages: [
            {
              id: "msg-1",
              role: "user",
              content: "Hello",
              created_at: "2026-01-01T00:00:00Z",
            },
          ],
        }),
        { status: 200 }
      )
    );

    const result = await getSessionHistory("session-abc");

    expect(result.messages).toEqual([
      {
        id: "msg-1",
        role: "user",
        content: "Hello",
        created_at: "2026-01-01T00:00:00Z",
      },
    ]);
    expect(globalThis.fetch).toHaveBeenCalledWith(
      expect.stringContaining("/sessions/session-abc/history"),
      expect.objectContaining({ method: "GET" })
    );
  });

  it("getSessionHistory keeps citation fields and page_end from a source snapshot", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          messages: [
            {
              id: "asst-1",
              role: "assistant",
              content: "Ten days.",
              created_at: "2026-01-01T00:00:00Z",
              model: "gpt-test",
              latency_ms: 1200,
              retrieval_debug: { original_query: "What is the limit?" },
              sources: [
                {
                  document_id: "doc-old",
                  file_name: "handbook-v1.pdf",
                  page_number: 3,
                  page_end: 5,
                  chunk_index: 2,
                  score: 0.91,
                  score_type: "vector",
                  chunk_text: "do not restore this",
                },
                {
                  file_name: "notes.txt",
                  chunk_index: 0,
                  score: 0.4,
                },
                { page_number: 9 },
                null,
              ],
            },
          ],
        }),
        { status: 200 }
      )
    );

    const result = await getSessionHistory("session-abc");

    expect(result.messages).toEqual([
      {
        id: "asst-1",
        role: "assistant",
        content: "Ten days.",
        created_at: "2026-01-01T00:00:00Z",
        sources: [
          {
            file_name: "handbook-v1.pdf",
            page_number: 3,
            page_end: 5,
            chunk_index: 2,
            score: 0.91,
            score_type: "vector",
          },
          {
            file_name: "notes.txt",
            chunk_index: 0,
            score: 0.4,
          },
        ],
      },
    ]);
    expect(result.messages[0]).not.toHaveProperty("model");
    expect(result.messages[0]).not.toHaveProperty("latency_ms");
    expect(result.messages[0]).not.toHaveProperty("retrieval_debug");
    expect(result.messages[0].sources?.[0]).not.toHaveProperty("document_id");
    expect(result.messages[0].sources?.[0]).not.toHaveProperty("chunk_text");
    expect(result.messages[0].sources?.[1]).not.toHaveProperty("page_number");
  });

  it.each([
    ["null snapshot", null],
    ["missing sources field", undefined],
    ["non-array sources", { file_name: "handbook-v1.pdf" }],
  ])("getSessionHistory treats a %s as no citation and does not throw", async (_label, sources) => {
    const message: Record<string, unknown> = {
      id: "asst-1",
      role: "assistant",
      content: "Ten days.",
      created_at: "2026-01-01T00:00:00Z",
    };
    if (sources !== undefined) message.sources = sources;

    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(JSON.stringify({ messages: [message] }), { status: 200 })
    );

    const result = await getSessionHistory("session-abc");

    expect(result.messages).toHaveLength(1);
    expect(result.messages[0].content).toBe("Ten days.");
    if (sources === undefined) {
      expect(result.messages[0]).not.toHaveProperty("sources");
    } else {
      expect(result.messages[0].sources).toBeNull();
    }
  });

  it("getSessionHistory keeps an empty source snapshot as an empty list", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          messages: [
            {
              id: "asst-1",
              role: "assistant",
              content: "No citations.",
              sources: [],
            },
          ],
        }),
        { status: 200 }
      )
    );

    const result = await getSessionHistory("session-abc");

    expect(result.messages[0].sources).toEqual([]);
  });

  it("getSession returns parsed session metadata", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(JSON.stringify(SESSION_PAYLOAD), { status: 200 })
    );

    const result = await getSession("session-abc");

    expect(result).toEqual(SESSION_PAYLOAD);
    expect(globalThis.fetch).toHaveBeenCalledWith(
      expect.stringContaining("/sessions/session-abc"),
      expect.objectContaining({ method: "GET" })
    );
  });
});

describe("submitAnswerFeedback", () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  function requestBody(): Record<string, unknown> {
    const init = vi.mocked(globalThis.fetch).mock.calls[0]?.[1] as RequestInit;
    return JSON.parse(String(init.body)) as Record<string, unknown>;
  }

  it("posts thumbs up for an answer and omits an empty comment", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(JSON.stringify({ id: "fb-1" }), { status: 201 })
    );

    await submitAnswerFeedback({
      sessionId: "session-1",
      messageId: "asst-msg-9",
      rating: 1,
      comment: "   ",
    });

    expect(globalThis.fetch).toHaveBeenCalledTimes(1);
    expect(globalThis.fetch).toHaveBeenCalledWith(
      expect.stringContaining("/feedback"),
      expect.objectContaining({
        method: "POST",
        headers: { "Content-Type": "application/json" },
      })
    );
    const url = String(vi.mocked(globalThis.fetch).mock.calls[0]?.[0]);
    expect(url.endsWith("/feedback")).toBe(true);
    expect(requestBody()).toEqual({
      type: "answer",
      rating: 1,
      session_id: "session-1",
      message_id: "asst-msg-9",
    });
    expect(requestBody()).not.toHaveProperty("comment");
  });

  it("posts thumbs down with a one-line comment", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(JSON.stringify({ id: "fb-2" }), { status: 201 })
    );

    await submitAnswerFeedback({
      sessionId: "session-1",
      messageId: "asst-msg-9",
      rating: -1,
      comment: " missed the page ",
    });

    expect(requestBody()).toEqual({
      type: "answer",
      rating: -1,
      session_id: "session-1",
      message_id: "asst-msg-9",
      comment: "missed the page",
    });
  });

  it("rejects a 422 without treating the rating as saved", async () => {
    vi.mocked(globalThis.fetch).mockResolvedValue(
      new Response(JSON.stringify({ detail: "message_id_required" }), {
        status: 422,
      })
    );

    await expect(
      submitAnswerFeedback({
        sessionId: "session-1",
        messageId: "asst-msg-9",
        rating: 1,
      })
    ).rejects.toMatchObject({
      name: "ChatError",
      message: "message_id_required",
    });
  });

  it("rejects a network failure", async () => {
    vi.mocked(globalThis.fetch).mockRejectedValue(new TypeError("Failed to fetch"));

    await expect(
      submitAnswerFeedback({
        sessionId: "session-1",
        messageId: "asst-msg-9",
        rating: -1,
      })
    ).rejects.toMatchObject({
      code: "backend_unreachable",
      message: `Cannot reach the ChatVector API at \`${API_BASE}\`. Check that the backend is running.`,
    });
  });
});
