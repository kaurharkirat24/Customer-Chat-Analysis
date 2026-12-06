# CX Flow — Refactor & Improvement Plan

**Goal:** better code quality, less leftover code, consistent code standards, a clean folder structure. Each phase must leave the app working.

## Status

| Phase | Status |
|---|---|
| 0 — Housekeeping & configuration | ✅ Done (0.B leftovers deferred: non-breaking, do once things settle) |
| 1 — Remove Google sign-in | ✅ Done |
| 2 — Backend restructure | 🚧 **In progress**: steps 1–4 of 5 done |
| 3 — Correctness & security fixes | 🔲 Not started (some items already done, ticked below) |
| 4 — Frontend cleanup | 🔲 Not started (some items already done, ticked below) |
| 5 — pgvector RAG | 🔲 Not started |
| 6 — Docs & final pass | 🔲 Not started |

Legend: `[x]` done · `[ ]` to do. Tick items here as they land, so this file stays the single source of truth.

## Decisions (agreed)

| Topic | Decision |
|---|---|
| Google OAuth | Remove **Sign-in with Google** only. Email/password JWT login stays. Gmail API ingestion (its own OAuth token) stays. |
| S3 / attachments | Leave S3 code in place for now; no attachment testing. App must **not break** when S3 is unconfigured. Final storage decision comes at the end. |
| Pinecone | Replace with **pgvector** in the existing Postgres. (Pinecone was never implemented, only an env var + plan doc.) |
| Tests / Alembic | Out of scope for now. |
| Env config | **One `.env` in the project root**, shared by docker compose, the backend and Vite. Template: root `.env.example`. |

## Assumptions

- Current database contents are dev data. Since there are no migrations, schema changes (e.g. status column) are applied by **resetting the dev DB** (`docker compose down -v`).
- Gemini stays the LLM provider.

## Workflow for every phase

1. Work on the current branch (`feature_enhancements_updates`); **one commit per phase** (Phase 2: one per step), so any change can be undone with `git revert`.
2. Keep changes to the phase's scope: no drive-by cleanups that could break things.
3. Smoke test: `docker compose up --build`, sign up/log in, `POST /api/interactions/mock`, check dashboard + review queue + interaction detail.
4. Tick the items in this file.

## E2E test findings (2026-12-06)

Full stack in Docker (separate project, fresh DB, `GMAIL_ENABLED=false`), real Gemini, UI driven in headless Chrome. Working: signup/login/logout, mock ingestion for 8 intents (classification and routing correct), dashboard, interactions list + filters + spam tab, detail, review queue, self-resolve / reject / approve, customers, 404s, redirects. No JS errors; backend logs clean.
Not covered: real Gmail polling and sending, S3 attachments, JWT expiry.

High
- [x] **AI draft promises actions nobody took** ("I have processed a full refund ... 3 to 5 business days"). Fixed: the draft prompt forbids claiming actions or promising refunds, credits, deadlines or outcomes. Re-tested with real Gemini on two refund requests: drafts only acknowledge and say the team will follow up.
- [x] **Spam still gets an auto-reply.** Fixed: `route_intent` sends `is_spam=True` to a `spam` node first (`Spam_Ignored`, status `Spam`, no outgoing message or email).
- [x] **API is open.** Fixed: `app/auth/dependencies.py::get_current_user` on the interactions, review and customers routers (only `/auth/*` and `/health` stay open). Frontend `src/api.js::apiFetch` sends the token; a 401 clears it and returns to login. `resolved_by` now comes from the logged-in user. Tokens use `ACCESS_TOKEN_EXPIRE_MINUTES` (were hard-coded 15 min).
- [x] **Gmail polling is on by default.** Fixed: `GMAIL_ENABLED=false` in `.env` and `.env.example` (set `true` to process the real inbox).

UI → Phase 4
- [x] Signup validation errors show `[object Object]`. Fixed: Login joins the 422 `msg` values.
- [x] `/interactions/<missing id>` renders an empty detail page. Fixed: non-OK responses show "Interaction not found."
- [x] Clicking a customer showed all interactions. Fixed: Interactions reads `?search=` from the URL.
- [x] A failed resolve was silently ignored. Fixed: the error message is shown in the review panel.
- [ ] Dashboard metrics are computed in the browser from the 100-row list, so they are wrong past 100 interactions; spam is counted; "Auto-resolved" counts escalated and finance-pending items. Needs a backend stats endpoint.
- [ ] Not responsive: on a phone-width screen the sidebar takes most of the width and the content is cut off.
- [x] Customers page showed only the first 20. Fixed: Previous/Next paging, heading uses `total`, search runs on the server (`GET /customers/?search=`) across all pages.
- [x] Status filter lacked `Re_Routed`, `Failed_AI_Analysis`, `Processed`; timeframe lacked "Past 1 Year". Fixed (spam stays in the Spam tab).

Backend (low)
- [x] No password rules. Fixed: minimum 8 characters (`UserCreate`, plus `minLength` on the signup form).
- [x] Approve without a valid customer email logged a send. Fixed: returns 400 ("use self-resolve instead"); a `None` result from `send_email` is now a failure (500), so approve only logs `Human_Approved_Send` when Gmail accepted the message.
- [x] `/interactions/mock` accepted any string as `email`. Fixed: `EmailStr`.
- [x] Billing node set status `Pending`. Fixed: `Escalated` (handed to finance).

---

## Phase 0 — Housekeeping & configuration ✅

### 0.A Done

- [x] `backend/app/core/config.py`: typed settings (`pydantic-settings`). Required: `DATABASE_URL`, `SECRET_KEY` (≥ 32 chars), `GEMINI_API_KEY`. Wired into DB, Gemini (model configurable), S3 (optional), Gmail (token path, poll interval, `GMAIL_ENABLED`, `SYSTEM_EMAIL_ADDRESS`, which falls back to the Gmail profile address), CORS.
- [x] Logging: `from loguru import logger` in each module, f-string messages, no setup module. Only important events are logged (errors, warnings, key milestones). No `print` left in app code (scripts excepted).
- [x] Removed the fake `OpenAIProvider`; `get_llm()` returns Gemini.
- [x] Attachments are skipped with a warning when S3 isn't configured.
- [x] `requirements.txt` pinned; removed unused `langchain`, `langchain-google-genai`, `passlib`; added `pydantic-settings`.
- [x] Docker: Python 3.13; secrets excluded from the image; `token.json` mounted read-only; container `DATABASE_URL` built from `POSTGRES_*`; db container no longer receives app secrets.
- [x] Scripts: deleted `alter_db.py`; `reset_db.py` (with confirmation) and `send_test_emails.py` (`--to`) in `backend/scripts/`, run as `python -m scripts.<name>` from `backend/`.
- [x] Fixed duplicate `ix_customers_email` index that broke `create_all` on a fresh database.
- [x] Frontend config centralised in `src/config.js`; Vite dev proxy `/api → DEV_API_PROXY_TARGET`; nginx proxies `/api` in Docker.
- [x] Single root `.env` / `.env.example` (backend `config.py`, `vite.config.js` `envDir`, compose `env_file` all point at it).
- [x] Docstrings/comments simplified across modules.
- **Moved to Phase 5:** `pgvector` package and `pgvector/pgvector` image.

### 0.B Deferred leftovers (non-breaking; do after Phase 4 once the structure settles)

Leftovers:
- [x] JWT expiry: `create_access_token` now uses `ACCESS_TOKEN_EXPIRE_MINUTES` (done with route protection).
- [ ] Remove unused `OPENAI_API_KEY` from the local root `.env` (nothing reads it).
- [ ] `requirements.txt`: drop `httpx` (never imported; `google-genai` pulls it in itself).
- [ ] Scripts: remove the `sys.path.insert(...)` hacks (not needed with `python -m scripts.<name>`). In `send_test_emails.py`, create the temp files inside `main()`, not at import.
- [ ] Frontend template leftovers, all unreferenced: `src/App.css`, `src/assets/hero.png`, `src/assets/react.svg`, `src/assets/vite.svg`, `public/icons.svg`; replace the Vite-template `frontend/README.md` (delete it; the root README covers the frontend).
- [ ] `frontend/Dockerfile`: `as build` → `AS build` (BuildKit casing warning).

Code-standards tooling (baseline: **ruff 77 findings**, **eslint 14 errors**):
- [ ] Add `backend/pyproject.toml` with ruff config (`line-length = 110`, target `py313`, rules `E,F,W,I,B,UP,SIM`) and run `ruff check --fix` + `ruff format` once as its own commit (mechanical only: unused imports, import order, `Optional[X]` → `X | None`, `timezone.utc` → `UTC`). Leave behaviour-changing findings (B008 FastAPI `Depends` defaults, B005 `.strip('```json')`) to their phases. B008 is a FastAPI false positive: configure `extend-immutable-calls` for `Depends`/`Query`.
- [ ] Fix the 14 eslint errors (unused `React` imports, unused icons/vars).
- [ ] Add `.editorconfig` (UTF-8, LF, final newline, 4 spaces py / 2 spaces js) and `.gitattributes` (`* text=auto eol=lf`) to stop the CRLF/LF churn git warns about on Windows.
- [ ] Optional: `pre-commit` with ruff + eslint hooks.

Local working-directory cleanup (untracked, already git-ignored; just tidy the disk):
- [ ] `venv/` lives in the repo root while the README says `backend/venv`. Pick one location: **`backend/.venv`**, and update README.
- [ ] `cx_documentation.md`, `cx_implementation_plan.md`, `cx_prd.md`, `cx_task.md` in the root: move them to a git-ignored `docs/archive/` (or delete the outdated Pinecone plan now instead of in Phase 6).
- [ ] Delete stale `__pycache__/` and `frontend/dist/` build output whenever convenient.

---

## Phase 1 — Remove Google sign-in ✅

Scope is deliberately small so the Phase 2 restructure starts from less code. File paths below are the pre-Phase 2 ones.

Backend
- [x] `api/auth.py`: delete `POST /auth/google`, `GoogleTokenRequest`, the `id_token` / `google_requests` imports and the now-unused `settings` and `pydantic.BaseModel` imports. Login keeps a single "Incorrect email or password" path.
- [x] `app/core/config.py`: remove `google_client_id`.
- [x] `models/user.py`: `InternalUser.hashed_password` → `nullable=False` (applies to new databases; `create_all` doesn't alter an existing table).
- [x] `services/auth.py`: **kept** the `if not hashed_password` guard on purpose, so leftover Google-only users in an existing DB get a 401, not a 500.
- [x] Keep `google-auth`, `google-auth-oauthlib`, `google-api-python-client`: Gmail ingestion still needs them.

Frontend
- [x] `pages/Login.jsx`: remove `GoogleOAuthProvider`, the Google button and `/auth/google` handler (also fixes its unused `navigate`).
- [x] `src/config.js`: remove `GOOGLE_CLIENT_ID`.
- [x] `npm uninstall @react-oauth/google` (updates `package.json` + lock file).

Config / docs
- [x] Remove `GOOGLE_CLIENT_ID` and `VITE_GOOGLE_CLIENT_ID` from `.env.example` and the local `.env`.
- [ ] Optional: reset the dev DB (`docker compose down -v`) to get the non-nullable column. Not required: the guard above keeps an old DB working.

Verified: no match for `google_client_id|GOOGLE_CLIENT_ID|oauth/google|id_token` outside Gmail code; signup/login/duplicate/bad-password return 200/200/400/401 and `/auth/google` is 404 (TestClient on in-memory SQLite); frontend builds. Still to do: full Docker smoke test.

---

## Phase 2 — Backend restructure

One folder per module under `app/`. Inside a module: `routes.py` (endpoints only), `models.py` (Pydantic request/response models), `handler.py` (business logic, only where there is some), `utils.py` (important helpers only). All database tables live in `app/db/schemas.py`. No empty placeholder files; no imports inside functions.

```
backend/
  main.py                 # app, CORS, routers, /health, startup (init_db + Gmail poller)
  requirements.txt
  Dockerfile
  scripts/                # setup_gmail_auth.py, reset_db.py, send_test_emails.py
  app/
    core/config.py        # settings
    db/
      database.py         # engine, SessionLocal, Base, get_db
      schemas.py          # every table: InternalUser, Customer, Interaction, ActionLog, Attachment
      init_db.py          # create_all + status-column upgrade
    auth/                 # routes.py, models.py, utils.py (JWT + bcrypt), dependencies.py (get_current_user)
    customers/            # routes.py, models.py
    interactions/         # routes.py, models.py, handler.py (process_incoming: the one pipeline), utils.py
    review/               # routes.py, models.py, handler.py
    attachments/          # storage.py (S3 upload, presigned URLs), utils.py (file validation)
    gmail/                # client.py (fetch/send), poller.py (background loop), utils.py (sender/MIME parsing)
    llm/                  # llm.py (provider interface + Gemini, more providers later), prompts.py
    graph.py              # LangGraph: state, nodes, routing and graph in one file
```

Steps (one commit each):

1. [x] **Move only** (3 commits: `62a882c` db layer, `eb83569` services + graph, `1556cf5` routes). Files moved into the layout above with `git mv`, imports updated, behaviour and API paths unchanged.
   - `models/` → `app/db/`; tables created by `init_db()` at startup instead of on import.
   - `services/` → `app/attachments/` (S3 in `storage.py`, validation split into `utils.py`), `app/gmail/client.py`, `app/llm/llm.py` + `prompts.py`; `graph/` → single `app/graph.py`.
   - Gmail polling loop moved out of `main.py` into `app/gmail/poller.py`; `main.py` only builds the app, registers routers, `/health` and startup.
   - `api/` + `schemas/` → `app/auth`, `app/customers`, `app/interactions`, `app/review` (`routes.py` + Pydantic `models.py`).
   - Function-level imports moved to the top of each file.
   - Verified after each commit with TestClient on SQLite: same 10 routes; signup/login/bad login 200/200/401; list, queue, detail and resolve endpoints return the same data.
2. [x] **Thin routes, one pipeline.**
   - Gmail poller and `/ingestion/mock` both call `interactions/handler.process_incoming(...)`: saves customer, interaction and attachments, runs the graph, stores the result. On AI failure it rolls back, marks the interaction `Failed_AI_Analysis` and logs a `System_Alert`.
   - Mock path now stores confidence/priority/feature/spam and returns 200 with `"message": "AI analysis failed"` on AI failure (was a 500). Mock messages still send no emails (`send_replies=False`).
   - Poller: fetch → `process_incoming` per email; one bad email no longer stops the rest.
   - Review decisions in `review/handler.py`; the route only does 404 / 400 / 500 mapping.
   - `gmail/utils.py`: `parse_sender`, `extract_parts` (was a nested function in `fetch_unread_emails`).
   - Verified with TestClient on SQLite, LLM graph and Gmail faked: mock success + AI failure, poller (sender parsing, attachments, reply address), review 400/404/500/approve/reject, `extract_parts` on nested MIME parts.
3. [x] **Response models and query fixes.**
   - Every endpoint has a `response_model` from its module's `models.py` (JSON field names unchanged, so the frontend is unaffected). Only `/health` still returns a plain dict.
   - `GET /customers/{id}` returns 404 instead of `{"error": ...}`.
   - N+1 queries removed: interactions list 3 queries (was 1 + 3 per row), review queue 2 (was 1 + 2 per row), customers list 4 (was 2 + 2 per customer). Uses `joinedload`/`selectinload` and one aggregate count query.
   - `interactions/utils.py`: `timeframe_start`, `message_preview`.
   - Fixed the Customers page, which read the paginated response as an array (`data.customers`).
4. [x] **Rename** `/ingestion/interactions` → `/interactions/`, `/ingestion/mock` → `/interactions/mock`; `Dashboard.jsx` and `Interactions.jsx` updated.
   - Verified with TestClient on SQLite (old paths 404, filters, pagination, ordering, 404s, query counts) and `npm run build`.
5. [ ] `human_review_node` uses the provider interface, not `llm.client` directly.
- [x] Prompts moved to `app/llm/prompts.py` (step 1).
- [x] No imports inside functions (step 1; `scripts/reset_db.py` keeps one on purpose so it only connects after confirmation).
- [x] Drop the stub `OpenAIProvider` (done in Phase 0).
- [x] Model name (`gemini-2.5-flash`) from config (done in Phase 0).
- [x] Replace `print` with logging (done in Phase 0).

## Phase 3 — Correctness & security fixes

1. [x] **Protect the API:** `get_current_user` on every route except `/auth/*` and `/health`; `resolved_by` from the logged-in user.
   - [ ] Consider disabling open signup (config flag).
2. **Status values:**
   - [x] `interactions.status` is plain `VARCHAR` (was a native Postgres enum accepting only 5 values, so auto-handled interactions failed to save). `Interaction.StatusEnum` lists all 10 values the code writes. Existing DBs are converted automatically at startup by `_upgrade_status_column()` in `app/db/init_db.py` (idempotent; maps old names like `PENDING` → `Pending`). Remove it when migrations land.
   - [x] `Spam` status added.
   - [ ] Validate status in Python (reject unknown values); the enum lives in `app/db/schemas.py`.
3. [x] **Spam handling:** `is_spam=True` goes to a `spam` node that takes no outbound action.
4. [ ] **LLM output validation:** parse Gemini JSON into a Pydantic model with allowed values + safe defaults; fix `.strip('```json')` (strips characters, not a prefix).
5. Gmail reliability:
   - [ ] Mark email as read only after it has been persisted.
   - [x] System mailbox address from config (done in Phase 0).
   - [ ] Dedupe by Gmail message id (store `external_id` on Interaction).
6. [ ] **Outbound email:** `send_email` swallows `HttpError` and returns `None`, so ActionLog is always `"Success"`. Raise, and record real success/failure.
   - [x] Approve path checks the result (E2E fix). Graph auto-reply nodes still log `Success` regardless.
7. [x] **S3 optional:** skip upload/Gemini file attach with a warning when storage isn't configured (done in Phase 0).
8. Misc:
   - [ ] `Attachment.created_at` default evaluated at import time → `server_default=func.now()`, `DateTime(timezone=True)`.
   - [x] JWT expiry uses `ACCESS_TOKEN_EXPIRE_MINUTES`.
   - [x] No `create_all` side effect on import: `init_db()` runs at startup (Phase 2 step 1).
   - [ ] Validate query params with enums/`Literal` (`timeframe`, `decision`) instead of free strings.

## Phase 4 — Frontend cleanup

- [x] One API helper (`src/api.js::apiFetch`): base URL from config, sends the `Authorization` header, on 401 clears the token and redirects to login. Used by every page except Login.
- [ ] Auth context/hook instead of reading `localStorage` in `App.jsx` (currently evaluated once per render tree); one `ProtectedRoute` instead of five copies of the ternary.
- [x] Vite dev proxy `/api` so dev and Docker use the same paths (done in Phase 0).
- [x] API base URL from one place (`src/config.js`, done in Phase 0).
- [ ] Shared constants (statuses, priorities, colors) and reusable components (badges, tables, filters) extracted from pages.
- [x] `resolved_by` no longer sent from the client (server uses the logged-in user).
- [ ] User name from an auth context instead of `jwtDecode` in `Dashboard.jsx`.
- [ ] Folder layout: `src/api/`, `src/auth/`, `src/components/`, `src/pages/`, `src/constants/`, `src/styles/`.

## Phase 5 — pgvector RAG

1. [ ] Add `pgvector` to requirements; Postgres image `pgvector/pgvector:pg15` (alpine → Debian image: reset the volume); `CREATE EXTENSION IF NOT EXISTS vector` in `init_db`.
2. [ ] Table `interaction_embeddings` (`interaction_id`, `content`, `embedding vector(768)`, `created_at`) + HNSW cosine index.
3. [ ] Embeddings via Gemini embedding model (configurable model + dimension).
4. [ ] After an interaction is processed, embed message + intent/sentiment/summary (failure is logged, never blocks the pipeline). `scripts/backfill_embeddings.py` for existing rows.
5. [ ] `POST /api/rag/query`: embed question → top-k similar interactions (optionally filtered by timeframe/intent) → Gemini answers using only that context, returning cited interaction ids.
6. [ ] Frontend "Ask" page: question box, answer, links to cited interactions.

## Phase 6 — Docs & final pass

- [ ] Rewrite README (Postgres not SQLite, Docker-first setup, single root `.env`, Gmail token setup, env reference, architecture diagram of the pipeline). Today it still describes SQLite and `create_all` by hand.
- [ ] Remove `cx_implementation_plan.md` (outdated Pinecone plan), unless done in 0.B.
- [ ] Revisit deferred items: **attachment storage decision**, automated tests, migrations (Alembic).

---

## Execution order

1 → 2 → 3 → 4 → 0.B → 5 → 6. Phases 1 and 2 touch the same files, so Google removal goes first to keep the restructure smaller. 0.B leftovers (incl. ruff/eslint tooling) wait until the structure settles, so formatting churn doesn't mix with real changes. The JWT-expiry fix is done in Phase 3 together with route protection.
