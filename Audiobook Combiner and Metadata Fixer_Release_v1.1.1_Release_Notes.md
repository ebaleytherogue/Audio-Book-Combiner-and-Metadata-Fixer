## Audiobook Combiner and Metadata Fixer v1.1.1

*Draft — unreleased; additional enhancements will be added before publication.*

### Project Naming Standardization

- The Windows application now uses **Audiobook Combiner and Metadata Fixer** in its title bar and About dialog.
- New Windows portable builds use the corrected spelling in the executable, distribution folder and ZIP filename.
- Updated the documentation, local project folder references, and Windows build instructions to reflect the standardized name.
- Existing GitHub repository links, previously published releases, saved user preferences, and recognition of legacy media folder names are preserved.

### Configurable AAC Encoder and Bitrate

Users can now choose their preferred AAC encoder and audio bitrate when creating audiobooks. Open **File > Preferences > Audio Encoding** to select FFmpeg Native AAC or Fraunhofer FDK AAC (when supported by your FFmpeg installation), choose a bitrate preset or enter a custom target bitrate, and preview the estimated file size.

- Default settings remain native AAC at 96 kbps; Restore Defaults resets the encoding preferences.
- The app detects capabilities of your configured FFmpeg executable and refuses to silently substitute an unavailable encoder. No specialized FFmpeg binaries are bundled.
- The combine, single-file and batch chapter workflows (including periodic-marker fallback) show the selected encoder and bitrate before processing.
- Existing M4B chapter and metadata editing still stream-copy audio without re-encoding. Subtitle extraction is unaffected.
- Windows, macOS and Linux CLI users can choose `--encoder aac` or `--encoder libfdk_aac` with `--bitrate 128k`, for example.

