# Design system rules (frontend)

Non-negotiable rules for every pixel shipped from this repo. Source of truth: `design.md` (Ledger Lokality design.md v2.0.0). Root AGENTS.md points here.

- **No monospace typeface anywhere.** Not in tables, amounts, file names, or code identifiers. Owner directive. Tables use Plus Jakarta Sans with `font-variant-numeric: tabular-nums lining-nums`.
- **No em dash character anywhere** in product copy or docs (R-02). Use a comma, period, or hyphen.
- Display and money figures: **Fraunces** serif. Everything else: **Plus Jakarta Sans**. Scale and weights are fixed in design.md section 5.
- **Palette is closed** (design.md section 4): matcha means money in / confirmed / primary action, rust means money out / anomaly / destructive, amber means pending. Text uses the text variants (`#7DA26B`, `#E06A45`, `#D89B3D` dark; `#3F6334`, `#B8431F`, `#8A5A17` light), never the raw 3:1 fill colors, for words. No new hues without updating design.md first.
- **Both themes work.** Dark is primary, light is secondary but complete. A build that ships one broken theme fails review (R-21, R-34).
- **State ticks carry information only.** A 3px left tick on a ledger row exists only when the row has reconciliation state, and always pairs with a word ("selisih", "sesuai"), never color alone.
- Money format: Indonesian, `Rp` prefix, dot thousands, comma decimals (`Rp12.500.750`), right-aligned, tabular-nums.
- Every data view implements the four states in design.md section 10 (empty, loading, error, reconciled-clean), each naming the cause and next action in Bahasa Indonesia.
- MOTION 1: hover, focus, and honest determinate progress only. No entrance choreography, no loops, no shimmer placeholders for work that is not happening.
- One focal point per screen: the display-xl cash position on the dashboard, the composer plus active conversation on chat pages.
- Sample data shown before real upload must carry the visible tag "Data contoh untuk review desain" and synthetic counterparty names. Never render real names or counterparties from the company source files.
- Dashboard rule from the Close-the-Books spec: every number in the UI clicks through to its ledger rows and their source documents. A number without lineage does not ship.
