# Monk Music

![Monk Music](assets/hero.jpg)

Monk is a music workstation you talk to in Terminal. Run **`monk chat`** in a song directory, describe what you want, listen and ask for changes. You can also ask a coding assistant with access to your project to run the same commands.

The model writes and revises the arrangement. Monk plays it. Its local engine schedules the notes, synthesizes the instruments and drums, mixes the tracks, and exports stereo WAV and multitrack MIDI. Rendering works offline without REAPER, plugins or sample libraries.

## Hear a song first

From a checkout with Python 3.9 or later, run these commands in a macOS or Linux shell.

```sh
python3 -m venv venv
source venv/bin/activate
python -m pip install -e .
monk init after-hours --demo
monk render -p after-hours --play
```

*After Hours* is a 45-second, 85 BPM loop. Listen for the bass and vibraphone entering after four bars, then the stop just before the final phrase. The [demo score](monk/after_hours.json) is editable. If the directory already exists, skip `init`. Playback uses ffplay, mpv or macOS afplay. You can also open `after-hours/renders/mix.wav` directly.

## Start a session

For natural-language edits, use a signed-in Codex CLI. Run `codex login` if needed. **Automatic review is on by default** and sends the draft WAV to the selected model. Use `monk chat --no-review` with the default provider for text-only edits.

```sh
monk init my-beat
cd my-beat
monk chat
```

Try asking for a first take and a revision.

> Create a four-bar beat at 85 BPM with electric piano playing Dm7, G7, Cmaj7 and Am7. Give it a sparse boom-bap kit.

> Keep those voicings. Swing the hats more, lay the snare back and add a syncopated bass line.

Monk renders the draft, asks the model to listen, and applies one focused revision if needed. You hear the final mix. Press Ctrl+C during playback to stop it. To work on the demo instead, run `monk chat -p after-hours` from the checkout.

| In chat | From the song directory | What happens |
|---|---|---|
| Type a request | `monk ask "Bring up the bass" --play` | Compose or edit and play the result |
| `/review Check the snare fill` | `monk review "Check the snare fill" --play` | Listen to the current mix and apply any revision |
| `/render` | `monk render --play` | Rebuild WAV and MIDI locally |
| `/status` | `monk status` | Show tempo, length and parts |
| `/undo` | `monk undo` | Restore the score from before the last edit, including its review |
| `/quit` | | Leave the session |

Add `-p DIRECTORY` to work from elsewhere. Chat plays changes automatically unless you use `--no-play`. The one-shot commands only play with `--play`.

## What gets sent to a model?

Both providers send your request, the score and up to six recent turns. An automatic review includes the newly rendered WAV. Questions that leave the score unchanged and arrangements with no notes skip that pass.

| Provider | Composition | Listening pass |
|---|---|---|
| `codex` (default) | Score and text via `codex exec` | Draft WAV via the [Codex app server](https://developers.openai.com/codex/app-server). Requires a recent CLI and an audio-capable model. |
| `audio` | Also sends the existing WAV when the song has tracks | Draft WAV via the [OpenAI Responses API](https://developers.openai.com/api/docs/guides/audio-understanding). Requires `OPENAI_API_KEY`. |

Use `--provider audio` to choose the API, which defaults to `gpt-6.3-astra`. Override either provider's model with `--model` or `MONK_MODEL`. Calls count toward usage and API requests can incur charges. Each pass can retry a malformed edit once.

`--no-review` skips automatic listening. The audio provider still sends the pre-edit mix. Explicit `review` requests always send audio. If automatic review fails, Monk labels the valid draft unreviewed and keeps it. If a standalone review fails, your song stays unchanged.

## Keep your work

- **`song.json`** is the editable arrangement. [Learn the score format](docs/score.md).
- **`renders/mix.wav`** is the 44.1 kHz stereo mix. **`renders/draft.wav`** holds the first take if review revised it. Copy takes you want to keep before another edit, review or undo.
- **`midi/song.mid`** carries the performance to other instruments. The synth sounds and effects live in the WAV.
- **`.monk_history.json`** keeps up to 20 turns and prior scores for undo. Back up manual edits before undoing a turn.

For older REAPER songs, use `monk chat -p path/to/project.rpp`. See [how Monk works](PROJECT.md) for the legacy setup, source map and tests.

&copy; 2026 Charlie Wood · MIT

*Named after Thelonious Monk, the jazz pianist who bent harmony and rhythm in innovative ways.*
