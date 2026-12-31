param(
    [string]$Python = ".venv\Scripts\python.exe",
    [string]$Version = "dev"
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$AppName = "Audiobook Combiner and Metadata Fixer"
$DistRoot = Join-Path $RepoRoot "dist"
$AppFolder = Join-Path $DistRoot $AppName

# Keep Explorer, the About dialog, and the archive on the same version.
$AppSource = Get-Content -LiteralPath (Join-Path $RepoRoot "audiobook_app.py") -Raw
$AppVersionMatch = [regex]::Match($AppSource, '(?m)^APP_VERSION\s*=\s*"([^"\r\n]+)"\s*$')
if (-not $AppVersionMatch.Success) {
    throw "Could not read APP_VERSION from audiobook_app.py."
}
$ReleaseVersion = $AppVersionMatch.Groups[1].Value
$VersionPattern = '^(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})([-.][A-Za-z0-9.-]+)?$'
if ($ReleaseVersion -notmatch $VersionPattern) {
    throw "APP_VERSION must look like 1.2.0 or 1.2.0-rc1."
}
$VersionParts = @($Matches[1], $Matches[2], $Matches[3])
foreach ($Part in $VersionParts) {
    if ([int]$Part -gt [uint16]::MaxValue) {
        throw "Each version component must be between 0 and 65535."
    }
}
$WindowsVersion = ($VersionParts -join ', ') + ', 0'
if ($Version -ne "dev" -and ($Version -replace '^v', '') -cne $ReleaseVersion) {
    throw "Requested version '$Version' does not match APP_VERSION '$ReleaseVersion'. Use -Version v$ReleaseVersion or update APP_VERSION first."
}

Push-Location -LiteralPath $RepoRoot
try {
    if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
        throw "Python was not found at '$Python'. Create .venv or pass -Python with a Windows x64 Python executable."
    }

    & $Python -c "import struct, sys, tkinter; print(sys.version); print('Tkinter available; {0}-bit Python'.format(struct.calcsize('P') * 8)); assert sys.platform == 'win32' and struct.calcsize('P') * 8 == 64"
    if ($LASTEXITCODE -ne 0) {
        throw "The selected interpreter must be Windows x64 Python with Tcl/Tk support."
    }

    & $Python -m pip install -r requirements-windows.txt
    if ($LASTEXITCODE -ne 0) {
        throw "Installing the Windows build dependency failed."
    }

    New-Item -ItemType Directory -Path (Join-Path $RepoRoot "build") -Force | Out-Null
    $VersionFile = Join-Path $RepoRoot "build\audiobook-version.txt"
    @"
VSVersionInfo(
    ffi=FixedFileInfo(
        filevers=($WindowsVersion),
        prodvers=($WindowsVersion),
        mask=0x3F, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)
    ),
    kids=[
        StringFileInfo([
            StringTable('040904B0', [
                StringStruct('FileDescription', '$AppName'),
                StringStruct('FileVersion', '$ReleaseVersion'),
                StringStruct('ProductName', '$AppName'),
                StringStruct('ProductVersion', '$ReleaseVersion')
            ])
        ]),
        VarFileInfo([VarStruct('Translation', [1033, 1200])])
    ]
)
"@ | Set-Content -LiteralPath $VersionFile -Encoding ASCII

    $PyInstallerArgs = @(
        "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--onedir",
        "--name", $AppName,
        "--distpath", "dist",
        "--workpath", "build\pyinstaller",
        "--specpath", "build",
        "--version-file", $VersionFile,
        ("--add-data={0}:templates" -f (Join-Path $RepoRoot "templates")),
        "audiobook_app.py"
    )
    & $Python @PyInstallerArgs
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller did not complete successfully."
    }

    $ExeVersion = (Get-Item -LiteralPath (Join-Path $AppFolder "$AppName.exe")).VersionInfo
    if ($ExeVersion.FileVersion -cne $ReleaseVersion -or $ExeVersion.ProductVersion -cne $ReleaseVersion) {
        throw "The built EXE does not report the expected File Version and Product Version '$ReleaseVersion'."
    }
    Write-Host "Verified EXE File Version and Product Version: $ReleaseVersion"

    $RequiredFiles = @(
        "README-Windows.md",
        "README.md",
        "Audiobook-Combiner-and-Metadata-Fixer.png",
        "ChangeLog.md",
        "AI_Disclosure.md",
        "Audiobook_Tools_User_Guide.md",
        "FFmpeg_Installation_and_Advanced_Encoder_Setup.md",
        "FFmpeg_Encoder_Setup_Preferences.png",
        "README-Mac.md",
        "README-Linux.md",
        "Audiobook Combiner and Metadata Fixer_About_Mac_and_Linux.md",
        "audiobook_chapters.py",
        "audiobook_research.py",
        "subtitle_extractor.py",
        "Audiobook_Combiner_FIXED_v3.bat",
        "M4B_Metadata_Fixer_v2.bat"
    )
    foreach ($Name in $RequiredFiles) {
        $Source = Join-Path $RepoRoot $Name
        if (-not (Test-Path -LiteralPath $Source -PathType Leaf)) {
            throw "Required package file is missing: $Source"
        }
        Copy-Item -LiteralPath $Source -Destination $AppFolder -Force
    }
    Copy-Item -LiteralPath (Join-Path $RepoRoot "templates") -Destination $AppFolder -Recurse -Force

    if ($Version -eq "dev") {
        Write-Host "Portable app folder created: $AppFolder"
        Write-Host "No versioned ZIP was created. Pass -Version v$ReleaseVersion to package one."
    }
    else {
        $Archive = Join-Path $DistRoot ("Audiobook-Combiner-Windows-x64-Portable_v{0}.zip" -f $ReleaseVersion)
        if (Test-Path -LiteralPath $Archive) {
            Remove-Item -LiteralPath $Archive -Force
        }
        Compress-Archive -Path $AppFolder -DestinationPath $Archive -CompressionLevel Optimal
        Write-Host "Portable Windows ZIP created: $Archive"
    }
}
finally {
    Pop-Location
}
