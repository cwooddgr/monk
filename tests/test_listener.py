import io
import json
from pathlib import Path
from types import SimpleNamespace
import unittest

from monk.listener import _request


def fake_server(modalities, *events):
    model = {"model": "one", "isDefault": True, "inputModalities": modalities}
    replies = [
        {"id": 1, "result": {}},
        {"id": 2, "result": {"data": [model]}},
        {"id": 3, "result": {"thread": {"id": "test"}}},
        *events,
    ]
    return SimpleNamespace(stdin=io.StringIO(), stdout=map(json.dumps, replies))


class ListenerTests(unittest.TestCase):
    def test_forwards_local_audio_and_uses_final_message(self):
        server = fake_server(["text", "audio"],
            {"method": "item/completed", "params": {"item": {
                "type": "agentMessage", "phase": "commentary", "text": "working"}}},
            {"method": "item/completed", "params": {"item": {
                "type": "agentMessage", "phase": "final_answer", "text": "done"}}},
            {"method": "turn/completed", "params": {"turn": {"status": "completed"}}})
        self.assertEqual(_request(server, "Review", None, Path("mix.wav")), "done")
        messages = [json.loads(x) for x in server.stdin.getvalue().splitlines()]
        self.assertTrue(messages[-2]["params"]["ephemeral"])
        self.assertEqual(messages[-1]["params"]["input"][1],
                         {"type": "localAudio", "path": "mix.wav"})

    def test_no_audio_support(self):
        server = fake_server(["text"])
        with self.assertRaisesRegex(ValueError, "lacks audio"):
            _request(server, "Review", None, Path("mix.wav"))
        self.assertNotIn("turn/start", server.stdin.getvalue())

    def test_failed_turn(self):
        server = fake_server(["audio"], {"method": "turn/completed", "params": {
            "turn": {"status": "failed", "error": {"message": "Cannot read file"}}}})
        with self.assertRaisesRegex(ValueError, "Cannot read file"):
            _request(server, "Review", None, Path("mix.wav"))
