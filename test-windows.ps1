[CmdletBinding()]
param(
    [string]$Python = ".venv\Scripts\python.exe",
    [string]$FFmpegDirectory,
    [ValidatePattern('^test_[A-Za-z0-9_]+(?:\.py)?$')]
    [string]$TestModule
)

$ErrorActionPreference = "Stop"
# Native tools write normal diagnostics to stderr, especially unittest and FFmpeg.
# Capture both streams without PowerShell treating those diagnostics as failures.
$PSNativeCommandUseErrorActionPreference = $false
$RepoRoot = $PSScriptRoot
$OriginalPath = $env:PATH
$OriginalPythonEncoding = $env:PYTHONIOENCODING
$ExitCode = 1
$Writer = $null
$Report = $null
$RunStarted = Get-Date

function Write-Report([string]$Line) {
    Write-Host $Line
    if ($null -ne $Writer) {
        $Writer.WriteLine($Line)
        $Writer.Flush()
    }
}

function Find-Application([string]$Name) {
    $Command = Get-Command $Name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($Command) { return $Command.Source }
}

function Invoke-LoggedNative([string]$Executable, [string[]]$Arguments) {
    # Windows PowerShell 5.1 wraps redirected native stderr in ErrorRecords.
    $ErrorActionPreference = "Continue"
    $script:NativeLines = [System.Collections.Generic.List[string]]::new()
    & $Executable @Arguments 2>&1 | ForEach-Object {
        $Line = if ($_ -is [System.Management.Automation.ErrorRecord]) { $_.Exception.Message } else { $_.ToString() }
        if ($Line -eq 'System.Management.Automation.RemoteException') { $Line = '' }
        $script:NativeLines.Add($Line)
        Write-Report $Line
    }
    $script:NativeExit = $LASTEXITCODE
}

function Get-ExecutablePair([string]$Directory) {
    if (-not $Directory -or -not (Test-Path -LiteralPath $Directory -PathType Container)) { return }
    $Resolved = (Resolve-Path -LiteralPath $Directory).Path
    if ((Test-Path -LiteralPath (Join-Path $Resolved 'ffmpeg.exe') -PathType Leaf) -and
        (Test-Path -LiteralPath (Join-Path $Resolved 'ffprobe.exe') -PathType Leaf)) {
        return $Resolved
    }
}

Push-Location -LiteralPath $RepoRoot
try {
    $Source = Get-Content -LiteralPath (Join-Path $RepoRoot "audiobook_app.py") -Raw
    $VersionMatch = [regex]::Match($Source, '(?m)^APP_VERSION\s*=\s*"([^"\r\n]+)"\s*$')
    if (-not $VersionMatch.Success -or $VersionMatch.Groups[1].Value -notmatch '^\d+\.\d+\.\d+([-.][A-Za-z0-9.-]+)?$') {
        throw "Could not read a valid APP_VERSION from audiobook_app.py."
    }
    $Version = $VersionMatch.Groups[1].Value
    $Folder = Join-Path $RepoRoot "Test_Results\v$Version"
    New-Item -ItemType Directory -Path $Folder -Force | Out-Null
    $Stamp = $RunStarted.ToString('yyyyMMdd_HHmmss_fff')
    $Report = Join-Path $Folder "Test_Results_v${Version}_$Stamp.txt"
    # CreateNew prevents overwriting any previous run, even on a timestamp collision.
    while (Test-Path -LiteralPath $Report) {
        $Report = Join-Path $Folder "Test_Results_v${Version}_${Stamp}_$([guid]::NewGuid().ToString('N').Substring(0,8)).txt"
    }
    $Stream = [System.IO.File]::Open($Report, [System.IO.FileMode]::CreateNew, [System.IO.FileAccess]::Write, [System.IO.FileShare]::Read)
    $Writer = [System.IO.StreamWriter]::new($Stream, [System.Text.UTF8Encoding]::new($false))
    Write-Report "Audiobook Combiner and Metadata Fixer - automated test report"
    Write-Report "Application version: $Version"
    Write-Report "Started: $($RunStarted.ToString('yyyy-MM-dd HH:mm:ss zzz'))"
    Write-Report "Computer: $([System.Environment]::MachineName)"
    Write-Report "Repository: $RepoRoot"
    Write-Report "PowerShell: $($PSVersionTable.PSVersion)"
    $Pattern = if ($TestModule) { $TestModule -replace '(?<!\.py)$', '.py' } else { 'test*.py' }
    Write-Report "Test scope: $Pattern"
    $Git = Find-Application 'git.exe'
    if ($Git) {
        Write-Report "Git commit:"
        Invoke-LoggedNative $Git @('rev-parse','HEAD')
        Write-Report "Git working tree (empty below means clean):"
        Invoke-LoggedNative $Git @('status','--short')
        if ($NativeExit -ne 0) { Write-Report "Git status unavailable." }
    } else { Write-Report "Git metadata unavailable (git not on PATH)." }

    if (Test-Path -LiteralPath $Python -PathType Leaf) {
        $PythonExe = (Resolve-Path -LiteralPath $Python).Path
    } else {
        $PythonExe = Find-Application $Python
    }
    if (-not $PythonExe) { throw "Python not found: $Python. Create .venv or pass -Python." }
    Write-Report "Python executable: $PythonExe"
    $env:PYTHONIOENCODING = 'utf-8'
    Invoke-LoggedNative $PythonExe @('-c','import sys; print(sys.version); assert sys.version_info >= (3,10), ''Python 3.10 or later required''')
    if ($NativeExit -ne 0) { throw "Python validation failed." }

    # Explicit selection wins. Otherwise use a matching pair in app Preferences,
    # then the executables on PATH. Preferences are read only, never changed.
    $SelectedDirectory = $null
    if ($FFmpegDirectory) {
        $SelectedDirectory = Get-ExecutablePair $FFmpegDirectory
        if (-not $SelectedDirectory) { throw "-FFmpegDirectory must contain both ffmpeg.exe and ffprobe.exe." }
        Write-Report "FFmpeg selection: explicit directory"
    } else {
        $AppData = [System.Environment]::GetFolderPath('ApplicationData')
        if ($AppData) {
            $Preferences = Join-Path $AppData 'AudioBookCombiner\preferences.json'
            if (Test-Path -LiteralPath $Preferences -PathType Leaf) {
                try {
                    $Prefs = Get-Content -LiteralPath $Preferences -Raw -Encoding UTF8 | ConvertFrom-Json
                    if ($Prefs.ffmpeg -and $Prefs.ffprobe -and
                        [System.IO.Path]::IsPathRooted($Prefs.ffmpeg) -and [System.IO.Path]::IsPathRooted($Prefs.ffprobe) -and
                        (Split-Path $Prefs.ffmpeg -Leaf) -ieq 'ffmpeg.exe' -and
                        (Split-Path $Prefs.ffprobe -Leaf) -ieq 'ffprobe.exe' -and
                        (Split-Path $Prefs.ffmpeg -Parent) -ieq (Split-Path $Prefs.ffprobe -Parent)) {
                        $SelectedDirectory = Get-ExecutablePair (Split-Path $Prefs.ffmpeg -Parent)
                    }
                } catch { Write-Report "Could not read configured FFmpeg preferences; checking PATH." }
            }
        }
        if ($SelectedDirectory) { Write-Report "FFmpeg selection: application Preferences directory" }
        else { Write-Report "FFmpeg selection: PATH (override with -FFmpegDirectory)" }
    }
    if ($SelectedDirectory) { $env:PATH = "$SelectedDirectory;$OriginalPath" }
    $FFmpeg = Find-Application 'ffmpeg.exe'
    $FFprobe = Find-Application 'ffprobe.exe'
    $MediaReady = $true
    foreach ($ToolName in @('FFmpeg','FFprobe')) {
        $Exe = if ($ToolName -eq 'FFmpeg') { $FFmpeg } else { $FFprobe }
        if ($Exe) {
            Write-Report "${ToolName}: $Exe"
            Invoke-LoggedNative $Exe @('-version')
            if ($NativeExit -ne 0) { $MediaReady = $false }
        } else {
            Write-Report "WARNING: $ToolName not found; media integration tests may be skipped."
            $MediaReady = $false
        }
    }
    if ($FFmpeg -and $MediaReady) {
        Write-Report "AAC encoder capability check:"
        Invoke-LoggedNative $PythonExe @('-c','import audiobook_chapters as c; print(''AAC encoders: '' + ('', ''.join(sorted(c.detect_aac_encoders(''ffmpeg''))) or ''none''))')
        if ($NativeExit -ne 0) { $MediaReady = $false }
    }

    Write-Report ""
    Write-Report "=== Automated tests ==="
    Invoke-LoggedNative $PythonExe @('-u','-m','unittest','discover','-s','tests','-p',$Pattern,'-v')
    $TestExit = $NativeExit
    $TestOutput = $NativeLines -join "`n"
    $Ran = [regex]::Match($TestOutput, '(?m)^Ran (\d+) tests? in [\d.]+s\s*$')
    $NormalSummary = [regex]::Match($TestOutput, '(?m)^OK(?: \(skipped=(\d+)\))?\s*$')
    $Skipped = if ($NormalSummary.Groups[1].Success) { [int]$NormalSummary.Groups[1].Value } else { 0 }
    $OptionalSkips = [regex]::Matches($TestOutput, "(?m)skipped ['\x22]Configured FFmpeg has no FDK AAC['\x22]\s*$").Count
    Write-Report ""
    Write-Report "=== Validation summary ==="
    if ($TestExit -ne 0 -or -not $Ran.Success -or -not $NormalSummary.Success -or [int]$Ran.Groups[1].Value -eq 0) {
        Write-Report "Result: FAILED (test failure, no tests discovered, or missing test summary)."
        $ExitCode = 1
    } else {
        $Count = [int]$Ran.Groups[1].Value
        Write-Report "Total: $Count; Passed: $($Count - $Skipped); Skipped: $Skipped; Failed: 0"
        if ($Skipped -gt $OptionalSkips -or (-not $MediaReady -and -not $TestModule)) {
            Write-Report "Result: INCOMPLETE (required coverage unavailable; review skipped tests and prerequisites)."
            $ExitCode = 2
        } else {
            Write-Report "Result: PASSED"
            if ($OptionalSkips) { Write-Report "Optional FDK AAC runtime coverage was skipped; no compatible encoder available." }
            $ExitCode = 0
        }
        if ($TestModule) { Write-Report "This is a targeted run, not full-suite validation." }
    }
} catch {
    Write-Report "Result: ERROR - $($_.Exception.Message)"
    $ExitCode = 1
} finally {
    Write-Report "Finished: $((Get-Date).ToString('yyyy-MM-dd HH:mm:ss zzz'))"
    Write-Report "Total elapsed: $([math]::Round(((Get-Date) - $RunStarted).TotalSeconds,2)) seconds"
    if ($null -ne $Writer) {
        $Writer.Dispose()
        $Writer = $null
        try {
            Copy-Item -LiteralPath $Report -Destination (Join-Path $Folder 'Latest.txt') -Force
        } catch {
            Write-Warning "Could not update Latest.txt: $($_.Exception.Message)"
            $ExitCode = 1
        }
        Write-Host "Saved test results: $Report"
    }
    $env:PATH = $OriginalPath
    $env:PYTHONIOENCODING = $OriginalPythonEncoding
    Pop-Location
}
exit $ExitCode
