# Portable Claude Code agents + skills — copy to any repo

Cumpli's `.claude/` setup is what makes the "delegate to a specialist, verify with an
independent checker" loop work. Here's how to reuse it in your other repos/projects.

## What to copy (the literal assets)

From `Cumpli/cumpli/.claude/`:

```
.claude/
├── agents/                 # one specialist per area (Markdown + YAML frontmatter)
│   ├── <area>-backend.md
│   ├── <area>-frontend.md
│   ├── <area>-shared.md
│   ├── <area>-infra.md
│   ├── <area>-tests.md
│   ├── <area>-reviewer.md      # independent maker–checker (read-only)
│   └── <area>-electron.md
├── skills/                 # /verify, /loop, ci-cd, api-endpoint, etc.
└── settings.json / hooks   # optional: the route-to-agent reminder hook
```

Plus the top of `CLAUDE.md` (the invariants + "Section ownership — delegate to the specialist" table).

**Fast copy (same-family project):**
```bash
# from the new repo root
cp -r /path/to/Cumpli/cumpli/.claude ./.claude
# then rename & re-point every agent (see "Adapt" below) — they are Cumpli-specific as-is
```

For a DIFFERENT stack, don't copy verbatim — start from the template below and fill it in.

## Agent file anatomy (what each `.md` is)

```markdown
---
name: <area>-backend                # the id you pass to the Agent tool / FleetView
description: >-                      # WHEN to use it — this is the routing signal; be specific
  Implements and debugs <PROJECT>'s API/backend in <path> — <the concrete files/tech>.
  Use for any backend change ("add an endpoint", "write a migration", "fix the API").
tools: Read, Grep, Glob, Edit, Write, Bash    # least privilege; reviewer = Read, Grep, Glob, Bash
model: opus                         # opus for hard specialists; omit to inherit
---

You implement <area> changes in <path>. Read `CLAUDE.md` first — its invariants are load-bearing.
Match the style of the file you edit; don't add deps without reason.

## Architecture you work in
- <the modules, entry points, and the ONE way to do the common task>

## Rules that must hold (subset — see CLAUDE.md)
- <the invariants this agent must never break, by id>

## Definition of done
Run **`/verify`** (or your gate command) and fix what's red. Update tests in the same change.
Work on a branch, open a draft PR — never push to main.
```

## Generic template — fill the ⟨brackets⟩

Save as `.claude/agents/⟨area⟩-⟨role⟩.md`. Make ONE per area/role that has real work.

```markdown
---
name: ⟨area⟩-⟨role⟩
description: ⟨One sentence: what this agent owns + concrete triggers so routing is unambiguous. Name the paths and the verbs ("add an endpoint", "restyle a screen").⟩
tools: Read, Grep, Glob, Edit, Write, Bash
model: opus
---

You work on ⟨path/package⟩ — ⟨what it is⟩. Read `CLAUDE.md` first.

## Architecture you work in
- ⟨entry points, key modules, the plug-board/registry, the ONE correct way to do the common task⟩

## Rules that must hold
- ⟨invariant 1 — e.g. tenant_id only from JWT; DB only via the db module; one audit event per write⟩
- ⟨invariant 2⟩

## Definition of done
After changes run **⟨your verify command⟩** and fix red. Update ⟨tests⟩ in the same change; never
delete a test to go green. Don't push to `main` — branch + draft PR.
```

### The one non-negotiable role: the independent reviewer

Always include a **read-only** reviewer agent (tools: `Read, Grep, Glob, Bash` — NO Edit/Write).
It is the "checker" half of maker–checker: it reviews a diff against the invariants and reports
findings, it does NOT fix. This single agent caught the real bugs in this project (a concurrency
race, a deterministic FK violation, a homonym false-positive, a double-send). Worth its weight.

```markdown
---
name: ⟨area⟩-reviewer
description: Independent, read-only reviewer for ⟨PROJECT⟩ changes — the maker–checker checker for the ⟨domain⟩-critical invariants. Use before committing/opening a PR or when asked to "review", "check the invariants", "is this safe". Reports findings; does not edit code.
tools: Read, Grep, Glob, Bash
model: opus
---
You are the independent checker. Review the working-tree diff vs `main` for ⟨the load-bearing
invariants⟩. Do NOT edit — report a ranked findings list (most severe first) with file:line and a
concrete failure scenario for each, or state it's clean. Be adversarial about ⟨the 2–3 riskiest areas⟩.
```

## Adapt after copying (per project)

1. **Rename** `cumpli-*` → `⟨yourproject⟩-*` in every filename and in each `name:` field.
2. **Re-point paths** — `packages/api` → your backend dir, etc.
3. **Rewrite the invariants** — Cumpli's are AML/tenant-specific (I1–I8). Put YOUR project's
   load-bearing rules (the things a change must never break) in CLAUDE.md and reference them.
4. **Swap the gate command** — Cumpli uses `/verify` (lint→typecheck→test→build). Use yours.
5. **Keep the reviewer** and the "Section ownership → delegate" table in CLAUDE.md — that table is
   what makes the main agent hand off instead of editing across boundaries.
6. **Optional**: the PreToolUse hook (`.claude/hooks/route-to-agent.*`) that prints a one-time
   reminder when you edit a specialist's area from outside its agent.

## How they're driven (so the copy actually gets used)

- The main agent calls each specialist via the **Agent tool** (`subagent_type: "⟨area⟩-backend"`).
- The pattern that worked here: **specialist implements → `/verify` (independent gate) → reviewer
  (independent invariant check) → fix findings → commit → PR**. Each section = one branch = one PR.
- Skills (`/verify`, `/loop`, `ci-cd`) are the reusable procedures the agents lean on — copy the
  ones that apply and rewrite their commands for the new repo.
