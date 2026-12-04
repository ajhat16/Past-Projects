# Step 4: install the warm-cache mod (idle cache warming plus a resume note at the cap).
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [string]$ClaudeHome,
    [switch]$SkipInstall      # copy the files but do not register or install the plugin (used by tests)
)
. (Join-Path $PSScriptRoot 'lib\common.ps1')

$ClaudeHome = Resolve-ClaudeHome $ClaudeHome
$modDest = Join-Path $ClaudeHome 'mods\warm-cache'

Write-Step 'warm-cache mod'
Copy-Tree (Join-Path (Get-BundleRoot) 'assets\mod\warm-cache') $modDest

# Idle compaction fires at about 54 minutes on a large conversation, the same slot as the first warm-up.
$settingsPath = Join-Path $ClaudeHome 'settings.json'
$settings = Read-JsonFile $settingsPath
Set-Prop $settings 'idleCompaction' $false
Save-JsonFile $settingsPath $settings

if (-not (Test-Tool 'claude')) { Write-Warn 'claude is not on PATH; install the mod by hand (see README.md in the mod folder)'; return }
Write-Host ('  claude version: ' + ((& claude --version 2>&1) | Select-Object -First 1))

if ($SkipInstall) { Write-Host '  skipped plugin install (-SkipInstall)'; return }
if ($WhatIfPreference) {
    Write-Plan ('claude plugin marketplace add ' + $modDest)
    Write-Plan 'claude plugin install warm-cache@personal-mods'
    return
}

if ((& claude plugin marketplace list 2>&1 | Out-String) -match 'personal-mods') { Write-Ok 'marketplace personal-mods already added' }
else { & claude plugin marketplace add $modDest | Out-Host }

if ((& claude plugin list 2>&1 | Out-String) -match 'warm-cache') { Write-Ok 'warm-cache already installed' }
else { & claude plugin install 'warm-cache@personal-mods' | Out-Host }

Write-Host ''
Write-Host 'Verify, in a real session after a restart:'
Write-Host '  1. A row above the prompt shows "cache [#######---] 41m" once you have sent a prompt. /warm-cache prints it as text.'
Write-Host '  2. After a real idle stretch (54 minutes on a 1 hour cache) one warm-up fires. Its usage shows cache_read_input_tokens'
Write-Host '     close to the prompt size and the transcript gains no entry.'
Write-Host 'These two checks need a live session; the mod tests cannot prove them. Report the result to the owner.'
Write-Host 'Warm-ups are unattended API calls on this account. Turn them off with cache_warming = false under pluginConfigs.'
