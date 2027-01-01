"""One audio inference through the signed-in Codex app server over stdio."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Timer

from . import __version__


def _request(server, prompt, model, wav):
    def send(method, params, request_id=None):
        message = {"method": method, "params": params}
        if request_id is not None:
            message["id"] = request_id
        print(json.dumps(message), file=server.stdin, flush=True)

    send("initialize", {"clientInfo": {"name": "monk", "title": "Monk Music",
                                       "version": __version__}}, 1)
    answer = None
    for line in server.stdout:
        event = json.loads(line)
        if event.get("error"):
            raise ValueError(event["error"]["message"])
        method = event.get("method")
        params = event.get("params", {})
        if method and "id" in event:
            raise ValueError(f"Unexpected Codex request during listening: {method}")
        if event.get("id") == 1:
            send("initialized", {})
            send("model/list", {}, 2)
        elif event.get("id") == 2:
            models = event["result"]["data"]
            chosen = next((m for m in models if (m["model"] == model if model else m["isDefault"])), None)
            if not chosen or "audio" not in chosen["inputModalities"]:
                options = [m["model"] for m in models if "audio" in m["inputModalities"]]
                hint = f"Try --model {options[0]}." if options else "Try --provider audio."
                raise ValueError(f"Selected Codex model lacks audio input. {hint}")
            send("thread/start", {
                "model": chosen["model"], "ephemeral": True, "sandbox": "read-only",
                "approvalPolicy": "never", "config": {"web_search": "disabled"},
                "baseInstructions": "Evaluate the supplied music. Return JSON only. Never use tools.",
            }, 3)
        elif event.get("id") == 3:
            send("turn/start", {
                "threadId": event["result"]["thread"]["id"],
                "input": [{"type": "text", "text": prompt, "text_elements": []},
                          {"type": "localAudio", "path": str(wav)}],
            }, 4)
        elif method == "item/completed":
            item = params["item"]
            if item["type"] == "agentMessage" and item.get("phase") != "commentary":
                answer = item["text"]
        elif method == "turn/completed":
            turn = params["turn"]
            if turn["status"] != "completed" or not answer:
                error = turn.get("error") or {}
                raise ValueError(error.get("message") or "No review returned by Codex.")
            return answer
    raise ValueError("Codex stopped before returning audio feedback. Check codex login status.")


def listen(prompt, model, recording):
    args = ["codex", "app-server", "--disable", "apps", "--disable", "shell_tool",
            "--disable", "multi_agent", "--disable", "multi_agent_v2"]
    with TemporaryDirectory() as cwd:
        wav = Path(cwd) / "draft.wav"
        wav.write_bytes(recording)
        with subprocess.Popen(args, cwd=cwd, text=True, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as server:
            timer = Timer(240, server.kill)
            timer.start()
            try:
                return _request(server, prompt, model, wav)
            finally:
                timer.cancel()
                server.terminate()
                try:
                    server.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    server.kill()
