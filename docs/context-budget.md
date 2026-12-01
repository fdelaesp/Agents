# Context budget

What every session loads before the first message, and how this repo keeps it small.

## Before / after (global, every project)

Estimated with `claude-home/arsenal/measure_context.py` (name + description of each skill, agent and command; chars / 3.7). Confirm with `/context` inside Claude Code.

| Source | Before | After |
|---|---:|---:|
| cybersecurity-skills (818 skills) | ~101,700 | 0 (indexed, loaded on demand) |
| ECC (328 skills, 72 agents, 99 commands + hooks) | ~40,600 | 0 (indexed, loaded on demand) |
| caveman, ponytail, brightdata, impeccable, ui-ux-pro-max, karpathy | ~5,150 | ~5,150 |
| claude-home (agents, skills, commands, CLAUDE.md) | ~1,050 | ~1,200 |
| **Total** | **~148,500** | **~6,400** |

Project files (each repo's CLAUDE.md, skills, agents) come on top.

## Measured on the real machine (2026-11-30, `/context`)

| Session started in | Before | After |
|---|---:|---:|
| work project | 57.6k | 50.5k after ECC off (-7.1k) → **49.1k** after round 2 |
| home folder | 41.8k | **39.3k** |

Round 2 = core-only plugins via a "slim" plugin profile, global CLAUDE.md 9KB → 2.2KB,
project auto-memory MEMORY.md 17.7KB → 5KB, claude-mem 30 → 10 observations. The project session is 49.1k now:
system prompt 2.9k + system tools 18.4k (fixed by Claude Code) + skills 9.9k (listing
budget, stays ~full) + memory 8.4k (project CLAUDE.md 5.1k, MEMORY.md 2.4k) + messages
4.6k + agents 2.6k. Note: if a SessionStart hook manages `enabledPlugins` for you, change plugins
in that tool's profile, not in settings.json, or the hook reverts it.

The table above is an upper bound: Claude Code caps the skill listing, so ECC's 278
skills were already cut to <20 tokens each, and cybersecurity-skills was already
disabled on that machine. Fixed costs this repo can't change: system tools ~17.5k,
deferred tools ~25k, autocompact buffer ~33k (reserved, shows in the % bar).

Remaining levers seen there: project auto-memory `MEMORY.md` (~5.8k), global
`~/.claude/CLAUDE.md` (~2.9k), claude-mem session-start context, brightdata (21 skills).

## How it works

1. **Big packs off by default.** `settings.json` keeps ECC and cybersecurity-skills installed but disabled. Turn one on for a single project by copying `claude-home/profiles/*.settings.json` into that project's `.claude/settings.json`.
2. **Graph index instead of eager loading.** `arsenal/arsenal_graph.py build` indexes every installed skill/agent/command (enabled or not) into ~1,300 nodes linked by shared rare keywords and explicit links. `query "<task>"` ranks by BM25 and spreads one hop along edges, so a task pulls in 1-2 files, not 1,300 descriptions. The restore scripts build it automatically.
2b. **Per-prompt context router.** `arsenal/router.py` extends the index into a routing model. Nodes: skills, agents, commands (global and per project), auto-memory topic files and pre-compaction snapshots. Edges: shared rare keywords (IDF), explicit links and `[[wikilinks]]`, and co-usage (skills used in the same session, weighted by positive PMI). The prompts that preceded each real Skill/Agent call are folded into that node's keywords. A prompt seeds BM25 scores, personalized PageRank (local push) spreads them along the graph, and each candidate gets two permutation p-values: against past prompts of similar length that did *not* need that node, and against the best score *any* node reaches on prompts that needed nothing (Westfall-Young maxT); the larger one counts (intersection-union). Holm step-down labels candidates WHITE (point at it), GREY (point only if used before: precedent), BLACK (silent). The UserPromptSubmit hook prints only those pointers, so nothing is preloaded and nothing is lost. `router.py eval` replays past sessions (train/test split by session) and compares methods with exact McNemar tests, Holm-corrected. A PreCompact hook writes a markdown snapshot of the session; a SessionStart(compact) hook points the session at it. `install_router.py` registers the hooks (dry run by default, `--apply`, `--undo`).
3. **Grey-zone decisions.** `arsenal/greyzone.py` labels options WHITE / BLACK / GREY using two-proportion tests with Holm correction. GREY (a non-significant 51/49) is resolved from weighted precedents by bootstrap simulation, or reported as undetermined, never guessed. This is the three-valued grounded labeling from Calculemus applied to everyday choices.
4. **Model routing.** The `arsenal` skill holds one routing table: fable/opus orchestrate, review and handle grey calls; sonnet implements; haiku looks things up and runs checks.

## Measure your own machine

```bash
python ~/.claude/arsenal/measure_context.py --project path/to/repo
```

## Levers, by what they save (from code.claude.com docs, 2026-11)

| Lever | Saves | How |
|---|---|---|
| Plugins on demand | that plugin's skills + agents + hooks | keep only core plugins in `~/.claude/settings.json`; enable others per project in `.claude/settings.json` (`claude plugin details <name>` shows "Always-on" cost) |
| `enabledPlugins` precedence | fixes "disabled but still loads" | user < project < local < `--settings` < managed; highest source naming the plugin wins (`claude plugin list` shows which) |
| Hide rarely-used own skills | listing entry | `disable-model-invocation: true` in SKILL.md frontmatter: gone from context, still runs as `/name`; `skillOverrides` for non-plugin skills |
| Remove unused built-in tools | that tool's schema | bare-name `permissions.deny` (e.g. `"NotebookEdit"`); scoped rules like `Bash(rm *)` only block calls |
| Short global/project CLAUDE.md | its size, every session | keep a core; move detail to files read on demand. `@imports` do NOT save (they load with the parent); `.claude/rules/*.md` with `paths:` and subdirectory CLAUDE.md load only when matching files are read |
| Auto-memory | up to 200 lines / 25KB of MEMORY.md | keep MEMORY.md an index of one-line pointers; topic files load on demand |
| SessionStart hooks (claude-mem, caveman…) | their injected text | lower the injected amount in the plugin's own settings |
| MCP tool search | MCP schemas | default deferred (names only); don't set `ENABLE_TOOL_SEARCH=false` |
| Subagents | the main thread's context | heavy reading goes to an agent (haiku for lookups); only its summary returns |

The autocompact buffer is a reserve for compaction, not context in use; `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` can only compact *earlier*.
