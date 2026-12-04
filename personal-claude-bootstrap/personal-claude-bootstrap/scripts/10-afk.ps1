# Step 10: the /afk skill and its guard hook (unattended work in auto mode, no pushes or publishes).
[CmdletBinding(SupportsShouldProcess = $true)]
param([string]$ClaudeHome, [switch]$InstallMissing)
. (Join-Path $PSScriptRoot 'lib\common.ps1')

$ClaudeHome = Resolve-ClaudeHome $ClaudeHome
$assets = Join-Path (Get-BundleRoot) 'assets'

Write-Step '/afk skill and away-guards hook'
$pyOk = Ensure-Tool 'python' 'Python.Python.3.13' $InstallMissing.IsPresent
if (-not $pyOk -and -not $WhatIfPreference) { throw 'python is required for this step.' }

$hook = Join-Path $ClaudeHome 'hooks\away-guards.py'
Copy-Asset (Join-Path $assets 'hooks\away-guards.py') $hook

# The hook is registered in the skill's own frontmatter, so it is active only after /afk runs.
$skill = Join-Path $ClaudeHome 'skills\afk\SKILL.md'
$text = (Get-Content -LiteralPath (Join-Path $assets 'afk\SKILL.md') -Raw).Replace('__AWAY_GUARDS__', ($hook -replace '\\', '/'))
if ((Test-Path -LiteralPath $skill) -and ((Get-Content -LiteralPath $skill -Raw) -eq $text)) { Write-Host ('  unchanged: ' + $skill) }
else {
    Backup-File $skill
    Write-TextFile $skill $text
    if (-not $WhatIfPreference) { Write-Ok ('wrote ' + $skill) }
}

if (-not $WhatIfPreference) {
    Write-Host '  self-test:'
    & python $hook --self-test
    if ($LASTEXITCODE -ne 0) { throw 'away-guards self-test failed' }
}
Write-Host 'Needs step 1 (session-end) and step 6 (command guards).'
Write-Host 'Verify: in a scratch repo, switch to auto mode (Shift+Tab), run /afk <small task>. It works on an afk/ branch'
Write-Host 'and a git push is reported as "AFK: deferred". Start a new session afterwards; the hook stays on in that one.'