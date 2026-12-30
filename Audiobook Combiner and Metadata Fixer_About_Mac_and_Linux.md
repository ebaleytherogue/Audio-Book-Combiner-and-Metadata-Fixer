# Audiobook Combiner and Metadata Fixer on macOS and Linux

The two `.bat` launchers depend on Windows Command Prompt and embedded PowerShell and are Windows-only. The chapter marker command-line tool, `audiobook_chapters.py`, runs on Windows, macOS, and Linux with Python 3.10+ and FFmpeg/FFprobe installed. It uses Python's standard library; no virtual environment or third-party Python packages are required. macOS and Linux compatibility has not yet been tested.

See [README.md](README.md) for the cross-platform chapter tool's complete command-line guide. The examples below remain manual FFmpeg alternatives for combining files or fixing metadata.

The Python CLI supports `--encoder aac` (default) or `--encoder libfdk_aac` and `--bitrate 128k` for combining and creating chapters from source audio. The default target is 96 kbps; custom targets span 8–512 kbps. FDK AAC requires a compatible FFmpeg build; check `ffmpeg -hide_banner -encoders | grep aac`. If necessary, select that build with `--ffmpeg /path/to/ffmpeg`. Specify `--bitrate-mode maximum --bitrate 96k` to cap the requested bitrate. No alternate encoder is silently substituted. Existing M4B audio remains stream-copied during chapter and metadata edits. See [FFmpeg's FDK AAC documentation](https://ffmpeg.org/ffmpeg-codecs.html#libfdk_005faac) for build requirements. The manual examples below use native AAC at 128 kbps; adjust their `-c:a` and `-b:a` options if desired.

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
