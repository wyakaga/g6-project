# Close-the-Books migration status

Source: `C:\Users\LGSM124\Documents\Rakha\close-the-books` (`dev`).
Target: `g6-project`, branch `feat/close-the-books-migration`.

## Done

- Engine packages moved into `backend/app`:
  - `ingestion/` (intake, bank/cash/receipt/SOP parsers, OCR adapter, policy, validate, persist)
  - `closing/` (reconcile, categorize, review interrupt, ledger/PnL, report, audit)
  - `chatbot/` (intent router, hitung, cari, catat)
  - `ledger/` (`categories.py`, `matching.py`, `pnl.py`, `repository.py`)
  - `rag/embedder.py`, `llm/client.py`, `llm/factory.py`, `judgment/jev_client.py`
  - `observability/tracing.py` (Phoenix OTLP + SQLite span mirror)
- FastAPI routes moved under `app/api/v1` (`/api/v1/auth`, `/dashboard`, `/documents`,
  `/ingest`, `/jobs`, `/closings`, `/review`, `/ledger`, `/chat`, `/settings`, `/trace`).
- `IngestStore` supports both SQLite (tests) and PostgreSQL (psycopg compatibility layer,
  `ON CONFLICT` upserts, explicit transactions).
- Alembic revisions `0001_engine_schema`, `0002_users`, and `0003_spans` create the engine,
  user, and span tables.
- User accounts live in the `users` table with argon2 hashes; `scripts/create_user.py`
  seeds the first reviewer. Env passwords remain a bootstrap fallback.
- Jev is wired into API closings and chat through `AppContext.judge()` and
  `scripts/run_closing.py` / `chat.py`; without `JEV_API_KEY` the code falls back to
  DeepSeek or deterministic rules.
- Spans are written to the `spans` table through a second OTel processor; the SQLite
  `spans.db` mirror remains as a fallback for old runs.
- Closing review interrupts use `PostgresSaver` when the engine store is PostgreSQL;
  SQLite checkpoints remain for local SQLite runs.
- Engine test suite moved to `tests/engine` and green against SQLite; Postgres smoke run
  covered ingestion + closing.
- Frontend routes added: `/dashboard`, `/upload`, `/documents`, `/closings`,
  `/closings/[id]`, `/closings/[id]/review`, `/review`, `/ledger`, `/chat`, `/settings`,
  `/trace`, `/login`. Old routes redirect.

## Transitional compromises

- The engine repository currently uses SQL statements through a thin psycopg compatibility
  layer instead of SQLAlchemy repositories. `0001_engine_schema` is the source of truth for
  DDL; moving the repositories to SQLAlchemy 2 and session-based transactions remains.
- `IngestStore` still runs `CREATE TABLE IF NOT EXISTS` for local development and SQLite
  tests. In deployed environments run `alembic upgrade head` first.
- Users are stored in the `users` table with argon2 hashes; env-password login remains as
  a bootstrap fallback. A user-management UI has not been built.
- RapidOCR is an optional adapter and is not installed. Receipt photos need the vision path
  wired before production use.
- `document_processor.py` remains for the legacy `/api/v1/ingest/upload` endpoint; it is not
  used by the new Upload page, which calls the ingestion graph.
- The Settings page exposes chat quota only; model/key cards and test-connection endpoints
  from `migration-plan.md` section 7.4.2 are not implemented.
- Legacy g6 pages now redirect to the English routes; their old sample-data components stay
  in the tree until the design pass removes them.

## Verification

```text
backend: pytest (engine + g6), ruff check app, mypy app
frontend: npm run typecheck, npm run lint, npm run build
postgres: alembic upgrade head, ingestion graph, closing graph, API smoke
```
