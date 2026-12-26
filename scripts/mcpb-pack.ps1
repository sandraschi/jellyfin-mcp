#Requires -Version 5.1
# Shim: the canonical pack pipeline lives in mcp-central-docs (never vendored, so fixes apply fleet-wide).
$repoRoot = Split-Path -Parent $PSScriptRoot
$central = Join-Path (Split-Path -Parent $repoRoot) 'mcp-central-docs\scripts\fleet-mcpb-pack.ps1'
if (-not (Test-Path $central)) { throw "Canonical pack script missing: $central (clone mcp-central-docs next to this repo)" }
& $central -RepoRoot $repoRoot
exit $LASTEXITCODE
