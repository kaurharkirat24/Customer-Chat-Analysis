# CX Flow — Refactor & Improvement Plan

## Decisions (agreed)

| Topic | Decision |
|---|---|
| Google OAuth | Remove **Sign-in with Google** only. Email/password JWT login stays. Gmail API ingestion (its own OAuth token) stays. |
| S3 / attachments | Leave S3 code in place for now; no attachment testing. App must **not break** when S3 is unconfigured. Final storage decision comes at the end. |
| Pinecone | Replace with **pgvector** in the existing Postgres. (Pinecone was never implemented, only an env var + plan doc.) |
| Tests / Alembic | Out of scope for now. |

## Assumptions

- Current database contents are dev data. Since there are no migrations, schema changes (e.g. status column) are applied by **resetting the dev DB** (`docker compose down -v`).
- Gemini stays the LLM provider.

---

## Phase 0 — Housekeeping & configuration ✅ done

- `backend/app/core/config.py`: typed settings (`pydantic-settings`). Required: `DATABASE_URL`, `SECRET_KEY` (≥ 32 chars), `GEMINI_API_KEY`. Wired into DB, JWT, Gemini (model configurable), S3 (optional), Gmail (token path, poll interval, `GMAIL_ENABLED`, `SYSTEM_EMAIL_ADDRESS` — falls back to the Gmail profile address instead of a hard-coded one), CORS.
- `backend/app/core/logging.py`: stdlib logging; `print` replaced in app code. Unused loguru `logging_config.py` removed.
- Removed the fake `OpenAIProvider`; `get_llm()` returns Gemini.
- Attachments are skipped with a warning when S3 isn't configured.
- `requirements.txt` pinned; removed unused `langchain`, `langchain-google-genai`, `passlib`; added `pydantic-settings`.
- Docker: Python 3.10 → 3.13 (pinned deps no longer support 3.10, which is EOL); secrets excluded from the image; `token.json` mounted read-only; DB URL built from `POSTGRES_*` (root `.env`); db container no longer receives app secrets.
- Scripts: deleted `alter_db.py`; moved `reset_db.py` (with confirmation) and `send_test_emails.py` (`--to` argument) into `backend/scripts/`, run as `python -m scripts.<name>` from `backend/`.
- Fixed duplicate `ix_customers_email` index that broke `create_all` on a fresh database.
- **Moved to Phase 5:** `pgvector` package and `pgvector/pgvector` image (nothing uses them before then).

## Phase 1 — Remove Google sign-in

- Backend: delete `POST /api/auth/google`, `GoogleTokenRequest`, `GOOGLE_CLIENT_ID` usage and `id_token` imports in `api/auth.py`.
- `InternalUser.hashed_password` → non-nullable (users created via Google have no password; they're dropped with the DB reset or must sign up again).
- Frontend: remove Google button/provider from `Login.jsx` / `main.jsx`, the `@react-oauth/google` (or equivalent) package, `VITE_GOOGLE_CLIENT_ID`.

## Phase 2 — Backend restructure

Target layout:

```
backend/app/
  main.py                 # app factory, lifespan (replaces @app.on_event), routers, CORS from config
  core/                   # config.py, logging.py, security.py (JWT + bcrypt)
  db/                     # session.py (engine, SessionLocal, get_db), base.py, init_db.py
  models/                 # customer.py, interaction.py, action_log.py, attachment.py, user.py, embedding.py
  schemas/                # Pydantic request/response models for every endpoint
  api/
    deps.py               # get_db, get_current_user
    routes/               # auth.py, interactions.py, review.py, customers.py, rag.py
  services/
    interaction_service.py  # ONE shared pipeline: save customer+interaction → run graph → persist results
    gmail_client.py         # fetch/send only (no DB, no S3 logic inside)
    storage.py              # S3 wrapper; no-op + warning when unconfigured
    notifier.py             # outbound email sending (called by workflow actions)
    llm/                    # base.py (interface), gemini.py, prompts.py, output schema
    rag/                    # embeddings.py, vector_store.py (pgvector), qa.py
  workflow/               # state.py, nodes.py, routing.py, graph.py
  workers/gmail_poller.py # background loop calling interaction_service
backend/scripts/          # setup_gmail_auth.py, reset_db.py, send_test_emails.py, backfill_embeddings.py
```

Key changes:
- **Single processing path:** today `main.py` (Gmail) and `/ingestion/mock` duplicate the pipeline and the mock path skips confidence/priority/spam/email. Both call `interaction_service.process_incoming(...)`.
- Business logic out of `main.py` and route handlers; routes become thin.
- Replace `print` with structured logging everywhere.
- Fix N+1 queries (`joinedload` for customer/logs/attachments in list endpoints).
- Rename `/ingestion/interactions` → `/interactions` (update frontend).
- Drop the stub `OpenAIProvider` (returns fake data); keep the provider interface so another LLM can be added later.
- Model name (`gemini-2.5-flash`) from config, not hard-coded in two places.

## Phase 3 — Correctness & security fixes

1. **Protect the API:** `get_current_user` dependency on every route except `/auth/login`, `/auth/signup`, `/health`. Use the logged-in user as `resolved_by` instead of trusting the request body. Consider disabling open signup (config flag).
2. **Status values:** single `InteractionStatus` enum covering every value actually used (`Action_Taken`, `Logged`, `Escalated`, `Pending`, `Draft_Pending_Approval`, `Resolved`, `Resolved_By_Human`, `Re_Routed`, `Failed_AI_Analysis`, `Spam`); store as `String` validated in Python to avoid native Postgres enum breakage.
3. **Spam handling:** route `is_spam=True` to a `spam` node that takes no outbound action (today spam can still trigger auto-reply emails).
4. **LLM output validation:** parse Gemini JSON into a Pydantic model with allowed values + safe defaults; fix `.strip('```json')` (strips characters, not a prefix).
5. **Gmail reliability:** mark email as read only after it has been persisted; system mailbox address (currently hard-coded) from config; dedupe by Gmail message id (store `external_id` on Interaction).
6. **Outbound email:** `send_email` currently swallows errors and returns `None` → raise/log properly so action logs reflect real success/failure (ActionLog is always `"Success"` today).
7. **S3 optional:** if storage isn't configured, skip upload/Gemini file attach with a warning instead of failing the email.
8. Misc: `Attachment.created_at` default evaluated at import time → `server_default=func.now()`; JWT expiry uses `ACCESS_TOKEN_EXPIRE_MINUTES` (currently unused, tokens get 15 min); remove `create_all` side effect on `models` import (move to `init_db` in lifespan).

## Phase 4 — Frontend cleanup

- One API client (`src/api/client.js`): base URL from env, attaches `Authorization` header, on 401 clears token and redirects to login. Today pages mix `${API}/...` and `/api/...`.
- Auth context/hook instead of reading `localStorage` in `App.jsx` (currently only evaluated once).
- Vite dev proxy `/api → localhost:8000` so dev and Docker use the same paths.
- Shared constants (statuses, priorities, colors) and reusable components (badges, tables, filters) extracted from pages.
- `resolved_by` no longer sent from the client.

## Phase 5 — pgvector RAG

1. Add `pgvector` to requirements; Postgres image `pgvector/pgvector:pg15` (alpine → Debian image: reset the volume); `CREATE EXTENSION IF NOT EXISTS vector` in `init_db`.
2. Table `interaction_embeddings` (`interaction_id`, `content`, `embedding vector(768)`, `created_at`) + HNSW cosine index.
3. Embeddings via Gemini embedding model (configurable model + dimension).
4. After an interaction is processed, embed message + intent/sentiment/summary (failure is logged, never blocks the pipeline). `scripts/backfill_embeddings.py` for existing rows.
5. `POST /api/rag/query`: embed question → top-k similar interactions (optionally filtered by timeframe/intent) → Gemini answers using only that context, returning cited interaction ids.
6. Frontend "Ask" page: question box, answer, links to cited interactions.

## Phase 6 — Docs & final pass

- Rewrite README (Postgres not SQLite, Docker-first setup, Gmail token setup, env reference, architecture diagram of the pipeline).
- Remove `cx_implementation_plan.md` (outdated Pinecone plan).
- Revisit deferred items: **attachment storage decision**, automated tests, migrations.

---

## Execution order

0 → 1 → 2 → 3 → 4 → 5 → 6. Phases 1 and 2 touch the same files, so Google removal goes first to keep the restructure smaller. Each phase is a separate commit (or PR) on its own branch off `main`, with a manual smoke test: `docker compose up`, sign up/login, `POST /api/interactions/mock`, check dashboard + review queue.
