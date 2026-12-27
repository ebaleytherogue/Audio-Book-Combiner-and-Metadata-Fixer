## Audio Book Combiner and Metadata Fixer v1.1.0

This release expands the audiobook toolkit with a new video subtitle extraction workflow. Extract one or more embedded text subtitle tracks from a video without changing the original media file.

### Extract Subtitles from Video Files

- A fourth workflow, **Extract subtitles**, is available from the Media Tools home screen and Workflows menu.
- Browse to an MP4, MKV, M4V, MOV, AVI, TS, M2TS, WebM, or other FFmpeg-readable video file.
- Review subtitle track names, languages, stream indexes, codecs, and Default, Forced and hearing-impaired flags. Check individual tracks or select all compatible tracks.
- Preview and review filenames such as `Movie (Extended)_English Forced.srt`. Edit the movie or show name while retaining episode and edition identifiers as needed.
- Export supported text tracks to UTF-8 SRT using playback-relative timing. Duplicate names receive suffixes; existing files are never overwritten. Image-based subtitles are displayed but require OCR, which is not included in this release.

### Preferences and Results

- Set a dedicated **Subtitle Extractions** folder under File > Preferences. The app remembers the most recently browsed video folder separately from the audiobook folders.
- Review successful, failed, skipped or cancelled extractions, open the destination folder, or extract subtitles from another video.
- All processing is local. No new runtime dependencies are required beyond the existing FFmpeg and FFprobe executables. The source video remains untouched.

- The Media Tools launch screen opens at the correct size for all four workflows and cannot be unnecessarily resized. Guided workflow pages remain resizable.

### Cross-platform Command-line Support

The shared subtitle engine is also available on Windows, macOS and Linux through `list-subtitles` and `extract-subtitles`. Select absolute stream indexes or use `--all` for every compatible text track. Existing audiobook workflows remain available.

See the project README and platform guides for details. Subtitle comparison, OCR and batch subtitle extraction are deferred for future releases.
