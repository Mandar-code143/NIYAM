# NIYAM — Cited Statutory Legal Research Assistant

NIYAM is an AI-powered statutory legal research workstation for **Indian Information Technology and Data Protection Law**. Every research response is grounded in verbatim statutory provisions extracted from official Government of India PDFs, retrieved via **Hybrid Search (Exact Identifier + SQLite FTS5 + Semantic ChromaDB + Reciprocal Rank Fusion)**, and verified against a local SQLite database before citations are displayed.

## Architecture & Scope (Day 1 + Day 2 + Day 3 + Day 4)

- **Frontend:** TanStack Start + React 19 + TypeScript + Vite + Tailwind CSS v4 + Radix UI + Lucide Icons (`http://localhost:3000`).
- **Backend:** Separate Python 3.10+ FastAPI service (`http://localhost:8000`) + SQLAlchemy 2.0 + SQLite + PyMuPDF + Sentence-Transformers + ChromaDB + Google Gen AI SDK (`google-genai`).
- **Corpus:** Four official statutory instruments (`IT_ACT_2000`, `DPDP_ACT_2023`, `SPDI_RULES_2011`, `DPDP_RULES_2025`) — `209` parsed provisions and `237` section-aware chunks.
- **Day 2 Capabilities:**
  - Synchronized SQLite FTS5 (`sections_fts` and `chunks_fts`) with hash-based tracking and zero write side-effects during read queries.
  - Local CPU embeddings via `sentence-transformers/all-MiniLM-L6-v2` (384-dim normalized vectors) persisted in ChromaDB (`storage/chroma/`, collection `niyam_legal_chunks_v1`).
  - Hybrid Retrieval + Weighted Reciprocal Rank Fusion (`RRF_K=60`, weights `exact=3.0`, `lexical=1.0`, `semantic=1.0`, cross-instrument `document_hint=0.35`) with automatic degraded-mode fallback if Chroma/model is unavailable.
  - Canonical database-backed citation formatting (`[Document Short Title, Section/Rule X, PDF pp. Y–Z]`) and chunk/section/claim verification.
  - Conservative scope screening + calibrated evidence sufficiency refusal (`out_of_scope`, `no_evidence`, `insufficient_evidence`, `ambiguous_provision`, `citation_validation_failed`) with clearly labelled closest-section suggestions.
- **Day 3 Capabilities:**
  - **Hierarchical Statutory Library (`/sources`):** Deterministic chapter/part/type/parent-child tree builder (`buildProvisionTree.ts`), keyboard-accessible `DocumentTree`, cross-document provision search (`GET /api/library/search`), visible parser warnings, canonical citation copy, and Pin-to-Thread workflow.
  - **Persistent Research Threads (`/threads` + `/`):** Multi-turn conversations saved in SQLite (`Thread`, `Answer`, `Citation`, `AnswerClaim`, `AnswerClaimCitation`) with thread listing, creation, renaming, and reload persistence (`GET/POST /api/threads`, `GET/PATCH /api/threads/{thread_id}`).
  - **Persistent Pinning (`ThreadPin`):** Pin answers or statutory provisions (including `suggestion_only` labels for unverified closest suggestions) via `GET/POST /api/threads/{thread_id}/pins` and `DELETE /api/threads/{thread_id}/pins/{pin_id}`.
  - **Printable Research Notes (`/threads/$threadId/print`):** Print-focused note layout with `@media print` styling for browser Print / Save as PDF, preserving questions, answers, canonical citations, pinned provisions, and responsible-use disclaimers.
  - **Day 3 40-Question Evaluation Dataset:** Manually reviewed corpus-verified evaluation set ([day3_legal_evaluation_40.json](backend/tests/fixtures/day3_legal_evaluation_40.json)) plus validator script (`scripts/validate_day3_evaluation_set.py`), separate from the 24-query Day 2 internal benchmark.
- **Day 4 Capabilities:**
  - **One-Command Windows Installer & Tracked Migrations:** Idempotent installation via `install.ps1` / `install.bat` (`scripts/bootstrap_install.py`) and safe incremental schema upgrades (`backend/app/database/migrations.py`, `scripts/upgrade_db.py`) preserving existing `.env` secrets, Day 3 research databases, and Chroma indexes.
  - **Reproducible 40-Question Evaluation Engine:** `backend/app/services/evaluation/*`, CLI runner (`scripts/run_evaluation.py`), and FastAPI routes (`/api/evaluation/*`) supporting `retrieval_only` (default), `full_answer` (explicit Gemini quota opt-in), and `selected_cases` (`D3-001,D3-025,...`), persisting immutable reports under `reports/evaluations/` and SQLite `evaluation_runs` with JSON/CSV export and compatibility-checked run comparison.
  - **Evaluation Dashboard UI (`/evaluation`):** Trigger evaluation runs from persisted controls, inspect per-case RRF channels, missed primaries, and citation outcomes, compare compatible runs, and export reports without mock data.
  - **Security & Reliability Hardening:** Loopback-only CORS default (`ENABLE_LAN_CORS=false`), bounded HTTP payload size (`MAX_REQUEST_BODY_BYTES=262144`, returning `413 request_too_large`), log secret redaction (`_SecretRedactionFilter`), and explicit local single-user trust model documented in [SECURITY.md](docs/SECURITY.md).

## Folder Structure

```text
build-it-better-main/
├── backend/
│   ├── app/
│   │   ├── api/routes/          # health, documents/library, research, ingestion, retrieval, threads, evaluation
│   │   ├── database/            # SQLAlchemy models (Document..EvaluationRun), migrations, engine, Pydantic schemas
│   │   ├── services/
│   │   │   ├── evaluation/      # metric_calculator, evaluation_store, evaluator, evaluation_runner
│   │   │   ├── ingestion/       # source_registry, download_service, pdf_extractor, section_parser, chunker, ingestion_service
│   │   │   ├── retrieval/       # basic_retriever, fts_index_manager, embedding_service, vector_store, vector_index_manager, fusion, hybrid_retriever, closest_sections
│   │   │   ├── threads/         # thread_service (threads, AnswerClaim, ThreadPin CRUD)
│   │   │   ├── generation/      # gemini_service
│   │   │   ├── citation_formatter.py
│   │   │   ├── citation_verifier.py
│   │   │   ├── refusal_service.py
│   │   │   └── research_pipeline.py
│   │   ├── config.py
│   │   └── main.py
│   ├── tests/                   # Pytest suites + Day 2 benchmark + Day 3 40-question evaluation fixtures
│   └── requirements.txt
├── data/
│   ├── raw/                     # Official statutory PDFs
│   └── manifests/               # source_manifest.json
├── docs/
│   ├── DAY1_GAP_AUDIT.md
│   ├── DAY1_COMPLETION_REPORT.md
│   ├── DAY2_GAP_AUDIT.md
│   ├── DAY2_COMPLETION_REPORT.md
│   ├── DAY3_GAP_AUDIT.md
│   ├── DAY3_COMPLETION_REPORT.md
│   ├── DAY4_BASELINE_AUDIT.md
│   ├── DAY4_COMPLETION_REPORT.md
│   └── SECURITY.md
├── reports/
│   ├── evaluations/             # Immutable Day 4 JSON evaluation run artifacts
│   ├── day2_retrieval_benchmark.json
│   └── day3_evaluation_validation.json
├── scripts/
│   ├── bootstrap_install.py
│   ├── download_sources.py
│   ├── evaluate_retrieval.py
│   ├── run_evaluation.py
│   ├── upgrade_db.py
│   ├── validate_day3_evaluation_set.py
│   └── verify_sources.py
├── src/
│   ├── components/              # layout, library, threads, evaluation, research, evidence, documents, ingestion, ui
│   ├── lib/api.ts               # Typed FastAPI client
│   ├── routes/                  # /, /sources, /threads, /threads/$threadId/print, /evaluation, /ingestion
│   └── test/                    # Vitest tests
├── install.ps1
├── install.bat
└── .env.example
```

## Official Legal Document Sources

| ID                | Instrument                                                             | Source Authority   | Official Record                                                                                                    |
| :---------------- | :--------------------------------------------------------------------- | :----------------- | :----------------------------------------------------------------------------------------------------------------- |
| `IT_ACT_2000`     | Information Technology Act, 2000                                       | MeitY / India Code | [India Code 123456789/496511](https://indiacode.gov.in/handle/123456789/496511)                                    |
| `DPDP_ACT_2023`   | Digital Personal Data Protection Act, 2023                             | MeitY              | [DPDP Act 2023 PDF](https://www.meity.gov.in/static/uploads/2024/02/Digital-Personal-Data-Protection-Act-2023.pdf) |
| `SPDI_RULES_2011` | IT (Reasonable Security Practices and Procedures and SPDI) Rules, 2011 | MeitY / India Code | [India Code 123456789/510187](https://indiacode.gov.in/handle/123456789/510187)                                    |
| `DPDP_RULES_2025` | Digital Personal Data Protection Rules, 2025 (`G.S.R. 846(E)`)         | MeitY              | [DPDP Rules 2025 PDF](https://www.meity.gov.in/static/uploads/2025/11/53450e6e5dc0bfa85ebd78686cadad39.pdf)        |

## Setup & Running Locally

### One-Command Windows Installation

Clone the repository, add your `GEMINI_API_KEY` to `.env` (or let the installer copy `.env.example`), and run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1
```

Or double-click / launch from `cmd.exe`:

```bat
install.bat
```

To verify prerequisites, `.env`, PDF sources, DB schema migrations, and index sync without installing packages:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1 -CheckOnly
```

### Manual Step-by-Step Setup

#### 1. Environment Variables

Copy `.env.example` to `.env` in the project root and set `GEMINI_API_KEY`:

```powershell
Copy-Item .env.example .env
```

Key configuration variables in `.env.example`:

- `EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2`
- `EMBEDDING_DEVICE=cpu`
- `CHROMA_PERSIST_DIR=storage/chroma`
- `CHROMA_COLLECTION_NAME=niyam_legal_chunks_v1`
- `RRF_K=60`, `RRF_EXACT_WEIGHT=3.0`, `RRF_LEXICAL_WEIGHT=1.0`, `RRF_SEMANTIC_WEIGHT=1.0`, `RRF_DOC_HINT_WEIGHT=0.35`
- `ENABLE_LAN_CORS=false`, `MAX_QUESTION_CHARS=2000`, `MAX_REQUEST_BODY_BYTES=262144`

#### 2. Python Dependencies (CPU-Compatible)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
```

`sentence-transformers`, `chromadb`, and `numpy` run on CPU by default—no GPU/CUDA setup is required. On first run with internet access, `sentence-transformers/all-MiniLM-L6-v2` is downloaded once into your HuggingFace cache; subsequent starts load directly from the local cache (`local_files_only=True` first).

#### 3. Verify PDFs, Ingest Corpus, and Build Vector Index

```powershell
python scripts\verify_sources.py
```

Start the backend (`uvicorn`), then ingest and build/sync the ChromaDB vector index (`storage/chroma/` is derived from SQLite `storage/niyam.db` and is always rebuildable):

```powershell
uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
```

In another terminal (or via the `/ingestion` UI):

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/ingestion/run
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/retrieval/reindex -ContentType "application/json" -Body '{"force_rebuild": false}'
Invoke-RestMethod http://127.0.0.1:8000/api/retrieval/status
```

#### 4. Start the TanStack Start Frontend (`http://localhost:3000`)

```powershell
npm install
npm run dev -- --port 3000
```

## Running Tests & Retrieval Benchmark

```powershell
# Backend tests (mocked Gemini & local fixtures)
python -m pytest -c backend\pytest.ini backend\tests -v

# Optional live Gemini integration test
$env:RUN_LIVE_GEMINI_TESTS="1"
python -m pytest -c backend\pytest.ini backend\tests\test_gemini_integration_optional.py -v
Remove-Item Env:RUN_LIVE_GEMINI_TESTS

# Day 2 retrieval benchmark (writes reports/day2_retrieval_benchmark.json)
python scripts\evaluate_retrieval.py --k 5

# Day 3 40-question evaluation dataset validation (writes reports/day3_evaluation_validation.json)
python scripts\validate_day3_evaluation_set.py

# Day 4 reproducible 40-question evaluation suite (retrieval-only default; writes reports/evaluations/)
python scripts\run_evaluation.py --mode retrieval-only

# Day 4 selected-case evaluation with live Gemini & citation verification (uses Gemini quota)
python scripts\run_evaluation.py --mode selected-cases --cases D3-001,D3-025,D3-040 --include-llm

# Database migration status / safe upgrade check
python scripts\upgrade_db.py --check

# Frontend checks
npm test
npx tsc --noEmit
npm run lint
npm run build
```

## Understanding Refusal & Troubleshooting

- **Refusal behaviour:** When a query is clearly outside Indian IT/data-protection law (`out_of_scope`), asks for a non-existent section (`no_evidence`), has ambiguous bare numbers like `"Section 8"` (`ambiguous_provision`), or fails relevance thresholds (`insufficient_evidence`), NIYAM skips Gemini generation and displays a calm refusal notice along with **suggested closest provisions** (explicitly labelled as _not_ verified support for an answer).
- **Model/Index errors:** If the embedding model cannot download or `storage/chroma/` is missing or incompatible, `hybrid_retrieve` automatically switches to **degraded mode** (Exact Identifier + SQLite FTS5/lexical) and reports the degraded state in `/api/retrieval/status` and the UI's collapsible **Retrieval details** trace. Rebuild the vector index via `POST /api/retrieval/reindex` with `{"force_rebuild": true}`.
- **Disclaimer:** NIYAM provides statutory legal research assistance only and does not constitute personalized legal advice.
