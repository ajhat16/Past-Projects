# Step 11 (optional): extra skills. browser-bookmarks edits Brave, Chrome or Edge bookmarks with backups.
[CmdletBinding(SupportsShouldProcess = $true)]
param([string]$ClaudeHome)
. (Join-Path $PSScriptRoot 'lib\common.ps1')

$ClaudeHome = Resolve-ClaudeHome $ClaudeHome
Write-Step 'extra skills'
Copy-Tree (Join-Path (Get-BundleRoot) 'assets\extra-skills') (Join-Path $ClaudeHome 'skills')
Write-Host 'Verify: ask Claude Code "list my Chrome bookmark profiles". It runs bookmarks.py profiles.'