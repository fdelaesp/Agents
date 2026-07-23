# Install everything — paste this whole file as your first message

You are in an interactive Claude Code session. Run the installs below **for real**
using the `/plugin` slash command mechanism (not Bash, not simulated) — it opens
an interactive panel, which only works in a session like this one. After each
`/plugin install`, confirm it actually succeeded (check its output / run
`/plugin` to list installed plugins) before moving to the next one. If a command
errors, stop and show me the exact error instead of guessing a fix.

Do these in order:

## 0. Restore my settings + curated agents/skills (do this FIRST, outside the session)
Before the plugin installs, run the restore script once to drop my `settings.json`
(plugin manifest + statusline + theme), `CLAUDE.md`, and curated agents/commands/skills
into `~/.claude/`:
- Windows: `powershell -ExecutionPolicy Bypass -File claude-home\restore.ps1`
- mac/linux/Git Bash: `bash claude-home/restore.sh`

That restored `settings.json` already lists every marketplace + enabled plugin below in
`extraKnownMarketplaces` / `enabledPlugins`, so recent Claude Code may auto-install them
on next launch. The steps below are the explicit fallback — run them if any plugin is missing.

## 1. graphify
Already installed — skip (restored by step 0 into `~/.claude/skills/graphify`).

## 2. caveman
```
/plugin marketplace add JuliusBrussee/caveman
/plugin install caveman@caveman
```

## 3. ponytail
```
/plugin marketplace add DietrichGebert/ponytail
/plugin install ponytail@ponytail
```

## 4. andrej-karpathy-skills
```
/plugin marketplace add forrestchang/andrej-karpathy-skills
/plugin install andrej-karpathy-skills@karpathy-skills
```

## 5. impeccable
```
/plugin marketplace add pbakaus/impeccable
/plugin install impeccable@impeccable
```

## 6. ui-ux-pro-max
```
/plugin marketplace add nextlevelbuilder/ui-ux-pro-max-skill
/plugin install ui-ux-pro-max@ui-ux-pro-max-skill
```

## 7. firecrawl + other official-marketplace plugins
No new marketplace needed — these are all in the `claude-plugins-official`
marketplace I have registered:
```
/plugin install firecrawl@claude-plugins-official
/plugin install claude-md-management@claude-plugins-official
/plugin install commit-commands@claude-plugins-official
```
Then ask me for a Firecrawl API key (or a self-hosted instance URL) and run
`/firecrawl:setup` with it. If I don't have one handy, install the plugin
anyway and just tell me setup is still pending.

## 8. brightdata/skills
```
/plugin marketplace add brightdata/skills
/plugin install brightdata-plugin@brightdata-plugins
```
This needs `BRIGHTDATA_API_KEY` and `BRIGHTDATA_UNLOCKER_ZONE` (then `bdata
login`). Ask me for these. If I don't have them, install the plugin anyway
and tell me the credential step is still pending.

## 9. Anthropic-Cybersecurity-Skills
```
/plugin marketplace add mukul975/Anthropic-Cybersecurity-Skills
/plugin install cybersecurity-skills@anthropic-cybersecurity-skills
```

## 10. everything-claude-code (ECC) — install LAST
```
/plugin marketplace add affaan-m/ECC
/plugin install ecc@ecc
```
This one ships generic-named commands/agents that shadow things installed
above and this environment's built-in skills. After installing, list ECC's
commands/agents and check for overlap with (at minimum): `engineering:code-review`,
`engineering:security-review`, the built-in Plan mode, and anything already
installed in steps 2–9. Known collisions to check specifically: ECC's
`/code-review`, `/security-scan`, `/plan` commands and its `planner` agent.
Present me a clear list of what collides with what, and ask whether I want
to disable/rename any of ECC's pieces via `/plugin` — don't decide for me.

## 11. Copy pre-curated local skills/agents (not marketplace plugins)
These live in `C:\Users\franc\Desktop\Agents\collected\` already — just copy
them into my live config (create destination folders if needed):
- `collected\scrapling-skill\` → `~/.claude/skills/scrapling-skill/`
- `collected\claude-config-spiegel21\agents\*` → `~/.claude/agents/`
- `collected\claude-config-spiegel21\skills\*` → `~/.claude/skills/`
- `collected\claude-config-spiegel21\commands\*` → `~/.claude/commands/`

Scrapling's skill also needs the Python package: `pip install "scrapling[ai]"`.

## 12. Final report
Give me a short summary table: what installed cleanly, what's waiting on an
API key from me, and the full ECC collision list from step 10.

---
**Note:** you only need to paste this once. Everything above installs with
`scope: user`, so once it's done it's available in every future session
automatically — you don't need to run this file again unless you want to
add more plugins later.
