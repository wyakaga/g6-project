# AGENTS.md

Guide for AI coding agents working in this repository. No required format exists for this file; the closest AGENTS.md to an edited file wins, and explicit user chat prompts override everything written here.

## 1. Project overview

Ledger Lokality is the internal financial recap workspace for **PT Lokal Komoditi Indonesia (Lokality)**, a manufacturer of gluten-free noodles (mocaf, rice, and corn flour with tempeh fortification). It combines two solution directions from the brief:

1. **AI-assisted recap with a monthly PnL draft** (brief solution 1): ingest Cash Report xlsx and bank mutation PDFs, normalize them against the company SOP, reconcile against bank statements, and draft a Laba Rugi.
2. **Analytical chat over the company's own financial tables** (brief solution 2): the "Tanya Data" chatbot that answers questions in Bahasa Indonesia with traceable numbers.

The architecture follows **Close-the-Books** (the Group 6 solution doc): three surfaces (Capture, Workflow, Dashboard) over one engine, one ledger, one trace per run. The engine is a 9-node graph with three layers: DeepSeek handles language, tools, vision, and narrative (never computes), Jev produces typed judgments with probabilities (never writes or computes), and code produces every number. Full spec: https://docs.rakhawiratama.com/ (authoritative for architecture, models, observability, and build order; `design.md` governs the UI).

Product surface: one dashboard page (graphs, reconciliation strip, PnL draft, ledger table) with a docked chat panel, plus the chatbot as a standalone full-page view with a file inspector. UI copy is Bahasa Indonesia; internal docs (this file) are English.

## 2. Authoritative sources

Read these before making product or design decisions. Do not restate them here; this file only maps where they live.

| Source | Where | What it governs |
|---|---|---|
| Solution spec (Close-the-Books) | https://docs.rakhawiratama.com/ | Engine, graph, models, stack choices, observability, build order |
| Design system | `design.md` (repo root, v2.0.0) | Palette tokens, typography, layout, components, states, accessibility, data honesty |
| Case brief | offline program package | Business problem, users, scope, privacy constraints |
| Finance SOPs (3 PDFs) | offline program package | Bank reconciliation, cash-out recording, recording flow |
| Company data (Cash Report workbooks, bank mutation PDFs, January receipt photos) | offline program package, confidential | Measured dataset facts and fixture sources |

## 3. Stack and scaffolding

Stack choices come from the Close-the-Books spec; versions are the newest stable at the time of writing (22 Nov 2026, verified against npm and PyPI). Pin exact versions when scaffolding.

- **Web:** Next.js 16.4.6 (App Router), React 19.3.1, TypeScript 7 (strict), Tailwind CSS 4.3.5, shadcn/ui, TanStack Table 9.3.1 for the ledger and trace tables, lucide-react 1.77.0 for the few allowed icons.
- **API:** Python 3.12+, FastAPI 0.165, Pydantic 2.14 (strict request and response schemas).
- **Database:** PostgreSQL 16 + pgvector. Ledger, review queue, spans, and vectors in one store. No second database.
- **ORM and migrations:** SQLAlchemy 2.1 (async) + Alembic 1.20.
- **Job scheduling:** APScheduler inside the API (daily nudge, monthly close). No separate worker until volume demands it.
- **Parsing:** pymupdf for PDF text layers, openpyxl 3.1.5 for xlsx, DeepSeek vision for receipt photos. No separate OCR library.
- **Judgment:** Jev 1.14 with Clef fallback (identical API contract, switching is a base URL change).
- **Language, tools, vision, narrative:** DeepSeek V4.1 Flash.
- **Embedding:** bge-m3 served locally via Ollama with automatic fallback to OpenAI-compatible API embedder for SOP/policy RAG.
- **Observability:** OpenTelemetry SDK writing to our own spans table plus a trace page (OTel GenAI semantic conventions). No Langfuse for v1.
- **Eval:** pytest 9 + our own harness (golden set of 12 monthly scenarios).
- **Auth:** session cookie + argon2, two roles (data steward, reviewer), single tenant.
- **Deploy:** docker compose on the existing server, ports bound to 127.0.0.1, exposed via Cloudflare tunnel.

Planned structure once scaffolded:

```text
backend/
  app/
    api/             # FastAPI routes, thin controllers
    graph/           # graph executor: nodes, edges, checkpoints, retry budget
    nodes/           # the nine nodes, one module each, one owner per node
    ledger/          # ledger writes, PnL, invariants (the only transaction writer)
    parsing/         # xlsx and PDF intake, date forward-fill, normalization
    judgment/        # Jev and Clef client, prompt versions
    llm/             # DeepSeek client (tools, vision, narrative)
    rag/             # bge-m3 embeddings and vector search for the document branch
    wiki/            # compiled markdown wiki, incremental compiler, lint, index retriever
    observability/   # spans table, trace page, audit packet
  docs/
    ai-guardrails.md # AI engineering guardrails (moved out of this file)
  tests/
frontend/
  src/
    app/             # routes: dashboard, capture, workflow, trace
    components/      # chat, traceability drawer, ledger table, reconciliation strip
    design/          # tokens generated from design.md (both themes)
  docs/
    design-system-rules.md  # design system rules (moved out of this file)
```

## 4. Commands

Backend:

- Install: `cd backend && pip install -r requirements.txt`
- Run dev server: `cd backend && uvicorn app.main:app --reload`
- Tests: `cd backend && pytest -v` (single test: `pytest tests/test_parsing.py -k "forward_fill"`)
- Lint and typecheck: `cd backend && ruff check . && mypy app`
- Migrations: `cd backend && alembic revision --autogenerate -m "..."` then `alembic upgrade head`
- Wiki CLI: `python scripts/wiki.py [compile|lint|export|inspect]`

Frontend:

- Install: `cd frontend && npm install`
- Dev server: `cd frontend && npm run dev`
- Verify: `cd frontend && npm run typecheck && npm run build` (both must pass before you claim done)

Full stack: `docker compose up --build` from the repo root once compose files exist.

Agents must run the verification commands relevant to their change and fix failures before finishing. Do not report success from reading code; report it from command output.

## 5. Design system rules

Moved to `frontend/docs/design-system-rules.md`. They are non-negotiable for every pixel shipped from this repo.

## 6. Domain and SOP rules (hard rules)

Ingestion, ledger, and analytics code must obey these. They come from the SOPs and the measured dataset (1.025 rows, 7 months, accounts BNI, BRI, and kas operasional):

1. **Debet and Kredit are inverted from bank convention.** In the internal Cash Report, column `DEBET` is money in (`cash_in`) and `KREDIT` is money out (`cash_out`). The SOP states this explicitly. Never "fix" this mapping.
2. **Sanitize raw spreadsheets:** drop non-transaction aggregate rows (`Saldo Awal`, `SUB TOTAL`, `SISA SALDO`) before persisting; forward-fill `TANGGAL TRANSAKSI` and `TANGGAL INPUT DAN NAMA ADMIN` (one date covers a group of rows, and the files mix three date formats: `2026-01-01`, `1-Maret-26`, `1 Juni 2026`).
3. **Closed category enum of 14 observed values,** with the official SOP cash-out categories as its spine (Bahan Baku, Biaya-Gaji Karyawan, Biaya-Konsumsi, Biaya-Perlengkapan Kantor dan Administrasi, Biaya-Transportasi, Biaya-Ongkir, Biaya-Perbaikan Bangunan, Biaya-Operasional, Biaya-Pembelian Aset, Biaya-Sosial). Normalize the known typo twin (`Aministrasi` to `Administrasi`). Ignore raw `KATEGORI` values as truth: the BNI sheet is empty, BRI is uniform.
4. **PnL vs non-PnL split (`is_pnl_item`).** The official PnL is penjualan minus HPP minus beban. Assets, modal and prive, utang and piutang, and pajak are `is_pnl_item = FALSE` and must never reduce net profit. The HPP formula is still an open question with the PIC; until answered, the PnL states its assumption.
5. **Internal transfers are excluded (`is_internal_transfer`).** Fund movements between own accounts (BNI, BRI, kas operasional) are flagged and excluded from all income and expense queries, exactly as the SOP requires.
6. **Saldo invariant is a hard gate.** `saldo awal +/- mutasi = saldo akhir` holds on 99.7 percent of measured rows; a violation stops the run and becomes a finding, never a silent correction.
7. **Duplicates are detected, not trusted away.** Account + date + description + amount defines a candidate group (25 groups, 27 rows in the measured data); candidates go to judgment, not straight to deletion.
8. **Reconciliation carries six named selisih types** with a required keterangan each: belum tercatat, nominal salah, tanggal salah, transfer antar rekening, biaya administrasi bank, transaksi lain. Run weekly or monthly per the SOP.
9. **No per-SKU sales promises.** Income appears only as labeled incoming transfers or QRIS. Features that claim revenue per product are wrong by construction.

## 7. AI engineering guardrails

Moved to `backend/docs/ai-guardrails.md`. Short version: numbers are born from code, never from the LLM, and every run passes the tool gate, the confidence gate, and the number gate.

## 8. Testing and regression rules

- Ingestion tests run against anonymized fixture copies in `backend/tests/fixtures/` (copied once from the offline company data package, never referenced from code).
- Eval harness: a golden set of 12 monthly scenarios measuring accuracy, calibration, and faithfulness (per the Close-the-Books eval row).
- Required regression scenarios for any parser, graph, or query change: (1) a cross-account transfer is not double-counted, (2) non-PnL items do not reduce net profit, (3) the number gate blocks a hallucinated number, (4) the typo twin normalizes to one enum value, (5) the saldo invariant stops the run on a broken chain, (6) a duplicate group reaches judgment instead of silent deletion.
- Every analytics query function returns `(aggregated_metrics, source_tx_ids)` so the frontend can render the traceability panel; test that the ids resolve to real rows.
- Frontend: `npm run typecheck && npm run build` green, plus component tests for the four view states from design.md, the chat grounding chip, and the dashboard rule that every number clicks through to its rows and source documents.

## 9. Security, privacy, boundaries

- **The dataset is confidential and bootcamp-only** (Ops rule). Never push company data to any third-party service: no public repos, no cloud drives, no uploads of raw files to model vendors. Only the question text and final aggregates ever reach the model APIs (see `backend/docs/ai-guardrails.md`).
- Never commit real company financial data, real names, or account numbers. The original data folders stay outside the repo; fixtures are anonymized copies.
- **Model keys are not stored in the app.** They are requested from Hub per project as Bearer keys. Other secrets live in `.env` (git-ignored). Never hardcode or log any of them.
- Never modify the original company files (Cash Report workbooks, bank mutation PDFs, receipt photos, SOP PDFs, the brief). They are read-only inputs kept outside the repo.
- Excel is an export format only (timestamped, hashed). Never use Excel files as a database.
- Do not add databases, stores, or services beyond section 3 without updating this file first and asking the user. Langfuse, ClickHouse, Redis, and separate workers are deliberately rejected for v1.

## 10. Build priorities (from the spec)

1. **P0:** automatic categorization with the 14-value enum and dedupe; ledger plus PnL plus verifier and the 5-panel dashboard; the missing-receipt tracker (26 to 86 rows per month lack proof).
2. **P1:** chat that records (parse, gates, dedupe); chat that asks numbers (whitelisted queries); the daily completeness nudge.
3. **P2:** SOP RAG with mandatory citations; written recommendations, only with supporting row references.

## 11. Workflow conventions

- Conventional commits: `feat:`, `fix:`, `chore:`, `docs:`, `test:`.
- Branches: `feat/<scope>`, `fix/<scope>`.
- Before finishing any task: run the relevant verification commands, then state what was run and the outcome. A change without green checks is not done.
- Treat this file as living documentation: when a command, rule, or structure changes in the repo, update the matching section here in the same change.
