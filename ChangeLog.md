# ChangeLog

This file records user-facing changes to the Audiobook Combiner and Metadata Fixer.

## Unreleased - targeting v1.2.0

### Expanded AAC Encoding Controls

- Added AAC-LC, HE-AAC v1 and HE-AAC v2 profile selection for compatible FDK AAC builds, alongside native AAC-LC. HE-AAC v2 requires stereo; the application does not upmix mono narration to use it.
- Added quality-based VBR for native AAC and FDK AAC-LC, with independently remembered quality settings. Match source remains the default; Fixed and Maximum bitrate modes remain available. VBR output size is content-dependent.
- Preferences and conversion reviews now expose encoder, profile, rate mode and quality. The shared CLI supports `--profile`, `--bitrate-mode vbr`, and `--quality`. Short compatibility checks before encoding check actual source parameters and the configured FFmpeg build.

### Preserve Compatible AAC Audio

- Added an optional, off-by-default preference and `--preserve-aac` CLI flag to preserve verified compatible AAC without re-encoding. Conversion reviews explain stream-copy eligibility or the reason re-encoding is required.
- Compatible MP4-family AAC tracks may be combined without re-encoding only when their audio configurations, complete packet timing and frame durations are verified. Tracks with encoder priming, padding, gaps or overlapping timestamps are decoded independently before a single new AAC encode; the review explains why preservation is not safe. Existing M4B chapter and metadata edits always stream-copy. A failed copy is not automatically retried as an encode.
- Verified multi-track copies check exact cumulative sample timing, chapter boundaries and output packet continuity. Large track selections can use temporary decoded PCM staging to avoid command-line limits; this may require substantial temporary disk space.
- Output checks include duration and AAC codec/profile where applicable, in addition to chapter verification. The combiner retains supported embedded cover artwork from the first track. Source files and existing outputs remain protected.

### Optional Encoder Setup and Documentation

- Preferences now labels Fraunhofer FDK AAC as optional and makes clear that an unavailable optional encoder requires no action unless the user wants that functionality. The new **How to enable additional encoders** button opens the bundled local guide; the Help menu offers the same guide.
- Added a dedicated [FFmpeg installation and advanced encoder setup guide](FFmpeg_Installation_and_Advanced_Encoder_Setup.md) covering required executables, optional FDK acquisition and configuration on Windows, macOS and Linux, compatibility checks, troubleshooting and redistribution considerations. No specialized binaries are bundled or installed automatically.
- Updated the user guide and platform READMEs to distinguish necessary software from optional components and clarify that native AAC-LC with Match source bitrate is the default; 96 kbps is only the initial Fixed/Maximum target. Legacy BAT behavior is unchanged.

### Developer testing and verification

- Added a reusable Windows test runner that discovers the current automated suite and records timestamped, version-specific reports with toolchain details and coverage status. Its companion testing guide explains prerequisites and optional encoder coverage; development tests and generated reports are not part of the portable application.

## v1.1.2 - 2026-12-30

### Source-aware AAC Bitrate and Conversion Review

- Added three bitrate modes: Match source bitrate (default), Fixed bitrate, and Maximum bitrate. Preferences establish defaults; an editable conversion review allows a per-operation override for single audiobooks, combined tracks, batch jobs and periodic fallback.
- Shows the actual source audio bitrate, target AAC bitrate and estimated output size before processing, including per-book batch estimates. Combined tracks use a duration-weighted source average. Maximum caps the requested encoder target, not actual encoded file size.
- Match source respects the supported 8–512 kbps range; if audio bitrate is unavailable, select Fixed bitrate. Existing M4B chapter and metadata operations continue to stream-copy audio without regard to AAC settings.
- Added `--bitrate-mode match|fixed|maximum` to the CLI. Existing explicit `--bitrate` commands still select Fixed bitrate when no mode is provided. Legacy BAT tools and subtitle extraction are unchanged.
- Windows About dialog identifies the application version.

### Preferences Window Location

- The existing Remember window location between sessions option now remembers the Preferences window position independently of the main window, including when closing with Save, Cancel, or the title-bar close button. If a saved position is no longer visible on a connected display, Preferences opens centered on the main window's display.

### Windows Executable Version Information

- Windows portable builds now embed File version, Product version and the application name in the EXE's Properties > Details, matching the About dialog. The build rejects a mismatched ZIP version and verifies the executable metadata before packaging, including for development builds.

## v1.1.1 - 2026-12-28

### Project Naming Standardization

- Standardized the application title, Windows executable, distribution folder, archive filename, documentation and local build paths to use **Audiobook Combiner and Metadata Fixer**.
- Retained the existing GitHub repository URL, user preferences location and compatibility with legacy media folder names.

### Configurable AAC Encoder and Bitrate

- Added **Audio Encoding** to Windows Preferences with native AAC (default) and optional Fraunhofer FDK AAC, bitrate presets, a custom target of 8–512 kbps, a file-size estimate, and Restore Defaults (native AAC, 96 kbps).
- Detects encoder availability from the configured FFmpeg executable and disables FDK AAC when unavailable. Validates encoding selections before processing, with no silent substitution.
- Shows the chosen encoder and bitrate on combine, single-file chapter, batch and periodic-fallback reviews. M4B chapter and metadata editing remain stream-copy operations, and subtitle extraction is unchanged.
- Added `--encoder aac|libfdk_aac` to the cross-platform CLI's combine and chapter creation commands; the existing `--bitrate` option is retained. Updated documentation and added regression tests.

## v1.1.0 - 2026-12-27

### Extract Embedded Video Subtitles

The Windows application now offers an **Extract subtitles** workflow from the Media Tools home screen and Workflows menu. Browse to a video, select one or more embedded text subtitle tracks, and review their proposed filenames before exporting individual UTF-8 SRT files.

- A new **Subtitle Extractions** preference stores the destination independently of the audiobook folders. The last video browsing location is also remembered.
- Track selection displays absolute stream indexes, original titles (or meaningful fallback names), language, codec, Default/Forced/SDH flags, and SRT compatibility. Select all and Deselect all controls are available; image-based subtitles are listed but disabled because they require OCR.
- Filenames follow `Movie or Show Name_Subtitle Name.srt`, with an editable movie/show name, preserved edition/episode identifiers, Windows-safe characters, and suffixes for duplicate names. Existing outputs are skipped rather than overwritten.
- Extraction uses the existing FFmpeg and FFprobe executables, preserves playback-relative timing, leaves the video untouched, and requires no Internet connection. SRT cannot retain all styling and positioning.
- Results identify every successful, failed, skipped or cancelled track and provide direct access to the destination folder. A track failure does not prevent the remaining extractions.

### Cross-platform Command-line Subtitle Tools

- Added `list-subtitles` and `extract-subtitles` subcommands for Windows, macOS and Linux, using the same extraction engine as the Windows app.
- Updated the portable build and platform user guides. No new third-party dependencies are required.

### Windows Home Screen Layout

- The Media Tools home screen opens at its measured content size so all four Open buttons and the footer are visible immediately, without manual resizing. It cannot be shrunk or stretched; guided workflow pages remain resizable and returning home restores the fitted size.

## v1.0.0 - 2026-12-14

### First Portable Windows Release

- Combined multiple audio tracks into a chaptered M4B, corrected M4B metadata with backup protection, and added chapters to single audiobooks or recursively processed folders.
- Supported recording-specific online chapter lookup, periodic navigation markers, manual CSV chapter maps, edition-research notes and periodic-marker fallback for failed online batch matches.
- Added persistent Incoming and Output folder preferences, configurable FFmpeg/FFprobe paths, FFmpeg console visibility, and remembered window position.
- Retained the cross-platform Python command-line tools and original Windows batch tools.
