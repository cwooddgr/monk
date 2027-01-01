"""A pattern is one bar. Compile the same performance for the synth and MIDI."""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass

from .midi import Note, note_name_to_midi, TICKS_PER_BEAT

PROGRAMS = {"acoustic": 25, "keys": 4, "bass": 33, "vibes": 11, "pad": 89, "pluck": 24, "lead": 80}
DRUMS = {"kick": 36, "snare": 38, "rim": 37, "hat": 42, "open": 46, "clap": 39,
         "shaker": 70, "crash": 49}
INSTRUMENTS = (*PROGRAMS, "drums")
EMPTY = {"bpm": 85, "bars": 4, "swing": 0, "tracks": {}}
LIMITS = {"db": (-48, 12), "pan": (-1, 1), "space": (0, 1), "delay": (0, 1),
          "late": (-80, 80), "roll": (0, 35), "swing": (0, 0.7)}


@dataclass
class Part:
    name: str
    instrument: str
    settings: dict
    notes: list[Note]


def number(value, low, high, label):
    if type(value) not in (float, int) or not low <= value <= high:
        raise ValueError(f"{label} must be a number from {low} to {high}")
    return value


def fields(obj, allowed, label):
    if not isinstance(obj, dict):
        raise ValueError(f"{label} must be an object")
    extra = obj.keys() - set(allowed)
    if extra:
        raise ValueError(f"Unknown {label} field: {', '.join(extra)}")


def apply_patch(score, patch):
    """Merge edits by track and pattern name. Arrays replace, null deletes."""
    if not isinstance(patch, dict):
        raise ValueError("Expected a changes object")
    result = copy.deepcopy(score)
    for key, value in patch.items():
        if value is None:
            if key not in result:
                raise ValueError(f"Can't remove missing {key}")
            del result[key]
        elif isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = apply_patch(result[key], value)
        else:
            result[key] = value
    return result


def pattern_notes(events, instrument, swing, roll):
    if not isinstance(events, list) or len(events) > 128:
        raise ValueError("Expected an array of up to 128 events per pattern")
    for event in events:
        if not isinstance(event, list) or len(event) != 4:
            raise ValueError("Each event needs [beat, pitches, duration, velocity]")
        beat, pitches, duration, velocity = event
        number(beat, 0, 3.999, "Beat")
        number(duration, 0.01, 16, "Duration")
        if type(velocity) is not int or not 1 <= velocity <= 127:
            raise ValueError("Velocity must be an integer from 1 to 127")
        if not isinstance(pitches, str) or not 1 <= len(pitches.split()) <= 10:
            raise ValueError("Use a pitch string such as 'D3 F3 A3'")
        # Swing moves the chord as a unit, then the roll offsets its notes.
        offbeat = 0.5 - abs(beat % 1 - 0.5)
        beat += swing * offbeat
        for i, pitch in enumerate(pitches.split()):
            if instrument == "drums":
                if pitch not in DRUMS:
                    raise ValueError(f"Unknown drum {pitch}")
                key = DRUMS[pitch]
            else:
                key = note_name_to_midi(pitch)
                number(key, 21, 108, "Piano pitch")
            yield Note(key, beat + i*roll, duration, velocity)


def compile_score(score):
    fields(score, EMPTY, "song")
    bpm = number(score.get("bpm"), 40, 240, "BPM")
    bars = score.get("bars")
    if type(bars) is not int or not 1 <= bars <= 32:
        raise ValueError("Use 1 to 32 bars")
    swing = number(score.get("swing", 0), 0, 0.7, "Swing")
    tracks = score.get("tracks")
    if not isinstance(tracks, dict) or len(tracks) > 12:
        raise ValueError("Expected tracks object with up to 12 tracks")
    parts = []
    count = 0
    seconds = 0
    for name, track in tracks.items():
        if not re.fullmatch(r"[\w -]{1,48}", name):
            raise ValueError("Track names can contain letters, numbers, spaces, - and _")
        fields(track, [*LIMITS, "instrument", "patterns", "sequence"], name)
        for k, (lo, hi) in LIMITS.items():
            if k in track:
                number(track[k], lo, hi, k)
        instrument = track.get("instrument")
        if instrument not in INSTRUMENTS:
            raise ValueError(f"{name} needs an instrument from {INSTRUMENTS}")
        patterns = track.get("patterns")
        seq = track.get("sequence")
        if not isinstance(patterns, dict) or "-" in patterns or len(patterns) > 32:
            raise ValueError(f"{name} needs patterns, '-' is reserved for rests")
        if not isinstance(seq, list) or not 1 <= len(seq) <= bars:
            raise ValueError(f"{name} needs a sequence of 1 to {bars} pattern names")
        phrases = {"-": []}
        for key, events in patterns.items():
            try:
                phrases[key] = list(pattern_notes(
                    events, instrument, track.get("swing", swing), track.get("roll", 0)*bpm/60000
                ))
            except ValueError as exc:
                raise ValueError(f"{name} / {key}: {exc}") from exc
        notes = []
        for bar in range(bars):
            key = seq[bar % len(seq)]
            if not isinstance(key, str) or key not in phrases:
                raise ValueError(f"{name}: unknown pattern {key}")
            for note in phrases[key]:
                start = bar * 4 + note.start_beat
                start += track.get("late", 0) * bpm / 60000
                tick = max(0, round(start * TICKS_PER_BEAT))
                if tick >= bars * 4 * TICKS_PER_BEAT:
                    raise ValueError(f"{name}: late hit extends past the last bar")
                start = tick / TICKS_PER_BEAT
                duration = min(note.duration_beats, bars * 4 - start)
                notes.append(Note(note.pitch, start, duration, note.velocity))
                count += 1
                seconds += duration * 60 / bpm
                if count > 8192 or seconds > 2400:
                    raise ValueError("Too many simultaneous or sustained notes, simplify the score")
        # One MIDI key cannot retrigger until its previous note has ended.
        following = {}
        for n in sorted(notes, key=lambda n: n.start_beat, reverse=True):
            if n.pitch in following:
                n.duration_beats = min(n.duration_beats, following[n.pitch] - n.start_beat)
                if n.duration_beats <= 0:
                    raise ValueError(f"{name}: duplicate pitch at beat {n.start_beat:g}")
            following[n.pitch] = n.start_beat
        parts.append(Part(name, instrument, track, notes))
    return parts
