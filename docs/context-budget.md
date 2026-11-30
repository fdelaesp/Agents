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

Project files come on top (cumpli ~9.2k, camp-sniper ~3.8k, ari.ai ~1.7k).

## Measured on the real machine (2026-11-30, `/context`)

| Session started in | Before | After |
|---|---:|---:|
| cumpli | 57.6k | 50.5k (-7.1k; custom agents 7.3k → 2.4k, messages 7.3k → 5.2k) |

The table above is an upper bound: Claude Code caps the skill listing, so ECC's 278
skills were already cut to <20 tokens each, and cybersecurity-skills was already
disabled on that machine. Fixed costs this repo can't change: system tools ~17.5k,
deferred tools ~25k, autocompact buffer ~33k (reserved, shows in the % bar).

Remaining levers seen there: cumpli auto-memory `MEMORY.md` (~5.8k), global
`~/.claude/CLAUDE.md` (~2.9k), claude-mem session-start context, brightdata (21 skills).

## How it works

1. **Big packs off by default.** `settings.json` keeps ECC and cybersecurity-skills installed but disabled. Turn one on for a single project by copying `claude-home/profiles/*.settings.json` into that project's `.claude/settings.json`.
2. **Graph index instead of eager loading.** `arsenal/arsenal_graph.py build` indexes every installed skill/agent/command (enabled or not) into ~1,300 nodes linked by shared rare keywords and explicit links. `query "<task>"` ranks by BM25 and spreads one hop along edges, so a task pulls in 1-2 files, not 1,300 descriptions. The restore scripts build it automatically.
3. **Grey-zone decisions.** `arsenal/greyzone.py` labels options WHITE / BLACK / GREY using two-proportion tests with Holm correction. GREY (a non-significant 51/49) is resolved from weighted precedents by bootstrap simulation, or reported as undetermined, never guessed. This is the three-valued grounded labeling from Calculemus applied to everyday choices.
4. **Model routing.** The `arsenal` skill holds one routing table: fable/opus orchestrate, review and handle grey calls; sonnet implements; haiku looks things up and runs checks.

## Measure your own machine

```bash
python ~/.claude/arsenal/measure_context.py --project path/to/repo
```
