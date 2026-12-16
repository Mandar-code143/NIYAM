import { QueryClient } from "@tanstack/react-query";
import { createRouter, rootRouteId } from "@tanstack/react-router";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { SourceStatus } from "@/components/documents/SourceStatus";
import { EvidencePanel } from "@/components/evidence/EvidencePanel";
import { ResearchAnswer } from "@/components/research/ResearchAnswer";
import { routeTree } from "@/routeTree.gen";

describe("App routing", () => {
  it("matches /, /sources, and /ingestion instead of falling back to not found", () => {
    const router = createRouter({
      routeTree,
      context: { queryClient: new QueryClient() },
    });

    for (const path of ["/", "/sources", "/ingestion"]) {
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

  it("renders verified source reference wording without exaggerated legal claims", () => {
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
            },
          ],
          evidence: [],
          refusal_reason: null,
          retrieval: {},
          processing: { status: "completed", model: "gemini-2.5-flash" },
          created_at: "2026-12-16T10:00:00Z",
        }}
        onSelectCitation={vi.fn()}
      />,
    );
    expect(screen.getAllByText(/Source reference verified/i).length).toBeGreaterThan(0);
    expect(screen.queryByText(/100% legally correct/i)).not.toBeInTheDocument();
  });

  it("displays accurate status badges for missing/pending/completed documents", () => {
    const { rerender } = render(<SourceStatus status="missing_source" />);
    expect(screen.getByText("missing_source")).toBeInTheDocument();

    rerender(<SourceStatus status="completed" />);
    expect(screen.getByText("completed")).toBeInTheDocument();
  });
});
