---
name: arsenal
description: Find and load a specialist skill, agent or command on demand (1,300+ indexed, incl. disabled ECC and cybersecurity packs), and settle close 50/50 calls with Holm-corrected stats and precedents instead of guessing.
---

# Arsenal: load on demand, decide without guessing

Most of the arsenal is installed but **not** loaded into context. It is indexed
as a graph at `~/.claude/arsenal/graph.json`. Pull in only the part a task needs.

## 1. Find what to load

```bash
python ~/.claude/arsenal/arsenal_graph.py query "<the task in plain words>" -k 5
```

- Read only the top 1–2 hits' files (the path is printed). Follow that file's
  own instructions; open its `references/` only when the file points there.
- A hit from a disabled plugin replaces `${CLAUDE_PLUGIN_ROOT}` with the folder
  that holds the plugin (the part of the path before `/skills/` or `/agents/`).
- `no match` means none is needed: work without loading anything.
- After installing or updating plugins: `python ~/.claude/arsenal/arsenal_graph.py build`.

### Pointers you didn't ask for

If the router hook is installed, a prompt may arrive with an `arsenal router` note listing
`likely` and `maybe` nodes (skills, agents, memory notes, pre-compaction snapshots). These
passed a permutation test against your past prompts with Holm correction:

- **likely** (WHITE): open that file before working; it is significantly relevant.
- **maybe** (GREY): undetermined, shown only because you used it before (precedent). Open it
  only if the task actually touches it.
- Nothing listed means nothing in the arsenal is needed: don't go looking.

After compaction, a `snapshot` note points at the markdown saved just before it (original ask,
later requests, files changed, task list). Read it when the summary lacks a detail.

## 2. Close calls: black, white, or grey

When two options are near 50/50 (two designs, two fixes, two libraries, two
readings of the ask), don't pick by feel. Count the evidence for each as
successes out of trials (tests passed, benchmarks won, cases it handled) and run:

```bash
python ~/.claude/arsenal/greyzone.py decide A:41/50 B:37/50
```

- **WHITE**: the leader is significantly better than every rival after Holm
  correction. Choose it.
- **BLACK**: significantly worse than the leader. Drop it.
- **GREY** (undetermined): a 51/49 gap that isn't significant. Then:
  1. `greyzone.py precedent --tags <topic,area> A B` resamples similar past
     cases from `.claude/precedents.jsonl` (thousands of simulated worlds) to
     see whether the small gap is real here.
  2. If it is still GREY, say so plainly. Take the reversible option, or
     gather more evidence, or ask the person. Never present a grey call as certain.
  3. Afterwards, record the outcome so the next close call has a precedent:
     `greyzone.py record --tags <topic,area> --choice A --ok 1 --note "why"`.

Decompose before deciding: if a choice depends on sub-questions, label those
first. A choice that rests on a GREY sub-question is GREY too (grounded labeling).

## 3. Model routing for subagents

| Work | Model |
|---|---|
| Orchestrating, planning, architecture, hard debugging, final review, grey-zone calls | `fable` or `opus` |
| Routine implementation, tests, refactors, PR text | `sonnet` |
| Search, file lookup, running tests/linters and reporting | `haiku` |

Pass `model:` explicitly when spawning an agent. Default down a tier when unsure,
and escalate only if the cheaper model's result fails verification.
