# Step 7: Obsidian vault plus the vault-mcp server (schema enforced on every write).
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [string]$ClaudeHome,
    [string]$VaultRoot,                  # default: %USERPROFILE%\Documents\Vault
    [switch]$InstallMissing,
    [switch]$SkipObsidian,
    [switch]$SkipMcpRegistration,        # used by tests that target a throwaway -ClaudeHome
    [switch]$SkipPackages                # skip pip install and the pytest run (same use)
)
. (Join-Path $PSScriptRoot 'lib\common.ps1')

$ClaudeHome = Resolve-ClaudeHome $ClaudeHome
if (-not $VaultRoot) { $VaultRoot = Join-Path (Join-Path $env:USERPROFILE 'Documents') 'Vault' }
$assets = Join-Path (Get-BundleRoot) 'assets\vault-mcp'
$mcpHome = Join-Path $ClaudeHome 'vault-mcp'

Write-Step 'prerequisites'
$pyOk = Ensure-Tool 'python' 'Python.Python.3.13' $InstallMissing.IsPresent
if (-not $pyOk -and -not $WhatIfPreference) { throw 'python is required for this step.' }
if (-not $SkipObsidian) {
    $obsidian = Join-Path $env:LOCALAPPDATA 'Programs\Obsidian\Obsidian.exe'
    if (Test-Path -LiteralPath $obsidian) { Write-Ok 'Obsidian found' }
    elseif ($InstallMissing -and -not $WhatIfPreference) { & winget install --id Obsidian.Obsidian -e --silent --accept-package-agreements --accept-source-agreements | Out-Host }
    elseif ($WhatIfPreference) { Write-Plan 'winget install --id Obsidian.Obsidian' }
    else { Write-Warn 'Obsidian is missing. Re-run with -InstallMissing to run: winget install --id Obsidian.Obsidian' }
}

Write-Step 'vault-mcp files'
Copy-Tree (Join-Path $assets 'src') (Join-Path $mcpHome 'src')
Copy-Tree (Join-Path $assets 'hooks') (Join-Path $mcpHome 'hooks')
Copy-Tree (Join-Path $assets 'tests') (Join-Path $mcpHome 'tests')
Copy-Asset (Join-Path $assets 'requirements.txt') (Join-Path $mcpHome 'requirements.txt')

$configPath = Join-Path $mcpHome 'config.json'
if (Test-Path -LiteralPath $configPath) {
    Write-Host ('  kept existing config: ' + $configPath)
} else {
    $cfg = Read-JsonFile (Join-Path $assets 'config.json')
    $cfg.vault_root = $VaultRoot
    Save-JsonFile $configPath $cfg
}

if (-not $WhatIfPreference -and -not $SkipPackages) {
    Write-Step 'python packages'
    & python -m pip install --user -q -r (Join-Path $mcpHome 'requirements.txt')
    if ($LASTEXITCODE -ne 0) { throw 'pip install failed' }
}

Write-Step ('vault folder ' + $VaultRoot)
foreach ($d in 'sessions', 'projects', 'guides', 'reference', 'research', 'inbox') { Ensure-Dir (Join-Path $VaultRoot $d) }
$obs = Join-Path $VaultRoot '.obsidian'
if (-not (Test-Path -LiteralPath $obs)) {
    Copy-Asset (Join-Path $assets 'obsidian\app.json') (Join-Path $obs 'app.json')
    Copy-Asset (Join-Path $assets 'obsidian\core-plugins.json') (Join-Path $obs 'core-plugins.json')
}
if (-not (Test-Path -LiteralPath (Join-Path $VaultRoot 'CLAUDE.md'))) {
    Copy-Asset (Join-Path $assets 'vault-CLAUDE.md') (Join-Path $VaultRoot 'CLAUDE.md')
}

Write-Step 'hooks (second layer for direct file writes)'
$settingsPath = Join-Path $ClaudeHome 'settings.json'
$settings = Read-JsonFile $settingsPath
$hook = ($mcpHome -replace '\\', '/') + '/hooks/vault_hook.py'
Add-HookEntry $settings 'PreToolUse' 'Write' ('python "' + $hook + '" guard') 5
$stampMatch = 'mcp__vault-mcp__write_note|mcp__vault-mcp__set_frontmatter_field'
$checkMatch = $stampMatch + '|mcp__vault-mcp__replace_section|mcp__vault-mcp__append_to_note'
Add-HookEntry $settings 'PostToolUse' $stampMatch ('python "' + $hook + '" stamp') 5
Add-HookEntry $settings 'PostToolUse' $checkMatch ('python "' + $hook + '" validate') 10
Save-JsonFile $settingsPath $settings

if (-not $SkipMcpRegistration) {
    Write-Step 'register the MCP server'
    if (-not (Test-Tool 'claude')) { Write-Warn 'claude not on PATH; register by hand' }
    elseif ($WhatIfPreference) { Write-Plan 'claude mcp add --scope user vault-mcp -- python <server.py>' }
    elseif ((& claude mcp list 2>&1 | Out-String) -match 'vault-mcp') { Write-Ok 'vault-mcp already registered' }
    else { & claude mcp add --scope user vault-mcp -- python (Join-Path $mcpHome 'src\server.py') | Out-Host }
}

if (-not $WhatIfPreference -and -not $SkipPackages) {
    Write-Step 'tests'
    & python -m pytest (Join-Path $mcpHome 'tests') -q -p no:cacheprovider
    if ($LASTEXITCODE -ne 0) { throw 'vault-mcp tests failed' }
}
Write-Host ('Verify: restart Claude Code, then ask it to write a note with type: banana. It is rejected with the reason.')
Write-Host ('Open the vault in Obsidian: ' + $VaultRoot)
Write-Host 'Edit schema.domains in ~\.claude\vault-mcp\config.json to add your own domains.'
