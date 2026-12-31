# Audiobook Combiner and Metadata Fixer for Windows

## Run the portable app

Extract the complete Windows ZIP and run `Audiobook Combiner and Metadata Fixer.exe` from the extracted folder. Keep `_internal` beside the EXE. The app uses FFmpeg and FFprobe for media operations; if you do not already have compatible programs, install them and add them to `PATH`, or set their executable paths under **File > Preferences**.

**Optional components:** FFmpeg and FFprobe are needed for media processing, but you do not need every supported encoder or external component. Only obtain additional components if you want the specific functionality they provide. Native AAC, including quality-based VBR, does not require FDK AAC. See [FFmpeg installation and advanced encoder setup](FFmpeg_Installation_and_Advanced_Encoder_Setup.md) for required files, optional acquisition and setup instructions.

The Media Tools home screen offers four workflows:

- **Combine audio files** lets you choose a source folder, review natural file order and tags, and create an M4B.
- **Fix M4B metadata** lets you review and correct tags, then replaces the M4B after creating a backup.
- **Add chapter markers** supports one audio file or a folder of audiobooks (including subfolders), with online chapter lookup, periodic markers, or manual CSV maps.

- **Extract subtitles** exports one or more embedded text subtitle tracks from a video as SRT files.

All four workflows are available from the desktop app. The chapter, combine and subtitle workflows leave source media unchanged. The metadata fixer creates a backup before replacing the selected M4B.

## Preferences

Choose **File > Preferences** to set:

- **Incoming books**: the initial location for selecting audiobooks and the base for relative research/map paths.
- **Output books**: the default destination for chaptered M4B files.
- **Subtitle Extractions**: the independent destination folder for extracted SRT files. Browse to an existing writable folder; it is remembered between sessions.
- **FFmpeg executable** and **FFprobe executable**: command names on `PATH` or full paths to the programs.
- **Audio Encoding**: Native AAC-LC and Match source bitrate are the defaults. Optional Fraunhofer FDK AAC is available only with a compatible build. Choose Match source, Fixed, Maximum or Quality-based VBR. Fixed/Maximum retain 96 kbps as the initial remembered target (custom range 8-512 kbps); VBR size depends on the audio. **Restore Defaults** resets only the encoding settings.
- **Display FFmpeg console window during processing**: show or hide FFmpeg's own output window during desktop workflows. Enabled by default; the app's progress window remains available either way.
- **Remember window location between sessions**: independently restores the main and Preferences windows' last screen positions when they remain visible on connected displays. Preferences remembers its position on Save, Cancel, or title-bar close; an off-screen position falls back to the center of the main window's display.

The preferences file is saved in the current Windows user's application-data folder. Changes made to the folder fields in Preferences are defaults for the desktop app. The CLI also accepts explicit `--incoming-dir` and `--output-dir` options.

The first time either research-notes button is used, Windows displays its native **Open with** chooser. Choose **Always** if offered to use that editor by default for `.md` files; this can also set Windows' system-wide Markdown association. **Forget default file editor** resets this app's chooser state so the native chooser appears again.

The package includes [AI_Disclosure.md](AI_Disclosure.md), also available from the app's **Help > AI Disclosure** menu.

The main window opens centered on first launch and remembers its last screen position by default. Change this behavior under **File > Preferences**. If the remembered position cannot accommodate the home window, the app opens centered. The Media Tools home screen automatically fits all four workflow buttons and has a fixed size; guided workflow pages remain resizable. Returning home restores the fitted size.

## Add chapter markers

Select one audio file or choose an entire folder; folder selection includes subfolders and checks every file for embedded chapters before processing. A single-file selection with existing chapters prompts you to review the incoming book before continuing. In folder mode, files with existing chapters are listed and set to Skip by default; double-click the Process cell to include or skip each book, and use Open selected source to review it in a player. For each included book, the app can search the public AudioSilo Meta catalog for recording-specific chapter timings, generate periodic navigation markers, or use a manual `<book>.chapters.csv` map. Online matches are reviewed one book at a time, and you confirm the exact edition before its chapter list is downloaded. You can create and edit a per-book Markdown research-notes file to supply edition details such as narrator, publisher, ISBN, or ASIN before matching. Folder mode preserves the folder structure under Output.

The Internet option sends detected title, author, narrator, runtime, language, and any ISBN/ASIN entered in the notes file to AudioSilo Meta for matching. The app downloads chapter starts only after you select and confirm a recording. After the main batch creation finishes, the app offers periodic markers for books whose online lookup failed; you can choose which books to include and set the interval. Books you intentionally skipped and books with successful online maps are excluded. The Internet option requires a connection; periodic and manual-map modes work without catalog access.

Manual CSV maps use UTF-8 with `start,title` columns. Folder mode creates or opens a separate CSV for each book. Review the chapter list and output summary before creating the M4B.

Review the chapter list and output summary before creating the M4B. M4B input is stream-copied. Other supported audio uses the selected encoder, profile and rate mode unless optional compatible AAC preservation is enabled (native AAC-LC matching the source bitrate by default). The app verifies that the output has audio and the expected chapter titles and boundaries; test the result in your playback apps before replacing a library copy.

**Review audio encoding** opens before the final confirmation in all audiobook-creation workflows, including batches and periodic fallback. It displays actual source audio bitrate from FFprobe, selected target bitrate, and estimated output size for each book. Override the mode or bitrate here for this operation only:

- **Match source bitrate:** use the reported audio bitrate, limited to the supported 8–512 kbps range.
- **Fixed bitrate:** request exactly the chosen AAC target, even if the source rate is lower.
- **Maximum bitrate:** request the lower of the source rate and the chosen maximum. This caps the requested bitrate, not actual encoded size.
- **Quality-based VBR:** use encoder-specific quality rather than a target bitrate. Output size depends on the audio.

Combined books use the duration-weighted average of the tracks' first audio streams. Multiple streams in a single non-M4B input are displayed separately and encoded using their individual targets. If FFprobe cannot determine an audio rate, select Fixed bitrate or Quality-based VBR; the file's overall container rate is not treated as an audio bitrate. Estimates use decimal MB and exclude container/artwork overhead; actual size may differ. Existing M4Bs being chaptered are always stream-copied, regardless of mode, with original file size used as an estimate.

The source file is not modified. Existing output files are not overwritten.

## Audio encoder availability

Preferences automatically checks the configured FFmpeg executable when opened and when its path changes. **Check encoders** refreshes the status. FDK AAC is disabled if not detected; if your saved encoder becomes unavailable later, an encoding workflow will stop and ask you to choose a compatible encoder or FFmpeg executable. It will not silently switch encoders. M4B stream-copy operations remain available independently of AAC encoder availability.

To check an FFmpeg installation in PowerShell:

```powershell
ffmpeg -hide_banner -encoders | Select-String 'aac'
```

If `libfdk_aac` is missing, no action is necessary unless you want FDK AAC. Only in that case, obtain a compatible FFmpeg build and configure its executable paths in Preferences. Click **How to enable additional encoders** to open the packaged [FFmpeg installation and advanced encoder setup](FFmpeg_Installation_and_Advanced_Encoder_Setup.md). FFmpeg's [FDK AAC documentation](https://ffmpeg.org/ffmpeg-codecs.html#libfdk_005faac) describes the build requirements. The application does not install or distribute a specialized FDK-enabled FFmpeg binary. Combine, single-file chapter creation, batch chapter creation and periodic fallback show the intended audio handling before processing.

## Extract subtitles

1. Open **Extract subtitles** from the home screen or Workflows menu. Browse for a video (MP4, MKV, M4V, MOV, AVI, TS, M2TS, WebM, or All files). The last video folder is remembered independently of Incoming books. If the extraction folder is unavailable, the app offers to open Preferences.
2. Review the tracks detected by FFprobe, including names, language, absolute stream index, codec and Default/Forced/SDH flags. Select one or more compatible tracks or use Select all / Deselect all. Edit the movie/show name if desired; the video's filename stem is the default. Review the filename preview.
3. Review the selected tracks, output filenames and destination. Choose **Extract Subtitles**. Existing files are marked and skipped, never replaced; duplicate track names receive numeric suffixes.
4. Review each successful, failed, skipped or cancelled track. Open the destination folder, extract another video, or return home.

Output names use `Movie or Show Name_Subtitle Name.srt`. Missing track titles are derived from language, flags or stream index. Text-based SubRip, MOV_TEXT, ASS, SSA and WebVTT can be converted to UTF-8 SRT; some styling and positioning may be lost. Image-based PGS, VobSub and DVB tracks are listed but disabled because they require OCR. The workflow preserves playback-relative timing without intentional cue merging or retiming. The source video is not modified and Internet access is not required.

## Command-line use

The command-line tool remains available across Windows, macOS, and Linux. It requires Python 3.10+ and FFmpeg/FFprobe. From the extracted folder, with Python installed, run:

```powershell
python .\audiobook_chapters.py --help
python .\audiobook_chapters.py combine "D:\Audiobooks\Incoming\Book Source" --author "Author Name" --output "D:\Audiobooks\Output\Book.m4b"
python .\audiobook_chapters.py fix-metadata "D:\Audiobooks\Incoming\Book.m4b" --title "Book Title" --author "Author Name"
python .\audiobook_chapters.py add-chapters "Book.mp3" --incoming-dir "D:\Audiobooks\Incoming" --output-dir "D:\Audiobooks\Output" --chapter-map "Book.chapters.csv"
python .\audiobook_chapters.py batch-add-chapters "D:\Audiobooks\Incoming" --mode interval --interval-minutes 15 --output-dir "D:\Audiobooks\Output"
```

For `batch-add-chapters`, choose `--mode internet`, `--mode interval`, or `--mode manual`. The command-line Internet flow reviews each matching recording before using its chapter times. Manual mode expects a `<book>.chapters.csv` beside each audio file. Folder structures are mirrored in the output folder.

The `combine`, `add-chapters`, and `batch-add-chapters` commands also accept `--encoder libfdk_aac --bitrate 128k` (or `--encoder aac`, the default). CLI options are independent of the GUI's saved preferences. Existing M4B chapter and metadata edits do not re-encode; bitrate is a target and actual results depend on the source and encoder.

See [README.md](README.md) for the complete command-line guide and [Audiobook_Tools_User_Guide.md](Audiobook_Tools_User_Guide.md) for the existing Windows tool instructions.

To list and extract subtitles from a video:

```powershell
python .\audiobook_chapters.py list-subtitles "D:\Videos\Movie.mp4"
python .\audiobook_chapters.py extract-subtitles "D:\Videos\Movie.mp4" --all --output-dir "D:\Subtitles"
```

Use `--streams 2 4` instead of `--all` to select specific absolute indexes from the listing. The destination folder must exist.

### AAC profiles, VBR and original-audio preservation (v1.2.0)

Native AAC defaults to AAC-LC. A compatible user-supplied FDK AAC build can use AAC-LC (`--profile aac_low`), HE-AAC v1 (`aac_he`) or stereo HE-AAC v2 (`aac_he_v2`). HE-AAC v2 does not upmix mono. FDK VBR is experimental and restricted to AAC-LC. The application checks actual source/build compatibility before encoding; unsupported combinations fail rather than silently substituting settings.

Match source remains the default. Fixed and Maximum retain their existing behavior; quality-based VBR uses `--bitrate-mode vbr --quality 1` for native AAC (0.1–5, default 1), or `--encoder libfdk_aac --bitrate-mode vbr --quality 3` for FDK AAC-LC (1–5, default 3). Higher quality generally uses more bits. Output size is content-dependent, not a fixed estimate. Existing explicit `--bitrate 64k` commands still choose Fixed.

Enable **Preserve compatible original AAC audio without re-encoding** in Preferences or use `--preserve-aac` to opt in. If this option is not selected, the selected encoding settings will apply. The review explains copy eligibility and any required re-encoding; compatible AAC in MP4-family containers can be remuxed, and multiple tracks require matching AAC configuration and verified contiguous, full-duration packets without priming, padding or gaps. When that cannot be established, AAC tracks are decoded separately before the new encode so track boundaries remain accurate. Very large selections may need temporary decoded PCM storage. Existing M4B chapter and metadata edits always stream-copy. A failed copy stops rather than automatically encoding; review the settings before retrying. Source files are unchanged.
