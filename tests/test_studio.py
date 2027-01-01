import base64
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import wave

from click.testing import CliRunner
import mido
import numpy as np

from monk.cli import cli
from monk.midi import note_name_to_midi, TICKS_PER_BEAT
from monk.score import apply_patch, compile_score, DRUMS, PROGRAMS
from monk.studio import Studio
from monk.synth import RATE, mix


SONG = {
    "bpm": 120, "bars": 2, "swing": .2,
    "tracks": {
        "Keys": {"instrument": "keys", "patterns": {"A": [[0, "Bb3 D4", 2, 75]]},
                 "sequence": ["A", "-"]},
        "Drums": {"instrument": "drums", "patterns": {"B": [[.5, "hat", .1, 80]]},
                  "sequence": ["B"]},
    }
}


class ScoreTests(unittest.TestCase):
    def test_pitch(self):
        self.assertEqual(note_name_to_midi("Bb3"), 58)
        self.assertEqual(note_name_to_midi("Cb4"), 59)
        self.assertEqual(note_name_to_midi("B#3"), 60)
        with self.assertRaises(ValueError):
            note_name_to_midi("Cmaj7")

    def test_swing_roll_rest_and_repeat(self):
        edited = apply_patch(SONG, {"tracks": {"Keys": {"roll": 25}, "Drums": {"late": 10}}})
        keys, drums = compile_score(edited)
        self.assertEqual([n.start_beat for n in keys.notes], [0, .05])
        self.assertEqual(len(drums.notes), 2)
        for i, n in enumerate(drums.notes):
            self.assertAlmostEqual(n.start_beat, i*4+.62, delta=1/TICKS_PER_BEAT)
        self.assertNotIn("roll", SONG["tracks"]["Keys"])

    def test_reject_invalid_data(self):
        for edit in ({"bars": 0}, {"bpm": float("nan")}, {"tracks": {"../Keys": {}}},
                     {"tracks": {"Keys": {"sequence": ["missing"]}}},
                     {"tracks": {"Drums": {"patterns": {"B": [[0, "snare", .2, 200]]}}}},
                     {"tracks": {"Keys": {"patterns": {"A": [[0, "F4 F4", 1, 70]]}}}}):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                compile_score(apply_patch(SONG, edit))

    def test_all_voices(self):
        for name in [*PROGRAMS, *DRUMS]:
            with self.subTest(name=name):
                track = {"instrument": name if name in PROGRAMS else "drums",
                         "patterns": {"A": [[0, "C4" if name in PROGRAMS else name, .25, 92]]},
                         "sequence": ["A"]}
                score = {"bpm": 240, "bars": 1, "tracks": {"Part": track}}
                audio = mix(score, compile_score(score))
                self.assertEqual(audio.shape, (2, RATE))
                self.assertTrue(.03 < np.max(np.abs(audio)) < 1)


class StudioTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.studio = Studio(Path(folder.name) / "test song")
        self.studio.init()
        self.studio.publish(SONG, [])

    def test_exports(self):
        wav = self.studio.wav.read_bytes()
        self.studio.render()
        self.assertEqual(wav, self.studio.wav.read_bytes())
        with wave.open(str(self.studio.wav)) as f:
            self.assertEqual((f.getnchannels(), f.getframerate(), f.getnframes()), (2, RATE, 4*RATE))
        mid = mido.MidiFile(self.studio.midi)
        self.assertAlmostEqual(mid.length, 4)
        self.assertEqual(len(mid.tracks), 3)
        drums = mid.tracks[2]
        hits = [m for m in drums if m.type == "note_on"]
        self.assertEqual([m.channel for m in hits], [9, 9])
        self.assertEqual(hits[0].time, round(.6*TICKS_PER_BEAT))

    @patch("monk.composer.codex", return_value='{"reply":"Oops","changes":{"bpm":0}}')
    def test_invalid_response_does_not_publish(self, mock):
        with self.assertRaisesRegex(ValueError, "BPM"):
            self.studio.edit("speed up", "codex", None)
        self.assertEqual(mock.call_count, 2)
        self.assertEqual(self.studio.read(), SONG)
        self.assertEqual(self.studio.edits(), [])

    @patch("monk.synth.mix", side_effect=ValueError("bad mix"))
    def test_render_failure_preserves_project(self, _):
        paths = [self.studio.song, self.studio.history, self.studio.midi, self.studio.wav]
        before = [p.read_bytes() for p in paths]
        with self.assertRaisesRegex(ValueError, "bad mix"):
            self.studio.publish(dict(SONG, bpm=147), [])
        self.assertEqual(before, [p.read_bytes() for p in paths])

    @patch("monk.composer.subprocess.run")
    def test_chat_undo_and_followup(self, run):
        def answer(changes, text):
            return subprocess.CompletedProcess([], 0, json.dumps({"reply": text, "changes": changes}))
        run.side_effect = [answer({}, "Try a bass line"), answer({"bpm": 87}, "Slower")]
        result = CliRunner().invoke(cli, ["chat", "-p", str(self.studio.root), "--no-play", "--no-review"],
                                    input="Ideas?\nSlow it down\n/status\n/quit\n")
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("87 BPM", result.output)
        self.assertIn("Try a bass line", run.call_args.kwargs["input"])
        self.assertIn("read-only", run.call_args.args[0])
        self.assertEqual(self.studio.read()["bpm"], 87)
        self.studio.undo()
        self.assertEqual(self.studio.read(), SONG)

    @patch.dict("os.environ", OPENAI_API_KEY="test")
    @patch("monk.composer.urlopen")
    def test_audio_mode_attaches_actual_mix(self, urlopen):
        reply = '{"reply":"More swing","changes":{"swing":0.28}}'
        data = {"output": [{"content": [{"type": "output_text", "text": reply}]}]}
        review = '{"heard":true,"reply":"Softer","changes":{"tracks":{"Keys":{"db":-2}}}}'
        feedback = {"output": [{"content": [{"type": "output_text", "text": review}]}]}
        urlopen.side_effect = [io.BytesIO(json.dumps(d).encode()) for d in (data, feedback)]
        before = self.studio.wav.read_bytes()
        self.studio.edit("More swing", "audio", "custom")
        req = json.loads(urlopen.call_args_list[0].args[0].data)
        self.assertEqual(req["model"], "custom")
        clip = req["input"][0]["content"][1]["audio_url"].split(",")[1]
        self.assertEqual(base64.b64decode(clip), before)
        second = json.loads(urlopen.call_args_list[1].args[0].data)
        draft = second["input"][0]["content"][1]["audio_url"].split(",")[1]
        self.assertEqual(base64.b64decode(draft), self.studio.draft.read_bytes())
        self.assertNotEqual(self.studio.draft.read_bytes(), before)
        self.assertNotEqual(self.studio.wav.read_bytes(), self.studio.draft.read_bytes())
        self.assertEqual(self.studio.read()["swing"], .28)

    @patch("monk.listener.listen")
    @patch("monk.composer.codex")
    def test_automatic_review_from_empty_project(self, compose, listen):
        fresh = Studio(self.studio.root.parent / "fresh")
        fresh.init()
        compose.return_value = json.dumps({"reply": "A groove", "changes": SONG})
        listen.return_value = json.dumps({
            "heard": True, "reply": "The hats were too sharp.",
            "changes": {"tracks": {"Drums": {"db": -3}}}
        })
        result = CliRunner().invoke(cli, ["ask", "-p", str(fresh.root), "A groove"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("too sharp", result.output)
        self.assertEqual(listen.call_count, 1)
        prompt, model, audio = listen.call_args.args
        self.assertIn("A groove", prompt)
        self.assertIn("LISTENING PASS", prompt)
        self.assertEqual(audio, self.studio.wav.read_bytes())
        self.assertEqual(fresh.draft.read_bytes(), audio)
        self.assertNotEqual(fresh.wav.read_bytes(), audio)
        self.assertEqual(fresh.read()["tracks"]["Drums"]["db"], -3)
        self.assertEqual(fresh.read()["tracks"]["Keys"], SONG["tracks"]["Keys"])
        self.assertEqual(len(fresh.edits()), 1)
        fresh.undo()
        self.assertFalse(fresh.wav.exists() or fresh.midi.exists() or fresh.draft.exists())
        self.assertFalse(fresh.read()["tracks"])

    @patch("monk.listener.listen")
    @patch("monk.composer.codex")
    def test_questions_and_opt_out_skip_review(self, compose, listen):
        compose.side_effect = ['{"reply":"yes","changes":{}}', '{"reply":"slower","changes":{"bpm":87}}']
        self.studio.edit("Ideas?", "codex", None)
        result = CliRunner().invoke(cli, ["ask", "--no-review", "-p", str(self.studio.root), "Slower"])
        self.assertEqual(result.exit_code, 0, result.output)
        listen.assert_not_called()
        self.assertEqual(self.studio.read()["bpm"], 87)

    @patch("monk.listener.listen", side_effect=ValueError("Offline"))
    @patch("monk.composer.codex", return_value='{"reply":"slower","changes":{"bpm":87}}')
    def test_review_failure_keeps_valid_draft(self, compose, listen):
        text, changed = self.studio.edit("Slower", "codex", None)
        self.assertTrue(changed)
        self.assertIn("unreviewed", text)
        self.assertEqual(self.studio.read()["bpm"], 87)
        self.assertEqual(self.studio.wav.read_bytes(), listen.call_args.args[2])
        self.assertFalse(self.studio.draft.exists())

    @patch("monk.listener.listen")
    def test_manual_review_refuses_invalid_and_accepts_no_change(self, listen):
        listen.return_value = '{"heard":true,"reply":"Faster","changes":{"bpm":160}}'
        with self.assertRaisesRegex(ValueError, "tempo"):
            self.studio.edit("Listen", "codex", None, review_only=True)
        self.assertFalse(self.studio.edits())
        listen.return_value = '{"heard":true,"reply":"Nice groove","changes":{}}'
        result = CliRunner().invoke(cli, ["review", "-p", str(self.studio.root), "Check the kit"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("Check the kit", listen.call_args.args[0])
        self.assertIn("Nice groove", result.output)
        self.assertEqual(self.studio.read(), SONG)
        self.assertFalse(self.studio.draft.exists())

    @patch("monk.listener.listen")
    def test_manual_review_protects_concurrent_changes(self, listen):
        def while_listening(*args):
            self.studio.publish(dict(SONG, bpm=135), [])
            return '{"heard":true,"reply":"More swing","changes":{"swing":0.3}}'
        listen.side_effect = while_listening
        with self.assertRaisesRegex(ValueError, "Project changed"):
            self.studio.edit("Review", "codex", None, review_only=True)
        self.assertEqual(self.studio.read()["bpm"], 135)
        self.assertFalse(self.studio.edits())

    def test_demo_and_legacy_init(self):
        runner = CliRunner()
        demo = Studio(self.studio.root.parent / "demo")
        result = runner.invoke(cli, ["init", str(demo.root), "--demo"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(len(compile_score(demo.read())), 5)
        self.assertTrue(demo.wav.exists())
        result = runner.invoke(cli, ["init", str(demo.root), "--demo"])
        self.assertNotEqual(result.exit_code, 0)
        legacy = demo.root.parent / "legacy"
        result = runner.invoke(cli, ["init", str(legacy), "-t", "minimal"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertTrue((legacy / "legacy.rpp").exists())
