## Audiobook Combiner and Metadata Fixer v1.2.0

This release expands encoding choices and adds optional preservation of compatible original AAC audio, helping avoid unnecessary quality loss and re-encoding time.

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
- Added a dedicated [FFmpeg installation and advanced encoder setup guide](../FFmpeg_Installation_and_Advanced_Encoder_Setup.md) covering required executables, optional FDK acquisition and configuration on Windows, macOS and Linux, compatibility checks, troubleshooting and redistribution considerations. No specialized binaries are bundled or installed automatically.
- Updated the user guide and platform READMEs to distinguish necessary software from optional components and clarify that native AAC-LC with Match source bitrate is the default; 96 kbps is only the initial Fixed/Maximum target. Legacy BAT behavior is unchanged.

### Developer testing and verification

- Source checkout contributors can use the new Windows test runner and testing guide to run the current suite and retain versioned reports. These development tools are not required for the portable application.

### Compatibility

- Native AAC-LC and Match source bitrate remain the defaults. FDK AAC requires a user-supplied compatible FFmpeg build; FDK VBR is experimental and limited to AAC-LC.
- Quality levels are encoder-specific: native AAC 0.1–5 (default 1), FDK AAC 1–5 (default 3). Higher settings generally use more bits; VBR cannot predict an exact file size.
- Stream copying is deliberately conservative: when source compatibility cannot be established, the review explains why encoding is required. Existing M4B editing, subtitle extraction, and legacy BAT tools are unchanged.
- No new Python dependencies are required. Exhale/xHE-AAC is not included.
