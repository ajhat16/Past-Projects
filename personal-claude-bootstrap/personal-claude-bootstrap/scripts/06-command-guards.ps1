# Step 6: block recursive force deletes and commits on protected branches.
[CmdletBinding(SupportsShouldProcess = $true)]
param([string]$ClaudeHome, [switch]$InstallMissing)
. (Join-Path $PSScriptRoot 'lib\common.ps1')

$ClaudeHome = Resolve-ClaudeHome $ClaudeHome
Write-Step 'command guards'
$pyOk = Ensure-Tool 'python' 'Python.Python.3.13' $InstallMissing.IsPresent
$gitOk = Ensure-Tool 'git' 'Git.Git' $InstallMissing.IsPresent
if (-not ($pyOk -and $gitOk) -and -not $WhatIfPreference) { throw 'python and git are required for this step.' }

$hook = Join-Path $ClaudeHome 'hooks\command-guards.py'
Copy-Asset (Join-Path (Get-BundleRoot) 'assets\hooks\command-guards.py') $hook

$settingsPath = Join-Path $ClaudeHome 'settings.json'
$settings = Read-JsonFile $settingsPath
$command = 'python "' + ($hook -replace '\\', '/') + '"'
Add-HookEntry $settings 'PreToolUse' 'Bash|PowerShell' $command 5
Save-JsonFile $settingsPath $settings

if (-not $WhatIfPreference) {
    Write-Host '  self-test:'
    & python $hook --self-test
    if ($LASTEXITCODE -ne 0) { throw 'command-guards self-test failed' }
}
Write-Host 'Verify: in a scratch repo on main, a git commit is blocked; on a feature branch it is allowed.'
