# NIYAM `v1.0.0` — Live Demo Script & Evidence Checklist

**Target Duration:** 6–7 minutes  
**Preconditions:** Backend running on `http://127.0.0.1:8000`, frontend running on `http://localhost:3000`, valid `GEMINI_API_KEY` (or `LLM_PROVIDER=openai_compatible`) configured in `.env`, corpus synced (`4` documents, `209` provisions, `237` chunks).

---

## Part 1 — Setup, Authentication & Role Isolation (1.5 min)

1. Open `http://localhost:3000` cleanly on a fresh database (or sign in at `/login` on an initialized database).
2. On `/setup` (fresh DB), create the first **Administrator** account (`admin`, 10+ char password). Point out that `/api/auth/setup` closes automatically once an admin exists (no public self-signup).
3. Open **Admin → Users** (`/admin/users`), create an **Associate** account, and point out:
   - Argon2id password hashing + HTTP-only `niyam_session` cookie + `X-CSRF-Token`.
   - User-isolated private research threads, private uploaded documents, and usage logs.

---

## Part 2 — Matters, Hybrid Retrieval & Citation-Verified Research (2 min)

1. Open **Matters** (`/matters`), create a legal workspace (e.g., `DPDP Compliance Audit — Client A`), and show the **Research** (`/`) matter filter selector.
2. Create a thread inside that matter and ask:
   - **Exact statutory question:** `What compensation liability applies under Section 43A of the IT Act, 2000 when a body corporate fails to protect sensitive personal data?`
   - Point out **Retrieval Trace** (`exact_identifier` + `fts5` + `semantic` fused via `rrf`), **Verified Citations** (`[IT Act, 2000, Section 43A, PDF pp. 7–7]`, verified against SQLite), and expandable **Statutory Evidence** with exact PDF page provenance.
3. Ask a **conceptual paraphrase question** without section numbers (e.g., `What obligations apply to safeguarding personal data and reporting breaches under Indian law?`) to demonstrate hybrid FTS5 + ChromaDB semantic ranking.
4. Ask an **out-of-scope / missing section question** (e.g., `What are the penalties under Section 999 of the Indian Penal Code?`) to show honest refusal with **Closest Candidate Provisions** labeled explicitly as _closest sections — did not directly answer_.
5. Pin an answer and a statutory section, open **Threads** (`/threads`) and **Printable Matter Note** (`/matters/<id>/print`) to show citation-preserving print output.

---

## Part 3 — Custom PDF / HTML Document Ingestion (1 min)

1. Navigate to **Ingestion & Custom Upload** (`/ingestion`).
2. Upload a statutory `.html` or `.pdf` file (or demonstrate Official HTTPS URL validation rules `.gov.in` / `.nic.in`).
3. Point out:
   - HTML sanitization strips `<script>`, `onclick`, and unsafe URIs (`Sanitized untrusted HTML...` warning recorded).
   - Automatic SQLite + FTS5 + ChromaDB indexing; open the newly uploaded document in **Statutory Library** (`/sources`) and verify private visibility isolation.

---

## Part 4 — Multi-Provider LLM Settings, Usage & 40-Question Evaluation (1.5 min)

1. Navigate to **LLM Settings & Usage** (`/settings`):
   - Show active provider (`gemini` / `openai_compatible` / `local_openai`), masked API key (never exposed raw), and recorded token/latency telemetry (`/api/usage`).
2. Navigate to **Evaluation** (`/evaluation`):
   - Show the **40-question dataset**, `Primary Recall@5`, `Primary Recall@8`, `MRR`, `nDCG@5`, `Correct Refusal Rate`, `Overall Citation Accuracy (CEHPOINT >=80% target)` vs honest `N/A` in retrieval-only mode, plus run-to-run comparison guard when modes differ.
3. Click any case in the **Case Inspector** to inspect retrieved RRF channel ranks, verified/rejected citations, and per-claim support status.

---

## Recording & Screenshot Checklist

- [ ] Browser opened at `http://localhost:3000` (no secret values or `.env` visible on screen).
- [ ] First-run admin setup / login + `/admin/users` shown.
- [ ] Research query with verified citation + clickable evidence drawer shown.
- [ ] Refusal + closest provisions shown.
- [ ] Custom PDF/HTML upload + Statutory Library browse shown.
- [ ] Matter workspace + printable research note shown.
- [ ] `/settings` (masked key + usage logs) and `/evaluation` (metrics + inspector) shown.
