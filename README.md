# Agents

Personal collection of Claude Code plugin install instructions, curated
agents/skills, and a portable agent-bundle template — all meant to be
dropped into any machine or session to get a consistent Claude Code setup
running everywhere.

## Quick start

To reproduce my full Claude Code setup on a new machine:

1. **Clone this repo** and run the restore script once — it copies my
   `settings.json` (the plugin manifest + statusline + theme), `CLAUDE.md`,
   and curated agents/commands/skills into `~/.claude/`, backing up anything
   it would overwrite:
   - Windows: `powershell -ExecutionPolicy Bypass -File claude-home\restore.ps1`
   - mac/linux/Git Bash: `bash claude-home/restore.sh`
2. **Open an interactive Claude Code session** (terminal `claude`, or the
   desktop/web chat — this only works where `/plugin` can open its panel) and
   paste [`install-everything-prompt.md`](install-everything-prompt.md) as your
   first message to install the plugin marketplaces + plugins.

The restored `settings.json` already lists every marketplace and enabled plugin
in `extraKnownMarketplaces` / `enabledPlugins`, so recent Claude Code may
auto-install them on launch — step 2 is the explicit fallback. Claude will run
every `/plugin marketplace add` / `/plugin install`, ask for the API keys it
needs (Firecrawl, Bright Data), install `everything-claude-code` last and flag
name collisions. You only need to do this once per machine — plugins install
with `scope: user`, so they persist across every future session automatically.

**`claude-home/` is the source of truth for settings** — after changing my live
`~/.claude` config, re-snapshot and commit so a second machine stays in sync.

## Contents

| Path | What it is |
|---|---|
| [`claude-home/`](claude-home) | **Portable snapshot of my `~/.claude`** — `settings.json` (plugin manifest, statusline, theme), `CLAUDE.md`, `agents/`, `commands/`, `skills/`, plus `restore.ps1`/`restore.sh` to copy it onto a new machine. Source of truth for settings. |
| [`claude-home/arsenal/`](claude-home/arsenal) | Context tools: `router.py` (per-prompt context router: graph + personalized PageRank + Holm-tested WHITE/GREY/BLACK pointers, pre-compaction snapshots; install hooks with `install_router.py`), `arsenal_graph.py` (on-demand skill index), `greyzone.py` (Holm-corrected close-call rule), `measure_context.py` (what loads at start). See [`docs/context-budget.md`](docs/context-budget.md). |
| [`claude-home/profiles/`](claude-home/profiles) | Per-project switches to turn the big ECC / cybersecurity packs back on where needed. |
| [`install-everything-prompt.md`](install-everything-prompt.md) | Self-contained prompt — paste it into a fresh session to install everything below in one go. |
| [`plugin-install-commands.md`](plugin-install-commands.md) | The same install commands as reference docs, with per-plugin notes on API keys and collisions. |
| [`collected/scrapling-skill/`](collected/scrapling-skill) | Claude skill for web scraping via [Scrapling](https://github.com/D4Vinci/Scrapling) (anti-bot bypass, stealth headless browsing, spiders). Requires `pip install "scrapling[ai]"`. |
| [`collected/claude-config-spiegel21/`](collected/claude-config-spiegel21) | Reusable agents/skills/commands cherry-picked from [spiegel21/claude-config](https://github.com/spiegel21/claude-config) — the personal/machine-specific parts (settings, hooks, sync scripts) were deliberately left out. |
| [`AGENTS-PORTABLE-TEMPLATE.md`](AGENTS-PORTABLE-TEMPLATE.md) | Template + conventions for writing a portable `.claude/agents/` set (maker–checker pattern: specialist + independent read-only reviewer) for any repo. |
| `claude-agents-bundle.tgz` | Archived agent bundle referenced by the portable template. |

### Agents in `collected/claude-config-spiegel21/agents/`

| Agent | Role |
|---|---|
| `code-reviewer` | Independent, read-only reviewer for a diff — reports findings, doesn't edit. |
| `debugger` | Root-cause investigator for bugs/failing tests/crashes. |
| `executor` | Applies a precisely-specified change and runs the given verification command. |
| `pr-author` | Drafts commit messages and PR descriptions from a diff. Read-only. |
| `scout` | Fast, cheap, read-only reconnaissance — locate files/symbols, map a subsystem. |
| `verifier` | Runs tests/builds/linters and reports distilled pass/fail. |

### Skills in `collected/claude-config-spiegel21/skills/`

- `handoff-prompt` — compose a self-contained execution prompt from a plan, for handing off to a fresh session or another agent.
- `propose-automations` — reviews recent sessions for repeated workflows and proposes (never auto-creates) new skills/agents/hooks.

## Known collisions

`everything-claude-code` (ECC) defines generic-named commands/agents
(`/code-review`, `/security-scan`, `/plan`, `planner`) that shadow the
`code-reviewer` agent above and some environments' built-in
`engineering:code-review` / `engineering:security-review` skills. See
[`plugin-install-commands.md`](plugin-install-commands.md) for the full
list — resolve via `/plugin` after installing.

## Not included here

Full source clones of third-party projects this repo draws from (Scrapling,
spiegel21/claude-config) are intentionally excluded — they're public repos
you can clone directly; only the extracted, reusable pieces live here.
