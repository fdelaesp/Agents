# Plugin install checklist

Generated 2026-07-08. I could not run `/plugin` or a `claude` CLI from this
(non-interactive) session — there's no `claude` binary on PATH and this session
can't open the interactive plugin panel. Real plugin installs are tracked in
`~/.claude/plugins/installed_plugins.json` with `"scope": "user"`, which is
what makes an install persist across every future session automatically —
once you run the commands below in an interactive Claude Code session (or
via the desktop app's plugin manager), nothing further is needed to keep them
available going forward.

Run each block below, in order, in an interactive session.

---

## 1. graphify
Already installed and available in this environment (`~/.claude/skills/graphify`).
Nothing to do.

## 2. caveman (JuliusBrussee/caveman)
```
/plugin marketplace add JuliusBrussee/caveman
/plugin install caveman@caveman
```
Namespaced commands (`/caveman`, `/caveman-review`, etc.) and subagents
(`cavecrew-*`) — no collisions with anything else in this batch. No API key
needed. Note: its `caveman-shrink` MCP middleware rewrites tool descriptions
for *other* connected MCP servers — worth knowing it sits in that path.

## 3. ponytail (DietrichGebert/ponytail)
```
/plugin marketplace add DietrichGebert/ponytail
/plugin install ponytail@ponytail
```
Namespaced commands, two auto-loading Node hooks. Requires Node.js on PATH.
No collisions, no API key.

## 4. andrej-karpathy-skills (forrestchang)
```
/plugin marketplace add forrestchang/andrej-karpathy-skills
/plugin install andrej-karpathy-skills@karpathy-skills
```
Lowest-risk item in the batch: one guideline skill, no commands/agents/hooks/MCP.

## 5. impeccable (pbakaus/impeccable)
```
/plugin marketplace add pbakaus/impeccable
/plugin install impeccable@impeccable
```
23 subcommands, all under `/impeccable <verb>` — namespaced. No API key.
Note: `/impeccable pin <command>` lets *you* mint new standalone command
names later — that's a self-inflicted collision risk to watch, not one from
the plugin itself.

## 6. ui-ux-pro-max (nextlevelbuilder)
```
/plugin marketplace add nextlevelbuilder/ui-ux-pro-max-skill
/plugin install ui-ux-pro-max@ui-ux-pro-max-skill
```
Auto-activating skill, no slash commands. Requires Python 3. Free tier needs
no credentials; an undocumented "premium" tier mentions AI image generation
that may need credentials later — not wired up by default.

## 7. firecrawl
**No new marketplace needed** — it's already listed in the
`claude-plugins-official` marketplace you have registered (confirmed by
reading the local marketplace cache directly):
```
/plugin install firecrawl@claude-plugins-official
```
Then run `/firecrawl:setup` and supply a Firecrawl API key (or point it at a
self-hosted instance). Commands: `/firecrawl:scrape`, `/firecrawl:crawl`,
`/firecrawl:search`, `/firecrawl:map`, `/firecrawl:agent`.

## 8. brightdata/skills
```
/plugin marketplace add brightdata/skills
/plugin install brightdata-plugin@brightdata-plugins
```
**Requires `BRIGHTDATA_API_KEY`** (and `BRIGHTDATA_UNLOCKER_ZONE`) — get these
from your Bright Data account, then run `bdata login` per their setup flow.
21 skills/commands (`search`, `scrape`, `data-feeds`, `scraper-builder`,
`competitive-intel`, etc.) — all namespaced under Bright Data's own naming,
no collisions with the rest of this batch.

## 9. Anthropic-Cybersecurity-Skills (mukul975)
```
/plugin marketplace add mukul975/Anthropic-Cybersecurity-Skills
/plugin install cybersecurity-skills@anthropic-cybersecurity-skills
```
817 skills across 29 domains, mapped to MITRE ATT&CK/NIST. Despite the repo
name, it is **not** an official Anthropic project — README carries an
authorized-use/defensive-education disclaimer, but genuinely includes
dual-use content (C2 analysis, credential abuse, rootkit techniques). Use
judgment about when these auto-activate; nothing here requires an API key.

## 10. everything-claude-code / ECC (affaan-m/ECC — repo was renamed from
`everything-claude-code`, same content)
```
/plugin marketplace add affaan-m/ECC
/plugin install ecc@ecc
```
**⚠ Install this last and expect to prune it.** It ships 67 agents, 277+
skills, 93 commands, 15+ auto-loading hooks (secret detection, MCP audit
logging, pre-exec/post-edit), and MCP configs for GitHub/Playwright/browser
DevTools/Supabase/Vercel/Railway/Exa.

**Confirmed collisions to resolve after install** — these ECC command/agent
names shadow things you already have in this environment:
| ECC defines | Shadows |
|---|---|
| `/code-review` command | `engineering:code-review` skill |
| `/security-scan` command | `engineering:security-review` skill |
| `/plan` command | the built-in Plan mode workflow |
| `planner` agent | generic name, likely to get auto-selected over more specific agents |
| `/test-coverage`, `/build-fix`, `/sessions` | generic names, worth checking against any project-local commands you add later |

After installing, run `/plugin` (or the desktop plugin manager) and disable
or rename the individual colliding commands/agents you don't want ECC to
own — the plugin doesn't let you selectively install sub-pieces, only
disable them post-install.

---

## Non-plugin sources (downloaded, not installed)

These two aren't Claude Code plugins (no `.claude-plugin` manifest, or a
manifest that isn't meant for redistribution), so instead of "installing"
them I cloned the source and pulled out the reusable parts:

- **`source-repos/scrapling/`** — full clone of
  [D4Vinci/Scrapling](https://github.com/D4Vinci/Scrapling), the Python
  scraping library `scrapling.readthedocs.io` documents. It turns out the
  repo bundles a real Claude skill (`agent-skill/Scrapling-Skill/SKILL.md`),
  which is copied to `collected/scrapling-skill/` — drop that folder into
  `~/.claude/skills/scrapling-skill` to make it auto-activate for scraping
  tasks. It requires the Python package: `pip install "scrapling[ai]"`.
  Optionally also usable as an MCP server:
  ```json
  { "mcpServers": { "scrapling": { "command": "scrapling", "args": ["mcp"] } } }
  ```
  No API key required (runs locally).

- **`source-repos/claude-config-spiegel21/`** — full clone of
  [spiegel21/claude-config](https://github.com/spiegel21/claude-config), one
  person's personal dotfiles. It has standing authorization baked into its
  own `CLAUDE.md` to auto-push edits to *their* GitHub repo via a hook — not
  something to install wholesale. Instead, the reusable, non-personal pieces
  (agent definitions, skills, commands — not their `settings.json`, hooks,
  or sync scripts) are copied into `collected/claude-config-spiegel21/`:
  - `agents/`: code-reviewer, debugger, executor, pr-author, scout, verifier
  - `skills/`: handoff-prompt, propose-automations
  - `commands/`: ask-output, disk-check, gh-check

  None of these collide with anything currently in your `~/.claude/agents`
  or `~/.claude/skills` (you currently have no user-level agents, and only
  `graphify` as a skill). They *do* overlap conceptually with what ECC (#10
  above) also provides under different names (e.g. spiegel21's
  `code-reviewer` agent vs. ECC's `/code-review` command) — if you install
  both, pick one to actually use per task so you're not maintaining two
  parallel "review my code" paths.
