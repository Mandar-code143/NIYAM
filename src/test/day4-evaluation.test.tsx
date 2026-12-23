import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";

import { EvaluationCaseInspector } from "@/components/evaluation/EvaluationCaseInspector";
import { EvaluationCaseTable } from "@/components/evaluation/EvaluationCaseTable";
import { EvaluationComparePanel } from "@/components/evaluation/EvaluationComparePanel";
import { EvaluationKpiGrid } from "@/components/evaluation/EvaluationKpiGrid";
import { EvaluationRunControls } from "@/components/evaluation/EvaluationRunControls";
import type {
  EvaluationCaseResult,
  EvaluationDatasetResponse,
  EvaluationRunDetail,
  EvaluationRunSummary,
} from "@/lib/api";

const SAMPLE_DATASET: EvaluationDatasetResponse = {
  dataset_id: "niyam_day3_legal_evaluation",
  dataset_version: "1.0",
  dataset_sha256: "a8ebab655ce31234567890abcdef",
  total_questions: 40,
  cases: [
    {
      id: "D3-001",
      category: "direct_section",
      difficulty: "easy",
      question: "What does Section 43A of the IT Act deal with?",
      expected_answerable: true,
      expected_refusal_reason: null,
    },
  ],
};

const SAMPLE_CASE_PASS: EvaluationCaseResult = {
  case_id: "D3-001",
  category: "direct_section",
  difficulty: "easy",
  question: "What does Section 43A of the IT Act deal with?",
  expected_answerable: true,
  actual_answerable: true,
  expected_refusal_reason: null,
  actual_refusal_reason: null,
  expected_primary_section_ids: ["IT_ACT_2000_S43A"],
  accepted_secondary_section_ids: ["SPDI_RULES_2011_R8"],
  expected_closest_section_ids: [],
  retrieved_evidence: [
    {
      section_id: "IT_ACT_2000_S43A",
      chunk_id: "IT_ACT_2000_S43A_C01",
      document_id: "IT_ACT_2000",
      provision_number: "43A",
      heading: "Compensation for failure to protect data",
      page_start: 21,
      page_end: 22,
      rrf_score: 0.081967,
      fused_rank: 1,
      contributing_channels: ["exact_identifier", "fts5", "semantic"],
      channel_ranks: { exact_identifier: 1, lexical: 1, semantic: 1 },
    },
  ],
  retrieval_diagnostics: {
    recognized_identifiers: ["43A"],
    methods_used: ["exact_identifier", "fts5", "semantic", "rrf"],
  },
  retrieval_metrics: {
    primary_recall_at_5: 1.0,
    primary_recall_at_8: 1.0,
    primary_hit_at_5: true,
    primary_hit_at_8: true,
    all_primary_retrieved_at_8: true,
    mrr: 1.0,
    ndcg_at_5: 1.0,
    primary_provisions_retrieved: ["IT_ACT_2000_S43A"],
    primary_provisions_missed: [],
    secondary_provisions_retrieved: ["SPDI_RULES_2011_R8"],
  },
  actual_answer: "Retrieval-only pass.",
  verified_citations: [],
  rejected_citations: [],
  claims: [],
  closest_sections: [],
  citation_metrics: null,
  execution_status: "completed",
  outcome: "passed",
  error: null,
  elapsed_ms: 41.2,
};

const SAMPLE_CASE_FAIL: EvaluationCaseResult = {
  ...SAMPLE_CASE_PASS,
  case_id: "D3-025",
  category: "cross_instrument",
  difficulty: "hard",
  question:
    "What minimum security safeguards are required under the DPDP Act, 2023 and DPDP Rules, 2025?",
  expected_primary_section_ids: ["DPDP_ACT_2023_S8", "DPDP_RULES_2025_R6"],
  retrieval_metrics: {
    primary_recall_at_5: 0.5,
    primary_recall_at_8: 0.5,
    primary_hit_at_5: true,
    primary_hit_at_8: true,
    all_primary_retrieved_at_8: false,
    mrr: 1.0,
    ndcg_at_5: 0.6131,
    primary_provisions_retrieved: ["DPDP_RULES_2025_R6"],
    primary_provisions_missed: ["DPDP_ACT_2023_S8"],
    secondary_provisions_retrieved: [],
  },
  outcome: "failed",
};

const SAMPLE_RUN: EvaluationRunDetail = {
  run_id: "eval_20261221T141120Z_de04232b",
  dataset_id: "niyam_day3_legal_evaluation",
  dataset_version: "1.0",
  dataset_sha256: "a8ebab655ce3",
  corpus_hash: "00df706b2d09",
  app_commit_sha: "91ccf16",
  mode: "retrieval_only",
  run_llm: false,
  status: "completed",
  total_cases: 40,
  passed_cases: 39,
  failed_cases: 1,
  skipped_cases: 0,
  error_cases: 0,
  report_path: "reports/evaluations/eval_20261221T141120Z_de04232b.json",
  started_at: "2026-12-21T14:11:20Z",
  completed_at: "2026-12-21T14:12:00Z",
  embedding_model: "sentence-transformers/all-MiniLM-L6-v2",
  gemini_model: null,
  retrieval_config: { rrf_k: 60 },
  aggregate_metrics: {
    primary_recall_at_5: 0.9219,
    primary_recall_at_8: 0.9844,
    mrr: 0.8542,
    ndcg_at_5: 0.8476,
    answerability_accuracy: 1.0,
    exact_identifier_success_rate: 1.0,
    correct_refusal_rate: 1.0,
    false_refusal_rate: 0.0,
    false_answer_rate: 0.0,
    citation_existence_rate: null,
    citation_relevance_precision: null,
    citation_primary_recall: null,
  },
  warnings: [],
  cases: [SAMPLE_CASE_PASS, SAMPLE_CASE_FAIL],
};

function renderWithQuery(node: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{node}</QueryClientProvider>);
}

describe("Day 4 Evaluation UI Components", () => {
  it("validates selected case IDs and triggers retrieval-only or selected-case runs", () => {
    const onStartRun = vi.fn();
    const onRefreshRuns = vi.fn();
    render(
      <EvaluationRunControls
        dataset={SAMPLE_DATASET}
        isRunning={false}
        isOffline={false}
        onStartRun={onStartRun}
        onRefreshRuns={onRefreshRuns}
      />,
    );

    expect(screen.getByText(/40 cases/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /start evaluation run/i }));
    expect(onStartRun).toHaveBeenCalledWith({ mode: "retrieval_only" });

    fireEvent.change(screen.getByLabelText(/evaluation mode/i), {
      target: { value: "selected_cases" },
    });
    const input = screen.getByLabelText(/case ids/i);
    fireEvent.change(input, { target: { value: "   " } });
    fireEvent.click(screen.getByRole("button", { name: /start evaluation run/i }));
    expect(screen.getByText(/enter one or more comma-separated case ids/i)).toBeInTheDocument();

    fireEvent.change(input, { target: { value: "d3-001, d3-025" } });
    fireEvent.click(screen.getByRole("button", { name: /start evaluation run/i }));
    expect(onStartRun).toHaveBeenCalledWith({
      mode: "selected_cases",
      caseIds: ["D3-001", "D3-025"],
      includeLlm: false,
    });
  });

  it("renders persisted KPI metrics and real export links without mock LLM citation claims", () => {
    render(<EvaluationKpiGrid run={SAMPLE_RUN} />);
    expect(screen.getByText("92.2%")).toBeInTheDocument();
    expect(screen.getByText("98.4%")).toBeInTheDocument();
    expect(screen.getByText(/Retrieval-only mode \(no LLM citations\)/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /export json/i })).toHaveAttribute(
      "href",
      expect.stringContaining(
        "/api/evaluation/runs/eval_20261221T141120Z_de04232b/export?format=json",
      ),
    );
    expect(screen.getByRole("link", { name: /export csv/i })).toHaveAttribute(
      "href",
      expect.stringContaining(
        "/api/evaluation/runs/eval_20261221T141120Z_de04232b/export?format=csv",
      ),
    );
  });

  it("filters per-case results and inspects missed primaries and RRF ranks", () => {
    const onSelectCase = vi.fn();
    render(
      <>
        <EvaluationCaseTable
          cases={[SAMPLE_CASE_PASS, SAMPLE_CASE_FAIL]}
          selectedCaseId="D3-025"
          onSelectCase={onSelectCase}
        />
        <EvaluationCaseInspector caseItem={SAMPLE_CASE_FAIL} />
      </>,
    );

    expect(screen.getByText(/Per-Case Evaluation Results \(2\/2\)/i)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/filter evaluation cases by outcome/i), {
      target: { value: "failed" },
    });
    expect(screen.getByText(/Per-Case Evaluation Results \(1\/2\)/i)).toBeInTheDocument();
    const targetCell = screen.getAllByText("D3-025")[0];
    expect(targetCell).toBeDefined();
    if (targetCell) {
      fireEvent.click(targetCell);
    }
    expect(onSelectCase).toHaveBeenCalledWith("D3-025");

    expect(screen.getByText(/Missed Primaries \(@8\)/i)).toBeInTheDocument();
    expect(screen.getByText("#1")).toBeInTheDocument();
    expect(screen.getByText("IT_ACT_2000_S43A")).toBeInTheDocument();
  });

  it("shows single-run compare message when fewer than two runs exist", () => {
    const singleRun: EvaluationRunSummary[] = [SAMPLE_RUN];
    renderWithQuery(<EvaluationComparePanel runs={singleRun} />);
    expect(
      screen.getByText(/At least two saved evaluation runs are required to compare metrics/i),
    ).toBeInTheDocument();
  });
});
