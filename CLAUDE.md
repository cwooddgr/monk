# Monk Music

An LLM-driven CLI for music production: Claude edits Reaper project files directly, and Reaper runs headless only to render audio. `PROJECT.md` and `README.md` have the background.

**Status (2026-09-30):** dormant since the January 2026 MVP (hardcoded to `claude-sonnet-4-20250514`); Reaper isn't installed on Charlie's Mac. Ideas for a future pass are in `docs/redesign-ideas.md`.

## Commands

```sh
pip install -e .          # Python 3.9+
monk --help
monk init <project-name>
monk chat                 # from a project directory; or: monk chat -p /path/to/project.rpp
```

There are no tests: `tests/` is empty, though `pytest` is listed as a dev extra. Running it needs Reaper installed, `ANTHROPIC_API_KEY` set, and ffplay or mpv for previews.

## Decisions

- There's no live DAW connection. Monk edits `.rpp`, MIDI, and audio files, and all state lives in those files.
- The `.rpp` format reference is https://wiki.cockos.com/wiki/index.php/RPP_File_Format.
