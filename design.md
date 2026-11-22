---
name: Ledger Lokality
version: 2.0.0
updated: 2026-11-18
product: Financial recap workspace for PT Lokal Komoditi Indonesia (Lokality)
scope: One dashboard page with graphs and an embedded chatbot (docked panel), plus the chatbot as a standalone full-page view. Chatbot ingests xlsx, xls, and csv uploads and reviews them as tables.
dials: ENERGY 2 / RHYTHM 2 / MOTION 1
---

# Ledger Lokality, design.md v2.0.0

## 1. Scope and sources

Ledger Lokality is an internal financial recap workspace for PT Lokal Komoditi Indonesia, a manufacturer of gluten-free noodles (mocaf flour, rice, and corn with tempeh fortification). The app covers the brief's problem statement: recap of income (uang masuk) and expenses (uang keluar), monthly PnL draft support, and conversational Q&A over the company's own financial tables. It combines the brief's solution directions 1 and 2: AI-assisted recap with a PnL draft, and an analytical chat over the financial database.

The design is grounded in the company's real artifacts, not in a generic finance template:

- The Cash Report ledger format (Cash Report BNI and BRI, operational cash report). Columns: Tanggal Input dan Nama Admin, Tanggal Transaksi, Keterangan, Kategori, Keterangan Uang Masuk, Keterangan Uang Keluar, Debet, Kredit, Saldo, Lampiran Nota.
- The bank reconciliation SOP: download mutations from BRI, BNI, and Bank Jago, compare each bank transaction against the internal recap, identify selisih (discrepancies), group them by cause (unrecorded transaction, wrong amount, wrong date, unrecorded inter-account transfer, bank admin fees), correct, and finalize.
- The cash-out recording SOP and its category list: Bahan Baku, Biaya-Gaji Karyawan, Biaya-Konsumsi, Biaya-Perlengkapan Kantor dan Administrasi, Biaya-Transportasi, Biaya-Ongkir, Biaya-Perbaikan Bangunan, Biaya-Operasional, Biaya-Pembelian Aset, Biaya-Sosial.

Users (from the brief): the data steward (admin or finance staff who uploads, checks, and recaps) and the result reviewer (owner or management who reads monthly summaries). Product copy is Bahasa Indonesia. This document is written in English for the build team.

## 2. Design soul

Ledger Lokality should feel like a well-kept estate ledger for a commodity craft producer: dark moss paper, warm amber ink accents, serif numerals that read like a printed annual report, and the quiet authority of double-entry bookkeeping. It is a working tool for people who reconcile accounts every week, so precision outranks decoration and every number is traceable.

Personality traits.

- Grounded. Every figure carries its source (file, period, row range). Nothing floats without provenance.
- Calm authority. The interface speaks in ledger rules and aligned columns, not in badges and glows.
- Craft, not corporate. The botanical palette and the serif display voice reflect an artisanal food manufacturer, not a fintech startup.

## 3. Dials and design read

Design read: internal finance dashboard and analytical chat for Indonesian finance staff and business owners, in a dark botanical ledger language, dial ENERGY 2 / RHYTHM 2 / MOTION 1.

- ENERGY 2 (balanced). Confident hierarchy with one strong focal zone per screen (the month's cash position). Not a marketing site, not a sterile admin grid.
- RHYTHM 2 (consistent with a few breaks). The dashboard repeats a steady ledger grid, broken deliberately by three compositions: the cash position hero, the reconciliation strip, and the chat dock.
- MOTION 1 (hover states only). Motion exists to confirm state changes: focus rings, hover tints, parse progress. No entrance choreography, no loops, no parallax. All non-essential motion stops under prefers-reduced-motion.

## 4. Palette (R-01, R-29, R-31)

The six brand colors were supplied by the owner. Mapping under the R-29 cap (2 to 3 core colors plus 1 accent, neutrals not counted):

- Core chromatic colors: Ceremonial Matcha (primary identity and accent of record), Burnt Sienna Rust, Raw Amber (semantic status pair: rust for uang keluar, anomalies, and selisih; amber for pending and needs-review).
- Neutral ramp (not counted against the cap): Abyssal Pine, Nordic Moss, Lichen Gray, and the derived surface tints below form one desaturated green-neutral family that reads as dark paper and ink.

### 4.1 Dark theme (primary)

Brand reason for a dark default: the supplied palette is a deep forest family; the product is a long-session reconciliation tool used daily by the same few staff, where a low-glare dark ledger reduces eye strain; and the dark moss ground gives the ledger identity that a default light admin panel cannot. A light theme is fully specified below and both modes must work if a toggle ships (R-21, R-34).

| Token | Value | Source | Contrast (computed with antislop-human checker) |
|---|---|---|---|
| color/canvas | #111E19 | Abyssal Pine | base ground |
| color/surface | #18271F | derived tint of Nordic Moss | |
| color/surface-raised | #233D32 | Nordic Moss | |
| color/surface-subtle | #2C463A | derived tint | |
| color/border | #33513F | derived hairline | decorative separators only |
| color/border-strong | #9CA69E | Lichen Gray | meaningful input edges, 6.83:1 on canvas |
| color/ink (text primary) | #F2F5EF | derived near-white | 15.60:1 on canvas, PASS |
| color/text-secondary | #9CA69E | Lichen Gray | 6.83:1 on canvas, PASS |
| color/accent (matcha) | #557A46 | Ceremonial Matcha | 3.48:1 vs canvas, PASS for graphics and 3:1 marks, use text variant for words |
| color/accent-text | #7DA26B | derived matcha bright | 5.93:1 on canvas, PASS normal text; 4.06:1 on surface-raised, PASS 3:1 graphics |
| color/accent-fill (primary button) | #7DA26B with ink #111E19 label | | label 5.93:1, PASS |
| color/rust | #C84B28 | Burnt Sienna Rust | 3.67:1 vs canvas, PASS for 3:1 marks; words use rust-text |
| color/rust-text | #E06A45 | derived | 5.16:1 on canvas, PASS normal text |
| color/rust-fill (destructive or uang keluar emphasis) | #A93D20 with text #F2F5EF | derived | 5.65:1, PASS |
| color/amber | #C98A2C | Raw Amber | 5.85:1 on canvas, 5.30:1 on surface, PASS normal text |
| color/amber-on-raised | #D89B3D | derived | 4.86:1 on surface-raised, PASS |
| chart/series-1 uang masuk | #7DA26B | matcha bright | 5.38:1 on surface, 3:1 marks PASS |
| chart/series-2 uang keluar | #C84B28 | rust | 3.67:1 vs canvas PASS |
| chart/series-3 pending or unreconciled | #C98A2C | amber | 5.85:1 PASS |
| chart/grid | #33513F | hairline | decorative |
| focus/ring | #C98A2C, 2px, offset 2px | Raw Amber | 5.85:1, PASS 3:1 indicator bar |

Semantic rules (fixed, never decorative):

- Matcha always means money in, confirmed, reconciled, or the primary action.
- Rust always means money out, anomaly, selisih, or destructive action. Never for decoration.
- Amber always means pending, unreconciled, or needs review.
- A colored left tick on a ledger row marks real state only (matcha tick: reconciled; amber tick: pending; rust tick: selisih found). No tick is drawn on rows with no state. This is the only allowed left-edge stripe, because it carries information.

### 4.2 Light theme (secondary, fully working)

| Token | Value | Contrast (computed) |
|---|---|---|
| color/canvas | #F4F6F1 | base |
| color/surface | #EAEEE6 | |
| color/surface-raised | #FDFEFC | |
| color/border | #D7DED2 | decorative |
| color/border-strong | #55645B | |
| color/ink | #16241D | 14.80:1 on canvas, PASS |
| color/text-secondary | #55645B | 5.74:1 on canvas, PASS |
| color/accent (matcha) | #557A46 | fill 4.53:1 with canvas text; graphics PASS |
| color/accent-text | #3F6334 | 6.34:1 on canvas, PASS |
| color/rust-text | #B8431F | 5.00:1, PASS |
| color/amber-text | #8A5A17 | 5.43:1, PASS |
| chart grid | #D7DED2 | decorative |

In light mode, rust and amber appear as text and dot marks, never as filled buttons; the only filled accent button is matcha with canvas-colored label (4.53:1, PASS).

## 5. Typography (R-06, user directive: no monospace)

Hard rule: the product uses no monospace typeface anywhere. Not in tables, not in file names, not in amounts, not in code identifiers. Monospace-as-aesthetic is an antislop tell (R-06) and the owner has banned it outright.

| Role | Face | Usage | Reason (R-31) |
|---|---|---|---|
| Display and numerals of record | Fraunces | Cash position figure, monthly totals, PnL draft headline, page titles | Warm old-style serif that echoes the printed annual report of a craft commodity producer; gives the big money figures their voice |
| Body, UI, tables | Plus Jakarta Sans | Everything else, including every number | Humanist grotesque by the Indonesian foundry Tokotype; tall x-height keeps dense ledger rows legible, and an Indonesian typeface for an Indonesian product is identity, not default |

Numbers in tables, chips, and chat answers use Plus Jakarta Sans with `font-variant-numeric: tabular-nums lining-nums`, so decimal columns align like a cash report without borrowing a terminal look.

Scale (dark theme values; light theme identical sizes):

- display-xl: Fraunces 600, 40px/1.1, letter-spacing -0.02em. The month cash position only. Exactly one per screen.
- display-lg: Fraunces 600, 28px/1.15, -0.02em. Month in and out totals, PnL headline.
- heading: Fraunces 500, 18px/1.3, -0.01em. Card and panel titles.
- body: Plus Jakarta Sans 400, 14px/1.5. Table cells, chat messages.
- body-sm: Plus Jakarta Sans 400, 13px/1.45. Secondary table text, schema chips.
- caption: Plus Jakarta Sans 500, 11.5px/1.4, letter-spacing 0.02em. Axis labels, meta lines. Sentence case or mild tracking only; no extreme-tracked uppercase labels.

Money format is Indonesian: Rp prefix, dot as thousands separator, comma as decimal separator (Rp12.500.750 or Rp12.500.750,50), always with tabular-nums.

## 6. Spacing, radius, elevation

- Spacing scale (4px base): 4, 8, 12, 16, 24, 32, 48, 64. Section gaps vary between 24 and 48 by hierarchy; do not apply one uniform gap everywhere (RHYTHM 2).
- Radius: 6px on cards, panels, and message bubbles; 4px on controls, inputs, chips, and table cells; full round only on status dots and count pills. Radius is a hierarchy tool, never pill-everything (R-11).
- Elevation: flat-first. Surfaces separate by tint steps (canvas, surface, surface-raised), not by shadow. One shadow token exists for true overlays only: 0 4px 16px rgba(17,30,25,0.5) in dark, rgba(22,36,29,0.10) in light, used by popovers and the mobile chat sheet (R-12).
- Motion tokens: 150ms ease-out for hover and focus, 200ms ease-out for state changes. Progress indicators for file parsing may run continuously because they report real work; anything moving over 5 seconds needs a pause or a completion state, and everything respects prefers-reduced-motion (R-19, R-39).

## 7. Identity motif

The Ledger Rule. Every data surface is built from horizontal hairlines in #33513F, one per row, like accounting paper. On top of this steady rhythm, exactly one element per screen breaks it: the display-xl cash position in Fraunces. The second signature is the state tick, a 3px vertical bar on a ledger row's left edge, colored only when the row carries reconciliation state (section 4.1). Swap the logo and the design still reads as Ledger Lokality because the hairline paper, the serif money voice, and the state ticks belong to the product's own workflow.

## 8. Layout

### 8.1 Dashboard (single page)

The one decision this screen supports: is this month healthy, and what still needs reconciliation? Hierarchy follows that question (C-3). No default sidebar plus four-stat-cards-plus-chart template.

- Top bar (64px, surface): wordmark Lokality (text wordmark until the owner supplies a logo, R-23), period selector (month and year), account filter chips (BRI, BNI, Bank Jago, Kas Operasional; chips reflect only banks present in uploaded files), primary action button "Unggah Cash Report" (matcha fill). Navigation shows only views that exist: Dasbor and Tanya Data (R-24).
- Cash position hero (full width, canvas): display-xl saldo akhir for the selected month and accounts, flanked by display-lg uang masuk and uang keluar totals, each with its period label. This is the single focal point. Sample values carry a visible "Data contoh untuk review desain" tag until real data loads (R-17, R-38).
- Ledger zone (two-column, asymmetric 7/5 on a 12-col grid, breaks the uniform rhythm):
  - Left: "Uang masuk dan uang keluar, per bulan" bar chart. Title states the question it answers. Series colors from section 4.1, 3:1 against canvas PASS. Legend labels uang masuk and uang keluar in words, never color-only.
  - Left, below: "Pengeluaran per kategori" horizontal bars using the SOP category list, so management sees where cash out went (Bahan Baku, Biaya-Gaji Karyawan, and so on).
  - Right: reconciliation strip, "Rekonsiliasi {month}": matched count, selisih count grouped by SOP causes (belum tercatat, salah nominal, salah tanggal, transfer antar rekening, biaya admin), each cause a count with an amber or rust text label, and a "Mulai Rekonsiliasi" action. When clean, it says so plainly: "Semua transaksi sesuai. Rekonsiliasi selesai."
  - Right, below: PnL draft card, "Draf Laba Rugi {month}", with the monthly PnL line items and an explicit data-completeness note when inputs are missing.
- Ledger table (full width): the uploaded cash report as a reviewable table. Columns mirror the real file: Tanggal Input dan Nama Admin, Tanggal Transaksi, Keterangan, Kategori, Uang Masuk, Uang Keluar, Saldo, Nota. Dates and amounts right-aligned with tabular-nums. Row ticks show reconciliation state. Row actions exist only if implemented (R-26). Pagination states the true row count.
- Chat dock (380px, right, Mode A): persistent "Tanya Data" panel. See section 8.3.

### 8.2 Standalone chat page (Mode B)

"Tanya Data" as a full page for deep sessions: chat conversation on the left 40 percent, the file inspector on the right 60 percent. The inspector shows the active file's toolbar (file name, sheet tabs, search, density), a schema strip (every column chip with its detected type and missing-value count, rust dot when nulls exist), and the table review card (header, rows, right-aligned amounts, status ticks, pagination). Uploading xlsx, xls, or csv here parses, shows progress, then opens the table for review before its data joins the dashboard. A pane divider at 40 percent carries the hairline treatment.

### 8.3 Chatbot (both modes share one design)

- Identity: panel title "Tanya Data" with a single matcha dot that marks a real state only (connected to parsed data), subtitle "Jawaban merujuk pada file yang diunggah".
- Conversation: assistant messages on surface, user messages on surface-raised with a matcha left tick (marks it as the user's turn, an information-carrying stripe). Every numeric answer ends with a grounding chip in body-sm: source file name, sheet, and row range, in text (not color-only).
- Composer: input "Tanya soal data yang diunggah", attach button (plus glyph, aria-label "Lampirkan file"), send button "Kirim" (matcha fill, dark theme label ink 5.93:1). Hint line: "Enter untuk kirim, Shift+Enter untuk baris baru".
- Dropzone: "Seret file XLSX, XLS, atau CSV ke sini", plus a real file picker behind it (the dropzone is a labeled button, keyboard operable, R-32).
- Streaming state: honest progress text ("Membaca baris 400 sampai 800 dari 1.248") with a determinate progress track. Never a fake typing shimmer for work that is not happening.
- Sample conversation content uses synthetic counterparties and role labels (Admin Keuangan), never real names from the company's source files (R-38, privacy note in the brief).

## 9. Component notes

- Wordmark: "Lokality" in Fraunces 600. Logo file pending owner confirmation; the text wordmark is the honest placeholder, tagged [LOGO: menunggu aset dari pemilik] in handoff notes (R-23).
- Buttons: primary matcha fill; secondary outline with border-strong; destructive rust fill reserved for real destructive actions. Labels are specific verbs from the workflow: "Unggah Cash Report", "Mulai Rekonsiliasi", "Kirim", "Simpan Koreksi" (R-15). No arrows as decoration; an arrow is allowed only on the single download-mutations action, where direction is the meaning (R-08).
- Chips: bank filter chips and schema chips, 4px radius, real state only (selected, has nulls, reconciled). No decorative capsule badges with unverifiable marketing labels (R-09).
- Table: header row on surface-subtle with an ink 1px bottom border; row hairlines #33513F; 44px minimum row height and 44px tap targets on all controls (R-03). Numeric columns right-aligned, tabular-nums. Empty cells stay empty; they never receive invented filler (R-38).
- Icons: used only where a word would crowd the layout (attach, download mutation, close, sort). Relevance over library aesthetics; if no genuinely relevant icon exists, the label stands alone (R-04). No emoji in UI copy.
- Charts carry the question in their title, a stated period, and axis labels in caption style; segments hold 3:1 against their neighbors; a sentence replaces any chart whose answer fits in one line (C-3).

## 10. States (R-27, C-4)

Every data view ships four states, each naming the cause and the next action, in Bahasa Indonesia:

- Empty: "Belum ada data. Unggah Cash Report atau mutasi rekening untuk mulai." with the upload action inline.
- Loading: file parsing shows file name, progress bar, and rows read so far; chart and table loads state what is loading.
- Error: parse failure states what failed and why ("Format kolom tidak dikenali pada file X. Periksa template Cash Report.") with "Coba lagi".
- Reconciled-clean: the reconciliation strip's explicit success line (section 8.1).

Chat states: no-data answer ("Saya belum punya data untuk menjawab itu. Unggah Cash Report periode terkait dulu."), partial-data answer that names the gap, and parse-in-progress answer that waits instead of guessing. Laba questions answer only when the PnL rules and inputs are adequate, exactly as the brief requires.

## 11. Accessibility (R-25, R-32, R-39, antislop-human)

- Contrast: every pairing in sections 4.1 and 4.2 was verified with the antislop-human contrast checker script; ratios are printed in the tables. Matcha and rust at full strength pass the 3:1 graphics bar on canvas but fail 4.5:1 as normal text, so text variants (accent-text #7DA26B, rust-text #E06A45, amber-on-raised #D89B3D) exist and must be used for words.
- Focus: 2px Raw Amber ring, 2px offset, on every interactive element in both themes; never outline none without replacement.
- Keyboard: full tab order following visual order, Enter and Space activation, Escape closes dialogs and the mobile chat sheet, dropzone and file picker operable without a pointer.
- Semantics: actions are buttons, navigation is links with real destinations, every icon-only control has an aria-label, every form field has a visible label, images get alt text, tables use real th and scope.
- Status is never color-only: ticks and dots always pair with a word (a selisih row reads "selisih" in text, not just a rust tick).
- Zoom and mobile: layouts hold at 200% zoom; on screens under 768px the dashboard stacks (hero, charts, reconciliation, table, PnL), the ledger table scrolls horizontally with the Keterangan column pinned, and the chat becomes a bottom sheet opened by a "Tanya Data" button with 44px targets and the focused input never hidden behind the keyboard (R-03).

## 12. Data honesty (R-17, R-36, R-38)

- No number appears without a source: file, period, and row range are traceable in the UI for every figure shown.
- Until real company data loads, every displayed value is tagged "Data contoh untuk review desain" where the user can see it. Sample values use synthetic counterparty names and Admin Keuangan role labels, never real persons or counterparties from the source files.
- The PnL draft states its data-completeness assumptions. Missing inputs produce a named gap, not a silent estimate.
- No performance, security, or compliance claims anywhere in the UI.

## 13. Delivery gate

Any build from this document runs the antislop Delivery Gate (core skill) before delivery, plus the UI and Human skill checklists, and reports PASS/FAIL per item with evidence. Fixed answers for this design system:

- No em dash character anywhere in product or doc text (R-02).
- Palette stays inside the section 4 mapping; no new hues without updating this file (R-29).
- No monospace typeface in any build (owner directive, R-06).
- Dark and light themes both fully work; neither may ship broken (R-21, R-34).
- One focal point per screen; the display-xl cash position on dashboard, the composer plus active conversation on chat pages (core Part 3).
- MOTION 1 holds: hover, focus, and honest progress only; any loop or entrance choreography is a FAIL against this file (R-19).
