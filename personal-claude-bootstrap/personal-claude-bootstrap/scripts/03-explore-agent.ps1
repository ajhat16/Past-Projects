# Step 3: Explore agent pinned to the Haiku model (read-only searches cost less).
[CmdletBinding(SupportsShouldProcess = $true)]
param([string]$ClaudeHome)
. (Join-Path $PSScriptRoot 'lib\common.ps1')

$ClaudeHome = Resolve-ClaudeHome $ClaudeHome
Write-Step 'Explore agent on Haiku'
Copy-Asset (Join-Path (Get-BundleRoot) 'assets\agents\explore.md') (Join-Path $ClaudeHome 'agents\explore.md')
Write-Host 'Verify: run /agents. Explore is listed with model haiku.'
