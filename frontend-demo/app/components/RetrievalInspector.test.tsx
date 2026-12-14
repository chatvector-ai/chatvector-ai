import { describe, expect, it } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import RetrievalInspector from "./RetrievalInspector";

async function openInspector() {
  const user = userEvent.setup();
  await user.click(screen.getByText("Retrieval inspector"));
}

describe("RetrievalInspector query section", () => {
  it("renders skipped state and reason when resolution was not applied", async () => {
    render(
      <RetrievalInspector
        data={{
          question: "what about renewal?",
          retrieval_debug: {
            history_resolution_applied: false,
            history_resolution_skipped_reason: "standalone_question",
          },
        }}
      />
    );

    expect(screen.getByText("(developer)")).toBeInTheDocument();
    expect(screen.queryByText("Skipped (standalone_question)")).not.toBeInTheDocument();

    await openInspector();

    expect(screen.getByText("Skipped (standalone_question)")).toBeInTheDocument();
    expect(screen.queryByText("Ran")).not.toBeInTheDocument();
    expect(screen.getByText("what about renewal?")).toBeInTheDocument();
  });

  it("renders fallback state separately from skip", async () => {
    render(
      <RetrievalInspector
        data={{
          question: "follow-up",
          retrieval_debug: {
            history_resolution_fallback_reason: "llm_failure",
            effective_retrieval_query: "follow-up",
          },
        }}
      />
    );

    await openInspector();

    expect(screen.getByText("Fallback (llm_failure)")).toBeInTheDocument();
    expect(screen.queryByText(/Skipped/)).not.toBeInTheDocument();
  });

  it("renders ran state without inventing a resolved query when omitted", async () => {
    render(
      <RetrievalInspector
        data={{
          question: "unchanged wording",
          retrieval_debug: {
            history_resolution_applied: true,
            effective_retrieval_query: "unchanged wording",
          },
        }}
      />
    );

    await openInspector();

    expect(screen.getByText("Ran")).toBeInTheDocument();
    expect(screen.queryByText("Resolved query")).not.toBeInTheDocument();
    expect(screen.getAllByText("unchanged wording").length).toBe(2);
  });

  it("renders resolved and searched queries when present", async () => {
    render(
      <RetrievalInspector
        data={{
          question: "what about renewal?",
          retrieval_debug: {
            history_resolution_applied: true,
            history_resolved_query: "What is the renewal policy for POL-HR-014?",
            effective_retrieval_query: "What is the renewal policy for POL-HR-014?",
          },
        }}
      />
    );

    await openInspector();

    expect(screen.getByText("Resolved query")).toBeInTheDocument();
    expect(screen.getByText("Searched query")).toBeInTheDocument();
    expect(
      screen.getAllByText("What is the renewal policy for POL-HR-014?").length
    ).toBe(2);
  });

  it("does not render transformed queries when the list is empty or missing", async () => {
    render(
      <RetrievalInspector
        data={{
          question: "plain question",
          retrieval_debug: {
            transformed_queries: [],
          },
        }}
      />
    );

    await openInspector();

    expect(screen.queryByText("Transformed queries")).not.toBeInTheDocument();
  });

  it("hides transformed queries when query transformation is off or did not run", async () => {
    render(
      <RetrievalInspector
        data={{
          question: "what is the policy?",
          retrieval_debug: {
            original_query: "what is the policy?",
            transformed_queries: ["what is the policy?"],
            effective_config: {
              query_transformation_enabled: { value: false, source: "env" },
            },
          },
        }}
      />
    );

    await openInspector();

    expect(screen.getByText("Original")).toBeInTheDocument();
    expect(screen.queryByText("Transformed queries")).not.toBeInTheDocument();
  });

  it("shows transformed queries when query transformation is on", async () => {
    render(
      <RetrievalInspector
        data={{
          question: "what is the policy?",
          retrieval_debug: {
            original_query: "what is the policy?",
            transformed_queries: [
              "what is the company policy?",
              "policy renewal guidelines",
            ],
            transformation_strategy: "expand",
            effective_config: {
              query_transformation_enabled: { value: true, source: "request" },
              query_transformation_strategy: { value: "expand", source: "request" },
            },
          },
        }}
      />
    );

    await openInspector();

    expect(screen.getByText("Transformed queries")).toBeInTheDocument();
    expect(screen.getByText("what is the company policy?")).toBeInTheDocument();
    expect(screen.getByText("policy renewal guidelines")).toBeInTheDocument();
    expect(screen.getByText("expand")).toBeInTheDocument();
  });

  it("keeps the inspector inside a collapsed details element", () => {
    const { container } = render(
      <RetrievalInspector
        data={{
          question: "Q",
          retrieval_debug: { effective_retrieval_query: "Q" },
        }}
      />
    );

    const details = container.querySelector("details");
    expect(details).not.toBeNull();
    expect(details?.hasAttribute("open")).toBe(false);
    expect(screen.getByText("Retrieval inspector")).toBeInTheDocument();
    expect(screen.getByText("(developer)")).toBeInTheDocument();
  });

  it("omits history rows when history fields are absent", async () => {
    render(
      <RetrievalInspector
        data={{
          question: "only original",
        }}
      />
    );

    await openInspector();

    expect(screen.getByText("only original")).toBeInTheDocument();
    expect(screen.queryByText(/Skipped/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Fallback/)).not.toBeInTheDocument();
    expect(screen.queryByText("Ran")).not.toBeInTheDocument();
    expect(screen.queryByText("Window")).not.toBeInTheDocument();
    expect(screen.queryByText("Messages dropped")).not.toBeInTheDocument();
  });

  it("renders window and dropped counts for a history-ran payload", async () => {
    render(
      <RetrievalInspector
        data={{
          question: "what about that?",
          retrieval_debug: {
            history_resolution_applied: true,
            history_window: { retrieval: 2, generation: 4 },
            history_truncation: {
              retrieval_messages_dropped: 6,
              generation_messages_dropped: 2,
            },
            history_resolution_latency_ms: 45,
            effective_retrieval_query: "renewal policy for POL-HR-014",
          },
        }}
      />
    );

    await openInspector();

    expect(screen.getByText("Ran")).toBeInTheDocument();
    expect(screen.getByText("Window")).toBeInTheDocument();
    expect(screen.getByText("retrieval 2 · generation 4")).toBeInTheDocument();
    expect(screen.getByText("Messages dropped")).toBeInTheDocument();
    expect(screen.getByText("retrieval 6 · generation 2")).toBeInTheDocument();
    expect(screen.getByText("Resolution latency")).toBeInTheDocument();
    expect(screen.getByText("45ms")).toBeInTheDocument();
  });

  it("omits window and dropped rows when those fields are absent from a ran payload", async () => {
    render(
      <RetrievalInspector
        data={{
          question: "unchanged wording",
          retrieval_debug: {
            history_resolution_applied: true,
            effective_retrieval_query: "unchanged wording",
          },
        }}
      />
    );

    await openInspector();

    expect(screen.getByText("Ran")).toBeInTheDocument();
    expect(screen.queryByText("Window")).not.toBeInTheDocument();
    expect(screen.queryByText("Messages dropped")).not.toBeInTheDocument();
    expect(screen.queryByText("Resolution latency")).not.toBeInTheDocument();
  });

  it("does not render window or drops when no history decision exists", async () => {
    render(
      <RetrievalInspector
        data={{
          question: "standalone without a decision",
          retrieval_debug: {
            history_window: { retrieval: 2, generation: 4 },
            history_truncation: { retrieval_messages_dropped: 6 },
            original_query: "standalone without a decision",
          },
        }}
      />
    );

    await openInspector();

    expect(screen.queryByText("Ran")).not.toBeInTheDocument();
    expect(screen.queryByText("Window")).not.toBeInTheDocument();
    expect(screen.queryByText("Messages dropped")).not.toBeInTheDocument();
    expect(screen.queryByText("retrieval 2 · generation 4")).not.toBeInTheDocument();
  });

  it("renders present window without inventing a dropped count", async () => {
    render(
      <RetrievalInspector
        data={{
          question: "follow-up",
          retrieval_debug: {
            history_resolution_skipped_reason: "standalone_question",
            history_window: { retrieval: 2 },
          },
        }}
      />
    );

    await openInspector();

    expect(screen.getByText("Skipped (standalone_question)")).toBeInTheDocument();
    expect(screen.getByText("retrieval 2")).toBeInTheDocument();
    expect(screen.queryByText("Messages dropped")).not.toBeInTheDocument();
  });
});

describe("RetrievalInspector config and diagnostics", () => {
  it("renders effective config, rerank fallback, and distinct latencies", async () => {
    render(
      <RetrievalInspector
        data={{
          question: "test",
          latency_ms: 400,
          request_latency_ms: 1200,
          retrieval_debug: {
            effective_config: {
              match_count: { value: 5, source: "request" },
              scope: { value: "tenant", source: "env" },
            },
            timing_ms: { search: 80, total: 300 },
            reranker: {
              provider: "cohere",
              fallback_reason: "timeout",
            },
          },
        }}
      />
    );

    await openInspector();

    expect(screen.getByText("Effective config")).toBeInTheDocument();
    expect(screen.getByText("5 (request)")).toBeInTheDocument();
    expect(screen.getByText("Rerank")).toBeInTheDocument();
    expect(screen.getByText("timeout")).toBeInTheDocument();
    expect(screen.getByText("Generation latency")).toBeInTheDocument();
    expect(screen.getByText("Request latency")).toBeInTheDocument();
    expect(screen.getByText("400ms")).toBeInTheDocument();
    expect(screen.getByText("1.2s")).toBeInTheDocument();
    expect(screen.getByText("Scope and filter")).toBeInTheDocument();
    expect(screen.getByText("tenant (env)")).toBeInTheDocument();
  });

  it("labels vector and hybrid RRF sources with distinct scale labels and shows scale note", async () => {
    render(
      <RetrievalInspector
        data={{
          sources: [
            {
              file_name: "vec.pdf",
              page_number: 1,
              chunk_index: 0,
              score: 0.91,
              score_type: "vector",
            },
            {
              file_name: "hybrid.pdf",
              page_number: 2,
              chunk_index: 1,
              score: 0.016,
              score_type: "hybrid_rrf",
            },
          ],
        }}
      />
    );

    await openInspector();

    expect(screen.getByText("Vector similarity")).toBeInTheDocument();
    expect(screen.getByText("Rank score")).toBeInTheDocument();
    expect(screen.queryByText("Vector similarity score")).not.toBeInTheDocument();
    expect(screen.queryByText("Hybrid RRF score")).not.toBeInTheDocument();
    expect(screen.queryByText(/^Score$/)).not.toBeInTheDocument();
    expect(screen.queryByText(/confidence/i)).not.toBeInTheDocument();
    expect(
      screen.getByText(
        "Rank score and vector similarity use different scales and are not directly comparable.",
      ),
    ).toBeInTheDocument();
  });

  it("renders exactly one row per metric for vector, hybrid, and reranked chunks without duplicates", async () => {
    render(
      <RetrievalInspector
        data={{
          sources: [
            {
              file_name: "vector_chunk.pdf",
              page_number: 1,
              chunk_index: 0,
              score: 0.85,
              score_type: "vector",
              vector_score: 0.85,
            },
            {
              file_name: "hybrid_chunk.pdf",
              page_number: 2,
              chunk_index: 1,
              score: 0.02,
              score_type: "hybrid_rrf",
              rrf_score: 0.02,
              vector_score: 0.75,
              full_text_score: 1.5,
            },
            {
              file_name: "reranked_chunk.pdf",
              page_number: 3,
              chunk_index: 2,
              score: 0.95,
              score_type: "reranked",
              reranker_score: 0.95,
              rrf_score: 0.02,
              vector_score: 0.7,
            },
          ],
        }}
      />
    );

    await openInspector();

    // Verify deprecated / duplicate labels do not appear anywhere
    expect(screen.queryByText("Vector similarity score")).not.toBeInTheDocument();
    expect(screen.queryByText("Hybrid RRF score")).not.toBeInTheDocument();
    expect(screen.queryByText("RRF score")).not.toBeInTheDocument();
    expect(screen.queryByText("Reranked score")).not.toBeInTheDocument();

    // Verify modern metric labels are rendered
    expect(screen.getAllByText("Vector similarity")).toHaveLength(3);
    expect(screen.getAllByText("Rank score")).toHaveLength(2);
    expect(screen.getAllByText("Reranker score")).toHaveLength(1);
    expect(screen.getAllByText("Full-text score")).toHaveLength(1);

    // Scale note is shown
    expect(
      screen.getByText(
        "Rank score and vector similarity use different scales and are not directly comparable.",
      ),
    ).toBeInTheDocument();
  });

  it("omits the scale note for pure vector search", async () => {
    render(
      <RetrievalInspector
        data={{
          sources: [
            {
              file_name: "vec.pdf",
              page_number: 1,
              chunk_index: 0,
              score: 0.88,
              score_type: "vector",
              vector_score: 0.88,
            },
          ],
        }}
      />
    );

    await openInspector();

    expect(screen.getByText("Vector similarity")).toBeInTheDocument();
    expect(
      screen.queryByText(
        "Rank score and vector similarity use different scales and are not directly comparable.",
      ),
    ).not.toBeInTheDocument();
  });

  it("omits rerank section when reranker is absent", async () => {
    render(
      <RetrievalInspector
        data={{
          question: "no rerank",
          retrieval_debug: {
            timing_ms: { search: 50 },
          },
        }}
      />
    );

    await openInspector();

    expect(screen.queryByText("Rerank")).not.toBeInTheDocument();
    expect(screen.getByText("Search")).toBeInTheDocument();
  });

  it("keeps history decision rows in the query section", async () => {
    render(
      <RetrievalInspector
        data={{
          question: "follow-up",
          retrieval_debug: {
            history_resolution_applied: true,
            effective_retrieval_query: "resolved follow-up",
            effective_config: {
              hybrid_enabled: { value: true, source: "env" },
            },
          },
        }}
      />
    );

    await openInspector();

    expect(screen.getByText("Ran")).toBeInTheDocument();
    expect(screen.getByText("Searched query")).toBeInTheDocument();
    expect(screen.getByText("Effective config")).toBeInTheDocument();
  });
});

describe("RetrievalInspector eligible documents section", () => {
  it("renders eligible documents with resolved filenames and marks contributing documents", async () => {
    render(
      <RetrievalInspector
        data={{
          question: "test question",
          retrieval_debug: {
            eligible_document_ids: ["doc-1", "doc-2"],
            eligible_document_count: 2,
          },
          sources: [{ file_name: "handbook.pdf", chunk_index: 0 }],
        }}
        documentMap={{
          "doc-1": "handbook.pdf",
          "doc-2": "policy.pdf",
        }}
      />
    );

    await openInspector();

    expect(screen.getByText("Eligible documents (2)")).toBeInTheDocument();
    const section = screen.getByRole("region", { name: "Eligible documents" });
    expect(within(section).getByText("handbook.pdf")).toBeInTheDocument();
    expect(within(section).getByText("policy.pdf")).toBeInTheDocument();
    expect(within(section).getByText("Contributed chunk")).toBeInTheDocument();
    expect(screen.queryByText(/truncated/i)).not.toBeInTheDocument();
  });

  it("does not render eligible documents section when eligible_document_ids is absent", async () => {
    render(
      <RetrievalInspector
        data={{
          question: "test question",
          retrieval_debug: {
            original_query: "test",
          },
        }}
      />
    );

    await openInspector();

    expect(screen.queryByText(/Eligible documents/)).not.toBeInTheDocument();
  });

  it("shows short id when document id is unknown", async () => {
    render(
      <RetrievalInspector
        data={{
          question: "test question",
          retrieval_debug: {
            eligible_document_ids: ["12345678-90ab-cdef-1234-567890abcdef"],
            eligible_document_count: 1,
          },
        }}
      />
    );

    await openInspector();

    expect(screen.getByText("Eligible documents (1)")).toBeInTheDocument();
    expect(screen.getByText("12345678")).toBeInTheDocument();
  });

  it("renders a truncation note when truncated is true or count exceeds list length", async () => {
    render(
      <RetrievalInspector
        data={{
          question: "test question",
          retrieval_debug: {
            eligible_document_ids: ["doc-1", "doc-2"],
            eligible_document_count: 10,
            truncated: true,
          },
        }}
        documentMap={{
          "doc-1": "handbook.pdf",
          "doc-2": "policy.pdf",
        }}
      />
    );

    await openInspector();

    expect(screen.getByText("Eligible documents (10)")).toBeInTheDocument();
    expect(screen.getByText(/truncated/i)).toBeInTheDocument();
    expect(screen.getByText(/Showing first 2 of 10 eligible documents/i)).toBeInTheDocument();
  });
});
