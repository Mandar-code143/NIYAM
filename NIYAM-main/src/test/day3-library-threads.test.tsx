import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

vi.mock("@tanstack/react-router", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@tanstack/react-router")>();
  return {
    ...actual,
    Link: ({
      children,
      to,
      className,
    }: {
      children: ReactNode;
      to?: string;
      className?: string;
    }) => (
      <a href={typeof to === "string" ? to : "#"} className={className}>
        {children}
      </a>
    ),
  };
});

import { DocumentTree } from "@/components/library/DocumentTree";
import { ProvisionDetailPanel } from "@/components/library/ProvisionDetailPanel";
import { buildProvisionTree } from "@/components/library/buildProvisionTree";
import { PinnedItems } from "@/components/threads/PinnedItems";
import { ThreadList } from "@/components/threads/ThreadList";
import { ResearchAnswer } from "@/components/research/ResearchAnswer";
import type { DocumentResponse, SectionSummary } from "@/lib/api";

const SAMPLE_DOC: DocumentResponse = {
  id: "IT_ACT_2000",
  title: "Information Technology Act, 2000",
  short_title: "IT Act, 2000",
  document_type: "act",
  jurisdiction: "India",
  year: 2000,
  issuing_authority: "MeitY",
  official_url: "https://indiacode.gov.in/handle/123456789/496511",
  source_file_path: "data/raw/IT_ACT_2000.pdf",
  source_sha256: "abc",
  source_version: "2000 Act",
  ingestion_status: "completed",
  extraction_status: "completed",
  provision_count: 3,
  extracted_page_count: 44,
  page_count: 44,
  warnings: [],
  created_at: "2026-12-16T00:00:00Z",
  updated_at: "2026-12-16T00:00:00Z",
};

describe("Day 3 Library Tree & Components", () => {
  it("builds cycle-safe hierarchical tree from chapters, parents, and fallback groups without duplicates", () => {
    const sections: SectionSummary[] = [
      {
        id: "IT_ACT_2000_S43A",
        document_id: "IT_ACT_2000",
        parent_section_id: null,
        provision_type: "section",
        provision_number: "43A",
        heading: "Compensation for failure to protect data",
        part_name: null,
        chapter_name: "CHAPTER IX",
        hierarchy_path: "CHAPTER IX / SECTION 43A",
        page_start: 21,
        page_end: 22,
        parse_status: "parsed",
        parse_confidence: 0.95,
      },
      {
        id: "IT_ACT_2000_S43A_EXP",
        document_id: "IT_ACT_2000",
        parent_section_id: "IT_ACT_2000_S43A",
        provision_type: "explanation",
        provision_number: "43A-Exp",
        heading: "Explanation",
        part_name: null,
        chapter_name: "CHAPTER IX",
        hierarchy_path: "CHAPTER IX / SECTION 43A / EXPLANATION",
        page_start: 22,
        page_end: 22,
        parse_status: "needs_review",
        parse_confidence: 0.72,
      },
      {
        id: "IT_ACT_2000_CYCLIC_A",
        document_id: "IT_ACT_2000",
        parent_section_id: "IT_ACT_2000_CYCLIC_B",
        provision_type: "section",
        provision_number: "99A",
        heading: "Cyclic A",
        part_name: null,
        chapter_name: null,
        hierarchy_path: "SECTION 99A",
        page_start: 35,
        page_end: 35,
        parse_status: "parsed",
        parse_confidence: 0.8,
      },
      {
        id: "IT_ACT_2000_CYCLIC_B",
        document_id: "IT_ACT_2000",
        parent_section_id: "IT_ACT_2000_CYCLIC_A",
        provision_type: "section",
        provision_number: "99B",
        heading: "Cyclic B",
        part_name: null,
        chapter_name: null,
        hierarchy_path: "SECTION 99B",
        page_start: 36,
        page_end: 36,
        parse_status: "parsed",
        parse_confidence: 0.8,
      },
    ];

    const result = buildProvisionTree(SAMPLE_DOC, sections);
    expect(result.provisionCount).toBe(4);
    expect(result.cyclicCount).toBe(2);
    expect(result.nodes.map((n) => n.label)).toEqual(["CHAPTER IX", "Other provisions"]);
    const chapNode = result.nodes[0]!;
    expect(chapNode.children[0]?.provision?.id).toBe("IT_ACT_2000_S43A");
    expect(chapNode.children[0]?.children[0]?.provision?.id).toBe("IT_ACT_2000_S43A_EXP");
  });

  it("expands tree nodes, exposes parser warnings, and supports provision selection", () => {
    const sections: SectionSummary[] = [
      {
        id: "IT_ACT_2000_S43A",
        document_id: "IT_ACT_2000",
        parent_section_id: null,
        provision_type: "section",
        provision_number: "43A",
        heading: "Compensation for failure to protect data",
        part_name: null,
        chapter_name: "CHAPTER IX",
        hierarchy_path: "CHAPTER IX / SECTION 43A",
        page_start: 21,
        page_end: 22,
        parse_status: "needs_review",
        parse_confidence: 0.72,
      },
    ];
    const tree = buildProvisionTree(SAMPLE_DOC, sections);
    const onSelect = vi.fn();
    const onToggle = vi.fn();

    render(
      <DocumentTree
        documentTitle={SAMPLE_DOC.title}
        nodes={tree.nodes}
        expandedIds={new Set([tree.nodes[0]!.id])}
        selectedSectionId={null}
        onToggleNode={onToggle}
        onExpandAll={vi.fn()}
        onCollapseAll={vi.fn()}
        onSelectProvision={onSelect}
      />,
    );

    expect(screen.getByText("CHAPTER IX")).toBeInTheDocument();
    expect(screen.getByText("needs_review")).toBeInTheDocument();
    fireEvent.click(screen.getByText(/Section 43A/i));
    expect(onSelect).toHaveBeenCalledWith("IT_ACT_2000_S43A");
  });

  it("renders honest empty provision detail state and thread/pin workflows", () => {
    const qc = new QueryClient();
    const onCreate = vi.fn();
    const onUnpin = vi.fn();

    render(
      <QueryClientProvider client={qc}>
        <div>
          <ProvisionDetailPanel sectionId={null} />
          <ThreadList
            threads={[
              {
                id: "th-1",
                title: "DPDP Breach Inquiry",
                created_at: "2026-12-18T10:00:00Z",
                updated_at: "2026-12-18T10:05:00Z",
                answer_count: 2,
                pin_count: 1,
                latest_question: "What does Rule 7 require?",
              },
            ]}
            activeThreadId="th-1"
            isLoading={false}
            isCreating={false}
            onSelectThread={vi.fn()}
            onCreateThread={onCreate}
          />
          <PinnedItems
            pins={[
              {
                id: "pin-1",
                thread_id: "th-1",
                target_type: "section",
                target_id: "DPDP_RULES_2025_R7",
                section_id: "DPDP_RULES_2025_R7",
                title: "RULE 7 — Intimation of personal data breach",
                document_id: "DPDP_RULES_2025",
                document_title: "Digital Personal Data Protection Rules, 2025",
                canonical_citation: "[DPDP Rules, 2025, Rule 7, PDF p. 26]",
                page_start: 26,
                page_end: 26,
                suggestion_only: true,
                created_at: "2026-12-18T10:05:00Z",
              },
            ]}
            onInspectSection={vi.fn()}
            onUnpin={onUnpin}
          />
        </div>
      </QueryClientProvider>,
    );

    expect(screen.getByText(/Select a statutory provision/i)).toBeInTheDocument();
    expect(screen.getByText("DPDP Breach Inquiry")).toBeInTheDocument();
    expect(screen.getByText(/Suggestion only \(unverified\)/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Unpin/i }));
    expect(onUnpin).toHaveBeenCalledWith("pin-1");
  });

  it("exposes pin controls on ResearchAnswer cards", () => {
    const onPinAnswer = vi.fn();
    const onPinSection = vi.fn();

    render(
      <ResearchAnswer
        result={{
          answer_id: "ans-43a",
          thread_id: "th-1",
          answerable: true,
          answer: "Section 43A provides damages for negligent security practices.",
          claims: [
            {
              text: "Damages apply for negligent handling of sensitive personal data.",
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
            methods_used: ["exact_identifier", "rrf"],
            evidence_count: 1,
            degraded_mode: false,
          },
          processing: { status: "completed", model: "gemini-2.5-flash" },
          created_at: "2026-12-18T10:00:00Z",
        }}
        onSelectCitation={vi.fn()}
        onPinAnswer={onPinAnswer}
        onPinSection={onPinSection}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: /Pin answer/i }));
    expect(onPinAnswer).toHaveBeenCalledWith("ans-43a");

    fireEvent.click(screen.getByRole("button", { name: /Pin provision/i }));
    expect(onPinSection).toHaveBeenCalledWith("IT_ACT_2000_S43A", false);
  });
});
