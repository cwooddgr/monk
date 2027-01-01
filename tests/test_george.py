"""Offline checks for the optional Swift renderer and stereo chamber."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from monk.george import render_george, string_events
from monk.midi import Note
from monk.studio import Studio
from monk.score import compile_score
from monk.synth import RATE, mix


class GeorgeTests(unittest.TestCase):
    def test_rolled_chord_and_restrike(self):
        notes = [Note(50, 0, 1), Note(57, .04, .5), Note(62, .08, .5),
                 Note(66, .12, .5), Note(50, 1, .5)]
        events = string_events(notes, 120)
        plucks = [e for e in events if e["kind"] == "pluck"]
        self.assertEqual([e["string"] for e in plucks], [2, 3, 4, 5, 2])
        stops = [e["time"] for e in events if e["kind"] == "damp" and e["string"] == 2]
        self.assertEqual(stops, [.75])

    def test_unplayable_stroke(self):
        for pitches in ([39], [40, 45, 50, 55, 59, 64, 66]):
            with self.assertRaisesRegex(ValueError, "fingering"):
                string_events([Note(k, 0, 1) for k in pitches], 90)

    def test_chamber_and_dry_override(self):
        score = {"bars": 1, "bpm": 240, "tracks": {
            "Steel": {"instrument": "acoustic", "sequence": ["a"],
                      "patterns": {"a": [[0, "E2", .25, 76]]}, "space": .5}}}
        parts = compile_score(score)
        stem = np.zeros(RATE, dtype="f")
        stem[0] = .4
        dry = mix(score, parts, stems={"Steel": stem}, chamber_level=0)
        wet = mix(score, parts, stems={"Steel": stem}, chamber_level=1)
        self.assertFalse(dry[:, 1:].any())
        self.assertTrue(wet[:, 1:].any())
        self.assertFalse(np.array_equal(wet[0], wet[1]))
        self.assertEqual(stem[0], np.float32(.4))

    @patch("monk.george.guitar_stems")
    def test_preserves_original(self, stems):
        with TemporaryDirectory() as folder:
            studio = Studio(Path(folder)/"test")
            studio.init()
            studio.publish({"bars": 1, "bpm": 240, "tracks": {
                "Steel": {"instrument": "acoustic", "sequence": ["a"],
                          "patterns": {"a": [[0, "E2", .25, 76]]}}}}, [])
            previous = studio.wav.read_bytes()
            kit = Path(folder)/"kit"
            probe = kit/"Tests/InstrumentTests/ToneProbe.swift"
            probe.parent.mkdir(parents=True)
            probe.touch()
            stems.return_value = {"Steel": np.zeros(RATE, dtype="f")}
            alt = studio.wav.with_name("george.wav")
            render_george(studio, kit, {}, 1, alt)
            self.assertNotEqual(alt.read_bytes(), previous)
            self.assertEqual(studio.wav.read_bytes(), previous)
