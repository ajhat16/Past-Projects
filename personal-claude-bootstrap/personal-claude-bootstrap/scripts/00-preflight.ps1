# Step 0: report what is installed. Changes nothing.
[CmdletBinding()]
param()
. (Join-Path $PSScriptRoot 'lib\common.ps1')

Write-Step 'preflight'
$os = [System.Environment]::OSVersion.Version
Write-Host ('  Windows build: ' + $os + '   PowerShell: ' + $PSVersionTable.PSVersion)
if ($env:OS -ne 'Windows_NT') { Write-Warn 'These scripts target Windows. Stop and tell the user.' }

$rows = @(
    @{ Tool = 'claude';  Needed = 'everything';                 Id = '(already installed, you are running it)' },
    @{ Tool = 'git';     Needed = 'statusline, guards, vault';  Id = 'Git.Git' },
    @{ Tool = 'node';    Needed = 'statusline (npx)';           Id = 'OpenJS.NodeJS.LTS' },
    @{ Tool = 'python';  Needed = 'guards, vault-mcp, hooks';   Id = 'Python.Python.3.13' },
    @{ Tool = 'pwsh';    Needed = 'step 8 (PowerShell 7)';      Id = 'Microsoft.PowerShell' },
    @{ Tool = 'winget';  Needed = 'installing the above';       Id = '(ships with Windows)' },
    @{ Tool = 'wt';      Needed = 'step 8 (Windows Terminal)';  Id = 'Microsoft.WindowsTerminal' },
    @{ Tool = 'code';    Needed = 'step 8 (VS Code font)';      Id = 'Microsoft.VisualStudioCode' }
)
foreach ($r in $rows) {
    $found = Test-Tool $r.Tool
    $ver = ''
    if ($found -and $r.Tool -in 'claude', 'git', 'node', 'python') { try { $ver = (& $r.Tool --version 2>&1 | Select-Object -First 1) } catch { } }
    '{0,-8} {1,-8} {2,-34} {3}  {4}' -f $r.Tool, $(if ($found) { 'found' } else { 'MISSING' }), $r.Needed, $r.Id, $ver
}
Write-Host ''
Write-Host 'Missing tools are installed by the step that needs them when you pass -InstallMissing.'
