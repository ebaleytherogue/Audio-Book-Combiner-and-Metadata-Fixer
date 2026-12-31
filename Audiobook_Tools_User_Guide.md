# Audiobook Combiner & Metadata Fixer
## User Guide - Version 3 Combiner / Version 2 Metadata Fixer / Chapter Tool

**Platform:** Windows 11  
**Required software:** FFmpeg and FFprobe  
**Script files:**
- `Audiobook_Combiner_FIXED_v3.bat`
- `M4B_Metadata_Fixer_v2.bat`

**Optional components:** FFmpeg and FFprobe are needed for media processing, but you do not need every supported encoder or external component. Only obtain additional components if you want the specific functionality they provide. Native AAC, including quality-based VBR, does not require FDK AAC. See [FFmpeg installation and advanced encoder setup](FFmpeg_Installation_and_Advanced_Encoder_Setup.md) for required files, optional acquisition and setup instructions.

## Table of Contents

1. [What the Two Scripts Do](#1-what-the-two-scripts-do)
2. [Before You Begin](#2-before-you-begin)
3. [Using the Audiobook Combiner](#3-using-the-audiobook-combiner)
4. [Using the M4B Metadata Fixer](#4-using-the-m4b-metadata-fixer)
5. [Adding Chapters to an Existing Audio File](#5-adding-chapters-to-an-existing-audio-file)
6. [Which Tool Should I Use?](#6-which-tool-should-i-use)
7. [Troubleshooting](#7-troubleshooting)
8. [Recommended Workflow](#8-recommended-workflow)
9. [Script Version Reference](#9-script-version-reference)

---

## 1. What the Two Scripts Do

These scripts perform two different jobs.

### Audiobook Combiner — v3

Use this when an audiobook consists of **multiple audio files** and you want one `.m4b` audiobook containing chapters.

The combiner:
- Finds audio files in the selected book folder and its subfolders.
- Sorts them in natural numerical order.
- Combines them into a single M4B audiobook.
- Creates a chapter for each original audio file.
- Encodes the audio as AAC at 96 kbps.
- Adds book title, author, album, genre, and year metadata.
- Places the completed M4B in the parent folder.
- Leaves the original audio files untouched.

### M4B Metadata Fixer — v2

Use this when you **already have a single M4B file**, but its metadata is incorrect, incomplete, or missing.

The fixer:
- Identifies the title and year from the filename.
- Identifies the author from the containing folder.
- Corrects the audiobook's embedded metadata.
- Preserves the audio without re-encoding.
- Preserves existing chapters.
- Preserves embedded cover art when present.
- Creates a backup of the original file.

**Important:** The fixer does not merge audio files, and the combiner is not intended for correcting an already-combined M4B.

---

## 2. Before You Begin

### FFmpeg installation

For the Windows app and CLI, use the installed FFmpeg/FFprobe programs on PATH or configure their paths; see [FFmpeg installation and advanced encoder setup](FFmpeg_Installation_and_Advanced_Encoder_Setup.md). The legacy BAT scripts below instead expect these paths:

`C:\apps\ffmpeg\bin\ffmpeg.exe`

`C:\apps\ffmpeg\bin\ffprobe.exe`

This is the installation location we previously configured.

### Prepare the BAT files

Extract both BAT files from the `.7z` archive into a convenient folder, such as:

`C:\apps\Audiobook Tools\`

Do not attempt to execute them from inside the archive preview.

### Recommended library organization

Our successful library arrangement was:

```text
H:\DLNA_Media\Books\Audiobooks\
    Anne Rice\
        2002 - Blackwood Farm.m4b
        2003 - Blood Canticle.m4b
        2009 - Angel Time.m4b

    Peter F. Hamilton\
        Book Title.m4b
```

Keep finished M4Bs directly inside their author's folder. This arrangement worked with both Jellyfin and the Volume audiobook player.

---

## 3. Using the Audiobook Combiner

### Example: A multi-file audiobook

Suppose you have:

```text
H:\DLNA_Media\Books\Audiobooks\
    Anne Rice\
        1982 - Cry to Heaven (read by Ray Hagen)\
            1_ Part I\
                Chapter 01.mp3
                Chapter 02.mp3
            2_ Part II\
                Chapter 01.mp3
                Chapter 02.mp3
            ...
            8_ Afterword.mp3
```

You do not need to move the chapter files out of their subfolders.

### Step-by-step instructions

**Step 1 — Find the source book folder.**

Open Windows File Explorer and locate the folder containing the original audio files.

**Step 2 — Drag the entire book folder onto the BAT file.**

Drag:

`1982 - Cry to Heaven (read by Ray Hagen)`

onto:

`Audiobook_Combiner_FIXED_v3.bat`

Drag the **folder**, not an individual MP3.

**Step 3 — Review the metadata.**

The script examines the folder name and proposes metadata.

For this example:

| Field | Value |
|---|---|
| Title | Cry to Heaven |
| Author | Anne Rice |
| Year | 1982 |
| Album | Cry to Heaven |

The author is suggested from the parent folder.

Press **Enter** to accept the suggested author, or type a replacement author name.

If the parent folder has a generic name such as `Audiobooks`, the script asks you to enter the author manually.

**Step 4 — Inspect the audio-file order.**

The script displays the files it intends to combine.

Verify that the chapters appear in the correct order.

It uses natural sorting, meaning Chapter 2 comes before Chapter 10, even if the filenames do not have leading zeros.

It also sorts using the relative folder paths, allowing numbered Part I, Part II, etc. folders to remain intact.

**Step 5 — Confirm the operation.**

When satisfied, type:

`COMBINE`

and press Enter.

**Step 6 — Wait for FFmpeg to finish.**

FFmpeg will encode the audio into AAC and assemble the M4B.

Long audiobooks can take considerable time.

Do not close the command window during processing.

**Step 7 — Find the finished audiobook.**

The output is written **one folder level above** the source book folder.

For example:

```text
Anne Rice\
    1982 - Cry to Heaven.m4b

    1982 - Cry to Heaven (read by Ray Hagen)\
        1_ Part I\
        2_ Part II\
        ...
```

The source folder remains untouched.

**Step 8 — Verify the result.**

Open the M4B in VLC, Jellyfin, or Volume.

Check that:
- The audiobook plays.
- The beginning and ending sound correct.
- The duration looks reasonable.
- Chapters are present and in order.
- The title and author are correct.

Only after successful verification should you consider deleting the original multi-file source folder.

### Supported source formats

The combiner searches for:

`.mp3`, `.m4a`, `.aac`, `.wav`, `.flac`, `.ogg`, `.opus`, `.wma`

It requires at least two audio files.

It does not directly process `.zab` archives or existing `.m4b` files.

### Important limitations

- Each original audio file becomes one chapter. It does not automatically detect chapter boundaries inside a single audio file.
- It re-encodes the audio to AAC at 96 kbps.
- It does not preserve embedded cover artwork from the source files.
- It will not overwrite an existing output M4B with the same filename.
- A misleading folder name can produce an incorrect inferred title or year.

---

## 4. Using the M4B Metadata Fixer

### When to use it

Use the fixer when an existing M4B:
- Displays an incorrect title.
- Has no author information.
- Has an incorrect album name.
- Is missing its publication year.
- Needs consistent audiobook metadata for Jellyfin or Volume.

### Step-by-step instructions

**Step 1 — Place the M4B directly inside its author's folder.**

For example:

```text
H:\DLNA_Media\Books\Audiobooks\
    Anne Rice\
        2003 - Blood Canticle.m4b
```

This is important because the fixer determines the author from the M4B's immediate parent folder.

**Step 2 — Check the filename.**

The recommended filename format is:

`YYYY - Book Title.m4b`

Examples:

`2002 - Blackwood Farm.m4b`

`2003 - Blood Canticle.m4b`

`2009 - Angel Time.m4b`

The leading four-digit year becomes the embedded date metadata.

The script also removes trailing parenthetical information, such as `(VC10 - read by David Pittu)`, when deriving the title.

**Step 3 — Drag the M4B onto the fixer BAT.**

Drag:

`2003 - Blood Canticle.m4b`

onto:

`M4B_Metadata_Fixer_v2.bat`

Drag the **file**, not its folder.

**Step 4 — Review the proposed metadata.**

For this example, the script should derive:

| Field | Value |
|---|---|
| Title | Blood Canticle |
| Artist | Anne Rice |
| Album Artist | Anne Rice |
| Album | Blood Canticle |
| Year | 2003 |
| Genre | Audiobook |
| Media Type | 2 |

Unlike the combiner, the fixer relies on the parent folder for the author and does not provide the same author-override dialog.

**Step 5 — Confirm the operation.**

Type:

`FIX`

and press Enter.

**Step 6 — Wait for completion.**

The fixer copies the existing audio streams into a new M4B with corrected metadata.

It does **not** re-encode the audio, so processing is usually much faster than running the combiner.

**Step 7 — Inspect the results.**

The corrected audiobook retains its original filename.

The fixer also creates a backup with a name resembling:

`2003 - Blood Canticle.before-metadata-fix.bak.m4b`

The backup contains the original file from before the metadata correction.

**Step 8 — Verify and clean up.**

Test the corrected M4B in Jellyfin and Volume.

Confirm the chapter list, audio playback, and metadata.

Once satisfied, you can delete the `.before-metadata-fix.bak.m4b` backup to reclaim disk space.

### Important limitations

- It handles one M4B at a time.
- It does not merge separate audio files.
- It cannot correct the author automatically if the parent folder is incorrectly named.
- It does not restore chapters that never existed.
- It does not recover missing audio or improve audio quality.
- It does not overwrite the original without first making a backup.

---

## 5. Adding Chapters to an Existing Audio File

The Windows app also offers this workflow from its home screen. It can process
one file or recursively process a folder of audiobooks, with a choice of
online chapter lookup, one shared periodic-marker interval, or an individual
manual CSV map for each book. Folder mode mirrors the source subfolders under
the chosen output directory. The app checks for existing chapters first. A
single-file run prompts you to review an already-chaptered source; folder mode
lists each file's chapter count and sets files that already have chapters to
Skip by default. You can open a selected source in its default player and opt
in to process a book if you still want a new chapter set.

Use `audiobook_chapters.py` to create a new M4B with embedded chapter markers from one audio file. It accepts supported audio such as M4B, MP3, WAV, FLAC, M4A, AAC, OGG, OPUS, and WMA. The original file remains untouched.

This command-line workflow works on Windows, macOS, and Linux. It requires Python 3.10 or later, plus FFmpeg and FFprobe on `PATH`. The tool uses no third-party Python packages. On macOS and Linux, use `python3` if `python` does not point to Python 3.

Create a per-book edition research note from the project template, then fill in the identifying details you know:

```text
python audiobook_chapters.py init-notes "Book Research.md" --incoming-dir "D:\Audiobooks\Incoming"
```

Use those notes while looking online for chapter information that matches the exact recording. For verified story chapters, create a UTF-8 CSV with `start,title` columns. The first start must be `00:00:00`; each row marks the start of a chapter. For example:

The app's Internet option searches the public AudioSilo Meta catalog using
available audio tags and details from the notes. It presents candidate
recordings for review and downloads chapter starts only after you confirm the
edition. This sends the detected title, author, narrator, runtime, language,
and any supplied ISBN/ASIN to the catalog. If no reliable match is found, use
a manual CSV or periodic markers.

When online lookup fails for selected books, the folder workflow offers a
periodic-marker fallback after the main M4B creation run completes. Choose the
books and one interval to use for them. Books you intentionally skipped and
books with successful online maps are not included.

```csv
start,title
00:00:00.000,Opening
00:12:37.500,Chapter 1
00:29:11.000,Chapter 2
```

If reliable story chapter times are unavailable, generate evenly spaced navigation points instead:

```text
python audiobook_chapters.py make-map "Long Book.mp3" --interval-minutes 15
```

Review the map, then create the chaptered M4B:

```text
python audiobook_chapters.py add-chapters "Long Book.mp3" --incoming-dir "D:\Audiobooks\Incoming" --output-dir "D:\Audiobooks\Output" --chapter-map "Long Book.chapters.csv" --notes "Book Research.md"
```

Relative audio, chapter-map, and notes paths are looked up in Incoming first. Absolute paths remain valid. Without `--output-dir`, the default output is `Long Book.chaptered.m4b` beside the input. An explicit `--output` filename overrides `--output-dir`. The tool refuses to overwrite existing files. If the input already has chapters, it first asks you to review the source and type `REVIEWED`; it then asks for a final `CREATE` confirmation and verifies the output's audio and chapter data with FFprobe. M4B input is stream-copied; other supported audio is encoded with native AAC matching the source bitrate by default unless optional compatible AAC preservation is enabled. Use `--encoder libfdk_aac` and/or `--bitrate 128k` to choose another available encoder or target bitrate. The optional research-notes file is copied beside the output for reference.

### Configurable audio encoding (Windows app and Python CLI)

Open **File > Preferences > Audio Encoding** in the Windows application. Native AAC-LC and Match source bitrate are the defaults. Optional FDK AAC is available with a compatible FFmpeg. Choose Match source, Fixed, Maximum, or Quality-based VBR. Fixed/Maximum retain 96 kbps as the initial remembered target (custom range 8-512 kbps); VBR size depends on the audio. Restore Defaults resets the encoding choices. The settings are remembered between sessions, and the review screen displays the audio handling before processing.

The app checks the configured FFmpeg executable for encoder availability. If FDK AAC is missing, the optional FDK choice is disabled; no action is required unless you want that encoder. Use **How to enable additional encoders** to open the [FFmpeg installation and advanced encoder setup](FFmpeg_Installation_and_Advanced_Encoder_Setup.md) for acquisition, configuration and verification. A previously selected encoder that becomes unavailable is never silently replaced. You can check FFmpeg in PowerShell with:

```powershell
ffmpeg -hide_banner -encoders | Select-String 'aac'
```

FDK AAC requires a compatible FFmpeg build; see [FFmpeg's documentation](https://ffmpeg.org/ffmpeg-codecs.html#libfdk_005faac). The application does not supply a specialized FDK-enabled binary. On macOS and Linux, use `grep aac` instead of `Select-String 'aac'`.

The Python CLI supports `--encoder aac` or `--encoder libfdk_aac` and `--bitrate 128k` for `combine`, `add-chapters`, and `batch-add-chapters` (including periodic-marker fallback). For example:

```text
python audiobook_chapters.py combine "Book Audio" --author "Author Name" --encoder libfdk_aac --bitrate 128k
```

Use `--bitrate-mode maximum --bitrate 96k` to cap the requested target, or `--bitrate-mode match` (default with no `--bitrate`). See README-Windows.md for the mode definitions, estimates, unknown-rate handling, and combined-track averaging. These controls only apply when encoding audio. Existing M4B chapter and metadata edits stream-copy audio; subtitle extraction is unaffected. Bitrate is a target, and supported rate/channel combinations vary by encoder. Higher rates cannot restore audio quality already lost to compression. The legacy standalone BAT combiner described in sections 1–3 still uses native AAC at 96 kbps.

For complete command help, run `python audiobook_chapters.py --help`. Full setup and command examples are in [README.md](README.md).

For folder processing from the command line, run `batch-add-chapters` with
`--mode internet`, `--mode interval`, or `--mode manual`; see the complete
examples in [README.md](README.md).

## 6. Which Tool Should I Use?

| Situation | Use |
|---|---|
| Book contains multiple audio chapter files | Combiner v3 |
| Book has multiple numbered subfolders containing audio | Combiner v3 |
| Book has one audio file that needs chapter markers | `audiobook_chapters.py` |
| Book already has one M4B but wrong metadata | Metadata Fixer v2 |
| M4B has no author or year | Metadata Fixer v2 |
| M4B is already working perfectly | Neither |
| ZAB archive contains one M4B | Extract M4B; use fixer or chapter tool only if needed |

---

## 7. Troubleshooting

### Combiner says there are too few audio files

Verify that the source folder contains at least two supported audio files.

An existing single M4B is not a valid combiner input.

### Combiner reports that the output already exists

The combiner intentionally refuses to overwrite an existing output file.

Inspect the existing M4B before proceeding. Rename or relocate it only if you know it is safe.

### Chapters are out of order

Check the source-order preview before typing `COMBINE`.

If necessary, rename the source audio files or folders so that their numerical ordering is unambiguous, then restart the script.

### Author is incorrect

For the combiner, type the correct author when the metadata prompt appears.

For the fixer, move the M4B into the correct author's folder before running it.

### The audiobook appears in Jellyfin but not Volume

Our earlier troubleshooting established that placing M4Bs directly in the author folder resolved discovery problems for Blood Canticle.

Check the folder hierarchy first, then rescan the Jellyfin library.

### The BAT cannot find FFmpeg

Confirm that these files exist:

```text
C:\apps\ffmpeg\bin\ffmpeg.exe
C:\apps\ffmpeg\bin\ffprobe.exe
```

The cross-platform chapter tool looks for `ffmpeg` and `ffprobe` on `PATH` by default. If they are installed elsewhere, supply their executable paths with `--ffmpeg` and `--ffprobe`.

### Can I delete the original files?

Yes, but only after verifying the completed audiobook.

The combiner does not delete source files. The metadata fixer creates a backup that can be deleted after successful verification.

---

## 8. Recommended Workflow

For every new audiobook:

1. Place the source folder inside the correct author's folder.
2. If it contains multiple audio files, run the **Combiner v3**.
3. Inspect the proposed author and chapter order.
4. Type `COMBINE` and wait.
5. Test the completed M4B in Jellyfin and Volume.
6. Delete the old source folder only after confirming the output is good.
7. If you instead receive an existing M4B with poor metadata, run the **Metadata Fixer v2**.
8. If a single audio file has no useful chapters, prepare a chapter map and run `audiobook_chapters.py`.
9. Verify the corrected M4B and remove its backup when satisfied.

**Golden rule:** Never delete the original audio until you have verified the replacement.

---

## 9. Script Version Reference

| Script | Version | Confirmation |
|---|---|---|
| Audiobook_Combiner_FIXED_v3.bat | v3 | `COMBINE` |
| M4B_Metadata_Fixer_v2.bat | v2 | `FIX` |

These are the versions we successfully used for the Anne Rice audiobook library project.

The v3 combiner was successfully tested on *Angel Time*, with playback and chapters confirmed in both Jellyfin and Volume.

The v2 metadata fixer was successfully tested on *Blood Canticle*, correcting its metadata while preserving all 31 chapters.

**End of User Guide**

### AAC profiles, VBR and original-audio preservation (v1.2.0)

Native AAC defaults to AAC-LC. A compatible user-supplied FDK AAC build can use AAC-LC (`--profile aac_low`), HE-AAC v1 (`aac_he`) or stereo HE-AAC v2 (`aac_he_v2`). HE-AAC v2 does not upmix mono. FDK VBR is experimental and restricted to AAC-LC. The application checks actual source/build compatibility before encoding; unsupported combinations fail rather than silently substituting settings.

Match source remains the default. Fixed and Maximum retain their existing behavior; quality-based VBR uses `--bitrate-mode vbr --quality 1` for native AAC (0.1–5, default 1), or `--encoder libfdk_aac --bitrate-mode vbr --quality 3` for FDK AAC-LC (1–5, default 3). Higher quality generally uses more bits. Output size is content-dependent, not a fixed estimate. Existing explicit `--bitrate 64k` commands still choose Fixed.

Enable **Preserve compatible original AAC audio without re-encoding** in Preferences or use `--preserve-aac` to opt in. If this option is not selected, the selected encoding settings will apply. The review explains copy eligibility and any required re-encoding; compatible AAC in MP4-family containers can be remuxed, and multiple tracks require matching AAC configuration and verified contiguous, full-duration packets without priming, padding or gaps. When that cannot be established, AAC tracks are decoded separately before the new encode so track boundaries remain accurate. Very large selections may need temporary decoded PCM storage. Existing M4B chapter and metadata edits always stream-copy. A failed copy stops rather than automatically encoding; review the settings before retrying. Source files are unchanged.
