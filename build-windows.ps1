param(
    [string]$Python = ".venv\Scripts\python.exe",
    [string]$Version = "dev"
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$AppName = "Audiobook Combiner and Metadata Fixer"
$DistRoot = Join-Path $RepoRoot "dist"
$AppFolder = Join-Path $DistRoot $AppName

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

    $PyInstallerArgs = @(
        "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--onedir",
        "--name", $AppName,
        "--distpath", "dist",
        "--workpath", "build\pyinstaller",
        "--specpath", "build",
        ("--add-data={0}:templates" -f (Join-Path $RepoRoot "templates")),
        "audiobook_app.py"
    )
    & $Python @PyInstallerArgs
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller did not complete successfully."
    }

    $RequiredFiles = @(
        "README-Windows.md",
        "README.md",
        "Audiobook-Combiner-and-Metadata-Fixer.png",
        "ChangeLog.md",
        "AI_Disclosure.md",
        "Audiobook_Tools_User_Guide.md",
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
        Write-Host "No versioned ZIP was created. Pass -Version x.y.z to package one."
    }
    else {
        if ($Version -notmatch '^v?\d+\.\d+\.\d+([-.][A-Za-z0-9.-]+)?$') {
            throw "Version must look like 1.0.0, v1.0.0, or 1.0.0-rc1."
        }
        $Archive = Join-Path $DistRoot ("Audiobook-Combiner-Windows-x64-Portable_v{0}.zip" -f $Version.TrimStart('v'))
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
