#!/usr/bin/env bash
# restore.sh - copy this portable ~/.claude snapshot onto a new mac/linux machine (or Git Bash).
# Run:  bash claude-home/restore.sh
# Backs up anything it would overwrite, then copies. Never touches .credentials.json or plugins/ cache.
set -euo pipefail

src="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
dst="$HOME/.claude"
stamp="$(date +%Y%m%d-%H%M%S)"
backup="$dst/backups/restore-$stamp"

mkdir -p "$dst"

# plugins-reference and the restore scripts themselves are NOT restored
for item in settings.json CLAUDE.md statusline-combo.ps1 agents commands skills; do
    from="$src/$item"
    [ -e "$from" ] || continue
    to="$dst/$item"
    if [ -e "$to" ]; then
        mkdir -p "$backup"
        cp -r "$to" "$backup/$item"
    fi
    cp -r "$from" "$to"
    echo "restored $item"
done

echo ""
echo "Done. Overwritten files (if any) backed up to: $backup"
echo "Next: open an interactive Claude Code session and paste install-everything-prompt.md"
echo "      to install the plugin marketplaces + plugins (they live in plugins/ cache, not vendored here)."
