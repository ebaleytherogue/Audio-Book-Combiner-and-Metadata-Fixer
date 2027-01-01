# Audiobook Combiner and Metadata Fixer

![Audiobook Combiner and Metadata Fixer](Audiobook-Combiner-and-Metadata-Fixer.png)

This project provides tools for combining audiobook tracks, correcting M4B metadata, adding chapter markers, and extracting embedded video subtitles. It includes a portable Windows desktop app, a cross-platform Python command-line tool, and two Windows batch tools.

## GitHub Community Discussions for this project

See [this project's discussions](https://github.com/ebaleytherogue/Audio-Book-Combiner-and-Metadata-Fixer/discussions) to view or join the conversation!

## Development Roadmap

View planned features, upcoming releases and development progress
on the [Project Roadmap](https://github.com/users/ebaleytherogue/projects/1/views/2).

**Optional components:** FFmpeg and FFprobe are needed for media processing, but you do not need every supported encoder or external component. Only obtain additional components if you want the specific functionality they provide. Native AAC, including quality-based VBR, does not require FDK AAC. See [FFmpeg installation and advanced encoder setup](FFmpeg_Installation_and_Advanced_Encoder_Setup.md) for required files, optional acquisition and setup instructions.

## Choose a tool

| What you want to do | Tool |
|---|---|
| Combine multiple audio files into one chaptered M4B | Windows app, Python command-line tool, or Windows batch combiner |
| Correct tags on an existing M4B | Windows app, Python command-line tool, or Windows batch metadata fixer |
| Add researched, periodic, or manually mapped chapters to an audio file | Windows app or Python command-line tool |
| Process a folder of audiobooks for chapter markers | Windows app or Python command-line tool |
| Extract embedded video subtitles to SRT | Windows app or Python command-line tool |

## Windows desktop app

The portable Windows app provides four guided workflows:

- **Combine audio files** — Choose an audiobook folder, review the audio file order and proposed tags, and create a chaptered M4B.
- **Fix M4B metadata** — Review and correct the tags on an existing M4B. The app creates a backup before replacing the original.
- **Add chapter markers** — Create a chaptered M4B from one audio file or process a folder of books using online chapter lookup, periodic markers, or manual CSV maps.

- **Extract subtitles** - Select embedded text subtitle tracks from a video and export individual SRT files.

The app includes preferences for incoming and output folders, Subtitle Extractions, FFmpeg and FFprobe locations, audio encoding, and processing display options. The combine, chapter and subtitle workflows leave their source media unchanged. Existing output files are not overwritten.

Under **File > Preferences > Audio Encoding**, choose native AAC or Fraunhofer FDK AAC (if the configured FFmpeg supports it), and set a default target bitrate from the presets or enter a custom 8–512 kbps value. Native AAC-LC with Match source bitrate remains the default; 96 kbps is the remembered Fixed/Maximum target, not the default mode. The final review shows the settings used for re-encoding; existing M4B chapter and metadata edits still stream-copy audio without changing its bitrate.

Download the portable app from [GitHub Releases](https://github.com/ebaleytherogue/Audio-Book-Combiner-and-Metadata-Fixer/releases). For installation and workflow instructions, see [README-Windows.md](README-Windows.md). To build the app from source, see [BUILD-WINDOWS.md](BUILD-WINDOWS.md). Contributors can run the automated tests using [TESTING.md](TESTING.md).

## Python command-line tool

The Python command-line tool works on Windows, macOS, and Linux. It supports:

- **Combining audio** — Recursively find supported audio files in a book folder, sort them in natural order, and combine them into a chaptered M4B.
- **Fixing metadata** — Correct the tags on an M4B while preserving its audio and existing chapters. The original is kept as a backup.
- **Adding chapters to one file** — Use a CSV chapter map or generate periodic navigation markers.
- **Batch chapter processing** — Process a folder and its subfolders using online chapter research, periodic markers, or per-book CSV maps.

- **Subtitle extraction** - List embedded subtitle tracks and extract selected streams or all compatible text tracks as SRT.

The chapter workflow can also create edition research notes to help identify the exact recording. For online matching, it sends detected title, author, narrator, runtime, language, and any ISBN or ASIN supplied in the notes to the AudioSilo Meta service. Chapter timings are retrieved only after you select and confirm a matching recording.

### Requirements

- Python 3.10 or later
- FFmpeg and FFprobe available on your `PATH`

The command-line tool uses Python’s standard library; no third-party Python packages are required. On macOS and Linux, use `python3` if `python` does not run Python 3.

### Example commands

Combine a folder of audio files:

```text
python audiobook_chapters.py combine "D:\Audiobooks\Incoming\Book Audio" --title "Book Title" --author "Author Name" --output "D:\Audiobooks\Output\Book Title.m4b"
```

Correct the metadata on an existing M4B:

```text
python audiobook_chapters.py fix-metadata "D:\Audiobooks\Incoming\Book.m4b" --title "Book Title" --author "Author Name" --year 2024
```

Add chapters to one audio file using a CSV map:

```text
python audiobook_chapters.py add-chapters "Book.mp3" --incoming-dir "D:\Audiobooks\Incoming" --output-dir "D:\Audiobooks\Output" --chapter-map "Book.chapters.csv"
```

Batch-create periodic chapter markers:

```text
python audiobook_chapters.py batch-add-chapters "D:\Audiobooks\Incoming" --mode interval --interval-minutes 15 --output-dir "D:\Audiobooks\Output"
```

For full setup instructions, options, and examples, see:

- [macOS command-line guide](README-Mac.md)
- [Linux command-line guide](README-Linux.md)

Run `python audiobook_chapters.py --help` for the available commands. For help on a specific command, add `--help` after its name, such as `python audiobook_chapters.py batch-add-chapters --help`.

### Choose an AAC encoder and bitrate

The `combine`, `add-chapters`, and `batch-add-chapters` commands accept `--encoder aac` or `--encoder libfdk_aac` and `--bitrate 128k` (selects Fixed bitrate). With no bitrate arguments, Match source bitrate is the default. Use `--bitrate-mode maximum --bitrate 96k` to cap the target, or `--bitrate-mode match` explicitly. For example:

```text
python audiobook_chapters.py combine "Book Audio" --author "Author Name" --encoder libfdk_aac --bitrate 128k
```

Run `ffmpeg -hide_banner -encoders` to check the installed build. FDK AAC requires an FFmpeg build compiled with `libfdk_aac`; it is optional and is not distributed with this application. See [FFmpeg's encoder documentation](https://ffmpeg.org/ffmpeg-codecs.html#libfdk_005faac). Use `--ffmpeg` to select a compatible executable and `--ffprobe` to select its probe executable. Unavailable encoders and invalid bitrate values are rejected before audio encoding; no alternate encoder is silently substituted. Actual AAC bitrate and supported rate/channel combinations depend on the encoder and input. These settings do not affect stream-copy M4B operations or subtitle extraction.

## Windows batch tools

The repository also includes two Windows batch tools:

- `Audiobook_Combiner_FIXED_v3.bat` combines multiple audio files into one M4B, creating a chapter from each source file.
- `M4B_Metadata_Fixer_v2.bat` corrects tags on an existing M4B while preserving its audio and chapters and creating a backup.

See [Audiobook_Tools_User_Guide.md](Audiobook_Tools_User_Guide.md) for their setup, instructions, and limitations.
The legacy BAT combiner retains its original native AAC/96 kbps behavior; use the Windows app or Python CLI to choose a different encoder or bitrate.

## Supported audio and safeguards

The tools use FFmpeg and FFprobe for media processing. Supported source formats include MP3, M4A, AAC, WAV, FLAC, OGG, OPUS, WMA, and M4B where applicable.

The combine and chapter workflows create new output files and leave their source audio untouched. They check for existing outputs rather than overwriting them. Metadata-fixing workflows preserve the audio and chapters and create a backup before replacing the original M4B.

## Platform availability

- The desktop app and batch files are for Windows.
- The Python command-line tool supports Windows, macOS, and Linux.
- macOS and Linux desktop apps are not currently provided.

## Project information

See [AI_Disclosure.md](AI_Disclosure.md) for information about the project’s development.

## Extract video subtitles

Create the destination folder first. List tracks, then select the absolute stream indexes shown by the listing (the numbers are examples).

```text
python audiobook_chapters.py list-subtitles "Movie (Extended).mp4"
python audiobook_chapters.py extract-subtitles "Movie (Extended).mp4" --streams 2 4 --output-dir "D:/Subtitles"
```

Use `--all` instead of `--streams` for every compatible text track. Use `--title` to override the movie/show name, otherwise the video filename stem is retained, including edition or episode identifiers. Outputs use `Movie_Track Name.srt`; duplicate track names receive suffixes and existing outputs are skipped. The CLI returns a nonzero exit status when a requested extraction fails or is skipped.

MP4, MKV, M4V, MOV, AVI, TS, M2TS, WebM and other FFmpeg-readable video containers are supported when they contain compatible text subtitles. SubRip, MOV_TEXT, ASS, SSA and WebVTT can be converted to UTF-8 SRT; styling and positioning may be lost. Image-based PGS, VobSub and DVB subtitles require OCR and are not converted by this feature. Extraction is local and leaves the source video unchanged.

See [ChangeLog.md](ChangeLog.md) for user-facing release history.

### AAC profiles, VBR and original-audio preservation (v1.2.0)

Native AAC defaults to AAC-LC. A compatible user-supplied FDK AAC build can use AAC-LC (`--profile aac_low`), HE-AAC v1 (`aac_he`) or stereo HE-AAC v2 (`aac_he_v2`). HE-AAC v2 does not upmix mono. FDK VBR is experimental and restricted to AAC-LC. The application checks actual source/build compatibility before encoding; unsupported combinations fail rather than silently substituting settings.

Match source remains the default. Fixed and Maximum retain their existing behavior; quality-based VBR uses `--bitrate-mode vbr --quality 1` for native AAC (0.1–5, default 1), or `--encoder libfdk_aac --bitrate-mode vbr --quality 3` for FDK AAC-LC (1–5, default 3). Higher quality generally uses more bits. Output size is content-dependent, not a fixed estimate. Existing explicit `--bitrate 64k` commands still choose Fixed.

Enable **Preserve compatible original AAC audio without re-encoding** in Preferences or use `--preserve-aac` to opt in. If this option is not selected, the selected encoding settings will apply. The review explains copy eligibility and any required re-encoding; compatible AAC in MP4-family containers can be remuxed, and multiple tracks require matching AAC configuration and verified contiguous, full-duration packets without priming, padding or gaps. When that cannot be established, AAC tracks are decoded separately before the new encode so track boundaries remain accurate. Very large selections may need temporary decoded PCM storage. Existing M4B chapter and metadata edits always stream-copy. A failed copy stops rather than automatically encoding; review the settings before retrying. Source files are unchanged.
