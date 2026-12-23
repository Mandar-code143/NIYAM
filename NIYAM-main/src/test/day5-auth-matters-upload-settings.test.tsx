import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { AuthProvider, useAuth } from "@/components/auth/AuthContext";
import { EvaluationCaseInspector } from "@/components/evaluation/EvaluationCaseInspector";
import { EvaluationKpiGrid } from "@/components/evaluation/EvaluationKpiGrid";
import { CustomDocumentImportPanel } from "@/components/ingestion/CustomDocumentImportPanel";
import type { EvaluationCaseResult, EvaluationRunDetail } from "@/lib/api";

function AuthConsumerProbe() {
  const auth = useAuth();
  return (
    <div>
      <span>{auth.hasAuthProvider ? "auth-provider-active" : "no-auth-provider"}</span>
      <span>{auth.user ? auth.user.username : "anonymous"}</span>
    </div>
  );
}

describe("Day 5 UI components", () => {
  it("renders CustomDocumentImportPanel safely in offline mode without crashing", () => {
    const qc = new QueryClient();
    render(
      <QueryClientProvider client={qc}>
        <CustomDocumentImportPanel isOffline />
      </QueryClientProvider>,
    );
    expect(screen.getByText(/Custom Legal Document Ingestion/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Upload PDF \/ HTML/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Official HTTPS URL/i })).toBeInTheDocument();
  });

  it("renders EvaluationKpiGrid with CEHPOINT 80% target badge and provider metadata", () => {
    const run: EvaluationRunDetail = {
      run_id: "eval_full_1",
      dataset_id: "niyam_day3_legal_evaluation",
      dataset_version: "1.0",
      dataset_sha256: "abc",
      corpus_hash: "1234567890abcdef",
      mode: "full_answer",
      status: "completed",
      total_cases: 40,
      passed_cases: 36,
      failed_cases: 4,
      skipped_cases: 0,
      error_cases: 0,
      report_path: "reports/evaluations/eval_full_1.json",
      started_at: "2026-12-22T10:00:00Z",
      completed_at: "2026-12-22T10:05:00Z",
      provider: "gemini",
      model_name: "gemini-2.5-flash",
      run_llm: true,
      retrieval_config: { enable_semantic: true },
      warnings: [],
      aggregate_metrics: {
        primary_recall_at_5: 0.9,
        primary_recall_at_8: 0.95,
        mrr: 0.88,
        ndcg_at_5: 0.87,
        answerability_accuracy: 0.92,
        exact_identifier_success_rate: 1.0,
        correct_refusal_rate: 1.0,
        false_refusal_rate: 0.0,
        false_answer_rate: 0.0,
        citation_existence_rate: 0.97,
        citation_relevance_precision: 0.9,
        citation_primary_recall: 0.91,
        overall_citation_accuracy: 0.86,
        meets_cehpoint_80_target: true,
        invalid_citation_count: 1,
        unsupported_claim_count: 2,
      },
      cases: [],
    };
    render(<EvaluationKpiGrid run={run} />);
    expect(screen.getByText(/Overall Citation Accuracy \(CEHPOINT 80%\)/i)).toBeInTheDocument();
    expect(screen.getByText(/86\.0%/i)).toBeInTheDocument();
    expect(screen.getByText(/MEETS >=80% TARGET/i)).toBeInTheDocument();
    expect(screen.getByText(/LLM: gemini \(gemini-2\.5-flash\)/i)).toBeInTheDocument();
  });

  it("renders retrieval-only N/A wording honestly when LLM citations are absent", () => {
    const run: EvaluationRunDetail = {
      run_id: "eval_ret_1",
      dataset_id: "niyam_day3_legal_evaluation",
      dataset_version: "1.0",
      dataset_sha256: "abc",
      corpus_hash: "1234567890abcdef",
      mode: "retrieval_only",
      status: "completed",
      total_cases: 40,
      passed_cases: 40,
      failed_cases: 0,
      skipped_cases: 0,
      error_cases: 0,
      report_path: "reports/evaluations/eval_ret_1.json",
      started_at: "2026-12-22T10:00:00Z",
      completed_at: "2026-12-22T10:01:00Z",
      run_llm: false,
      retrieval_config: { enable_semantic: true },
      warnings: [],
      aggregate_metrics: {
        primary_recall_at_5: 1.0,
        primary_recall_at_8: 1.0,
        mrr: 0.95,
        ndcg_at_5: 0.96,
        answerability_accuracy: 1.0,
        exact_identifier_success_rate: 1.0,
        correct_refusal_rate: 1.0,
        false_refusal_rate: 0.0,
        false_answer_rate: 0.0,
        citation_existence_rate: null,
        citation_relevance_precision: null,
        citation_primary_recall: null,
        overall_citation_accuracy: null,
      },
      cases: [],
    };
    render(<EvaluationKpiGrid run={run} />);
    expect(
      screen.getByText(/Retrieval-only mode — LLM citation accuracy N\/A/i),
    ).toBeInTheDocument();
  });

  it("renders EvaluationCaseInspector claim verification support breakdown", () => {
    const caseItem: EvaluationCaseResult = {
      case_id: "Q-001",
      category: "exact_identifier",
      difficulty: "easy",
      question: "What does Section 43A cover?",
      expected_answerable: true,
      actual_answerable: true,
      expected_refusal_reason: null,
      actual_refusal_reason: null,
      expected_primary_section_ids: ["IT_ACT_2000_S43A"],
      accepted_secondary_section_ids: [],
      expected_closest_section_ids: [],
      retrieved_evidence: [],
      retrieval_diagnostics: {},
      verified_citations: [
        {
          section_id: "IT_ACT_2000_S43A",
          document_id: "IT_ACT_2000",
          document_title: "Information Technology Act, 2000",
          provision_number: "43A",
          heading: "Compensation for failure to protect data",
          page_start: 21,
          page_end: 22,
          official_url: "https://indiacode.gov.in",
          canonical_citation: "[IT Act, 2000, Section 43A]",
          excerpt: "Where a body corporate...",
          verification_status: "verified_source_reference",
        },
      ],
      rejected_citations: [],
      claims: [
        {
          text: "Compensation applies to negligent handling of SPDI.",
          citation_ids: ["IT_ACT_2000_S43A"],
          supported: true,
        },
        {
          text: "Unsupported extra remark.",
          citation_ids: [],
          supported: false,
        },
      ],
      closest_sections: [],
      actual_answer: "Grounded answer text.",
      retrieval_metrics: {
        primary_recall_at_5: 1,
        primary_recall_at_8: 1,
        primary_hit_at_5: true,
        primary_hit_at_8: true,
        all_primary_retrieved_at_8: true,
        mrr: 1,
        ndcg_at_5: 1,
        primary_provisions_retrieved: ["IT_ACT_2000_S43A"],
        primary_provisions_missed: [],
        secondary_provisions_retrieved: [],
      },
      citation_metrics: {
        valid_citation_count: 1,
        invalid_citation_count: 0,
        citation_existence_rate: 1,
        primary_citation_precision: 1,
        relevance_precision: 1,
        primary_citation_recall: 1,
        unsupported_claim_count: 1,
        evaluated_for_answer_citations: true,
      },
      outcome: "failed",
      execution_status: "completed",
      elapsed_ms: 42.3,
    };
    render(<EvaluationCaseInspector caseItem={caseItem} />);
    expect(
      screen.getByText(/Claim Verification \(1 unsupported \/ 2 total\)/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/\[supported\]/i)).toBeInTheDocument();
    expect(screen.getByText(/\[unsupported\]/i)).toBeInTheDocument();
  });

  it("provides AuthProvider context cleanly inside QueryClientProvider", () => {
    const qc = new QueryClient();
    render(
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <AuthConsumerProbe />
        </AuthProvider>
      </QueryClientProvider>,
    );
    expect(screen.getByText("auth-provider-active")).toBeInTheDocument();
  });
});
