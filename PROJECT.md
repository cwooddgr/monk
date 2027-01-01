# How Monk works

Monk 0.2 is a file-based music workstation. Its primary interface is [a terminal conversation](README.md). A model decides what to write. A local Python engine turns the score into a performance that you can reproduce, inspect and change.

## One turn from request to playback

1. [The CLI](monk/cli.py) opens a song directory. [Studio](monk/studio.py) reads `song.json` and up to six recent requests and replies.
2. [The composer](monk/composer.py) requests a JSON edit. Monk merges objects by name, replaces arrays in full and removes fields marked `null`. Omitted fields retain their prior values. A question can return an empty edit.
3. [The score compiler](monk/score.py) validates the [score](docs/score.md), expands one-bar patterns, applies swing and timing, and resolves repeated pitches. MIDI and audio share the resulting note list.
4. [The synth](monk/synth.py) generates the sound locally with NumPy and SciPy. It mixes tracks in stereo, applies room and echo sends, wraps tails across the loop boundary and softens peaks.
5. With automatic review enabled, a changed score containing notes gets one listening pass. [The Codex listener](monk/listener.py) checks audio support and attaches a temporary WAV. The alternative API provider embeds the WAV in a Responses request. The reviewer can accept the take or propose an edit relative to the draft.
6. Monk checks that the review preserves tempo, length, track names and instruments and leaves at least one note. It renders any revision and exports [Type 1 MIDI](monk/midi.py) with named tracks, tempo, 4/4 meter and drums on channel 10. [Playback](monk/preview.py) uses the final WAV.

A review can still change notes and mix settings. For example, softening one shared drum pattern affects every bar that uses it. To isolate one fill, ask for a variation of the pattern in that bar.

## Files and recovery

Monk checks the score and history again after the model replies. If either changed while it was working, it asks you to retry. It stages the render and exports in a temporary directory before replacing individual project files. A failed render leaves prior outputs in place.

An automatic review failure preserves the validated first take and reports the failure. A standalone review failure leaves the prior take in place. A successful revision saves the first take as `renders/draft.wav`. Undo restores the pre-turn score, regenerates its outputs and skips intervening questions. It can also restore an empty project, which removes the generated mix and MIDI.

## Development

From the checkout, activate the environment used to install Monk. Run these offline checks with a fresh directory name.

```sh
python -m unittest discover -s tests -v
monk init test-listening --demo
monk status -p test-listening
monk render -p test-listening
```

Tests use simulated provider responses and real local synthesis and MIDI export. To check a live provider, use a project you are comfortable sending to it and run `monk review -p test-listening --play`. See [provider behavior](README.md#what-gets-sent-to-a-model) before running live requests.

## Original REAPER projects

`monk init NAME -t minimal` creates the original template. Pass a specific `.rpp` to `monk chat -p` to open it. When given a directory, chat prefers `song.json` and otherwise looks for a single `.rpp`.

The legacy path uses [chat.py](monk/chat.py), [llm.py](monk/llm.py), [project.py](monk/project.py), [rpp.py](monk/rpp.py) and [render.py](monk/render.py). It requires `ANTHROPIC_API_KEY` for model edits, REAPER for rendering and a drum plugin for audible percussion. Its model and rendering path are independent of the new review controls. There is no automatic conversion between formats.

[Original project proposal](https://github.com/cwooddgr/monk/blob/666662652abb70b169d180d952b2fdb131fd5dfb/PROJECT.md) · [Redesign decisions](docs/redesign-ideas.md)
