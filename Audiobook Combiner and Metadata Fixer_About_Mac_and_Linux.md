# Audiobook Combiner and Metadata Fixer on macOS and Linux

The two `.bat` launchers depend on Windows Command Prompt and embedded PowerShell and are Windows-only. The chapter marker command-line tool, `audiobook_chapters.py`, runs on Windows, macOS, and Linux with Python 3.10+ and FFmpeg/FFprobe installed. It uses Python's standard library; no virtual environment or third-party Python packages are required. macOS and Linux compatibility has not yet been tested.

See [README.md](README.md) for the cross-platform chapter tool's complete command-line guide.

**Optional components:** FFmpeg and FFprobe are needed for media processing, but you do not need every supported encoder or external component. Only obtain additional components if you want the specific functionality they provide. Native AAC, including quality-based VBR, does not require FDK AAC. See [FFmpeg installation and advanced encoder setup](FFmpeg_Installation_and_Advanced_Encoder_Setup.md) for required files, optional acquisition and setup instructions. The examples below remain manual FFmpeg alternatives for combining files or fixing metadata.

The Python CLI supports `--encoder aac` (default) or `--encoder libfdk_aac` and `--bitrate 128k` for combining and creating chapters from source audio. Match source bitrate is the default; 96 kbps is the initial Fixed/Maximum target only, and custom targets span 8-512 kbps. FDK AAC requires a compatible FFmpeg build; check `ffmpeg -hide_banner -encoders | grep aac`. If necessary, select that build with `--ffmpeg /path/to/ffmpeg`. Specify `--bitrate-mode maximum --bitrate 96k` to cap the requested bitrate. No alternate encoder is silently substituted. Existing M4B audio remains stream-copied during chapter and metadata edits. See [FFmpeg's FDK AAC documentation](https://ffmpeg.org/ffmpeg-codecs.html#libfdk_005faac) for build requirements. The manual examples below use native AAC at 128 kbps; adjust their `-c:a` and `-b:a` options if desired.

## macOS · Terminal

With Homebrew installed:

```bash
brew install ffmpeg
```

Check both tools with `ffmpeg -version` and `ffprobe -version`. Work in a folder containing copies of your audio files.

To correct tags in an existing M4B, use a new output filename. This copies the first audio stream and any cover stream, carries over chapters, and sets the audiobook tags. Replace the example title and author.

```bash
ffmpeg -n -i "Original.m4b" -map 0:a:0 -map '0:v?' \\
  -map_metadata 0 -map_chapters 0 -c copy \\
  -metadata 'title=Book Title' -metadata 'album=Book Title' \\
  -metadata 'artist=Author Name' -metadata 'album_artist=Author Name' \\
  -metadata 'genre=Audiobook' -metadata media_type=2 "Corrected.m4b"
ffprobe -v error -show_format -show_chapters "Corrected.m4b"
```

For a manual combine, create `tracks.ffconcat` in the audio folder, with one entry per file in playback order. This example assumes the inputs have matching audio stream parameters.

```text
ffconcat version 1.0
file 'Chapter 01.mp3'
file 'Chapter 02.mp3'
```

To add chapters, create `chapters.ffmeta` with the following structure. Use `ffprobe -v error -show_entries format=duration -of csv=p=0 "Chapter 01.mp3"` for each track and replace the example boundaries with cumulative durations in milliseconds.

```text
;FFMETADATA1
[CHAPTER]
TIMEBASE=1/1000
START=0
END=60000
title=Chapter 01
[CHAPTER]
TIMEBASE=1/1000
START=60000
END=125000
title=Chapter 02
```

```bash
ffmpeg -n -f concat -i tracks.ffconcat -f ffmetadata -i chapters.ffmeta \\
  -map 0:a:0 -map_chapters 1 -c:a aac -b:a 128k "Combined.m4b"
ffprobe -v error -show_chapters "Combined.m4b"
```

Check playback and chapter boundaries. These commands require manual file ordering, chapter timings, and tag entry.

## Linux · Bash

Install FFmpeg for your distribution. On Fedora, Fedora’s `ffmpeg-free` build may have codec restrictions. Check `ffmpeg -encoders` for AAC support before combining.

```bash
# Ubuntu or Debian
sudo apt update
sudo apt install ffmpeg

# Fedora
sudo dnf install ffmpeg-free

# Arch Linux
sudo pacman -Syu ffmpeg
```

Check both tools with `ffmpeg -version` and `ffprobe -version`. Work in a folder containing copies of your audio files.

To correct tags in an existing M4B, use a new output filename. This copies the first audio stream and any cover stream, carries over chapters, and sets the audiobook tags. Replace the example title and author.

```bash
ffmpeg -n -i "Original.m4b" -map 0:a:0 -map '0:v?' \\
  -map_metadata 0 -map_chapters 0 -c copy \\
  -metadata 'title=Book Title' -metadata 'album=Book Title' \\
  -metadata 'artist=Author Name' -metadata 'album_artist=Author Name' \\
  -metadata 'genre=Audiobook' -metadata media_type=2 "Corrected.m4b"
ffprobe -v error -show_format -show_chapters "Corrected.m4b"
```

For a manual combine, create `tracks.ffconcat` in the audio folder, with one entry per file in playback order. This example assumes the inputs have matching audio stream parameters.

```text
ffconcat version 1.0
file 'Chapter 01.mp3'
file 'Chapter 02.mp3'
```

To add chapters, create `chapters.ffmeta` with the following structure. Use `ffprobe -v error -show_entries format=duration -of csv=p=0 "Chapter 01.mp3"` for each track and replace the example boundaries with cumulative durations in milliseconds.

```text
;FFMETADATA1
[CHAPTER]
TIMEBASE=1/1000
START=0
END=60000
title=Chapter 01
[CHAPTER]
TIMEBASE=1/1000
START=60000
END=125000
title=Chapter 02
```

```bash
ffmpeg -n -f concat -i tracks.ffconcat -f ffmetadata -i chapters.ffmeta \\
  -map 0:a:0 -map_chapters 1 -c:a aac -b:a 128k "Combined.m4b"
ffprobe -v error -show_chapters "Combined.m4b"
```

Check playback and chapter boundaries. These commands require manual file ordering, chapter timings, and tag entry.

### AAC profiles, VBR and original-audio preservation (v1.2.0)

Native AAC defaults to AAC-LC. A compatible user-supplied FDK AAC build can use AAC-LC (`--profile aac_low`), HE-AAC v1 (`aac_he`) or stereo HE-AAC v2 (`aac_he_v2`). HE-AAC v2 does not upmix mono. FDK VBR is experimental and restricted to AAC-LC. The application checks actual source/build compatibility before encoding; unsupported combinations fail rather than silently substituting settings.

Match source remains the default. Fixed and Maximum retain their existing behavior; quality-based VBR uses `--bitrate-mode vbr --quality 1` for native AAC (0.1–5, default 1), or `--encoder libfdk_aac --bitrate-mode vbr --quality 3` for FDK AAC-LC (1–5, default 3). Higher quality generally uses more bits. Output size is content-dependent, not a fixed estimate. Existing explicit `--bitrate 64k` commands still choose Fixed.

Enable **Preserve compatible original AAC audio without re-encoding** in Preferences or use `--preserve-aac` to opt in. If this option is not selected, the selected encoding settings will apply. The review explains copy eligibility and any required re-encoding; compatible AAC in MP4-family containers can be remuxed, and multiple tracks require matching AAC configuration and verified contiguous, full-duration packets without priming, padding or gaps. When that cannot be established, AAC tracks are decoded separately before the new encode so track boundaries remain accurate. Very large selections may need temporary decoded PCM storage. Existing M4B chapter and metadata edits always stream-copy. A failed copy stops rather than automatically encoding; review the settings before retrying. Source files are unchanged.
