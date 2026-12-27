#requires -Version 5.1
<#
One-click PBR material importer for MaterialGen.

Double-click ImportMaterial.bat, or drag a folder of exported PBR maps onto it.
It finds the maps, asks for a material name, then runs the normal MaterialGen
pipeline: packs ORM, imports textures, creates <generated_path>/<Folder>/<Name>
(parent M_Master_PBR, object-local tiling). Textures go in the same <Folder> as the material.
Paths and name prefixes come from materialgen_config.json next to this script.

Optional arguments for command-line use:
  -Folder "D:\path\to\maps"   -Name M_MyMaterial   -AssetFolder MyFolder   -Force
  -Destination /Game/Sequence/Mats/Generated   -Config my_config.json   -NoPause
#>
param(
    [Parameter(Position = 0)]
    [string]$Folder = "",
    [string]$Name = "",
    [string]$AssetFolder = "",
    [switch]$Force,
    [string]$Destination = "",
    [string]$Config = "",
    [switch]$NoPause
)

$ErrorActionPreference = "Stop"
$toolDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$generator = Join-Path $toolDir "generate_material.py"

# Find the Unreal project folder by walking up from the tool folder.
$projectRoot = $null
$cursor = $toolDir
while (-not [string]::IsNullOrWhiteSpace($cursor)) {
    $uproject = Get-ChildItem -LiteralPath $cursor -Filter "*.uproject" -File -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($null -ne $uproject) { $projectRoot = $cursor; break }
    $parent = Split-Path -Parent $cursor
    if ($parent -eq $cursor) { break }
    $cursor = $parent
}
if ([string]::IsNullOrWhiteSpace($projectRoot)) {
    $projectRoot = (Resolve-Path (Join-Path $toolDir "..\..")).Path
}

# Load materialgen_config.json (or -Config / $env:MATERIALGEN_CONFIG), falling back to defaults.
$cfgPath = $Config
if ([string]::IsNullOrWhiteSpace($cfgPath)) { $cfgPath = $env:MATERIALGEN_CONFIG }
if ([string]::IsNullOrWhiteSpace($cfgPath)) { $cfgPath = Join-Path $toolDir "materialgen_config.json" }
$cfg = @{
    generated_path   = "/Game/Sequence/Mats/Generated"
    material_prefix  = "M_"
    instance_prefix  = "MI_"
    working_folder   = "Saved/MaterialGen"
}
if (Test-Path -LiteralPath $cfgPath -PathType Leaf) {
    try {
        $json = Get-Content -Raw -LiteralPath $cfgPath | ConvertFrom-Json
        foreach ($key in @("generated_path", "material_prefix", "instance_prefix", "working_folder")) {
            if ($null -ne $json.PSObject.Properties[$key]) { $cfg[$key] = [string]$json.$key }
        }
    } catch {
        Write-Host "ERROR: could not read config file $cfgPath : $($_.Exception.Message)" -ForegroundColor Red
        if (-not $NoPause) { Read-Host "Press Enter to close" | Out-Null }
        exit 1
    }
}
$materialPrefix = $cfg.material_prefix
$instancePrefix = $cfg.instance_prefix
if ([string]::IsNullOrWhiteSpace($Destination)) { $Destination = $cfg.generated_path }
$savedDir = Join-Path $projectRoot ($cfg.working_folder -replace '/', '\')
$lastFolderFile = Join-Path $savedDir "one_click_last_folder.txt"

function Convert-ToMaterialName([string]$Raw) {
    if ([string]::IsNullOrWhiteSpace($Raw)) { return "" }
    $clean = $Raw.Trim()
    $clean = $clean -replace '[^A-Za-z0-9_]', '_'
    $clean = $clean -replace '_+', '_'
    $clean = $clean.Trim('_')
    if (-not [string]::IsNullOrEmpty($materialPrefix) -and -not $clean.StartsWith($materialPrefix)) {
        $clean = "$materialPrefix$clean"
    }
    return $clean
}

function Get-DefaultAssetFolder([string]$MaterialName) {
    if ([string]::IsNullOrWhiteSpace($MaterialName)) { return "" }
    $prefixes = @()
    foreach ($p in @($instancePrefix, $materialPrefix)) {
        if (-not [string]::IsNullOrEmpty($p) -and ($prefixes -notcontains $p)) { $prefixes += $p }
    }
    foreach ($prefix in $prefixes) {
        if ($MaterialName.StartsWith($prefix) -and $MaterialName.Length -gt $prefix.Length) {
            return $MaterialName.Substring($prefix.Length)
        }
    }
    return $MaterialName
}

function Convert-ToFolderName([string]$Raw) {
    if ([string]::IsNullOrWhiteSpace($Raw)) { return "" }
    $clean = $Raw.Trim() -replace '[^A-Za-z0-9_]', '_'
    $clean = $clean -replace '_+', '_'
    return $clean.Trim('_')
}

function Get-DefaultMaterialName([string]$MapFolder) {
    $base = Split-Path -Leaf $MapFolder
    $base = $base -replace '(?i)[-_\s]*maps?$', ''
    $parts = $base -split '[^A-Za-z0-9]+' | Where-Object { $_ -ne "" }
    $pascal = ($parts | ForEach-Object {
        if ($_.Length -gt 0) { $_.Substring(0, 1).ToUpper() + $_.Substring(1) } else { "" }
    }) -join ''
    if ([string]::IsNullOrWhiteSpace($pascal)) { $pascal = "Material" }
    return Convert-ToMaterialName $pascal
}

function Test-HasMaps([string]$MapFolder) {
    $exts = @('.png', '.jpg', '.jpeg', '.tga', '.bmp', '.tif', '.tiff')
    $found = Get-ChildItem -LiteralPath $MapFolder -File -ErrorAction SilentlyContinue |
        Where-Object { $exts -contains $_.Extension.ToLowerInvariant() }
    return ($null -ne $found -and @($found).Count -gt 0)
}

function Select-MapFolder([string]$StartAt) {
    Add-Type -AssemblyName System.Windows.Forms | Out-Null
    $dialog = New-Object System.Windows.Forms.FolderBrowserDialog
    $dialog.Description = "Choose the folder containing your PBR maps (albedo/basecolor, normal, roughness, metallic, height, AO or ORM)"
    $dialog.ShowNewFolderButton = $false
    if (-not [string]::IsNullOrWhiteSpace($StartAt) -and (Test-Path -LiteralPath $StartAt)) {
        $dialog.SelectedPath = $StartAt
    }
    $result = $dialog.ShowDialog()
    if ($result -ne [System.Windows.Forms.DialogResult]::OK) { return "" }
    return $dialog.SelectedPath
}

Write-Host ""
Write-Host "============================================================" -ForegroundColor DarkYellow
Write-Host "  MaterialGen one-click PBR material importer" -ForegroundColor Yellow
Write-Host "============================================================" -ForegroundColor DarkYellow
Write-Host ""

# Resolve the map folder: drag-and-drop / argument, or folder picker.
if (-not [string]::IsNullOrWhiteSpace($Folder)) {
    $Folder = $Folder.Trim('"')
    if (Test-Path -LiteralPath $Folder -PathType Leaf) { $Folder = Split-Path -Parent $Folder }
    if (-not (Test-Path -LiteralPath $Folder -PathType Container)) {
        Write-Host "ERROR: folder not found: $Folder" -ForegroundColor Red
        if (-not $NoPause) { Read-Host "Press Enter to close" | Out-Null }
        exit 1
    }
} else {
    $startAt = $projectRoot
    if (Test-Path -LiteralPath $lastFolderFile) {
        $saved = (Get-Content -LiteralPath $lastFolderFile -ErrorAction SilentlyContinue | Select-Object -First 1)
        if (-not [string]::IsNullOrWhiteSpace($saved) -and (Test-Path -LiteralPath $saved)) { $startAt = $saved }
    }
    $Folder = Select-MapFolder $startAt
    if ([string]::IsNullOrWhiteSpace($Folder)) {
        Write-Host "Cancelled."
        if (-not $NoPause) { Read-Host "Press Enter to close" | Out-Null }
        exit 0
    }
}
$Folder = (Resolve-Path -LiteralPath $Folder).Path
if (-not (Test-HasMaps $Folder)) {
    Write-Host "ERROR: no image maps found in $Folder" -ForegroundColor Red
    if (-not $NoPause) { Read-Host "Press Enter to close" | Out-Null }
    exit 1
}
Write-Host "Map folder : $Folder"

# Ask for the Unreal material asset name.
$defaultName = Get-DefaultMaterialName $Folder
if ([string]::IsNullOrWhiteSpace($Name)) {
    $entered = Read-Host "Material name [$defaultName]"
    if ([string]::IsNullOrWhiteSpace($entered)) { $Name = $defaultName } else { $Name = $entered }
}
$Name = Convert-ToMaterialName $Name
if ([string]::IsNullOrWhiteSpace($Name) -or $Name -eq $materialPrefix) {
    Write-Host "ERROR: invalid material name." -ForegroundColor Red
    if (-not $NoPause) { Read-Host "Press Enter to close" | Out-Null }
    exit 1
}
Write-Host "Asset name : $Name"
if ([string]::IsNullOrWhiteSpace($AssetFolder)) {
    $AssetFolder = Get-DefaultAssetFolder $Name
} else {
    $AssetFolder = Convert-ToFolderName $AssetFolder
}
if ([string]::IsNullOrWhiteSpace($AssetFolder)) {
    Write-Host "ERROR: could not derive a subfolder name; pass -AssetFolder." -ForegroundColor Red
    if (-not $NoPause) { Read-Host "Press Enter to close" | Out-Null }
    exit 1
}
Write-Host "Destination: $Destination/$AssetFolder  (material + maps in this folder)"

# Check for an existing asset and ask before overwriting it.
$destRel = $Destination
if ($destRel.StartsWith("/Game/")) { $destRel = $destRel.Substring(6) }
$destRel = $destRel.Trim('/') -replace '/', '\'
$assetFile = Join-Path $projectRoot ("Content\" + $destRel + "\" + $AssetFolder + "\" + $Name + ".uasset")
if ((Test-Path -LiteralPath $assetFile) -and -not $Force) {
    $answer = Read-Host "Asset already exists. Overwrite? [y/N]"
    if ($answer -match '^(?i)y(es)?$') { $Force = $true }
    else {
        Write-Host "Stopped; existing material was not changed."
        if (-not $NoPause) { Read-Host "Press Enter to close" | Out-Null }
        exit 0
    }
}

# Find Python.
$python = $null
$pyCmd = Get-Command python -ErrorAction SilentlyContinue
if ($null -ne $pyCmd) { $python = $pyCmd.Source }
if ($null -eq $python) {
    $pyCmd = Get-Command py -ErrorAction SilentlyContinue
    if ($null -ne $pyCmd) { $python = $pyCmd.Source }
}
if ($null -eq $python) {
    Write-Host "ERROR: Python 3 was not found on PATH." -ForegroundColor Red
    if (-not $NoPause) { Read-Host "Press Enter to close" | Out-Null }
    exit 1
}
if (-not (Test-Path -LiteralPath $generator)) {
    Write-Host "ERROR: generator not found: $generator" -ForegroundColor Red
    if (-not $NoPause) { Read-Host "Press Enter to close" | Out-Null }
    exit 1
}

# Remember this folder for next time.
New-Item -ItemType Directory -Force -Path $savedDir | Out-Null
Set-Content -LiteralPath $lastFolderFile -Value $Folder -Encoding ASCII

# Run the normal MaterialGen pipeline.
$argsList = @(
    $generator,
    "--type", "pbr",
    "--name", $Name,
    "--textures_dir", $Folder,
    "--destination", $Destination,
    "--asset_folder", $AssetFolder
)
if ($Force) { $argsList += "--force" }
if (-not [string]::IsNullOrWhiteSpace($Config)) { $argsList += @("--config", $Config) }

Write-Host ""
Write-Host "Running MaterialGen (import textures, pack ORM, create material instance)..." -ForegroundColor Cyan
Push-Location $projectRoot
try {
    & $python @argsList
    $code = $LASTEXITCODE
} finally {
    Pop-Location
}
Write-Host ""
if ($code -eq 0) {
    Write-Host "SUCCESS: $Destination/$AssetFolder/$Name is imported and saved." -ForegroundColor Green
    Write-Host "If Unreal Editor is open, refresh the Content Browser to see it."
} else {
    Write-Host "FAILED (exit code $code). See the messages above and $($cfg.working_folder)\${Name}_ue.log." -ForegroundColor Red
}
if (-not $NoPause) { Read-Host "Press Enter to close" | Out-Null }
exit $code
