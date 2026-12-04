# Step 1: session-end and plan skills. No dependencies.
[CmdletBinding(SupportsShouldProcess = $true)]
param([string]$ClaudeHome)
. (Join-Path $PSScriptRoot 'lib\common.ps1')

$ClaudeHome = Resolve-ClaudeHome $ClaudeHome
$assets = Join-Path (Get-BundleRoot) 'assets'

Write-Step 'session-end and plan skills'
Copy-Tree (Join-Path $assets 'skills') (Join-Path $ClaudeHome 'skills')
Ensure-Dir (Join-Path $ClaudeHome 'plans')
Ensure-Dir (Join-Path $ClaudeHome 'session-logs')
Write-Host 'Verify: in a scratch folder run /session-end. A log file appears and a resume block prints.'
