# AGENTS.md (backend)

Working in `backend/`? The AI engineering guardrails are mandatory reading before you touch any model call, graph node, or ledger write:

- Read `docs/ai-guardrails.md` (three-layer division, three gates, chat routing, privacy, rejected approaches, from the Close-the-Books spec).
- Root `AGENTS.md` one level up governs the stack, domain and SOP rules, testing, and workflow for this directory.
- Stack here: Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2 async, Alembic, PostgreSQL 16 + pgvector, APScheduler, pymupdf, openpyxl.
- Verify before done: `ruff check . && mypy app && pytest -v`.
