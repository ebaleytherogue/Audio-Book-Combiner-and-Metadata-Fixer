# Repository Instructions

## ChangeLog and release notes maintenance

- For every authorized, user-facing change, update `ChangeLog.md` in the same task with a polished, self-contained, copy-ready entry under the current `Unreleased` target version. Do not wait for a commit, tag, or push.
- Skip discussion-only work and changes the user explicitly asks to leave out of the changelog. Focus on user-visible behavior and benefits, not a commit-by-commit history or unsupported claims.
- Read the current changelog before editing it. Follow its existing version and feature-based organization, and do not guess the target version or release date.
- Keep a separate, copy-ready Markdown release notes file for the intended release in the repository root, named `Audiobook Combiner and Metadata Fixer_Release_vX.Y.Z_Release_Notes.md`. Use a release title, concise introductory summary, feature-based sections, and relevant compatibility notes, consistent with the Aligner and Replicator projects.
- If release notes already exist for the current unreleased target version, update that same file when subsequent user-facing changes are implemented. Do not create duplicate draft files or increment the version without authorization.
- Once the user confirms a release has been published, retain its dated changelog entry and release notes, and establish the next unreleased target as directed. Do not rewrite published releases without explicit authorization.
- Do not commit, push, publish a release, or make other online GitHub changes without the user's explicit permission.
