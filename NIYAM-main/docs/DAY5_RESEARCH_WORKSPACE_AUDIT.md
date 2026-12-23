# NIYAM — Day 5 Research Workspace & Matters Audit

**Audit Timestamp:** 2026-12-22T20:14:00+05:30  
**Scope:** Statutory Library, Matters, Persistent Threads, Pinning, Ownership Isolation, and Printable Notes

---

## 1. End-to-End Associate Workflow Verification

| Step | Capability                               | Backend Endpoint / Service                                 | Frontend Route / Component                             | Verification Status                                                                                                                    |
| :--- | :--------------------------------------- | :--------------------------------------------------------- | :----------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------- |
| 1    | Login / First-run setup                  | `POST /api/auth/setup`, `POST /api/auth/login`             | `/setup`, `/login`, `AuthContext.tsx`                  | Tested (`test_auth_and_isolation.py`, routing Vitest)                                                                                  |
| 2    | Create/access authorized matter          | `GET/POST/PATCH /api/matters`, `/api/matters/{id}/members` | `/matters` (`matters.index.tsx`)                       | Tested (`test_auth_and_isolation.py` cross-user isolation + clean-checkout smoke check `201`)                                          |
| 3    | Start matter-linked research thread      | `POST /api/threads` (`matter_id`)                          | `/` (`index.tsx` matter & thread selectors)            | Tested (`test_threads.py`, clean-checkout smoke check `201`)                                                                           |
| 4    | Ask legal question & inspect citations   | `POST /api/research/ask`                                   | `ResearchComposer`, `ResearchAnswer`, `CitationDrawer` | Tested (`test_research_and_api.py`, `test_day2_citation_and_refusal.py`)                                                               |
| 5    | Pin answers & statutory provisions       | `GET/POST/DELETE /api/threads/{id}/pins`                   | `PinToThreadDialog.tsx`, `PinnedItems.tsx`             | Tested (`test_thread_pins.py`, `day3-library-threads.test.tsx`)                                                                        |
| 6    | Revisit threads & saved answers          | `GET /api/threads`, `GET /api/threads/{id}`                | `/threads` (`ThreadWorkspace.tsx`)                     | Tested (`test_threads.py`, `day3-library-threads.test.tsx`)                                                                            |
| 7    | Printable thread & matter research notes | `GET /api/threads/{id}`, `GET /api/matters/{id}/threads`   | `/threads/$threadId/print`, `/matters/$matterId/print` | Print routes, `print:hidden` controls, `window.print()`, and consolidated citation sections verified via route & Vite build inspection |

---

## 2. Print View & Isolation Review

- **Printable Views:** Both `src/routes/threads.$threadId.print.tsx` and `src/routes/matters.$matterId.print.tsx` hide interactive navigation/print toolbars (`no-print ... print:hidden`), strip card borders in print (`print:border-0 print:bg-white print:p-0`), and render full Q&A turn chronology, verified citations, pinned statutory references, and timestamps. Notice: automated browser PDF-printer binary invocation cannot run headless in unit tests; print styling and DOM layout were verified in source and production SSR/client bundle (`vite build`).
- **Ownership & Legacy Data Isolation:** Legacy pre-authentication threads/answers (`owner_user_id IS NULL`) remain unexposed to anonymous or associate accounts and are assigned strictly to the first Administrator on `/api/auth/setup` (`auth_service.py:_assign_legacy_records_to_admin`).
- **Cross-User & Cross-Matter Enforcement:** `test_auth_and_isolation.py` verifies directly at FastAPI API boundaries that unauthenticated calls return `401` and an associate receives `403`/`404` when attempting to read another user's matter, thread, pins, or private documents.
