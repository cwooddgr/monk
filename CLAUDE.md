# Monk Music

Read README.md for current usage. PROJECT.md and docs/redesign-ideas.md are historical.

- Default projects use song.json. The score compiler feeds both multitrack MIDI and the offline NumPy/SciPy synth. Edit the score, then run `monk render -p DIRECTORY` to regenerate both.
- `monk init NAME --demo` makes a playable project without credentials. `monk chat` uses Codex by default. Automatic review sends the draft audio to the selected model unless disabled with `--no-review`. The opt-in audio provider also sends the pre-edit mix to the OpenAI API.
- Existing REAPER projects use the original chat.py, llm.py, project.py, render.py and rpp.py path.
- Run `python -m unittest discover -s tests -v` in the installed environment. Tests mock provider calls.
