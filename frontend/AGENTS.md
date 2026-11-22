# AGENTS.md (frontend)

Working in `frontend/`? The design system rules are mandatory reading before you touch any UI:

- Read `docs/design-system-rules.md` (non-negotiable palette, typography, states, motion rules, from design.md v2.0.0).
- Root `AGENTS.md` one level up governs the stack, commands, and workflow for this directory.
- Stack here: Next.js 16 (App Router), React 19, TypeScript strict, Tailwind CSS 4, shadcn/ui, TanStack Table 9, lucide-react.
- Verify before done: `npm run typecheck && npm run build`.
