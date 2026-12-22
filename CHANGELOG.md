# Changelog

All notable changes to PatchMem are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project
adheres to semantic versioning.

## [0.5.0] - 2026-12-23

### Fixed

- `patchmem diff` now rejects missing or unreadable replay-arm evidence with a
  clean one-line `error:` instead of reporting a false `removed`/`altered`/inert
  verdict. Both arms are read with strict UTF-8; an empty arm, an arm with only
  corrupt/non-assistant lines, or an arm with invalid UTF-8 bytes names the arm
  and exits 1. A valid text-only assistant arm remains genuine zero-decision
  evidence (`patchmem/cli.py`, `patchmem/influence_diff.py`).
- Altered diff rows now render a changed input key whose value is `null` or
  absent, showing `(absent)` vs `null` instead of identical before/after
  previews (`patchmem/influence_diff.py`, `patchmem/render_diff.py`).
- `patchmem edit` turns a non-UTF-8 editor buffer into a clean `PatchError`
  naming the temp file and byte offset, and preserves the authored buffer for
  recovery instead of unlinking it (`patchmem/patch.py`).
- A nonexistent or mistyped explicit session path now raises a clean
  `TranscriptError` instead of silently resolving an unrelated session under
  `~/.claude/projects`; the fallback search matches bare ids/prefixes only and
  no longer accepts substring matches (`patchmem/transcript.py`).
- `patchmem edit` rejects an unchanged or placeholder editor buffer instead of
  writing a placeholder `patch.md` and reporting success (`patchmem/patch.py`).
- Malformed `tool_use`/`text` block fields (`id: null`, `name: 1`,
  `input: "ls"`, `text: null`) now raise a clean `TranscriptError` carrying
  `path:lineno` for transcripts, and are skipped as corrupt lines in replay
  arms instead of leaking a pydantic `ValidationError` traceback
  (`patchmem/transcript.py`, `patchmem/cli.py`,
  `patchmem/influence_diff.py`).

### Changed

- Version lockstep: `VERSION`, `pyproject.toml`, `patchmem.__version__`, the
  CLI `--version` output, and `web/site.json` `meta.content_version` all
  report 0.5.0 (`tests/test_version_lockstep.py`).

## [0.4.0] - 2026-11-19

### Added

- `patchmem diff --control <control.jsonl> --patched <patched.jsonl>` (with
  optional `--patch-md`) diffs an explicit arm pair, so a replay produced
  outside PatchMem can feed the structural decision diff without hand-placing
  files under `~/.patchmem/runs/<session>/`.

### Fixed

- A non-UTF-8 `patch.md` (for example, one saved by a GBK/GB18030 editor) now
  raises a clean `PatchError`: `patchmem diff` warns and renders without the
  header, and `patchmem resume` prints a one-line error instead of a raw
  `UnicodeDecodeError` traceback (`patchmem/patch.py`).
- `patchmem diff` no longer reports "patch was inert" when both arms produced
  zero tool_use decisions. Empty or wholly corrupt arm files are an error
  (exit 1), not evidence that the patch changed nothing (`patchmem/cli.py`).
- `patchmem resume` (m2 stub), `patchmem diff` with missing arms, and both
  `--hosted` stubs now exit non-zero; exit 0 is reserved for a command that
  produced its documented output (`patchmem/cli.py`).
- `patchmem view` renders sessions longer than Python's recursion limit — a
  linear 1500-message transcript no longer raises `RecursionError`
  (`patchmem/wm_view.py`).

### Changed

- Version lockstep: `VERSION`, `pyproject.toml`, `patchmem.__version__`, the
  CLI `--version` output, and `web/site.json` `meta.content_version` all
  report 0.4.0 (`tests/test_version_lockstep.py`).

## [0.2.0] - 2026-09-11

### Fixed

- `patchmem edit` no longer crashes with a raw traceback when `$EDITOR` /
  `$VISUAL` carries flags (`code --wait`, `vim -f`, …). The editor command is
  now split with `shlex.split`, and an unlaunchable or failing editor reports
  a clean one-line error instead of a `FileNotFoundError` traceback
  (`patchmem/patch.py`).
- `patchmem edit` no longer silently strips `#`-prefixed lines from the
  operator-authored patch body — markdown headings in working-memory patches
  round-trip verbatim, matching the on-disk `patch.md` format
  (`patchmem/patch.py`).
- A transcript line that is valid JSON but not an object now raises a clean
  `TranscriptError` carrying `file:lineno` in every command, instead of an
  `AttributeError` traceback (`patchmem/transcript.py`).
- Altered decisions in `patchmem diff` now render the changed input keys and
  their before/after values; previously an altered decision whose changed key
  was neither `command` nor `path` rendered identical before/after previews
  that hid the change (`patchmem/influence_diff.py`, `patchmem/render_diff.py`).

### Changed

- Version lockstep: `VERSION`, `pyproject.toml`, `patchmem.__version__`, the
  CLI `--version` output, and `web/site.json` `meta.content_version` all
  report 0.2.0, guarded by a new version-consistency test
  (`tests/test_version_lockstep.py`).

## [0.1.0] - 2026-08-16

Initial release.

- `patchmem view` — parentUuid-linked decision tree + working-memory blocks in
  a rich TUI.
- `patchmem edit` — `$EDITOR` patch authoring with anchor verification,
  writes `patch.md`.
- `patchmem diff` — structural patch-influence-diff over two replayed arms
  (`compute_diff`), the owned replay-ablation primitive; gate-3 honesty
  (structural diff only, never model attribution) guarded by tests.
- `patchmem resume` — m2 stub: the runtime adapter shape ships via
  `config.py`; the two-arm replay spawn is on the roadmap.

## [0.3.0] - 2026-10-16

### Fixed

- A malformed or mistyped `~/.patchmem/config.toml` no longer crashes every
  `patchmem` command with a raw `TOMLDecodeError`/`TypeError` traceback — a
  non-parsable file or a non-string `runtime` / `projects_dir` / `runs_dir`
  value now reports a clean one-line `error:` naming the file and cause
  (`patchmem/config.py`, `patchmem/cli.py`).
- `patchmem diff` no longer crashes with an `AttributeError` traceback when a
  replayed arm JSONL contains a line that is valid JSON but not an object —
  corrupt lines are skipped and the diff is computed from the decisions that
  parsed, matching the arm parser's existing corrupt-line contract
  (`patchmem/cli.py`, `patchmem/influence_diff.py`).
- `patchmem diff` no longer crashes with a raw `PatchError` traceback when the
  runs-dir patch metadata file (`runs/<session>/patch.md`) is malformed — it
  warns on stderr and renders the diff without the display-only header
  (`patchmem/cli.py`).
- A transcript containing invalid UTF-8 bytes now raises a clean
  `TranscriptError` carrying the file path instead of a raw
  `UnicodeDecodeError` traceback through every command
  (`patchmem/transcript.py`).

### Changed

- Version lockstep: `VERSION`, `pyproject.toml`, `patchmem.__version__`, the
  CLI `--version` output, and `web/site.json` `meta.content_version` all
  report 0.3.0 (`tests/test_version_lockstep.py`).

[0.5.0]: https://github.com/SuperMarioYL/patchmem/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/SuperMarioYL/patchmem/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/SuperMarioYL/patchmem/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/SuperMarioYL/patchmem/compare/v0.1.0...v0.2.0
