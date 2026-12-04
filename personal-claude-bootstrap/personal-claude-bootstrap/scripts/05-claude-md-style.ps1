# Step 5: global CLAUDE.md, the analytical output style and a Ctrl+Enter newline binding.
[CmdletBinding(SupportsShouldProcess = $true)]
param([string]$ClaudeHome)
. (Join-Path $PSScriptRoot 'lib\common.ps1')

$ClaudeHome = Resolve-ClaudeHome $ClaudeHome
$assets = Join-Path (Get-BundleRoot) 'assets'

Write-Step 'global CLAUDE.md'
$claudeMd = Join-Path $ClaudeHome 'CLAUDE.md'
if (Test-Path -LiteralPath $claudeMd) {
    # Never overwrite an existing CLAUDE.md: leave the new one beside it to merge by hand.
    Copy-Asset (Join-Path $assets 'claude\CLAUDE.md') (Join-Path $ClaudeHome 'CLAUDE.generic.md')
    Write-Warn 'CLAUDE.md already exists and was kept. The generic version is CLAUDE.generic.md; merge it by hand.'
} else {
    Copy-Asset (Join-Path $assets 'claude\CLAUDE.md') $claudeMd
}

Write-Step 'output style: analytical'
Copy-Asset (Join-Path $assets 'output-styles\analytical.md') (Join-Path $ClaudeHome 'output-styles\analytical.md')
$settingsPath = Join-Path $ClaudeHome 'settings.json'
$settings = Read-JsonFile $settingsPath
Set-Prop $settings 'outputStyle' 'analytical'
Save-JsonFile $settingsPath $settings

Write-Step 'keybinding: Ctrl+Enter inserts a newline'
$kb = Join-Path $ClaudeHome 'keybindings.json'
if (Test-Path -LiteralPath $kb) { Write-Warn ('kept existing ' + $kb + '; add the Ctrl+Enter binding from assets\claude\keybindings.json by hand') }
else { Copy-Asset (Join-Path $assets 'claude\keybindings.json') $kb }

Write-Host 'Verify: start a new session. Replies are terse and diagnosis-first. Ctrl+Enter starts a new line.'
