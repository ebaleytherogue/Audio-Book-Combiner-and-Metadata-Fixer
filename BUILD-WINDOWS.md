# Building the Windows app

This project builds a portable, one-folder Windows x64 application. The build uses PyInstaller. FFmpeg and FFprobe are not bundled; users provide them through `PATH` or the app's Preferences. The package includes the [FFmpeg installation and advanced encoder setup](FFmpeg_Installation_and_Advanced_Encoder_Setup.md) and its Preferences screenshot for offline help. Specialized encoder builds are optional and are never bundled.

## Requirements

- Windows x64
- Python 3.10 or later installed with Tcl/Tk
- PowerShell 5.1 or PowerShell 7
- Internet access during the first dependency installation, unless PyInstaller is already available in the selected environment

The desktop app, chapter CLI and subtitle extraction engine use the Python standard library. The build includes `subtitle_extractor.py` for CLI use. PyInstaller is the only Windows build dependency.

## Prepare the build environment

From PowerShell at the repository root, create a virtual environment if one does not already exist:

```powershell
Set-Location -LiteralPath 'G:\Code_Repositories\Audiobook Combiner and Metadata Fixer'
py -3.14 -m venv .venv
```

Install or refresh the build dependency:

```powershell
& .\.venv\Scripts\python.exe -m pip install -r .\requirements-windows.txt
```

The `.venv` folder persists between sessions. Activation is not required. If the repository has been moved or renamed, recreate the virtual environment at the new location because its launchers may reference absolute paths.

## Build

For a development build, create the portable app folder under `dist` without creating a ZIP:

```powershell
Set-Location -LiteralPath 'G:\Code_Repositories\Audiobook Combiner and Metadata Fixer'
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
.\build-windows.ps1
```

To build using another Windows x64 Python installation, pass it explicitly:

```powershell
.\build-windows.ps1 -Python 'C:\Path\To\python.exe'
```

To also create a versioned ZIP:

```powershell
.\build-windows.ps1 -Version vx.x.x
```

The script creates `dist\Audiobook Combiner and Metadata Fixer` with the EXE, `_internal` runtime folder, CLI script, templates, BAT workflows, `AI_Disclosure.md`, and user guides. With `-Version`, it also creates `dist\Audiobook-Combiner-Windows-x64-Portable_v1.2.0.zip`. The supplied version must match `APP_VERSION` in `audiobook_app.py`; development builds also embed that version in the EXE. The build verifies the Windows File version and Product version before packaging. A repeated build replaces the PyInstaller output folder and a ZIP with the same versioned name. The repository's `Release_Notes/` folder is source/release-management material only and is not included in the portable application folder or Windows ZIP; the packaged `ChangeLog.md` remains unchanged.

## Check the build

Check the executable's **Properties > Details** for File version and Product version, or inspect it from PowerShell:

```powershell
(Get-Item -LiteralPath '.\dist\Audiobook Combiner and Metadata Fixer\Audiobook Combiner and Metadata Fixer.exe').VersionInfo | Select-Object FileVersion, ProductVersion
```

1. Launch the EXE from the generated folder and confirm all four home-screen Open buttons and the footer are visible without resizing. Check that the home window cannot be resized, that guided workflows remain resizable, and that returning home restores its fitted size.
2. Open **File > Preferences** and confirm the Incoming and Output folder fields can be selected and saved.
3. Confirm the main window location is restored after closing and reopening when **Remember window location between sessions** is enabled. Move the app to another display or disable the option to check the fallback behavior.
4. With a representative test audiobook, check each workflow: combine a source folder, correct tags on a backed-up M4B, and add markers to one audio file. Confirm each app summary and output/backup location.
5. Check command-line help from the extracted folder using a Python 3 installation.
6. Configure **Subtitle Extractions**. Test multiple tracks in MP4 and MKV, names, timing, duplicate names, cancellation, existing-file protection, disabled image subtitles, and source integrity. Confirm the packaged CLI can list/extract tracks.

After each successful build, run the full automated source test suite with `.\test-windows.ps1` (use `-Python` and `-FFmpegDirectory` if needed). The script records versioned, timestamped results under `Test_Results`; see [TESTING.md](TESTING.md) for prerequisites, optional FDK coverage and report interpretation. Run this separately from the build script. Source tests do not replace the packaged EXE checks above.

The generated ZIP is a build artifact, not a release. Before publishing, test the extracted package on a Windows machine that does not have the build environment and record the tested archive's SHA-256 and source commit.
