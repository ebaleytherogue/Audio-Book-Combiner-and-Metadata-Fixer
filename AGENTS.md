# Repository Instructions

## ChangeLog and release notes maintenance

- For every authorized, user-facing change, update `ChangeLog.md` in the same task with a polished, self-contained, copy-ready entry under the current `Unreleased` target version. Do not wait for a commit, tag, or push.
- Skip discussion-only work and changes the user explicitly asks to leave out of the changelog. Focus on user-visible behavior and benefits, not a commit-by-commit history or unsupported claims.
- Read the current changelog before editing it. Follow its existing version and feature-based organization, and do not guess the target version or release date.
- Keep a separate, copy-ready Markdown release notes file for the intended release in the repository's `Release_Notes/` folder, named `Audiobook Combiner and Metadata Fixer_Release_vX.Y.Z_Release_Notes.md`. Keep this folder tracked in Git and exclude it from the portable Windows application and ZIP. Use a release title, concise introductory summary, feature-based sections, and relevant compatibility notes, consistent with the Aligner and Replicator projects.
- If release notes already exist for the current unreleased target version, update that same file when subsequent user-facing changes are implemented. Do not create duplicate draft files or increment the version without authorization.
- Once the user confirms a release has been published, retain its dated changelog entry and release notes, and establish the next unreleased target as directed. Do not rewrite published releases without explicit authorization.
- Do not commit, push, publish a release, or make other online GitHub changes without the user's explicit permission.

## Testing and validation

- After functional code changes and every successful Windows build, run the complete automated source test suite using `test-windows.ps1` from the repository root. Use the same Python environment as the build and the intended FFmpeg/FFprobe pair. A targeted run is useful during development but does not replace the full suite. Do not skip testing because a previous run passed.
- Add appropriate regression tests for new features and bug fixes. Preserve and maintain tracked test sources, the test runner, and testing documentation; keep generated results and caches out of Git and portable release packages.
- Review the complete timestamped report (including warnings, failures, errors and skipped tests), investigate unexpected results, correct regressions, rerun as needed, and report counts, coverage limitations and report location. Missing required FFmpeg/Tk coverage is incomplete; missing optional FDK AAC coverage is an expected skip if that encoder is unavailable, but disclose it. Never report success when no tests ran.
- The runner verifies source behavior, not the packaged EXE. After a Windows build also check embedded version information and package contents, and perform an appropriate packaged-application smoke test subject to the user's authorization. Report any validation not performed. Do not launch full-length audiobook conversions without explicit user approval; use small synthetic media for automation. Developer-only documentation changes do not require application testing.
- Retain each generated report under `Test_Results/vX.Y.Z/`, including failures. Do not delete historical reports without the user's permission. See `TESTING.md` for usage and prerequisites.
