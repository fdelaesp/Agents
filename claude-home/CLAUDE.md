# graphify
- **graphify** (`~/.claude/skills/graphify/SKILL.md`) - any input to knowledge graph. Trigger: `/graphify`
When the user types `/graphify`, use the installed graphify skill or instructions before doing anything else.

# arsenal
Most skills/agents are installed but not loaded. Before a specialist task, run `python ~/.claude/arsenal/arsenal_graph.py query "<task>"` and read only the top hit. For near-50/50 choices and subagent model choice, follow the `arsenal` skill (Holm-corrected grey-zone rule; fable/opus orchestrate & review, sonnet codes, haiku looks up).
