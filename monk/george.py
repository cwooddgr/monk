"""Optional local adapter for a trusted GuitarGeorgeKit checkout and its ToneProbe."""
from __future__ import annotations

import json
import os
import subprocess
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .score import compile_score
from .synth import RATE, filtered, mix, write_wav

TUNING = (40, 45, 50, 55, 59, 64)
# Match the preset levels at the mixer input, before the track faders.
GAIN = {"acoustic": 1.58, "twelve": 1.87, "trigger": 2.13}


def string_events(notes, bpm, position=1):
    """Assign a stroke's notes together, favoring open strings and free courses."""
    groups = []
    dt = 60 / bpm
    for note in sorted(notes, key=lambda n: n.start_beat):
        if not groups or (note.start_beat - groups[-1][0].start_beat) * dt > .105:
            groups.append([])
        groups[-1].append(note)

    strings = [[] for _ in TUNING]
    for chord in groups:
        chord.sort(key=lambda n: n.pitch)

        def cost(indices):
            frets = [n.pitch - TUNING[i] for i, n in zip(indices, chord)]
            if min(frets) < 0 or max(frets) > 21:
                return float("inf")
            ringing = sum(1 for i, n in zip(indices, chord) if strings[i]
                          and strings[i][-1][1] > dt*n.start_beat + .03
                          and strings[i][-1][2] != n.pitch)
            return sum(abs(f-position) for f in frets) + 9*ringing + max(frets)-min(frets)

        indices = min(combinations(range(6), len(chord)), key=cost, default=None)
        if not indices or not np.isfinite(cost(indices)):
            raise ValueError(f"No six-string fingering for the stroke at beat {chord[0].start_beat:g}")
        for i, n in zip(indices, chord):
            start = dt * n.start_beat
            strings[i].append((start, start + dt*n.duration_beats, n.pitch, n.velocity))

    events = []
    for i, line in enumerate(strings):
        for j, (start, end, pitch, velocity) in enumerate(line):
            events.append(dict(time=start, kind="pluck", string=i, note=pitch,
                               velocity=min(1, velocity/112), duration=.014))
            # A restrike already fades the old voice. Never mute the next note.
            if j+1 == len(line) or line[j+1][0] > end + .014:
                events.append(dict(time=end, kind="damp", string=i, note=0, velocity=0, duration=.16))
    return sorted(events, key=lambda event: event["time"])


def _probe(kit, folder, test, **env):
    cmd = ["swift", "test", "-c", "release", "--package-path", str(kit),
           "--scratch-path", str(folder / "build"), "--filter", "ToneProbe/" + test]
    if test == "render":
        cmd.append("--skip-build")
    result = subprocess.run(cmd, capture_output=True, text=True, env={**os.environ, **env})
    if result.returncode:
        raise ValueError(f"ToneProbe failed: {(result.stdout + result.stderr)[-1000:]}")


def guitar_stems(score, parts, kit, tones, folder):
    guitars = [p for p in parts if p.instrument == "acoustic"]
    if not guitars:
        raise ValueError("This score has no acoustic guitar tracks.")
    if not tones.keys() <= {p.name for p in guitars} or not set(tones.values()) <= GAIN.keys():
        raise ValueError("Use an acoustic track name and one of acoustic, twelve or trigger.")
    presets = folder / "presets.json"
    _probe(kit, folder, "dump", TONE_PROBE_DUMP=str(presets))
    if not presets.exists():
        raise ValueError("GuitarGeorgeKit did not export its tone profiles.")
    profiles = {p["id"]: p for p in json.loads(presets.read_text())}
    stems = {}
    for i, part in enumerate(guitars):
        tone = tones.get(part.name, "acoustic")
        if tone not in profiles:
            raise ValueError(f"No {tone} preset in this GuitarGeorgeKit checkout")
        dest = folder / str(i)
        dest.mkdir()
        script = dest / "script.json"
        single = all(n.duration_beats + n.start_beat <= m.start_beat + .03
                     for n, m in zip(part.notes, part.notes[1:]))
        data = dict(sampleRate=RATE, seconds=score["bars"]*240/score["bpm"] + 1,
                    profiles=[profiles[tone]],
                    events=string_events(part.notes, score["bpm"], 4 if single else 1))
        script.write_text(json.dumps(data))
        _probe(kit, folder, "render", TONE_PROBE_SCRIPT=str(script), TONE_PROBE_OUT=str(dest))
        x = np.fromfile(dest / "0.f32", dtype="<f4")
        if abs(x.size - RATE*data["seconds"]) > 1 or not np.isfinite(x).all():
            raise ValueError(f"Invalid ToneProbe output for {part.name}")
        stems[part.name] = (GAIN[tone]*(.70*x + .30*filtered(x, 5300))).astype("f")
    return stems


def render_george(studio, kit, tones, room_level, output):
    kit = Path(kit).expanduser().resolve()
    if not (kit / "Tests/InstrumentTests/ToneProbe.swift").is_file():
        raise ValueError("Pass --kit pointing to a local GuitarGeorgeKit with ToneProbe.swift.")
    score = studio.read()
    parts = compile_score(score)
    with TemporaryDirectory(dir=studio.root) as tmp:
        folder = Path(tmp)
        stems = guitar_stems(score, parts, kit, tones, folder)
        samples = mix(score, parts, stems=stems, chamber_level=room_level)
        write_wav(folder / "take.wav", samples)
        output.parent.mkdir(exist_ok=True)
        (folder / "take.wav").replace(output)
