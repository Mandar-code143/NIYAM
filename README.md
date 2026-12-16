# NIYAM — Cited Statutory Legal Research Assistant

NIYAM is an AI-powered statutory legal research workstation for **Indian Information Technology and Data Protection Law**. Every research response is grounded in verbatim statutory provisions extracted from official Government of India PDFs and verified against a local SQLite database before citations are displayed.

## Day 1 Scope

Day 1 delivers the corpus pipeline and end-to-end thin slice:

1. Official statutory PDF ingestion for four primary instruments (`IT_ACT_2000`, `DPDP_ACT_2023`, `SPDI_RULES_2011`, `DPDP_RULES_2025`).
2. Page-aware PyMuPDF extraction (`PageExtraction`) retaining original text, page numbers, hashes, and layout warnings.
3. Document-specific legal section & rule parsing (`Section`) with alphabetic suffix support (`43A`, `66A`), marginal-heading alignment, bilingual Gazette page filtering, and schedule isolation.
4. Deterministic legal-aware chunking (`Chunk`) keeping provisions intact or splitting long provisions at subsection boundaries.
5. Basic statutory retrieval (exact legal identifier recognition + SQLite FTS5 with lexical fallback).
6. Server-side Google Gen AI structured generation (`google-genai`) + database-backed citation verification (`CitationVerifier`) + Answer/Citation persistence (`Answer`, `Citation`, `Thread`).
7. TanStack Start workstation UI with Research (`/`), Sources (`/sources`), Ingestion Status (`/ingestion`), Evidence Panel, and Citation Drawer.

## Architecture

- **Frontend:** TanStack Start + React 19 + TypeScript + Vite + Tailwind CSS v4 + Radix UI + Lucide Icons (`http://localhost:3000` or Vite dev port).
- **Backend:** Separate Python 3.10+ FastAPI service (`http://localhost:8000`) + SQLAlchemy 2.0 + SQLite + PyMuPDF + Google Gen AI SDK (`google-genai`).
- **Security boundary:** `GEMINI_API_KEY` is read strictly by the Python backend and is never exposed to the browser. Hosted Lovable browser previews do not execute the Python backend.

## Folder Structure

```text
build-it-better-main/
├── backend/
│   ├── app/
│   │   ├── api/routes/          # health, documents, research, ingestion
│   │   ├── database/            # SQLAlchemy models, engine, Pydantic schemas
│   │   ├── services/
│   │   │   ├── ingestion/       # source_registry, download_service, pdf_extractor, section_parser, chunker, ingestion_service
│   │   │   ├── retrieval/       # basic_retriever (identifier + FTS5 + lexical fallback)
│   │   │   ├── generation/      # gemini_service
│   │   │   ├── citation_verifier.py
│   │   │   └── research_pipeline.py
│   │   ├── config.py
│   │   └── main.py
│   ├── tests/                   # Pytest suites (mocked Gemini for unit tests)
│   └── requirements.txt
├── data/
│   ├── raw/                     # Official statutory PDFs
│   └── manifests/               # source_manifest.json
├── docs/
│   ├── DAY1_GAP_AUDIT.md
│   └── DAY1_COMPLETION_REPORT.md
├── scripts/
│   ├── download_sources.py
│   └── verify_sources.py
├── src/
│   ├── components/              # layout, research, evidence, documents, ingestion, ui
│   ├── lib/api.ts               # Typed FastAPI client
│   ├── routes/                  # /, /sources, /ingestion
│   └── test/                    # Vitest tests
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

### 1. Environment Variables

Copy `.env.example` to `.env` in the project root:

```sh
cp .env.example .env
```

Set `GEMINI_API_KEY` in `.env` for live AI answer generation. If `GEMINI_API_KEY` is unset, corpus ingestion, parsing, database persistence, source browsing, and statutory retrieval still work; answer generation returns an explicit `llm_not_configured` state.

### 2. Python Backend Setup

```sh
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r backend/requirements.txt
```

### 3. Download & Verify Official PDFs

```sh
python scripts/download_sources.py
python scripts/verify_sources.py
```

If an official portal temporarily blocks automated download, place the official PDF manually in `data/raw/<DOCUMENT_ID>.pdf` and re-run `python scripts/verify_sources.py`.

### 4. Start the Backend API (`http://localhost:8000`)

```sh
uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
```

On startup, SQLite initializes at `storage/niyam.db` (anchored to project root). Trigger ingestion via the **Ingestion status** UI page (`/ingestion`) or `POST http://localhost:8000/api/ingestion/run`.

### 5. Frontend Setup & Startup (`http://localhost:3000`)

```sh
npm install
npm run dev -- --port 3000
```

If Vite runs on port `5173`, `CORS_ORIGINS` already allows both `http://localhost:3000` and `http://localhost:5173`.

## Running Tests & Checks

```sh
# Backend unit tests (uses mocked Gemini; optional live test skips if GEMINI_API_KEY is unset)
pytest backend/tests

# Frontend tests, typecheck, lint, and production build
npm test
npx tsc --noEmit
npm run lint
npm run build
```

## Citation Limitations & Legal Disclaimer

- **Source reference verified** confirms that a cited identifier (`section_id`) maps to an actual stored statutory provision in NIYAM's SQLite corpus and was present in the retrieved evidence context. It does **not** certify complete legal correctness or current enforcement/commencement status unless verified notifications are stored.
- NIYAM provides statutory research assistance only and does **not** constitute personalized legal advice.

## Day 1 Limitations & Planned Day 2 Extensions

- **Day 1 Limitations:** Lexical + FTS5 retrieval only (no dense vector search or ChromaDB yet), single-turn research answers without full multi-turn thread history UI, and commencement/amendment notifications stored as unverified metadata placeholders.
- **Planned Day 2:** Sentence-Transformer embeddings + ChromaDB vector index, Reciprocal Rank Fusion (RRF) hybrid retrieval, agentic tool orchestration, and richer refusal/closest-provision guidance.
