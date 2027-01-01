# Monk Music

See [README.md](README.md) for commands, [PROJECT.md](PROJECT.md) for the two rendering paths and [docs/score.md](docs/score.md) for score syntax.

- Run `python -m unittest discover -s tests -v` in the installed environment. Tests simulate provider calls and render real audio and MIDI.
- For an offline check, create a fresh project with `monk init test-song --demo`. Edit `test-song/song.json` and run `monk render -p test-song`. Keep personal songs, renders and history out of commits.
- `monk chat` and `monk ask` send the score and recent context to the provider. Automatic review sends the draft WAV. Codex with `--no-review` keeps audio local. The audio provider also sends the pre-edit mix. Explicit review always sends audio.
- Keep the original REAPER path available for existing `.rpp` files. New songs use the local score compiler and synth.
