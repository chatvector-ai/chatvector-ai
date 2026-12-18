import Link from "next/link";
import { DocLayout } from "@/app/components/DocLayout";
import { DocPageHeader } from "@/app/components/DocPageHeader";

type Phase = {
  number: string;
  title: string;
  status: string;
  statusStyles: string;
  description: string;
  completedItems?: string[];
  remainingItems?: string[];
};

const phases: Phase[] = [
  {
    number: "Phase 1",
    title: "Stabilize & Optimize Core Engine",
    status: "Complete",
    statusStyles: "bg-accent text-accent-foreground",
    description:
      "Core RAG backend hardened for reliability, observability, and performance. Shipped features include a robust ingestion pipeline, centralized retry logic, and built-in observability.",
  },
  {
    number: "Phase 2",
    title: "Enhance Developer Experience",
    status: "Complete",
    statusStyles: "bg-accent text-accent-foreground",
    description:
      "Expanded flexibility and developer experience: advanced chunking, query transformations, pluggable providers, Python SDK, production Docker Compose, CI, and the frontend demo.",
  },
  {
    number: "Phase 2.5",
    title: "Hardening & Consistency",
    status: "Complete",
    statusStyles: "bg-accent text-accent-foreground",
    description:
      "Stabilization pass ahead of Phase 3: unified API error contracts, provider timeout standardization, embedding validation, logging safety, and expanded test coverage.",
  },
  {
    number: "Phase 3",
    title: "Platform Evolution",
    status: "Complete",
    statusStyles: "bg-accent text-accent-foreground",
    description:
      "Multi-tenant, session-aware document intelligence: API-key auth, durable sessions, streaming chat and ingestion SSE in the demo, hybrid retrieval, reranking, both SDKs, and the expanded reference UI.",
    completedItems: [
      "Bearer API-key authentication and strict tenant isolation in production",
      "Durable session-based chat with persisted history and explicit session endpoints",
      "SSE streaming chat and demo wired to /chat/stream",
      "Hybrid retrieval, baseline reranking, session and tenant retrieval scopes",
      "Python and TypeScript SDKs with sessions and streaming",
      "MkDocs developer site with OpenAPI export",
    ],
    remainingItems: [
      "Redis-backed distributed rate-limit storage across workers",
      "Ingestion SSE client in the TypeScript SDK",
    ],
  },
  {
    number: "Phase 4",
    title: "Gated Conversation Retrieval",
    status: "Complete",
    statusStyles: "bg-accent text-accent-foreground",
    description:
      "History resolution runs only when a deterministic gate detects a follow-up. Per-request history overrides and the Brinewick eval-conversations harness support regression testing.",
  },
  {
    number: "Phase 5",
    title: "Product Quality Validation",
    status: "Complete",
    statusStyles: "bg-accent text-accent-foreground",
    description:
      "Structured audits (onboarding, realistic RAG, conversational robustness, product-reality journeys) measured the engine and reference UI and produced the gap list for Phase 6.",
  },
  {
    number: "Phase 6",
    title: "Product Truthfulness",
    status: "Complete",
    statusStyles: "bg-accent text-accent-foreground",
    description:
      "Aligned homepage, docs, and the reference chat UI with README and backend behavior: active document semantics, add vs replace, honest defaults in the advanced drawer, expanded history-gate cues, soft-error documentation, and Wave 4 experiment decision memos (adopt/reject — not automatic production changes).",
    completedItems: [
      "Public copy and Getting Started match make quickstart and supported providers",
      "Reference UI: active document, make active, scope-true labels, tenant filter exception",
      "Advanced drawer shows backend defaults; overrides reset on new chat",
      "Retrieval inspector and eligible-document debug improvements",
      "Conversational runner under backend/eval/phase6_conv_robust/",
    ],
  },
];

export default function RoadmapPage() {
  return (
    <DocLayout>
      <DocPageHeader
        kicker="future outlook"
        title="Roadmap"
        description="Phased delivery from stabilizing the core engine through platform evolution and ecosystem growth."
      />

      <h2 className="sr-only">Development phases</h2>
      <div className="mt-12 grid gap-6">
        {phases.map((phase, i) => (
          <section
            key={i}
            className="rounded-r-xl border border-border border-l-[3px] border-l-accent bg-surface p-8 shadow-sm"
          >
            <div className="mb-4 flex items-center justify-between">
              <span className="text-[0.7rem] uppercase tracking-widest text-accent-text/80 font-mono">
                {phase.number}
              </span>
              <span
                className={`rounded-full px-3 py-1 text-[0.65rem] font-bold uppercase tracking-wider ${phase.statusStyles}`}
              >
                {phase.status}
              </span>
            </div>

            <h3 className="mb-3 text-xl font-semibold text-foreground">
              {phase.title}
            </h3>

            <p className="text-[1rem] leading-[1.8] text-foreground/90">
              {phase.description}
            </p>

            {phase.completedItems && phase.completedItems.length > 0 && (
              <div className="mt-6">
                <h4 className="mb-2 text-sm font-semibold uppercase tracking-wide text-accent-text/80">
                  Shipped
                </h4>
                <ul className="list-inside list-disc space-y-1 text-[0.95rem] leading-relaxed text-foreground/85">
                  {phase.completedItems.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
            )}

            {phase.remainingItems && phase.remainingItems.length > 0 && (
              <div className="mt-6">
                <h4 className="mb-2 text-sm font-semibold uppercase tracking-wide text-foreground/70">
                  Remaining
                </h4>
                <ul className="list-inside list-disc space-y-1 text-[0.95rem] leading-relaxed text-foreground/85">
                  {phase.remainingItems.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
            )}
          </section>
        ))}
      </div>

      <div className="mt-16 flex flex-col gap-6 border-t border-border pt-8">
        <div>
          <p className="mb-2 text-sm text-foreground/80">
            Want to see what we&apos;re building right now?
          </p>
          <Link
            href="https://github.com/orgs/chatvector-ai/projects/2"
            className="inline-flex items-center gap-2 font-medium text-accent-text transition-colors hover:text-accent-text/80"
          >
            Check the ChatVector-AI Development Board →
          </Link>
        </div>

        <p className="border-l border-border pl-4 text-sm italic text-foreground/80">
          For full roadmap details, see{" "}
          <Link
            href="https://github.com/chatvector-ai/chatvector-ai/blob/main/ROADMAP.md"
            className="underline transition-colors hover:text-foreground"
          >
            ROADMAP.md on GitHub
          </Link>
          .
        </p>
      </div>
    </DocLayout>
  );
}
