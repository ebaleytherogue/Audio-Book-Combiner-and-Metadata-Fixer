## Audiobook Combiner and Metadata Fixer v1.1.2

This release improves control over audiobook file sizes by introducing source-aware audio bitrate selection and an editable pre-conversion review. It also remembers the Preferences window's position independently of the main application window.

### Source-aware Audio Bitrate

When AAC re-encoding is required, the application now defaults to matching the source audio bitrate rather than using a fixed target. This helps avoid unnecessarily large files when adding chapters to existing compressed audiobooks or combining audio tracks.

- **Match source bitrate (default):** Matches the measured audio bitrate within the supported 8-512 kbps target range.
- **Fixed bitrate:** Uses a specified AAC target regardless of the source.
- **Maximum bitrate:** Uses the lower of the measured source audio bitrate and the specified maximum, subject to the supported target range. This caps the requested encoder target rather than guaranteeing a particular output size.
- Choose the default mode and bitrate in **File > Preferences > Audio Encoding**. Existing support for FFmpeg Native AAC and optional Fraunhofer FDK AAC remains available.

### Review Audio Encoding Before Conversion

The Windows application now presents an editable audio encoding review before processing single audiobooks, combining tracks, processing a folder of audiobooks, or creating periodic chapter markers as a batch fallback.

- Review the source audio bitrate, requested AAC target, and estimated output file size before starting a conversion. Batch reviews include individual book estimates.
- Change the encoding mode or bitrate for the current operation without changing saved Preferences.
- Combined tracks use a duration-weighted source bitrate. If the source bitrate cannot be determined, select Fixed bitrate instead.
- Estimates exclude container and artwork overhead; actual AAC bitrates and output sizes may differ.

### Remember Preferences Window Location

- The existing **Remember window location between sessions** checkbox now also remembers where the Preferences window was last positioned, independently of the main application window and across sessions.
- Its position is retained whether Preferences is closed with Save, Cancel, or the title-bar X, when the saved setting is enabled.
- With the option disabled, or when the saved location is no longer visible on a connected display, Preferences opens centered on the main application's display. Existing window-sizing behavior is unchanged.

### Command-Line Support

Windows, macOS and Linux CLI users can now choose `--bitrate-mode match`, `--bitrate-mode fixed --bitrate 64k`, or `--bitrate-mode maximum --bitrate 96k`. Existing commands specifying `--bitrate` alone continue to use a fixed target.

### Windows Executable Version Information

- The executable now displays the application name and release version in Windows **Properties > Details**, including File version and Product version.
- The portable build verifies that both fields match the application's About dialog and versioned ZIP filename, preventing incorrectly versioned release packages.

### Backward Compatibility

- Adding chapters to an existing M4B and editing M4B metadata continue to use lossless audio stream copy, regardless of the AAC preferences. Existing source files remain protected.
- Subtitle extraction and the legacy standalone BAT tools are unchanged.
- The Windows About dialog now identifies the application version.

No new runtime dependencies are required. See the [Windows guide](../README-Windows.md) for audio encoding and conversion instructions.
