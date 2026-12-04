# Step 2: ccstatusline (repo, branch, changes, cwd / model, context bar / 5-hour and weekly limits).
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [string]$ClaudeHome,
    [string]$ConfigRoot,                 # default: %USERPROFILE%\.config
    [string]$Version = '2.2.34',         # pinned; a floating @latest would run new code on every refresh
    [switch]$InstallMissing
)
. (Join-Path $PSScriptRoot 'lib\common.ps1')

$ClaudeHome = Resolve-ClaudeHome $ClaudeHome
if (-not $ConfigRoot) { $ConfigRoot = Join-Path $env:USERPROFILE '.config' }
$assets = Join-Path (Get-BundleRoot) 'assets\statusline'
$cfgDir = Join-Path $ConfigRoot 'ccstatusline'

Write-Step ('ccstatusline ' + $Version)
$nodeOk = Ensure-Tool 'node' 'OpenJS.NodeJS.LTS' $InstallMissing.IsPresent
$gitOk = Ensure-Tool 'git' 'Git.Git' $InstallMissing.IsPresent
if (-not ($nodeOk -and $gitOk) -and -not $WhatIfPreference) { throw 'node and git are required for this step.' }

# sl-extra.js draws the context bar and the 5-hour / weekly usage limits.
$extraDest = Join-Path $cfgDir 'sl-extra.js'
Copy-Asset (Join-Path $assets 'sl-extra.js') $extraDest

$cfg = Read-JsonFile (Join-Path $assets 'settings.json')
$command = 'node ' + ($extraDest -replace '\\', '/')
foreach ($line in $cfg.lines) {
    foreach ($widget in $line) {
        if ($widget.type -eq 'custom-command') { $widget.commandPath = $widget.commandPath.Replace('__SL_EXTRA__', $command) }
    }
}
Save-JsonFile (Join-Path $cfgDir 'settings.json') $cfg

$settingsPath = Join-Path $ClaudeHome 'settings.json'
$settings = Read-JsonFile $settingsPath
Set-Prop $settings 'statusLine' ([pscustomobject]@{ type = 'command'; command = ('npx -y ccstatusline@' + $Version); padding = 0 })
Save-JsonFile $settingsPath $settings

Write-Host 'Verify: restart Claude Code. Three rows: repo, branch, changes, cwd / model and context bar / 5h and weekly usage.'
Write-Host 'The limits row stays empty while Claude Code sends no rate-limit data (it does on a subscription, after the first reply).'
