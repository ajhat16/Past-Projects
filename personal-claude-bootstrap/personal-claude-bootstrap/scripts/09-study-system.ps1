# Step 9: the study system (flashcard-creator skill, card list, reference material).
# Open Claude Code inside the destination folder to use the project-level skill.
[CmdletBinding(SupportsShouldProcess = $true)]
param([string]$Destination)
. (Join-Path $PSScriptRoot 'lib\common.ps1')

if (-not $Destination) { $Destination = Join-Path (Join-Path $env:USERPROFILE 'Documents') 'study-system' }
$src = Join-Path (Get-BundleRoot) 'assets\study-system'
# Your own data is never overwritten: these two files are copied only when they do not exist yet.
$userData = @('existing_cards.txt', 'flashcards_output.txt')

Write-Step ('study system -> ' + $Destination)
Copy-Tree $src $Destination $userData
foreach ($name in $userData) {
    $target = Join-Path $Destination $name
    if (Test-Path -LiteralPath $target) { Write-Host ('  kept existing: ' + $target) }
    elseif (Test-Path -LiteralPath (Join-Path $src $name)) { Copy-Asset (Join-Path $src $name) $target }
    else { Write-TextFile $target ''; if (-not $WhatIfPreference) { Write-Ok ('created empty ' + $target) } }
}
Write-Host 'Verify: cd into the folder, start Claude Code, and ask it to create flashcards from a short concept list.'
