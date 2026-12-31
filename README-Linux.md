# Audiobook Combiner and Metadata Fixer on Linux

This guide covers the project's **command-line tools** on Linux. The portable desktop app and the `.bat` launchers are Windows-only. The Python command-line tool supports combining audio, fixing M4B metadata, creating or batch-processing chaptered audiobooks, and extracting embedded video subtitles.

**I am willing to tackle creating a LINUX GUI if users show interest.** If so, start or join a discussion over in [the discussions section](https://github.com/ebaleytherogue/Audio-Book-Combiner-and-Metadata-Fixer/discussions)

## What you need

- A supported Linux distribution and a terminal
- Python 3.10 or later
- FFmpeg and FFprobe available on your `PATH`
- A local copy of this repository

FFmpeg provides both the `ffmpeg` and `ffprobe` programs; FFprobe is not a separate Python package. See [FFmpeg's download page](https://ffmpeg.org/download.html) for distribution package sources. Some Linux distributions split multimedia codecs into separate packages or repositories, so encoder availability can vary.

**Optional components:** FFmpeg and FFprobe are needed for media processing, but you do not need every supported encoder or external component. Only obtain additional components if you want the specific functionality they provide. Native AAC, including quality-based VBR, does not require FDK AAC. See [FFmpeg installation and advanced encoder setup](FFmpeg_Installation_and_Advanced_Encoder_Setup.md) for required files, optional acquisition and setup instructions.

## 1. Install Python and FFmpeg

Use the package manager for your distribution. These examples install the system Python and FFmpeg packages on common distributions.

### Ubuntu or Debian

```bash
sudo apt update
sudo apt install python3 ffmpeg
```

### Fedora

```bash
sudo dnf install python3 ffmpeg-free
```

Fedora's `ffmpeg-free` package may have codec limitations. If the AAC encoder is unavailable, use an FFmpeg package source appropriate for your Fedora version that includes AAC encoding, then check the encoder as described below.

### Arch Linux

```bash
sudo pacman -Syu python ffmpeg
```

After installation, confirm Python is version 3.10 or later and that both FFmpeg programs run:

```bash
python3 --version
ffmpeg -version
ffprobe -version
```

If your distribution's Python is older than 3.10, install a newer Python using that distribution's documented method. The project does not require third-party Python packages or a virtual environment.

## 2. Get the project files

Download and extract the repository ZIP from GitHub, or clone the repository if you use Git. Change to the extracted project directory. For example:

```bash
cd "$HOME/Downloads/Audiobook Combiner and Metadata Fixer"
```

Use the actual folder location on your system. Confirm that `audiobook_chapters.py` is in the current directory:

```bash
pwd
ls
```

## 3. Check the available commands

Run these from the project folder. Use `python3` on Linux:

```bash
python3 audiobook_chapters.py --help
python3 audiobook_chapters.py combine --help
python3 audiobook_chapters.py fix-metadata --help
python3 audiobook_chapters.py init-notes --help
python3 audiobook_chapters.py make-map --help
python3 audiobook_chapters.py add-chapters --help
python3 audiobook_chapters.py batch-add-chapters --help
```

## Combine a folder of audio files

The `combine` command searches a source folder and its subfolders for supported audio files. It creates a new M4B and chapter markers based on the files' playback order. Review that order before continuing.

```bash
python3 audiobook_chapters.py combine "/path/to/Book Audio" --title "Book Title" --author "Author Name"
```

You can choose a year, output filename, or encoding bitrate:

```bash
python3 audiobook_chapters.py combine "/path/to/Book Audio" \
  --title "Book Title" \
  --author "Author Name" \
  --year 2024 \
  --output "/path/to/Output/Book Title.m4b" \
  --bitrate 128k
```

The default encoder is native AAC (`aac`) and the default mode matches the source audio bitrate. The command asks you to confirm before combining and will not overwrite an existing output. `--yes` skips the confirmation prompt.

The `combine`, `add-chapters`, and `batch-add-chapters` commands accept `--encoder aac` or `--encoder libfdk_aac` plus `--bitrate 128k` (custom targets: 8–512 kbps). For example, append `--encoder libfdk_aac --bitrate 128k` to select Fraunhofer FDK AAC. Check `ffmpeg -hide_banner -encoders | grep aac` first; some builds do not include FDK AAC. Configure a compatible executable with `--ffmpeg /path/to/ffmpeg` if needed. See [FFmpeg's FDK AAC documentation](https://ffmpeg.org/ffmpeg-codecs.html#libfdk_005faac) for build requirements. Specify `--bitrate-mode maximum --bitrate 96k` to cap the requested target, or `--bitrate-mode match` to match the source. The tool will not silently substitute another encoder. Actual supported rates depend on source and encoder.

## Fix the tags on an existing M4B

`fix-metadata` creates a corrected copy while preserving the audio and existing chapters. Keep the source file as a backup until you have checked the output.

```bash
python3 audiobook_chapters.py fix-metadata "/path/to/Original.m4b" \
  --title "Book Title" \
  --author "Author Name" \
  --year 2024
```

By default, the corrected file is written alongside the source. The command asks before creating it and refuses to overwrite an existing file. `--yes` skips the confirmation prompt.

## Add story chapters from a CSV map

Create a UTF-8 CSV file with `start,title` columns. The first chapter must start at zero. Each later start time marks the beginning of the next chapter; the tool uses the audio duration for the final chapter's end.

```csv
start,title
00:00:00.000,Opening
00:12:37.500,Chapter 1
00:29:11.000,Chapter 2
```

Times can use `HH:MM:SS.mmm`, `MM:SS.mmm`, or seconds. Save the CSV, for example, as `Book.chapters.csv`. Then create the chaptered M4B:

```bash
python3 audiobook_chapters.py add-chapters "/path/to/Book.mp3" \
  --chapter-map "/path/to/Book.chapters.csv" \
  --output-dir "/path/to/Output"
```

For an M4B input, the tool stream-copies the audio without requiring the selected AAC encoder or changing the bitrate. Other supported audio inputs use the selected encoding settings by default; opt in to compatible AAC stream copy with `--preserve-aac`. The source is not modified. The tool asks you to confirm before processing and verifies the resulting audio and chapter markers.

### Make a periodic starter map

To make navigation markers at regular intervals, generate a starter CSV and review it before use:

```bash
python3 audiobook_chapters.py make-map "/path/to/Book.mp3" --interval-minutes 15
```

The CSV is saved beside the audio file. These are evenly spaced navigation points, not researched story-chapter boundaries.

### Create edition research notes

The optional notes template can help identify the exact recording when researching chapter information:

```bash
python3 audiobook_chapters.py init-notes "/path/to/Book Research.md"
```

Pass the notes file to `add-chapters` with `--notes "/path/to/Book Research.md"` to keep a copy beside the output.

## Batch-process a folder

The batch command scans a folder recursively. It can use online chapter research, periodic navigation markers, or per-book CSV maps.

Periodic markers, using a 15-minute interval:

```bash
python3 audiobook_chapters.py batch-add-chapters "/path/to/Incoming Books" \
  --mode interval \
  --interval-minutes 15 \
  --output-dir "/path/to/Output"
```

For researched story chapters, use `--mode internet`. The command uses the public AudioSilo Meta API over HTTPS to look for a matching recording; review the candidate and confirm it before chapter data is retrieved. For per-book CSV maps named `<audio-name>.chapters.csv`, use `--mode manual`:

```bash
python3 audiobook_chapters.py batch-add-chapters "/path/to/Incoming Books" \
  --mode manual \
  --output-dir "/path/to/Output"
```

The batch workflow reports existing chapters before processing. Review files that already contain chapters before choosing to include them. Existing output files are skipped. Run `python3 audiobook_chapters.py batch-add-chapters --help` for all options.

## Verify an output

Inspect an M4B's streams, tags, and chapters with FFprobe:

```bash
ffprobe -v error -show_format -show_streams -show_chapters "/path/to/Book.m4b"
```

Then play the M4B in an audiobook player and check several chapter boundaries before adding it to your library.

## Troubleshooting

- **`python3` is not found or is too old:** Install Python 3.10 or later using your distribution's documented package source.
- **`ffmpeg` or `ffprobe` is not found:** Install the FFmpeg package using your distribution's package manager, then check your `PATH`.
- **AAC encoder is unavailable:** Run `ffmpeg -encoders | grep aac`. Install an FFmpeg build with an AAC encoder to combine or encode audio requiring conversion. M4B and optionally verified compatible AAC audio can be stream-copied.
- **A path contains spaces:** Put the full path in double quotes, as shown in the examples.
- **The command will not overwrite a file:** Choose a new output path or move the existing output first. The source file is left untouched.

## Extract subtitles from videos

Create an output folder, inspect the embedded subtitle track list, then choose the absolute stream indexes displayed in that list (example: 2 and 4).

```bash
mkdir -p "$HOME/Subtitles"
python3 audiobook_chapters.py list-subtitles "$HOME/Movies/Movie.mkv"
python3 audiobook_chapters.py extract-subtitles "$HOME/Movies/Movie.mkv" --streams 2 4 --output-dir "$HOME/Subtitles"
```

Use `--all` instead of `--streams` for all compatible text tracks. Optionally specify `--title "Movie (Extended)"` to override the filename stem. Output uses `Movie_Track Name.srt`; duplicate track names get suffixes and existing files are skipped. The source is unchanged. SRT, MOV_TEXT, ASS, SSA and WebVTT text tracks are supported, with some loss of styling or positioning. Image-based subtitles need OCR and are not supported. FFmpeg and FFprobe must be available, but no Internet access or third-party Python packages are needed.

### AAC profiles, VBR and original-audio preservation (v1.2.0)

Native AAC defaults to AAC-LC. A compatible user-supplied FDK AAC build can use AAC-LC (`--profile aac_low`), HE-AAC v1 (`aac_he`) or stereo HE-AAC v2 (`aac_he_v2`). HE-AAC v2 does not upmix mono. FDK VBR is experimental and restricted to AAC-LC. The application checks actual source/build compatibility before encoding; unsupported combinations fail rather than silently substituting settings.

Match source remains the default. Fixed and Maximum retain their existing behavior; quality-based VBR uses `--bitrate-mode vbr --quality 1` for native AAC (0.1–5, default 1), or `--encoder libfdk_aac --bitrate-mode vbr --quality 3` for FDK AAC-LC (1–5, default 3). Higher quality generally uses more bits. Output size is content-dependent, not a fixed estimate. Existing explicit `--bitrate 64k` commands still choose Fixed.

Enable **Preserve compatible original AAC audio without re-encoding** in Preferences or use `--preserve-aac` to opt in. If this option is not selected, the selected encoding settings will apply. The review explains copy eligibility and any required re-encoding; compatible AAC in MP4-family containers can be remuxed, and multiple tracks require matching AAC configuration and verified contiguous, full-duration packets without priming, padding or gaps. When that cannot be established, AAC tracks are decoded separately before the new encode so track boundaries remain accurate. Very large selections may need temporary decoded PCM storage. Existing M4B chapter and metadata edits always stream-copy. A failed copy stops rather than automatically encoding; review the settings before retrying. Source files are unchanged.
