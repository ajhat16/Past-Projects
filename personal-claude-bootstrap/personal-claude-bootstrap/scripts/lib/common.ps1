# Shared helpers. Dot-source from each step script. Works on Windows PowerShell 5.1 and PowerShell 7.
# Every writer honors -WhatIf through $WhatIfPreference, which the calling script inherits.

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'

function Get-BundleRoot { Split-Path -Parent (Split-Path -Parent $PSScriptRoot) }

function Resolve-ClaudeHome([string]$Override) {
    if ($Override) { return $Override }
    return (Join-Path $env:USERPROFILE '.claude')
}

function Write-Step([string]$Message) { Write-Host ('[step] ' + $Message) -ForegroundColor Cyan }
function Write-Ok([string]$Message)   { Write-Host ('  ok: ' + $Message) -ForegroundColor Green }
function Write-Warn([string]$Message) { Write-Host ('  warn: ' + $Message) -ForegroundColor Yellow }
function Write-Plan([string]$Message) { Write-Host ('  WhatIf: ' + $Message) -ForegroundColor DarkGray }

# ---- files -------------------------------------------------------------------------------------

function Ensure-Dir([string]$Path) {
    if (Test-Path -LiteralPath $Path -PathType Container) { return }
    if ($WhatIfPreference) { Write-Plan ('create folder ' + $Path); return }
    New-Item -ItemType Directory -Force -Path $Path | Out-Null
}

function Write-TextFile([string]$Path, [string]$Text) {
    if ($WhatIfPreference) { Write-Plan ('write ' + $Path); return }
    Ensure-Dir (Split-Path -Parent $Path)
    [System.IO.File]::WriteAllText($Path, $Text, (New-Object System.Text.UTF8Encoding($false)))
}

function Backup-File([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return }
    $n = 1
    while (Test-Path -LiteralPath ($Path + '.bak-' + $n)) { $n++ }
    $dest = $Path + '.bak-' + $n
    if ($WhatIfPreference) { Write-Plan ('back up ' + $Path + ' -> ' + $dest); return }
    Copy-Item -LiteralPath $Path -Destination $dest
}

function Copy-Asset([string]$Source, [string]$Dest) {
    if (Test-Path -LiteralPath $Dest -PathType Leaf) {
        if ((Get-FileHash -LiteralPath $Source).Hash -eq (Get-FileHash -LiteralPath $Dest).Hash) {
            Write-Host ('  unchanged: ' + $Dest)
            return
        }
        Backup-File $Dest
    }
    if ($WhatIfPreference) { Write-Plan ('copy ' + $Source + ' -> ' + $Dest); return }
    Ensure-Dir (Split-Path -Parent $Dest)
    Copy-Item -LiteralPath $Source -Destination $Dest -Force
    Write-Ok ('wrote ' + $Dest)
}

function Copy-Tree([string]$SourceDir, [string]$DestDir, [string[]]$ExcludeNames = @()) {
    $SourceDir = $SourceDir.TrimEnd('\')
    foreach ($f in Get-ChildItem -LiteralPath $SourceDir -Recurse -File) {
        if ($f.FullName -match '__pycache__|\.pyc$|\.pytest_cache') { continue }
        if ($ExcludeNames -contains $f.Name) { continue }
        $rel = $f.FullName.Substring($SourceDir.Length).TrimStart('\')
        Copy-Asset $f.FullName (Join-Path $DestDir $rel)
    }
}

# ---- JSON (settings files) ---------------------------------------------------------------------

function Read-JsonFile([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return (New-Object psobject) }
    $raw = Get-Content -LiteralPath $Path -Raw
    if ([string]::IsNullOrWhiteSpace($raw)) { return (New-Object psobject) }
    $raw = $raw -replace '(?m)^\s*//.*$', ''   # whole-line comments only (Windows Terminal writes them)
    return ($raw | ConvertFrom-Json)
}

function Get-Prop($Obj, [string]$Name) {
    $p = $Obj.PSObject.Properties[$Name]
    if ($p) { return $p.Value }
    return $null
}

function Set-Prop($Obj, [string]$Name, $Value) {
    if ($Obj.PSObject.Properties[$Name]) { $Obj.$Name = $Value }
    else { Add-Member -InputObject $Obj -NotePropertyName $Name -NotePropertyValue $Value }
}

function Ensure-Object($Obj, [string]$Name) {
    $child = Get-Prop $Obj $Name
    if ($null -eq $child -or $child -isnot [System.Management.Automation.PSCustomObject]) {
        $child = New-Object psobject
        Set-Prop $Obj $Name $child
    }
    return $child
}

function Save-JsonFile([string]$Path, $Obj) {
    $text = (ConvertTo-Json -InputObject $Obj -Depth 30) + "`n"
    if (Test-Path -LiteralPath $Path -PathType Leaf) {
        $old = (ConvertTo-Json -InputObject (Read-JsonFile $Path) -Depth 30) + "`n"
        if ($old -eq $text) { Write-Host ('  unchanged: ' + $Path); $script:JsonChanged = $false; return }
        Backup-File $Path
    }
    Write-TextFile $Path $text
    if (-not $WhatIfPreference) { Write-Ok ('wrote ' + $Path) }
    $script:JsonChanged = $true
}

# Adds a command hook to settings.hooks.<Event> unless the same command is already registered.
function Add-HookEntry($Settings, [string]$Event, [string]$Matcher, [string]$Command, [int]$Timeout) {
    $hooks = Ensure-Object $Settings 'hooks'
    $current = Get-Prop $hooks $Event
    $entries = @()   # not assigned from an if-expression: that unrolls a one-element array into a bare object
    if ($null -ne $current) { $entries = @($current) }
    foreach ($entry in $entries) {
        $inner = Get-Prop $entry 'hooks'
        if ($null -eq $inner) { continue }
        foreach ($h in @($inner)) {
            if ((Get-Prop $h 'command') -eq $Command) { Write-Host ('  hook already present: ' + $Command); return }
        }
    }
    $newHook = [pscustomobject]@{ type = 'command'; command = $Command; timeout = $Timeout }
    $newEntry = [pscustomobject]@{ matcher = $Matcher; hooks = @($newHook) }
    $all = New-Object System.Collections.ArrayList
    foreach ($e in $entries) { [void]$all.Add($e) }
    [void]$all.Add($newEntry)
    Set-Prop $hooks $Event $all.ToArray()
}

# ---- tools -------------------------------------------------------------------------------------

function Update-SessionPath {
    $entries = foreach ($scope in 'Machine', 'User') { [Environment]::GetEnvironmentVariable('Path', $scope) -split ';' }
    $missing = $entries | ForEach-Object { [Environment]::ExpandEnvironmentVariables($_) } |
        Where-Object { $_ -and ($env:Path -split ';') -notcontains $_ } | Select-Object -Unique
    if ($missing) { $env:Path = $env:Path.TrimEnd(';') + ';' + ($missing -join ';') }
}

function Test-Tool([string]$Name) {
    $cmd = Get-Command $Name -ErrorAction SilentlyContinue
    if (-not $cmd) { return $false }
    if ($Name -eq 'python') {   # the Microsoft Store alias is a stub that exits non-zero
        try { $out = & python --version 2>&1; return ($LASTEXITCODE -eq 0 -and "$out" -match 'Python 3') } catch { return $false }
    }
    return $true
}

# Returns $true when the tool is usable afterwards. Installs through winget only when -InstallMissing was given.
function Ensure-Tool([string]$Tool, [string]$WingetId, [bool]$Install) {
    if (Test-Tool $Tool) { Write-Ok ($Tool + ' found'); return $true }
    if (-not $Install) {
        Write-Warn ($Tool + ' is missing. Re-run with -InstallMissing to run: winget install --id ' + $WingetId)
        return $false
    }
    if ($WhatIfPreference) { Write-Plan ('winget install --id ' + $WingetId); return $false }
    if (-not (Test-Tool 'winget')) { Write-Warn 'winget is not available; install the tool by hand'; return $false }
    & winget install --id $WingetId -e --silent --accept-package-agreements --accept-source-agreements | Out-Host
    Update-SessionPath
    if (Test-Tool $Tool) { Write-Ok ($Tool + ' installed'); return $true }
    Write-Warn ($Tool + ' still not found after install; open a new terminal and re-run this step')
    return $false
}

function Convert-ToPosixPath([string]$Path) {
    $p = $Path -replace '\\', '/'
    if ($p -match '^([A-Za-z]):(.*)$') { $p = '/' + $Matches[1].ToLower() + $Matches[2] }
    return $p
}
