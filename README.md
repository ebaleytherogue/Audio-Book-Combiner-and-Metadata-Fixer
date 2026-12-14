# Audio Book Combiner and Metadata Fixer

> **Windows desktop app available:** This project includes a portable Windows app. For instructions on using it, read [README-Windows.md](README-Windows.md). To build the app from source, see [BUILD-WINDOWS.md](BUILD-WINDOWS.md). Most users will want to simply download the built application from the Releases are on GitHub.
>
> ![Audio Book Combiner and Metadata Fixer](Audio-Book-Combiner-and-Metadata-Fixer.png)

This repository contains Windows batch tools for combining audiobook tracks
and fixing M4B metadata, a cross-platform Python command-line tool for adding
embedded chapter markers, and a Windows desktop app. See
[README-Windows.md](README-Windows.md) for the portable app and
[BUILD-WINDOWS.md](BUILD-WINDOWS.md) for build instructions.

## Add chapters to an audio file

The chapter tool creates a new M4B and leaves the source audio untouched. It
uses embedded M4B chapters in the same FFmpeg metadata format as the existing
combiner.

### Requirements

- Python 3.10 or later
- FFmpeg and FFprobe installed and available on `PATH`

The command-line tool uses only Python's standard library. Its `combine`,
`fix-metadata`, and chapter commands work from Windows PowerShell or Command
Prompt, macOS Terminal, and a Linux shell. On macOS or Linux, use `python3` if
the `python` command does not point to Python 3.

### 1. Create edition research notes

Copy the project's Markdown template and fill in whatever details are known:

```text
python audiobook_chapters.py init-notes "Book Research.md" --incoming-dir "D:\Audiobooks\Incoming"
```

The notes help identify the exact audiobook edition when researching chapter
titles and timing online. They are optional for processing. When supplied to
`add-chapters`, a copy is saved beside the output for reference.

### 2. Create a chapter map

For verified story chapters, make a UTF-8 CSV with `start,title` columns. The
first chapter must start at zero; each later row is the start of the next
chapter. The tool uses the next start time as the previous chapter's end, and
the audio duration as the final chapter's end.

```csv
start,title
00:00:00.000,Opening
00:12:37.500,Chapter 1
00:29:11.000,Chapter 2
```

Times may be `HH:MM:SS.mmm`, `MM:SS.mmm`, or seconds. To make a starter map
with evenly spaced navigation points instead, choose an interval in minutes:

```text
python audiobook_chapters.py make-map "Long Book.mp3" --interval-minutes 15
```

If the audio is in a separate Incoming books folder, pass that folder and just
the file name. The generated map is saved beside the audio:

```text
python audiobook_chapters.py make-map "Long Book.mp3" --incoming-dir "D:\Audiobooks\Incoming" --interval-minutes 15
```

Review or edit the generated CSV before creating the M4B.

### 3. Create the chaptered M4B

```text
python audiobook_chapters.py add-chapters "Long Book.mp3" --incoming-dir "D:\Audiobooks\Incoming" --output-dir "D:\Audiobooks\Output" --chapter-map "Long Book.chapters.csv" --notes "Book Research.md"
```

Relative audio, chapter-map, and notes paths are looked up in Incoming first
when that option is supplied. Absolute paths remain valid. Without
`--output-dir`, output is placed beside the input; an explicit `--output`
filename takes precedence over `--output-dir`. The tool refuses to overwrite
existing files and asks for `CREATE` before processing. If the input already
has embedded chapters, it first asks you to review the source and type
`REVIEWED`. Use `--yes` to skip these prompts in a scripted workflow. An M4B input is
stream-copied without audio re-encoding. Other supported audio inputs are
encoded to AAC at 96 kbps by default; change this with `--bitrate` (for example,
`--bitrate 128k`). The source file is never modified.

The command verifies that the output contains audio and the expected chapter
titles and boundaries. Test the resulting file in the players you use before
replacing an audiobook in your library.

### Process a folder of audiobooks

`batch-add-chapters` recursively finds supported audio files and mirrors their
relative folder paths under the output directory. For periodic markers, one
interval is used for every book:

```text
python audiobook_chapters.py batch-add-chapters "D:\Audiobooks\Incoming" --mode interval --interval-minutes 15 --output-dir "D:\Audiobooks\Output"
```

Choose `--mode internet` to search and confirm an exact recording for each
book. If a per-book `<name>.research-notes.md` exists beside the audio, its
edition details are included in that lookup. Choose `--mode manual` to use
each book's `<name>.chapters.csv`; the app's folder workflow can create those
maps and open each one for editing. Outputs already present are skipped.

Before method preparation, the command lists each file's embedded chapter
count. Files that already have chapters or could not be inspected are excluded
by default. Enter file numbers to choose a different set, or `ALL` to include
every file. Review any selected incoming book that already has chapters before
creating a new chaptered copy.

After the main Internet batch finishes, the CLI offers periodic-marker
fallback for books whose online search or chapter retrieval failed. You can
choose a subset and one interval. Books you intentionally skipped and books
with successful online maps are left out.

The online lookup uses the public AudioSilo Meta API over HTTPS. The CLI sends
detected title, author, narrator, runtime, language, and optional ISBN/ASIN
identifiers for matching; chapter timings are retrieved only after the user
selects and confirms a recording.

### Commands

```text
python audiobook_chapters.py --help
python audiobook_chapters.py init-notes --help
python audiobook_chapters.py make-map --help
python audiobook_chapters.py add-chapters --help
python audiobook_chapters.py batch-add-chapters --help
```

The `combine` and `fix-metadata` subcommands are also available for command-line users. Run `python audiobook_chapters.py combine --help` or `python audiobook_chapters.py fix-metadata --help` for their options.

## Existing Windows tools

- `Audiobook_Combiner_FIXED_v3.bat` combines multiple audio files into an M4B.
- `M4B_Metadata_Fixer_v2.bat` updates tags on an existing M4B.

See [Audiobook_Tools_User_Guide.md](Audiobook_Tools_User_Guide.md) for their
Windows workflows.
