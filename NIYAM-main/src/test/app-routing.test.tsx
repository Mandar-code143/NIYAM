import { QueryClient } from "@tanstack/react-query";
import { createRouter, rootRouteId } from "@tanstack/react-router";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { SourceStatus } from "@/components/documents/SourceStatus";
import { EvidencePanel } from "@/components/evidence/EvidencePanel";
import { ClosestProvisions } from "@/components/research/ClosestProvisions";
import { RefusalPanel } from "@/components/research/RefusalPanel";
import { ResearchAnswer } from "@/components/research/ResearchAnswer";
import { RetrievalTrace } from "@/components/research/RetrievalTrace";
import { routeTree } from "@/routeTree.gen";

describe("App routing", () => {
  it("matches /, /sources, and /ingestion instead of falling back to not found", () => {
    const router = createRouter({
      routeTree,
      context: { queryClient: new QueryClient() },
    });

    for (const path of [
      "/",
      "/login",
      "/setup",
      "/sources",
      "/ingestion",
      "/matters",
      "/matters/sample-1/print",
      "/evaluation",
      "/settings",
      "/admin/users",
      "/threads",
      "/threads/sample-1/print",
    ]) {
      const matches = router.matchRoutes(path);
      expect(matches.at(-1)?.routeId).not.toBe(rootRouteId);
    }
  });
});

describe("NIYAM UI components", () => {
  it("renders honest empty evidence state before a query", () => {
    render(<EvidencePanel evidence={[]} hasSearched={false} onInspectSection={vi.fn()} />);
    expect(
      screen.getByText(/Statutory evidence appears here after retrieval/i),
    ).toBeInTheDocument();
  });

  it("renders verified source reference wording and canonical citation without exaggerated legal claims", () => {
    render(
      <ResearchAnswer
        result={{
          answer_id: "ans-1",
          answerable: true,
          answer: "Section 43A addresses failure to protect sensitive personal data.",
          claims: [
            {
              text: "A body corporate may be liable for compensation.",
              citation_ids: ["IT_ACT_2000_S43A"],
              supported: true,
            },
          ],
          citations: [
            {
              section_id: "IT_ACT_2000_S43A",
              document_id: "IT_ACT_2000",
              document_title: "Information Technology Act, 2000",
              provision_number: "43A",
              heading: "Compensation for failure to protect data",
              page_start: 21,
              page_end: 22,
              official_url: "https://indiacode.gov.in/handle/123456789/496511",
              verification_status: "verified_source_reference",
              excerpt: "Where a body corporate...",
              canonical_citation: "[IT Act, 2000, Section 43A, PDF pp. 21–22]",
            },
          ],
          evidence: [],
          refusal_reason: null,
          retrieval: {
            methods_used: ["exact_identifier", "fts5", "semantic", "rrf"],
            evidence_count: 1,
            degraded_mode: false,
          },
          processing: { status: "completed", model: "gemini-2.5-flash" },
          created_at: "2026-12-16T10:00:00Z",
        }}
        onSelectCitation={vi.fn()}
      />,
    );
    expect(screen.getAllByText(/Source reference verified/i).length).toBeGreaterThan(0);
    expect(
      screen.getAllByText(/\[IT Act, 2000, Section 43A, PDF pp\. 21–22\]/i).length,
    ).toBeGreaterThan(0);
    expect(screen.queryByText(/100% legally correct/i)).not.toBeInTheDocument();
  });

  it("renders calm refusal panel with clearly labelled suggested closest provisions", () => {
    render(
      <RefusalPanel
        result={{
          answer_id: "ans-ref",
          answerable: false,
          answer: "Insufficient evidence.",
          claims: [],
          citations: [],
          evidence: [],
          refusal_reason: "insufficient_evidence",
          refusal_message:
            "The indexed statutory material does not provide enough evidence to answer reliably.",
          closest_sections: [
            {
              section_id: "SPDI_RULES_2011_R8",
              document_id: "SPDI_RULES_2011",
              document_title: "IT SPDI Rules, 2011",
              provision_type: "rule",
              provision_number: "8",
              heading: "Reasonable Security Practices and Procedures",
              page_start: 5,
              page_end: 5,
              match_channels: ["semantic", "fts5"],
              suggestion_only: true,
              official_url: "https://indiacode.gov.in/handle/123456789/510187",
              reason: "semantic similarity (0.42)",
            },
          ],
          retrieval: {
            methods_used: ["fts5", "semantic", "rrf"],
            evidence_count: 1,
            degraded_mode: false,
          },
          processing: { status: "insufficient_evidence" },
          created_at: "2026-12-17T10:00:00Z",
        }}
        onInspectSection={vi.fn()}
      />,
    );
    expect(
      screen.getByText(
        /NIYAM could not identify sufficient statutory evidence to answer this question reliably/i,
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Suggested provisions — not verified support for an answer/i),
    ).toBeInTheDocument();
    expect(screen.getByText("SPDI_RULES_2011_R8")).toBeInTheDocument();
  });

  it("renders closest provisions and retrieval trace cleanly", () => {
    render(
      <div>
        <ClosestProvisions items={[]} onInspectSection={vi.fn()} />
        <RetrievalTrace
          retrieval={{
            methods_used: ["exact_identifier", "semantic", "rrf"],
            evidence_count: 3,
            degraded_mode: false,
          }}
        />
      </div>,
    );
    expect(screen.getByText(/Retrieval details/i)).toBeInTheDocument();
  });

  it("displays accurate status badges for missing/pending/completed documents", () => {
    const { rerender } = render(<SourceStatus status="missing_source" />);
    expect(screen.getByText("missing_source")).toBeInTheDocument();

    rerender(<SourceStatus status="completed" />);
    expect(screen.getByText("completed")).toBeInTheDocument();
  });
});
