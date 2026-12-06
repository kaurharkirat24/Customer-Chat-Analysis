# CX Flow — Refactor & Improvement Plan

**Goal:** better code quality, less leftover code, consistent code standards, a clean folder structure. Each phase must leave the app working.

## Status

| Phase | Status |
|---|---|
| 0 — Housekeeping & configuration | ✅ Done (0.B leftovers deferred: non-breaking, do once things settle) |
| 1 — Remove Google sign-in | ✅ Done |
| 2 — Backend restructure | ⏭️ **Next** (some items already done, ticked below) |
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

1. Work on the current branch (`feature_enhancements_updates`); **one commit per phase**, so any phase can be undone with `git revert`.
2. Keep changes to the phase's scope: no drive-by cleanups that could break things.
3. Smoke test: `docker compose up --build`, sign up/log in, `POST /api/ingestion/mock` (later `/api/interactions/mock`), check dashboard + review queue + interaction detail.
4. Tick the items in this file.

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
- [ ] JWT expiry: `services/auth.py::create_access_token` ignores `ACCESS_TOKEN_EXPIRE_MINUTES` and defaults to 15 min. Use the setting (config says it's wired; it isn't).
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

Scope is deliberately small so the Phase 2 restructure starts from less code.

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

Today the backend is half-migrated: only `app/core/` is under `app/`; `api/`, `graph/`, `models/`, `schemas/`, `services/` and `main.py` sit at `backend/` root. Phase 2 moves everything under `app/` so there is one package and one import style (`from app.… import …`).

Target layout:

```
backend/
  pyproject.toml          # ruff config (from 0.B)
  requirements.txt
  Dockerfile
  scripts/                # setup_gmail_auth.py, reset_db.py, send_test_emails.py, backfill_embeddings.py
  app/
    main.py               # app factory, lifespan (replaces @app.on_event), routers, CORS from config
    core/                 # config.py, security.py (JWT + bcrypt; replaces services/auth.py)
    db/                   # session.py (engine, SessionLocal, get_db), base.py, init_db.py
    models/               # customer.py, interaction.py, action_log.py, attachment.py, user.py, embedding.py
    schemas/              # Pydantic request/response models for every endpoint
    api/
      deps.py             # get_db, get_current_user
      routes/             # auth.py, interactions.py, review.py, customers.py, rag.py
    services/
      interaction_service.py  # ONE shared pipeline: save customer+interaction → run graph → persist results
      gmail_client.py         # fetch/send only (no DB, no S3 logic inside)
      attachments.py          # validation + S3 wrapper (replaces security_service.py); no-op when unconfigured
      notifier.py             # outbound email sending (called by workflow actions)
      llm/                    # base.py (interface), gemini.py, prompts.py, output schema
      rag/                    # embeddings.py, vector_store.py (pgvector), qa.py
    workflow/             # state.py, nodes.py, routing.py, graph.py   (was graph/)
    workers/gmail_poller.py   # background loop calling interaction_service
```

- [ ] Move modules under `app/` as above; uvicorn entry becomes `app.main:app` (update Dockerfile + README).
- [ ] **Single processing path:** `main.py` (Gmail) and `/ingestion/mock` duplicate the pipeline, and the mock path skips confidence/priority/spam. Both call `interaction_service.process_incoming(...)`.
- [ ] Business logic out of `main.py` and route handlers; routes become thin.
- [ ] Response models (`schemas/`) for every endpoint instead of hand-built dicts; `customers/{id}` returns 404 instead of `{"error": ...}`.
- [ ] Fix N+1 queries (`joinedload`/`selectinload` for customer/logs/attachments in list endpoints; aggregate query for customer counts).
- [ ] Rename `/ingestion/interactions` → `/interactions` (update frontend).
- [ ] Prompts move to `services/llm/prompts.py`; `human_review_node` uses the provider interface, not `llm.client` directly.
- [ ] No function-level imports (`from models.attachment import Attachment` inside functions today).
- [x] Drop the stub `OpenAIProvider` (done in Phase 0).
- [x] Model name (`gemini-2.5-flash`) from config (done in Phase 0).
- [x] Replace `print` with logging (done in Phase 0).

## Phase 3 — Correctness & security fixes

1. [ ] **Protect the API:** `get_current_user` dependency on every route except `/auth/login`, `/auth/signup`, `/health`. Use the logged-in user as `resolved_by` instead of trusting the request body. Consider disabling open signup (config flag).
2. **Status values:**
   - [x] `interactions.status` is plain `VARCHAR` (was a native Postgres enum accepting only 5 values, so auto-handled interactions failed to save). `Interaction.StatusEnum` lists all 10 values the code writes. Existing DBs are converted automatically at startup by `_upgrade_status_column()` in `models/__init__.py` (idempotent; maps old names like `PENDING` → `Pending`). Remove it when migrations land.
   - [ ] Validate status in Python (reject unknown values); add `Spam`; move the enum to `app/models` in Phase 2.
3. [ ] **Spam handling:** route `is_spam=True` to a `spam` node that takes no outbound action (today spam can still trigger auto-reply emails).
4. [ ] **LLM output validation:** parse Gemini JSON into a Pydantic model with allowed values + safe defaults; fix `.strip('```json')` (strips characters, not a prefix).
5. Gmail reliability:
   - [ ] Mark email as read only after it has been persisted.
   - [x] System mailbox address from config (done in Phase 0).
   - [ ] Dedupe by Gmail message id (store `external_id` on Interaction).
6. [ ] **Outbound email:** `send_email` swallows `HttpError` and returns `None`, so ActionLog is always `"Success"`. Raise, and record real success/failure.
7. [x] **S3 optional:** skip upload/Gemini file attach with a warning when storage isn't configured (done in Phase 0).
8. Misc:
   - [ ] `Attachment.created_at` default evaluated at import time → `server_default=func.now()`, `DateTime(timezone=True)`.
   - [ ] JWT expiry uses `ACCESS_TOKEN_EXPIRE_MINUTES` (do it here, together with route protection; also listed in 0.B).
   - [ ] Remove `create_all` side effect on `models` import (move to `init_db` in lifespan).
   - [ ] Validate query params with enums/`Literal` (`timeframe`, `decision`) instead of free strings.

## Phase 4 — Frontend cleanup

- [ ] One API client (`src/api/client.js`): base URL from config, attaches `Authorization` header, on 401 clears token and redirects to login. Today every page calls `fetch` directly and none sends the token.
- [ ] Auth context/hook instead of reading `localStorage` in `App.jsx` (currently evaluated once per render tree); one `ProtectedRoute` instead of five copies of the ternary.
- [x] Vite dev proxy `/api` so dev and Docker use the same paths (done in Phase 0).
- [x] API base URL from one place (`src/config.js`, done in Phase 0).
- [ ] Shared constants (statuses, priorities, colors) and reusable components (badges, tables, filters) extracted from pages.
- [ ] `resolved_by` no longer sent from the client; user name from the auth context instead of `jwtDecode` in each page.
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
