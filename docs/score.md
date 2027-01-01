# Editing a Monk score

Create an empty project with `monk init test-score`. Replace its `song.json` with the example below and run `monk render -p test-score --play`. This works offline.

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
    },
    "Kit": {
      "instrument": "drums",
      "patterns": {
        "beat": [[0, "kick hat", 0.1, 90], [1, "rim", 0.1, 70],
                 [2, "kick hat", 0.1, 82], [3, "rim", 0.1, 74]]
      },
      "sequence": ["-", "-", "beat", "beat"]
    }
  }
}
```

The piano plays A, B, A, B. The kit enters in bar three. A sequence repeats until the end of the song. Each entry names a one-bar pattern or uses `"-"` for a rest. To vary only the last bar, duplicate pattern B as C, edit C and set the piano sequence to `["A", "B", "A", "C"]`.

## Notes and drums

Each event contains four values in order.

| Position | Meaning | Range or example |
|---|---|---|
| 1 | Start in quarter-note beats within the bar | 0 through 3.999. Beat 0 is the downbeat. |
| 2 | Up to ten space-separated pitches or drum names | `"Bb3 D4 F4"`, `"kick hat"` |
| 3 | Duration in beats | 0.01–16. Drum sounds have their own decay. |
| 4 | Velocity | Integer 1–127 |

Write pitches from A0 through C8. Middle C is C4. Spell out chords as individual notes in the order you want them struck. A new strike shortens any overlapping note of the same pitch on that track. Duplicate strikes at the same instant are invalid.

Choose an instrument from `acoustic` (steel-string guitar), `keys`, `bass`, `vibes`, `pluck`, `pad`, `lead` or `drums`. Kit pieces are `kick`, `snare`, `rim`, `hat`, `open`, `clap`, `shaker` and `crash`.

## Timing and mix

All controls below are optional. They default to zero except that a track inherits song swing unless it supplies its own value.

| Field | Range | Effect |
|---|---|---|
| `swing` | 0–0.7 | At 0.33, eighth notes approximate triplet swing. Use 0 for straight time. |
| `late` | −80 to 80 ms | Negative values push the part ahead. Positive values lay it back. |
| `roll` | 0–35 ms | Time between successive notes of an event, applied after swing |
| `db` | −48 to 12 | Track gain in decibels |
| `pan` | −1 to 1 | Left to right |
| `space` | 0–1 | Stereo room send |
| `delay` | 0–1 | Dotted-eighth echo send |

Songs use 4/4, 1–32 bars, 40–240 BPM and up to 12 tracks. Each track supports up to 32 patterns and each pattern up to 128 events. Sequence length must be between one and the song's bar count. Track names can use 1–48 letters, digits, spaces, hyphens or underscores.

See the [complete After Hours score](../monk/after_hours.json) for a 16-bar example with a bridge, a drum break and a pickup.

## Optional Guitar George render

On a Mac with Swift and a trusted local checkout of GuitarGeorgeKit, render the same acoustic parts through its offline ToneProbe. From a song directory, run the following command with your package path.

```sh
monk george --kit ~/projects/guitargeorge/GuitarGeorgeKit --room 1 --play
```

The command builds and runs the Swift package in a temporary build directory. The checkout must include the ToneProbe test and its acoustic body resource. The result is `renders/george.wav`. The usual mix, score and MIDI stay intact. Normal `monk render` and chat sessions still use the built-in synth.

- Acoustic tracks default to the measured six-string preset. Use `--tone 'Parlor guitar=twelve'` for a twelve-string part or `--tone 'Vocal guide=trigger'` for nylon. Substitute your own track names. Repeat the flag for multiple parts.
- The adapter assigns notes to six strings in standard tuning. A chord that cannot fit on those strings will produce a fingering error.
- The stereo chamber uses each track's `space` send. `--room 0` bypasses the chamber. Gain, pan and delay settings still apply.

Guitar George's measured acoustic and twelve-string sounds use string measurements and a fitted body response derived from [GuitarSet](https://zenodo.org/records/3371780) by Xi, Bittner, Pauwels, Ye and Bello, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The Swift source and body response stay in the separate checkout.
