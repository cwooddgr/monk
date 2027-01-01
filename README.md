# Monk Music

![Monk Music](assets/hero.jpg)

Describe a piece of music, listen to the result, then ask for changes. Monk edits a local score and renders a stereo loop and multitrack MIDI. New projects run without REAPER, plugins or sample libraries.

## Play the demo

Use Python 3.9+ in a virtual environment. Playback uses ffplay, mpv or macOS afplay. Rendering and the bundled demo work offline.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
monk init after-hours --demo
monk render -p after-hours --play
```

*After Hours* is a 16-bar beat at 85 BPM. Electric piano and rim clicks open the loop. A bass line and vibraphone enter over the second pass. The bridge moves through F major and F minor before returning to D minor. The [demo score](monk/after_hours.json) is editable.

## Compose and revise

The default provider uses a signed-in Codex CLI. Install it and run `codex login` if needed. Monk sends your request, score and up to six recent turns to Codex. **Automatic review is on by default.** Each musical edit also sends a fresh WAV of the draft to the selected model for feedback. Use `--no-review` with the default provider for text-only edits.

```sh
monk init my-beat
cd my-beat
monk chat
```

Try these requests in succession.

> Create a chill four-bar beat at 85 BPM with electric piano playing Dm7, G7, Cmaj7 and Am7. Give it a sparse boom-bap kit.

> Keep those voicings. Swing the hats more, put the snare slightly behind the beat and add a syncopated bass line.

Chat plays the reviewed mix after each change. Ctrl+C during playback stops the preview. Use `/status`, `/render`, `/undo` or `/quit`. Add `--no-play` to chat for silent operation. For a single edit or an offline bounce, run these from a song directory.

```sh
monk ask "Bring the bass up 2 dB and leave the other tracks alone" --play
monk status
monk undo
monk render
```

### Listen, critique and revise

After a composition or edit, Monk renders the draft locally. The reviewer receives the audio, the exact draft score and your original request. It can accept the take or suggest a focused revision. Monk checks that the revision keeps the tempo, bar count, tracks and instruments, renders any changes and plays only the final version. You can undo the full turn in one step. Questions and empty arrangements skip the automatic pass.

Review an existing loop with an optional focus. In chat use `/review` or `/review Check whether the snare covers the melody`. From a project directory, try these commands.

```sh
monk review "Check the transition from the bridge to the final hook" --play
monk ask "Move the tempo to 90 BPM" --no-review
```

The Codex provider composes through `codex exec` and uses the [Codex app server](https://developers.openai.com/codex/app-server) with local audio input for review. This requires a recent CLI and an audio-capable model. Use `--model` or `MONK_MODEL` to select one. If review fails, Monk labels the draft unreviewed and keeps the valid edit. A failed standalone review leaves your project unchanged.

`--provider audio` uses the [OpenAI Responses API](https://developers.openai.com/api/docs/guides/audio-understanding) instead and requires `OPENAI_API_KEY`. This mode also sends the existing mix on the initial request whenever the song has tracks, including when you disable automatic review. It defaults to `gpt-6.3-astra`. Model calls count toward usage and API requests can incur charges. Each pass retries malformed score responses once.

## Project files

| Path | Contents |
|---|---|
| `song.json` | Editable score, patterns, arrangement and mix settings |
| `midi/song.mid` | Type 1 MIDI with named tracks and drums on channel 10 |
| `renders/mix.wav` | 44.1 kHz, 16-bit stereo loop |
| `renders/draft.wav` | First take when review made a revision. Copy it before the next edit or undo to keep it. |
| `.monk_history.json` | Last 20 turns, including prior scores for undo |

The MIDI and WAV are rebuilt from the score. MIDI carries the performance. The synth sounds and effects are specific to the WAV. Back up hand edits before using undo, which restores the whole score from before the last conversational edit.

### Score format

Each track has an instrument, one-bar patterns and a sequence of pattern names. A short sequence repeats. Use `"-"` for a bar of silence. Events contain a zero-based beat, space-separated pitches, duration in beats and velocity (1–127). A drum event uses drum names in the pitch field.

```json
{
  "bpm": 85, "bars": 4, "swing": 0.15,
  "tracks": {
    "Piano": {
      "instrument": "keys", "roll": 8, "space": 0.3,
      "patterns": {
        "A": [[0, "D3 A3 C4 E4 F4", 1.5, 74], [2.5, "A3 C4 F4", 0.6, 61]],
        "B": [[0, "G2 F3 B3 E4", 2.75, 70]]
      },
      "sequence": ["A", "B"]
    }
  }
}
```

- Songs use 4/4, 1–32 bars, 40–240 BPM and up to 12 tracks.
- The [NumPy and SciPy synth](monk/synth.py) offers `keys`, `bass`, `vibes`, `pluck`, `pad`, `lead` and `drums`. Kit pieces are `kick`, `snare`, `rim`, `hat`, `open`, `clap`, `shaker` and `crash`.
- A swing of 0 is straight and 0.33 gives approximately triplet eighths. Track swing overrides song swing. Use `late` to shift a track and `roll` to spread the notes of a chord, both in milliseconds.
- Set `db` for gain, `pan` from −1 to 1, and `space` and `delay` from 0 to 1 for stereo room and dotted-eighth echo. Tails wrap into the start of the loop.

## Older projects

`monk chat -p path/to/project.rpp` uses the original REAPER and Anthropic workflow. It still needs REAPER for playback, an Anthropic API key for chat and a drum plugin for audible percussion. Use `monk init NAME -t minimal` for the original template. New projects leave existing .rpp files alone. [PROJECT.md](PROJECT.md) records the original design.

## Tests

```sh
python -m unittest discover -s tests -v
```

The tests render actual WAV and MIDI files. Provider replies are simulated, so tests work offline.

&copy; 2026 Charlie Wood

## License

MIT

*Named after Thelonious Monk, the jazz pianist who bent harmony and rhythm in innovative ways.*
