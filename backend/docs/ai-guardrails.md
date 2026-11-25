# AI engineering guardrails (backend)

Non-negotiable rules for every model call and every number the system emits. Source of truth: the Close-the-Books spec at https://docs.rakhawiratama.com/ (sections 03 to 06 and 11). Root AGENTS.md points here.

## Three-layer division of labor

- **DeepSeek V4.1 Flash** (language layer): picks tools, reads receipt photos (vision), formulates questions to the PIC, writes narratives with injected numbers. It never computes, never writes to the ledger.
- **Jev 1.14, fallback Clef** (judgment layer): narrow typed decisions with probabilities. Category choice over a closed set, anomaly judgments (duplicate, odd amount, out-of-period date), chat intent routing (hitung / cari / catat), query_id selection from the closed set, claim support verification. It never writes narrative and never computes.
- **Code** (deterministic layer): ledger, PnL, invariants, thresholds, gates, retry budgets. Every number is born here.

**Numbers are born from code, never from the LLM.** No model may add, subtract, or compute ratios. No exceptions.

## The three gates

1. **Tool gate.** Tools are whitelisted and arguments schema-validated. The tool loop exists only inside the Reconcile node and is capped at 8 steps.
2. **Confidence gate.** The Confidence Router (code, not a model) compares each Jev confidence against a per-category threshold t. Below t goes to the PIC review queue. `is_duplicate > 0.5` always goes to a human, regardless of category confidence.
3. **Number gate.** Before any narrative ships, extract every numeral from the draft and require a 100 percent match against query output. On mismatch: one rewrite, then fall back to the deterministic template.

## Orchestration rules

- There is no supervisor LLM. The graph executor (code) runs nodes and edges, stores checkpoints, enforces retry budgets and gates. Unbounded agent paths are rejected: they make the PnL nondeterministic.
- The Ledger + PnL node is the **only** writer to transaction tables. An invariant failure there halts the run. The system never produces a half-true report.
- PIC review answers re-enter the graph as new state for Jev, never as direct database edits. Learned rules (supplier + item = category) get persisted as rules, so the same question stops recurring.
- Cache discipline: keep the request prefix stable and identical across calls (tool schema, category list, accounting rules first; transaction data last) so DeepSeek input cache hits apply.

## Chat routing (hybrid, not RAG-only)

One entry point, three ways to answer, intent routed by Jev:

- **Hitung:** a whitelisted `query_id` runs parameterized SQL. Zero embeddings involved.
- **Cari dokumen:** wiki-first retrieval using compiled Markdown wiki (`index.md`, update log `log.md`, interlinked topic pages with 1-hop link expansion). Grounding gate enforces citation tags `[n]` and numeric fidelity against source excerpt via `unsupported_numbers`. Falls back to vector search (`policy_chunks`) only on legacy uncompiled databases. Primary embedder for legacy fallback is local Ollama (bge-m3) with automatic runtime fallback to an OpenAI-compatible API embedder.
- **Catat:** parse, pass the gates, dedupe, then write to the ledger with `source=chat` and the original message kept as evidence.

Knowledge base rule, one sentence: numbers never become embeddings, and text never becomes a source of numbers. The ledger is not embedded; documents, PIC notes, and policies are. Judgments are stored for audit and evaluation, not for retrieval.

## Privacy

- **Zero-row-exposure:** raw transaction rows, supplier names, and mutation details never leave the server. The intent router receives only the user question; the response synthesizer receives only final aggregates.
- Model keys are requested from Hub per project (Bearer) and never stored in the app.
- The dataset is bootcamp-confidential: no raw files or rows to any third-party service, including model vendors.

## Honest behavior

- **Honest refusal.** If the needed data is not in the ledger (physical stock, per-pack margins, and so on), refuse explicitly and say what to upload. Never estimate.
- **Reconciliation gate.** If the asked period is not `RECONCILED`, every PnL answer states that figures are still a draft.
- No generic business recommendations. A recommendation exists only with supporting row references, otherwise it is not built.

## Deliberately rejected approaches

Do not reintroduce these without changing the spec and asking the user:

- Free-form ReAct agents (unbounded paths, unpredictable cost, nondeterministic PnL). Only the bounded tool loop inside one node is allowed.
- RAG over the ledger (number questions are not similarity questions).
- Excel as a database (Excel is a timestamped, hashed export only).
- RAG over generated Excel exports (a stale derivative of the same numbers).
- Langfuse or any second observability stack for v1 (own spans table following OpenTelemetry GenAI semantic conventions is the requirement).
