# restore.ps1 - copy this portable ~/.claude snapshot onto a new Windows machine.
# Run from anywhere:  powershell -ExecutionPolicy Bypass -File claude-home\restore.ps1
# Backs up anything it would overwrite, then copies. Never touches .credentials.json or plugins/ cache.

$ErrorActionPreference = 'Stop'
$src = $PSScriptRoot
$dst = Join-Path $env:USERPROFILE '.claude'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$backup = Join-Path $dst "backups\restore-$stamp"

New-Item -ItemType Directory -Force -Path $dst | Out-Null

# top-level files + directories to restore (plugins-reference and this script are NOT restored)
$items = @('settings.json','CLAUDE.md','statusline-combo.ps1','agents','commands','skills','arsenal')

foreach ($item in $items) {
    $from = Join-Path $src $item
    if (-not (Test-Path $from)) { continue }
    $to = Join-Path $dst $item
    if (Test-Path $to) {
        New-Item -ItemType Directory -Force -Path $backup | Out-Null
        Copy-Item $to (Join-Path $backup $item) -Recurse -Force
    }
    Copy-Item $from $to -Recurse -Force
    Write-Host "restored $item"
}

# index every installed skill/agent (enabled or not) so they load on demand
try { python (Join-Path $dst 'arsenal\arsenal_graph.py') build } catch { Write-Host "graph build skipped (no python)" }

Write-Host ""
Write-Host "Done. Overwritten files (if any) backed up to: $backup"
Write-Host "Next: open an interactive Claude Code session and paste install-everything-prompt.md"
Write-Host "      to install the plugin marketplaces + plugins (they live in plugins/ cache, not vendored here)."
Write-Host "Note: statusline-combo.ps1 pins caveman/ponytail plugin-cache versions - if the statusline"
Write-Host "      is blank after plugins install, update the two paths in ~/.claude/statusline-combo.ps1."
