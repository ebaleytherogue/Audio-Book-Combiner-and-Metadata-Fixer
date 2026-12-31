# Automated testing

This is development infrastructure for contributors and maintainers, not an installation requirement for users of the portable application.

## Windows: run the complete suite

From PowerShell at the repository root:

```powershell
.\test-windows.ps1
```

The runner works with Windows PowerShell 5.1 and PowerShell 7. If local policy blocks the script, use the same process-scoped execution policy described in [BUILD-WINDOWS.md](BUILD-WINDOWS.md).

The script reads the application version from `APP_VERSION` in `audiobook_app.py`, uses the repository's `.venv\Scripts\python.exe` by default and discovers all `test*.py` modules in `tests`. No activation, version parameter or manual list of test files is required. Python 3.10 or later with Tcl/Tk is needed. Use a normal interactive desktop session for Tk GUI tests.

FFmpeg and FFprobe are needed for media integration tests. The runner first uses an explicit directory if supplied, otherwise a matching pair of standard-named executables configured in the app's Preferences (absolute paths in the same directory), then the executables available on PATH. It does not install software or change application Preferences or permanent PATH. For other configurations, supply the directory containing both `ffmpeg.exe` and `ffprobe.exe`:

```powershell
.\test-windows.ps1 -FFmpegDirectory 'C:\Tools\ffmpeg\bin'
.\test-windows.ps1 -Python 'C:\Path\To\python.exe' -FFmpegDirectory 'C:\Tools\ffmpeg\bin'
```

FDK AAC is optional. To validate its real encoder integration, supply a compatible FFmpeg/FFprobe pair with `libfdk_aac` available. No additional encoder installation is necessary unless you want that coverage. The report identifies the actual tools and AAC encoders. See [FFmpeg setup](FFmpeg_Installation_and_Advanced_Encoder_Setup.md).

## Targeted tests

```powershell
.\test-windows.ps1 -TestModule test_audio_encoding -FFmpegDirectory 'C:\Tools\ffmpeg\bin'
.\test-windows.ps1 -TestModule test_preferences_window.py
```

A targeted run does not replace the complete suite before a release. An unknown module or empty discovery is a failure, not a successful test.

On macOS or Linux, or to run the Python suite directly without automatic report retention:

```sh
python3 -m unittest discover -s tests -v
```

## Report retention and interpretation

Each run creates a unique UTF-8 text report in `Test_Results/vX.Y.Z/`, for example `Test_Results_v1.2.0_20261230_220457_123.txt`. The timestamps are local start times, including milliseconds. `Latest.txt` is a convenience copy of the most recently completed report in that version folder (including targeted runs, failures and incomplete runs). Historical reports are retained indefinitely unless the maintainer chooses to remove them. The existing legacy results were moved to this structure using their original last-modified timestamps and identifying suffixes.

Reports are displayed live while running and record the app version, start/end times, computer, Git commit/working tree, selected test scope, Python and FFmpeg/FFprobe paths and versions, AAC capability, individual results, diagnostics and final outcome. Review warnings even when the tests pass. The Git working tree status identifies uncommitted changes; a commit ID alone does not identify their exact contents.

| Exit code | Meaning |
| --- | --- |
| 0 | Tests passed; the optional FDK AAC runtime test may have been skipped. |
| 1 | A test failed, no tests ran, or the runner could not complete validation. |
| 2 | Tests that ran passed, but required coverage is missing (for example missing media tools or GUI display). |

Check `$LASTEXITCODE` in PowerShell immediately after the script. A skipped optional FDK integration test is not a test failure, but is not evidence that the real encoder was tested. Source tests use short generated media and isolated temporary test data. Do not use full-length audiobooks for automated tests.

## Before and after building

Run the full suite after functional changes and again after a successful Windows build. The build script itself does not launch tests; run the test script separately with the intended toolchain. Check the packaged EXE's version, contents and startup behavior using [BUILD-WINDOWS.md](BUILD-WINDOWS.md). Source tests do not exercise the frozen executable, and a successful build does not establish that tests passed.

The test runner, test code and this guide belong in source control; local reports, caches and test artifacts do not. None of the development test infrastructure is required in the downloadable portable package.
