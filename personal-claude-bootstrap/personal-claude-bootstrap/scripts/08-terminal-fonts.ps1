# Step 8: PowerShell 7, Windows Terminal default profile, Fira Code, and the font in VS Code and IntelliJ.
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [switch]$InstallMissing,
    [switch]$SkipPwsh, [switch]$SkipFont, [switch]$SkipTerminal, [switch]$SkipVSCode, [switch]$SkipIntelliJ, [switch]$SkipProfile,
    # Overrides, used by tests so nothing real is touched.
    [string]$FontDir, [switch]$SkipRegistry, [string]$WtSettingsPath, [string]$VSCodeSettingsPath,
    [string]$JetBrainsRoot, [string]$ProfilePath
)
. (Join-Path $PSScriptRoot 'lib\common.ps1')

$FiraVersion = '6.2'
$FiraUrl = 'https://github.com/tonsky/FiraCode/releases/download/' + $FiraVersion + '/Fira_Code_v' + $FiraVersion + '.zip'
$FiraSha256 = '0949915BA8EB24D89FD93D10A7FF623F42830D7C5FFC3ECBF960E4ECAD3E3E79'   # checked when this bundle was built
$PwshProfileGuid = '{574e775e-4f2a-5b96-ac1e-a2962a402336}'                       # Windows Terminal's id for PowerShell 7

# ---- 1. PowerShell 7 and Windows Terminal ------------------------------------------------------
if (-not $SkipPwsh) {
    Write-Step 'PowerShell 7'
    [void](Ensure-Tool 'pwsh' 'Microsoft.PowerShell' $InstallMissing.IsPresent)
    [void](Ensure-Tool 'wt' 'Microsoft.WindowsTerminal' $InstallMissing.IsPresent)
}

# ---- 2. Fira Code ------------------------------------------------------------------------------
if (-not $SkipFont) {
    Write-Step ('Fira Code ' + $FiraVersion)
    $regKey = 'HKCU:\Software\Microsoft\Windows NT\CurrentVersion\Fonts'
    if (-not $FontDir) { $FontDir = Join-Path $env:LOCALAPPDATA 'Microsoft\Windows\Fonts' }
    $have = $false
    if (-not $SkipRegistry -and (Test-Path $regKey)) {
        $have = [bool]((Get-ItemProperty $regKey).PSObject.Properties.Name | Where-Object { $_ -like 'Fira Code*' })
    }
    if ($have) { Write-Ok 'Fira Code already installed' }
    elseif ($WhatIfPreference) { Write-Plan ('download ' + $FiraUrl + ', check its SHA-256, install per-user into ' + $FontDir) }
    else {
        $tmp = Join-Path ([System.IO.Path]::GetTempPath()) ('firacode-' + [guid]::NewGuid().ToString('N'))
        New-Item -ItemType Directory -Path $tmp | Out-Null
        try {
            $zip = Join-Path $tmp 'firacode.zip'
            Invoke-WebRequest -Uri $FiraUrl -OutFile $zip -UseBasicParsing
            $hash = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash
            if ($hash -ne $FiraSha256) { throw ('Fira Code zip hash mismatch: ' + $hash) }
            Expand-Archive -LiteralPath $zip -DestinationPath (Join-Path $tmp 'x')
            Ensure-Dir $FontDir
            foreach ($f in Get-ChildItem -LiteralPath (Join-Path $tmp 'x\ttf') -Filter '*.ttf') {
                $dest = Join-Path $FontDir $f.Name
                Copy-Item -LiteralPath $f.FullName -Destination $dest -Force
                if (-not $SkipRegistry) {
                    $name = 'Fira Code ' + ($f.BaseName -replace '^FiraCode-', '') + ' (TrueType)'
                    New-ItemProperty -Path $regKey -Name $name -Value $dest -PropertyType String -Force | Out-Null
                }
            }
            Write-Ok ('installed Fira Code to ' + $FontDir)
        }
        finally { Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue }
    }
}

# ---- 3. Windows Terminal: default profile and font ---------------------------------------------
if (-not $SkipTerminal) {
    Write-Step 'Windows Terminal'
    $paths = @()
    if ($WtSettingsPath) { $paths += $WtSettingsPath }
    else {
        $paths += (Join-Path $env:LOCALAPPDATA 'Packages\Microsoft.WindowsTerminal_8wekyb3d8bbwe\LocalState\settings.json')
        $paths += (Join-Path $env:LOCALAPPDATA 'Packages\Microsoft.WindowsTerminalPreview_8wekyb3d8bbwe\LocalState\settings.json')
        $paths += (Join-Path $env:LOCALAPPDATA 'Microsoft\Windows Terminal\settings.json')
    }
    $found = @($paths | Where-Object { Test-Path -LiteralPath $_ })
    if ($found.Count -eq 0) { Write-Warn 'No Windows Terminal settings.json yet. Open Windows Terminal once, then re-run this step.' }
    foreach ($p in $found) {
        try {
            $s = Read-JsonFile $p
            if ((Get-Prop $s 'profiles') -is [array]) { Write-Warn ('old-style profiles array in ' + $p + '; edit it by hand'); continue }
            Set-Prop $s 'defaultProfile' $PwshProfileGuid
            $defaults = Ensure-Object (Ensure-Object $s 'profiles') 'defaults'
            $font = Ensure-Object $defaults 'font'
            Set-Prop $font 'face' 'Fira Code'
            if ($null -eq (Get-Prop $font 'size')) { Set-Prop $font 'size' 11 }
            Save-JsonFile $p $s
            if ($script:JsonChanged) { Write-Host '  note: comments in settings.json are not preserved; a .bak copy was kept.' }
        }
        catch { Write-Warn ('could not edit ' + $p + ' (' + $_.Exception.Message + '). Set the default profile and font in its UI.') }
    }
}

# ---- 4. VS Code: edit the text so comments and trailing commas survive -------------------------
function Set-JsoncKey([string]$Text, [string]$Key, [string]$Literal) {
    $pattern = '("' + [regex]::Escape($Key) + '"\s*:\s*)(true|false|null|"[^"]*"|-?\d+(\.\d+)?)'
    $re = New-Object System.Text.RegularExpressions.Regex($pattern)
    if ($re.IsMatch($Text)) { return $re.Replace($Text, ('${1}' + $Literal), 1) }
    if ($Text -match '^\s*\{\s*\}\s*$') { return ("{`n    `"" + $Key + "`": " + $Literal + "`n}`n") }
    $i = $Text.IndexOf('{')
    if ($i -lt 0) { return ("{`n    `"" + $Key + "`": " + $Literal + "`n}`n") }
    return $Text.Insert($i + 1, ("`n    `"" + $Key + "`": " + $Literal + ','))
}

if (-not $SkipVSCode) {
    Write-Step 'VS Code font'
    if (-not $VSCodeSettingsPath) { $VSCodeSettingsPath = Join-Path $env:APPDATA 'Code\User\settings.json' }
    $text = if (Test-Path -LiteralPath $VSCodeSettingsPath) { Get-Content -LiteralPath $VSCodeSettingsPath -Raw } else { '{}' }
    if ([string]::IsNullOrWhiteSpace($text)) { $text = '{}' }
    $new = Set-JsoncKey $text 'editor.fontFamily' '"''Fira Code'', Consolas, ''Courier New'', monospace"'
    $new = Set-JsoncKey $new 'editor.fontLigatures' 'true'
    if ($new -eq $text) { Write-Host ('  unchanged: ' + $VSCodeSettingsPath) }
    else {
        Backup-File $VSCodeSettingsPath
        Write-TextFile $VSCodeSettingsPath $new
        if (-not $WhatIfPreference) { Write-Ok ('wrote ' + $VSCodeSettingsPath) }
    }
}

# ---- 5. IntelliJ: editor-font.xml in each installed IDE config folder --------------------------
function Set-XmlOption($Component, [string]$Name, [string]$Value) {
    $node = $Component.SelectSingleNode("option[@name='" + $Name + "']")
    if (-not $node) {
        $node = $Component.OwnerDocument.CreateElement('option')
        $node.SetAttribute('name', $Name)
        [void]$Component.AppendChild($node)
    }
    $node.SetAttribute('value', $Value)
}

if (-not $SkipIntelliJ) {
    Write-Step 'IntelliJ font'
    $override = [bool]$JetBrainsRoot
    if (-not $JetBrainsRoot) { $JetBrainsRoot = Join-Path $env:APPDATA 'JetBrains' }
    if (-not $override -and (Get-Process -Name 'idea64' -ErrorAction SilentlyContinue)) {
        Write-Warn 'IntelliJ is running. Close it, then re-run this step with -SkipPwsh -SkipFont -SkipTerminal -SkipVSCode.'
    }
    else {
        $dirs = @(Get-ChildItem -LiteralPath $JetBrainsRoot -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^(IntelliJIdea|IdeaIC)\d' })
        if ($dirs.Count -eq 0) { Write-Warn 'No IntelliJ config folder yet. Start IntelliJ once, close it, then re-run this step.' }
        foreach ($d in $dirs) {
            $file = Join-Path $d.FullName 'options\editor-font.xml'
            if (Test-Path -LiteralPath $file) {
                $xml = New-Object System.Xml.XmlDocument
                $xml.Load($file)
                $comp = $xml.SelectSingleNode("//component[@name='DefaultFont']")
                if (-not $comp) {
                    $comp = $xml.CreateElement('component')
                    $comp.SetAttribute('name', 'DefaultFont')
                    [void]$xml.DocumentElement.AppendChild($comp)
                }
                $before = $xml.OuterXml
                Set-XmlOption $comp 'FONT_FAMILY' 'Fira Code'
                Set-XmlOption $comp 'USE_LIGATURES' 'true'
                if ($xml.OuterXml -eq $before) { Write-Host ('  unchanged: ' + $file); continue }
                Backup-File $file
                if ($WhatIfPreference) { Write-Plan ('update ' + $file) }
                else {
                    $ws = New-Object System.Xml.XmlWriterSettings
                    $ws.Indent = $true; $ws.IndentChars = '  '; $ws.OmitXmlDeclaration = $true
                    $ws.Encoding = New-Object System.Text.UTF8Encoding($false)
                    $w = [System.Xml.XmlWriter]::Create($file, $ws)
                    try { $xml.Save($w) } finally { $w.Close() }
                    Write-Ok ('updated ' + $file)
                }
            }
            else {
                $body = "<application>`n  <component name=`"DefaultFont`">`n    <option name=`"VERSION`" value=`"1`" />`n" +
                        "    <option name=`"FONT_FAMILY`" value=`"Fira Code`" />`n    <option name=`"USE_LIGATURES`" value=`"true`" />`n" +
                        "  </component>`n</application>`n"
                Write-TextFile $file $body
                if (-not $WhatIfPreference) { Write-Ok ('created ' + $file) }
            }
        }
    }
}

# ---- 6. PowerShell 7 profile: PATH refresh -----------------------------------------------------
if (-not $SkipProfile) {
    Write-Step 'PowerShell 7 profile'
    if (-not $ProfilePath -and (Test-Tool 'pwsh')) { $ProfilePath = (& pwsh -NoProfile -Command '$PROFILE.CurrentUserCurrentHost' | Select-Object -First 1) }
    if (-not $ProfilePath) { Write-Warn 'pwsh not found; re-run after installing PowerShell 7' }
    else {
        $marker = '# >>> personal-claude-bootstrap: PATH refresh >>>'
        $existing = if (Test-Path -LiteralPath $ProfilePath) { Get-Content -LiteralPath $ProfilePath -Raw } else { '' }
        if ($existing -and $existing.Contains($marker)) { Write-Host ('  unchanged: ' + $ProfilePath) }
        else {
            $snippet = @'
# >>> personal-claude-bootstrap: PATH refresh >>>
# A terminal inherits its parent's PATH, which can predate a later install.
# Add any Machine or User PATH entry from the registry that this session lacks.
$regPathEntries = foreach ($scope in 'Machine', 'User') { [Environment]::GetEnvironmentVariable('Path', $scope) -split ';' }
$missingPathEntries = $regPathEntries |
    ForEach-Object { [Environment]::ExpandEnvironmentVariables($_) } |
    Where-Object { $_ -and $_ -ne '\' -and ($env:Path -split ';') -notcontains $_ } |
    Select-Object -Unique
if ($missingPathEntries) { $env:Path = $env:Path.TrimEnd(';') + ';' + ($missingPathEntries -join ';') }
Remove-Variable regPathEntries, missingPathEntries
# <<< personal-claude-bootstrap <<<
'@
            Backup-File $ProfilePath
            Write-TextFile $ProfilePath ($existing + $(if ($existing -and -not $existing.EndsWith("`n")) { "`n" } else { '' }) + $snippet + "`n")
            if (-not $WhatIfPreference) { Write-Ok ('updated ' + $ProfilePath) }
        }
    }
}

Write-Host ''
Write-Host 'Verify: open a new Windows Terminal window. It starts PowerShell 7 in Fira Code.'
Write-Host 'Open a file in VS Code and in IntelliJ and check that ligatures show (try ->, =>, !=).'
Write-Host 'Unverified: whether the IntelliJ terminal follows the editor font. Check Settings > Editor > Font if it does not.'
