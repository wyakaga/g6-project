export interface Job {
  id: string;
  kind: string;
  status: "queued" | "running" | "done" | "failed";
  created_at: string;
  updated_at: string;
  plan: string[];
  progress: { done: number; total: number; percent: number };
  nodes: { name: string; at: string; summary: Record<string, unknown> }[];
  meta: Record<string, unknown>;
  result: Record<string, unknown> | null;
  error: string | null;
}

export interface Pnl {
  revenue: number;
  cogs: number;
  gross_profit: number;
  opex: number;
  operating_profit: number;
  other_income: number;
  other_expense: number;
  tax: number;
  net_profit: number;
  total_income?: number;
  total_expenses?: number;
  by_category: Record<string, number>;
  outside_pnl?: Record<string, number>;
  entries?: number;
}

export interface ClosingSummary {
  run_id: string;
  period: string;
  finished_at: string;
  net_profit: number | null;
  status: string;
  invariants_passed: boolean;
  verdict_passed: boolean | null;
  report: string | null;
  packet_sha256: string | null;
  packet_sha256_ok: boolean | null;
}

export interface CashAccount {
  account: string;
  opening_balance: number;
  closing_balance: number;
  as_of: string;
  source: string;
}

export interface SpendCategory {
  category: string;
  group: string;
  total: number;
  count: number;
}

export interface ReviewItem {
  id: string;
  run_id?: string;
  date: string;
  account: string;
  direction: "in" | "out";
  amount: number;
  description: string;
  notes?: string[];
  suggestion: string;
  confidence: number;
  reason: string | null;
  status?: string;
  answered_category?: string | null;
}

export interface DayCell {
  date: string;
  entries: number;
  chat_entries: number;
  has_data: boolean;
}

export interface RunStat {
  run_id: string;
  finished_at: string;
  net_profit?: number | null;
  documents?: number;
  new_documents?: number;
  issues?: number;
  duration_ms: number | null;
  llm_calls: number;
  cache_hits?: number;
  tokens_in: number;
  tokens_cached: number;
  tokens_out: number;
  cost_usd: number | null;
  cost_source?: string | null;
  cost_by_model?: Record<string, number>;
}

export function costSourceLabel(source?: string | null): string {
  if (!source) return "model belum punya harga di Phoenix";
  if (source === "cache") return "semua jawaban dari cache, tanpa biaya";
  if (source === "phoenix") return "harga per model dari Phoenix";
  if (source === "env") return "harga dari .env";
  if (source.includes("missing")) return "sebagian model belum punya harga di Phoenix";
  return "harga dari Phoenix + .env";
}

export interface MonthlyPoint {
  period: string;
  revenue: number;
  cogs: number;
  opex: number;
  net_profit: number;
}

export interface Dashboard {
  period: string | null;
  periods: string[];
  closing: ClosingSummary | null;
  summary: Pnl | null;
  monthly: MonthlyPoint[];
  cash: CashAccount[];
  spend_by_category: SpendCategory[];
  review: { count: number; items: ReviewItem[] };
  completeness: {
    days: DayCell[];
    missing_statements: { account: string; message: string }[];
    issues_by_code: Record<string, number>;
  };
  runs: { ingestion: RunStat | null; closing: RunStat | null };
}

export interface DocumentRow {
  id: string;
  name: string;
  hash: string;
  mime: string;
  doc_type: string;
  account: string | null;
  source: string;
  path: string | null;
  first_seen_at: string;
  last_seen_at: string;
  last_run_id: string;
  last_period: string | null;
  issue_count: number;
  n_bank_lines: number;
  n_book_entries: number;
  n_evidences: number;
  n_chunks: number;
}

export interface BankLine {
  id: string;
  doc_id: string;
  account: string;
  posted_at: string;
  description: string;
  direction: "in" | "out";
  amount: number;
  balance: number | null;
}

export interface BookEntry {
  id: string;
  doc_id: string;
  period: string;
  account: string;
  sheet: string;
  row: number;
  date: string | null;
  description: string;
  category: string | null;
  counterparty: string | null;
  direction: "in" | "out";
  amount: number;
  balance: number | null;
}

export interface Evidence {
  id: string;
  doc_id: string;
  kind: string;
  date: string | null;
  amount: number | null;
  fee: number | null;
  total: number | null;
  payer: string | null;
  payee: string | null;
  note: string | null;
  channel: string | null;
  account: string | null;
}

export interface DocumentDetail {
  document: DocumentRow;
  issues: { code: string; message: string }[];
  bank_lines: BankLine[];
  book_entries: BookEntry[];
  book_summaries: { doc_id: string; period: string; account: string; sheet: string; opening_balance: number | null }[];
  evidences: Evidence[];
  statement_summary?: {
    doc_id: string;
    account: string;
    period_start: string | null;
    period_end: string | null;
    opening_balance: number;
    total_out: number;
    total_in: number;
    closing_balance: number;
  };
  statement_checks?: { name: string; expected: number; actual: number; passed: boolean }[];
  policy: { doc_id: string; title: string; markdown: string; images_found: number; images_described: number } | null;
  policy_chunks: { id: string; title: string; section: string | null; ord: number; text: string; embedding_bytes: number | null }[];
}

export interface LedgerRow {
  id: string;
  run_id: string;
  period: string;
  date: string;
  account: string;
  direction: "in" | "out";
  amount: number;
  category: string;
  grp: string;
  description: string;
  category_source: string;
  confidence: number;
  evidence_ids: string[];
  bank_line_id: string | null;
}

export interface LedgerResponse {
  run_id: string | null;
  period: string | null;
  rows: LedgerRow[];
  total: number;
  offset: number;
  limit: number;
  summary: { count: number; total_in: number; total_out: number; net: number };
  options: { categories: string[]; accounts: string[]; sources: string[]; groups: string[] };
}

export interface ClosingRow {
  run_id: string;
  period: string | null;
  finished_at: string | null;
  net_profit: number | null;
  invariants_passed: boolean | null;
  verdict_passed: boolean | null;
  status: string;
  pending_review: number;
}

export interface ClosingTransaction {
  id: string;
  account: string;
  date: string;
  direction: "in" | "out";
  amount: number;
  description: string;
  notes: string[];
  bank_line_id: string | null;
  book_entry_ids: string[];
  evidence_ids: string[];
  kind: string;
  category: string | null;
  confidence: number | null;
  category_source: string | null;
  reason: string | null;
}

export interface ClosingDetail {
  run_id: string;
  period: string;
  closing: (ClosingRow & { report: string | null; packet_path: string | null }) | null;
  pnl: Pnl | null;
  invariants: { name: string; passed: boolean; detail: string }[];
  verdict: { passed: boolean; unsupported_numbers: string[]; attempts: number; used_template: boolean } | null;
  report: string | null;
  packet: { sha256: string; sha256_ok: boolean; created_at: string; artifacts: { name: string; size: number }[] } | null;
  transactions: ClosingTransaction[];
  issues: { code: string; message: string; doc_id?: string | null }[];
  review: { items: ReviewItem[]; pending: number };
  can_resume?: boolean;
}

export interface ReviewPayload {
  run_id: string;
  period: string;
  closing_status: string;
  categories: { name: string; group: string; direction: string; threshold: number }[];
  items: ReviewItem[];
  can_resume: boolean;
}

export interface Citation {
  n: number;
  doc_id: string;
  title: string;
  section: string | null;
  score: number;
  excerpt?: string;
}

export interface RetrievedContextItem {
  source_type: string;
  label: string;
  content: string;
  metadata?: Record<string, unknown>;
}

export interface ChatEntry {
  id: string;
  date: string;
  account: string;
  direction: "in" | "out";
  amount: number;
  description: string;
  category: string | null;
  confidence: number | null;
  status: string;
  created_at?: string;
}

export interface ChatResponse {
  message: string;
  intent: string;
  answer: string;
  facts: Record<string, unknown> | null;
  citations: Citation[];
  retrieved_context?: RetrievedContextItem[];
  entry: ChatEntry | null;
  issues: { code: string; message: string }[];
  period: string | null;
  session_id: string;
  usage?: { tokens_in: number; tokens_out: number; tokens_total: number; calls: number };
  quota?: ChatQuota;
}

export interface ChatSession {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  message_count: number;
  tokens: number;
}

export interface ChatMessage {
  id: string;
  session_id: string;
  role: "user" | "assistant";
  content: string;
  intent: string | null;
  payload: ChatResponse | null;
  tokens_in: number;
  tokens_out: number;
  usage_day: string;
  created_at: string;
}

export interface QuotaBucket {
  limit: number;
  used: number;
  remaining: number | null;
  percent: number;
}

export interface ChatQuota {
  day: string;
  week_start: string;
  daily: QuotaBucket;
  weekly: QuotaBucket;
}

export interface SettingsResponse {
  chat: ChatQuota;
  defaults: { chat_daily_tokens: number; chat_weekly_tokens: number };
}

export type ValueSource = "saved" | "env" | "default" | "none";

export interface ModelRole {
  role: "llm" | "jev";
  model: string;
  base_url: string;
  enabled: boolean;
  model_source: ValueSource;
  base_url_source: ValueSource;
  key_source: ValueSource;
  key_hint: string | null;
  defaults: { model: string; base_url: string; has_env_key: boolean };
}

export interface ModelsResponse {
  roles: Record<"llm" | "jev", ModelRole>;
  ocr: { engine: "vision" | "rapid"; options: string[] };
}

export interface ConnectionTest {
  ok: boolean;
  detail: string;
  model: string;
  latency_ms: number;
}

export interface ReviewSummary {
  review_items: number;
  chat_entries: number;
  total: number;
}

export interface Span {
  span_id: string;
  trace_id: string;
  run_id: string;
  name: string;
  kind: string;
  started_at: string;
  ended_at: string;
  duration_ms: number;
  status: string;
  attributes: Record<string, unknown>;
  source?: "mirror" | "phoenix" | string;
}

export interface TraceRun {
  run_id: string;
  spans: number;
  last_started: string;
}

export interface TraceResponse {
  run_id: string;
  spans: Span[];
  totals: RunStat;
  llm: Span[];
  gates: Span[];
  sources?: { mirror: number; phoenix: number; read_from_phoenix: number };
}

export interface RunRow {
  run_id: string;
  period: string;
  finished_at: string;
  n_documents: number;
  n_new_documents: number;
  n_issues: number;
  issues_by_code: Record<string, number>;
}

export interface RunDetail {
  run: RunRow;
  issues: { doc_id: string | null; code: string; message: string }[];
  documents: DocumentRow[];
}

export interface TopQuestion {
  question: string;
  count: number;
}

export interface ObservabilityModel {
  model: string;
  calls: number;
  tokens_in: number;
  tokens_out: number;
  tokens_cached: number;
  cost_usd: number | null;
}

export interface ObservabilityDay {
  date: string;
  calls: number;
  tokens_in: number;
  tokens_out: number;
}

export interface ErrorSpan {
  name: string | null;
  kind: string | null;
  run_id: string | null;
  started_at: string | null;
  status: string | null;
}

export interface ObservabilitySummary {
  generated_at: string;
  window_days: number;
  traces: number;
  runs: number;
  spans: number;
  llm_calls: number;
  tokens_in: number;
  tokens_out: number;
  tokens_cached: number;
  cost_usd: number | null;
  cost_source: string | null;
  cost_by_model: Record<string, number>;
  latency_ms: { avg: number | null; p95: number | null; max: number | null };
  errors: number;
  error_spans: ErrorSpan[];
  cache_hits: number;
  cache_hit_rate: number | null;
  models: ObservabilityModel[];
  daily: ObservabilityDay[];
  questions: { total: number; unique: number; top: TopQuestion[] };
}
