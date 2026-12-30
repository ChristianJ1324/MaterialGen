#requires -Version 5.1
<#
One-click PBR material importer for Unreal (legacy Unreal-only entry point).

Double-click ImportMaterial.bat, or drag one or more folders or ambientCG,
Poly Haven and FreePBR ZIPs onto it. ZIPs are extracted to a temporary folder,
map names are discovered, and the normal Universal Material Importer pipeline packs ORM,
imports textures, and creates <generated_path>/<Folder>/<Name>. DirectX
normals are selected for Unreal. For the graphical multi-engine importer use
UniversalMaterialImporter.bat instead.

Optional arguments for command-line use:
  -Folder "D:\path\to\maps", "D:\path\to\Pack.zip"  -Force
  -Name M_MyMaterial -AssetFolder MyFolder (single import only)
  -Destination /Game/Sequence/Mats/Generated -Config my_config.json
  -NoPause -DryRun
#>
param(
    [Parameter(Position = 0, ValueFromRemainingArguments = $true)]
    [string[]]$Folder = @(),
    [string]$Name = "",
    [string]$AssetFolder = "",
    [switch]$Force,
    [string]$Destination = "",
    [string]$Config = "",
    [switch]$NoPause,
    [switch]$DryRun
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

# Load universal_material_importer_config.json (or -Config / $env:UNIVERSAL_MATERIAL_IMPORTER_CONFIG), falling back to defaults.
$cfgPath = $Config
if ([string]::IsNullOrWhiteSpace($cfgPath)) { $cfgPath = $env:UNIVERSAL_MATERIAL_IMPORTER_CONFIG }
if ([string]::IsNullOrWhiteSpace($cfgPath)) { $cfgPath = Join-Path $toolDir "universal_material_importer_config.json" }
$cfg = @{
    generated_path   = "/Game/Sequence/Mats/Generated"
    material_prefix  = "M_"
    instance_prefix  = "MI_"
    working_folder   = "Saved/UniversalMaterialImporter"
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

function Get-DefaultMaterialName([string]$MapSource) {
    $base = Split-Path -Leaf $MapSource
    if ([System.IO.Path]::GetExtension($base) -ieq '.zip') {
        $base = [System.IO.Path]::GetFileNameWithoutExtension($base)
    }
    $base = $base -replace '(?i)[-_\s]*maps?$', ''
    $base = $base -replace '(?i)[-_\s]+\d+k(?:[-_\s]+(?:png|jpe?g|tga|tiff?|bmp))?$', ''
    $base = $base -replace '(?i)[-_\s]+(?:png|jpe?g|tga|tiff?|bmp)$', ''
    $parts = $base -split '[^A-Za-z0-9]+' | Where-Object { $_ -ne "" }
    $pascal = ($parts | ForEach-Object {
        if ($_.Length -gt 0) { $_.Substring(0, 1).ToUpper() + $_.Substring(1) } else { "" }
    }) -join ''
    if ([string]::IsNullOrWhiteSpace($pascal)) { $pascal = "MyMaterial" }
    return Convert-ToMaterialName $pascal
}

function Get-MapFolderScore([string]$MapFolder) {
    $exts = @('.png', '.jpg', '.jpeg', '.tga', '.bmp', '.tif', '.tiff', '.psd')
    $images = @(Get-ChildItem -LiteralPath $MapFolder -File -ErrorAction SilentlyContinue |
        Where-Object { $exts -contains $_.Extension.ToLowerInvariant() })
    if ($images.Count -eq 0) { return 0 }
    $basePattern = '(?i)(?:^|[_\-\s.])(?:base[_\-\s]?colou?r|albedo|diffuse|diff|colou?r|col|bc|d)$'
    $mapPattern = '(?i)(?:^|[_\-\s.])(?:normal(?:[_\-\s]?(?:dx|gl|map|directx|opengl|ogl))?|nor(?:[_\-\s]?(?:dx|gl))?|nrm|orm|arm|ao|ambient[_\-\s]?occlusion|roughness|metallic|metalness|height|disp|displacement)$'
    $mapNames = @($images | ForEach-Object { $_.BaseName -replace '(?i)[-_\s]+\d+k$', '' })
    if (@($mapNames | Where-Object { $_ -match $basePattern }).Count -gt 0) { return 3 }
    if (@($mapNames | Where-Object { $_ -match $mapPattern }).Count -gt 0) { return 2 }
    return 1
}

function Resolve-MapFolder([string]$StartFolder) {
    $folders = @((Get-Item -LiteralPath $StartFolder))
    $folders += @(Get-ChildItem -LiteralPath $StartFolder -Directory -Recurse -ErrorAction SilentlyContinue)
    $best = $null
    $bestScore = 0
    foreach ($candidate in $folders) {
        $score = Get-MapFolderScore $candidate.FullName
        if ($score -gt $bestScore -or ($score -eq $bestScore -and $score -gt 0 -and ($null -eq $best -or $candidate.FullName.Length -lt $best.FullName.Length))) {
            $best = $candidate
            $bestScore = $score
        }
    }
    if ($null -eq $best) { return (Resolve-Path -LiteralPath $StartFolder).Path }
    return $best.FullName
}

function Select-MapFolder([string]$StartAt) {
    Add-Type -AssemblyName System.Windows.Forms | Out-Null
    $dialog = New-Object System.Windows.Forms.FolderBrowserDialog
    $dialog.Description = "Choose a PBR map folder, or drag folders/ZIPs onto ImportMaterial.bat"
    $dialog.ShowNewFolderButton = $false
    if (-not [string]::IsNullOrWhiteSpace($StartAt) -and (Test-Path -LiteralPath $StartAt)) {
        $dialog.SelectedPath = $StartAt
    }
    $result = $dialog.ShowDialog()
    if ($result -ne [System.Windows.Forms.DialogResult]::OK) { return "" }
    return $dialog.SelectedPath
}

function Import-OneMaterial {
    param(
        [string]$Source,
        [string]$RequestedName = "",
        [string]$RequestedAssetFolder = "",
        [switch]$Overwrite,
        [switch]$WhatIfOnly
    )

    $tempRoot = $null
    try {
        $sourcePath = (Resolve-Path -LiteralPath $Source.Trim('"')).Path
        $nameSource = $sourcePath
        $isArchive = (Test-Path -LiteralPath $sourcePath -PathType Leaf) -and ([System.IO.Path]::GetExtension($sourcePath) -ieq '.zip')
        if ($isArchive) {
            $tempBase = [System.IO.Path]::GetTempPath()
            $tempRoot = Join-Path $tempBase ("UniversalMaterialImporter_" + [System.Guid]::NewGuid().ToString('N'))
            New-Item -ItemType Directory -Force -Path $tempRoot | Out-Null
            Write-Host "Extracting  : $sourcePath"
            Expand-Archive -LiteralPath $sourcePath -DestinationPath $tempRoot -Force
            $mapFolder = Resolve-MapFolder $tempRoot
            $rememberFolder = Split-Path -Parent $sourcePath
        } elseif (Test-Path -LiteralPath $sourcePath -PathType Leaf) {
            # Preserve the old convenience of dropping a single image file.
            $mapFolder = Split-Path -Parent $sourcePath
            $nameSource = $mapFolder
            $rememberFolder = $mapFolder
        } elseif (Test-Path -LiteralPath $sourcePath -PathType Container) {
            $mapFolder = Resolve-MapFolder $sourcePath
            $rememberFolder = $mapFolder
        } else {
            throw "folder or ZIP not found: $sourcePath"
        }

        if ((Get-MapFolderScore $mapFolder) -eq 0) { throw "no image maps found in $mapFolder" }
        Write-Host "Map folder : $mapFolder"

        $defaultName = Get-DefaultMaterialName $nameSource
        $materialName = $RequestedName
        if ([string]::IsNullOrWhiteSpace($materialName)) {
            if ($WhatIfOnly) {
                $materialName = $defaultName
            } else {
                $entered = Read-Host "Material name [$defaultName]"
                if ([string]::IsNullOrWhiteSpace($entered)) { $materialName = $defaultName } else { $materialName = $entered }
            }
        }
        $materialName = Convert-ToMaterialName $materialName
        if ([string]::IsNullOrWhiteSpace($materialName) -or $materialName -eq $materialPrefix) {
            throw "invalid material name."
        }
        Write-Host "Asset name : $materialName"
        if ([string]::IsNullOrWhiteSpace($RequestedAssetFolder)) {
            $materialAssetFolder = Get-DefaultAssetFolder $materialName
        } else {
            $materialAssetFolder = Convert-ToFolderName $RequestedAssetFolder
        }
        if ([string]::IsNullOrWhiteSpace($materialAssetFolder)) {
            throw "could not derive a subfolder name; pass -AssetFolder."
        }
        Write-Host "Destination: $Destination/$materialAssetFolder  (material + maps in this folder)"

        if ($WhatIfOnly) {
            Write-Host "DRY RUN    : $sourcePath -> $Destination/$materialAssetFolder/$materialName" -ForegroundColor Cyan
            return 0
        }

        # Check for an existing asset and ask before overwriting it.
        $destRel = $Destination
        if ($destRel.StartsWith("/Game/")) { $destRel = $destRel.Substring(6) }
        $destRel = $destRel.Trim('/') -replace '/', '\'
        $assetFile = Join-Path $projectRoot ("Content\" + $destRel + "\" + $materialAssetFolder + "\" + $materialName + ".uasset")
        $overwriteExisting = $Overwrite.IsPresent
        if ((Test-Path -LiteralPath $assetFile) -and -not $overwriteExisting) {
            $answer = Read-Host "Asset already exists. Overwrite? [y/N]"
            if ($answer -match '^(?i)y(es)?$') { $overwriteExisting = $true }
            else {
                Write-Host "Stopped; existing material was not changed."
                return 0
            }
        }

        New-Item -ItemType Directory -Force -Path $savedDir | Out-Null
        Set-Content -LiteralPath $lastFolderFile -Value $rememberFolder -Encoding ASCII
        $argsList = @(
            $generator,
            "--type", "pbr",
            "--name", $materialName,
            "--textures_dir", $mapFolder,
            "--destination", $Destination,
            "--asset_folder", $materialAssetFolder
        )
        if ($overwriteExisting) { $argsList += "--force" }
        if (-not [string]::IsNullOrWhiteSpace($Config)) { $argsList += @("--config", $Config) }

        Write-Host "Running Universal Material Importer (import textures, pack ORM, create material instance)..." -ForegroundColor Cyan
        Push-Location $projectRoot
        try {
            & $python @argsList | Out-Host
            $code = $LASTEXITCODE
        } finally {
            Pop-Location
        }
        if ($code -eq 0) {
            Write-Host "SUCCESS: $Destination/$materialAssetFolder/$materialName is imported and saved." -ForegroundColor Green
        } else {
            Write-Host "FAILED (exit code $code). See the messages above and $($cfg.working_folder)\${materialName}_ue.log." -ForegroundColor Red
        }
        return $code
    } finally {
        if ($null -ne $tempRoot -and (Test-Path -LiteralPath $tempRoot)) {
            Remove-Item -LiteralPath $tempRoot -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
}

Write-Host ""
Write-Host "============================================================" -ForegroundColor DarkYellow
Write-Host "  Universal Material Importer one-click PBR material importer" -ForegroundColor Yellow
Write-Host "============================================================" -ForegroundColor DarkYellow
Write-Host ""

$sources = @($Folder | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
if ($sources.Count -eq 0) {
    $startAt = $projectRoot
    if (Test-Path -LiteralPath $lastFolderFile) {
        $saved = (Get-Content -LiteralPath $lastFolderFile -ErrorAction SilentlyContinue | Select-Object -First 1)
        if (-not [string]::IsNullOrWhiteSpace($saved) -and (Test-Path -LiteralPath $saved)) { $startAt = $saved }
    }
    $selected = Select-MapFolder $startAt
    if ([string]::IsNullOrWhiteSpace($selected)) {
        Write-Host "Cancelled."
        if (-not $NoPause) { Read-Host "Press Enter to close" | Out-Null }
        exit 0
    }
    $sources = @($selected)
}
if ($sources.Count -gt 1 -and (-not [string]::IsNullOrWhiteSpace($Name) -or -not [string]::IsNullOrWhiteSpace($AssetFolder))) {
    Write-Host "ERROR: -Name and -AssetFolder can only be used with one folder/ZIP; batch imports derive them automatically." -ForegroundColor Red
    if (-not $NoPause) { Read-Host "Press Enter to close" | Out-Null }
    exit 1
}

# Find Python once for all real imports. Dry-run needs no Python or engine.
$python = $null
if (-not $DryRun) {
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
}

$failed = $false
foreach ($source in $sources) {
    Write-Host ""
    try {
        $code = Import-OneMaterial -Source $source -RequestedName $Name -RequestedAssetFolder $AssetFolder -Overwrite:$Force -WhatIfOnly:$DryRun
        if ($code -ne 0) { $failed = $true }
    } catch {
        Write-Host "ERROR importing $source : $($_.Exception.Message)" -ForegroundColor Red
        $failed = $true
    }
}
if (-not $NoPause) { Read-Host "Press Enter to close" | Out-Null }
if ($failed) { exit 1 }
exit 0
