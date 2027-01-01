"""Ask for score edits as data. Never evaluate generated code."""
from __future__ import annotations

import base64
import json
import os
import subprocess
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from .score import apply_patch, compile_score, DRUMS, INSTRUMENTS, LIMITS

GUIDE = """
You are Monk, a musician working on a loop with a producer. Respond ONLY with
one JSON object {"reply":"short musical explanation","changes":{...}}.
Do not use tools, run commands, read files, or include Markdown. All context
is here. Changes are a recursive merge patch on the score. Omit unchanged
keys, replace arrays in full, delete a track or pattern by setting it to null.
For a question, answer in reply with empty changes. Don't claim to hear audio
unless a recording is attached. If present it's the current mix before edits.

Score example (also a valid changes object):
{"bpm":85,"bars":4,"swing":0.13,"tracks":{
  "Piano":{"instrument":"keys","space":0.3,"roll":6,"patterns":{
    "A":[[0,"D3 A3 C4 E4 F4",1.4,73],[2.5,"A3 C4 F4",0.63,60]],
    "B":[[0,"G2 F3 B3 E4",2.75,71]]},"sequence":["A","B"]},
  "Kit":{"instrument":"drums","patterns":{
    "a":[[0,"kick hat",0.1,96],[0.5,"hat",0.1,48],[1,"snare",0.1,89],
         [2,"kick",0.1,95],[3,"snare",0.1,90]]},"sequence":["a"]}}}
Example changes for just a fader and timing:
{"tracks":{"Kit":{"db":-3,"late":10}}}

4/4, 1-32 bars, 40-240 bpm, up to 12 tracks. Each pattern is ONE bar.
Events are [beat from 0 to <4, space-separated pitches like "Bb3 D4" or
drum names, duration in beats 0.01-16, integer velocity 1-127].
C4=60, A0-C8. No chord symbols. Never duplicate a pitch on the same beat.
Sequence is an array of 1 to bars pattern IDs repeated cyclically. "-" rests.
Track names use letters, digits, spaces, - or _. Each new track requires
instrument, patterns, sequence. All other track fields optional, default 0.
db gain, pan (-1 left), space reverb send, delay dotted eighth echo send,
late in ms, roll in ms between chord tones. Swing delays offbeat eighths by
swing/2 beats, 0 straight, 0.33 triplet. Track swing overrides global swing.
Use intentional voicing and voice leading, varied dynamics, space for breath,
memorable motifs and occasional rhythmic variations. Preserve the producer's
existing choices unless asked to change them. Default to 4 or 8 bars. For a
new song, compose actual music in the requested style, don't copy the example.
""" + f"\nInstruments: {INSTRUMENTS}. Drum names: {tuple(DRUMS)}. Track ranges: {LIMITS}."


def codex(prompt, model):
    args = ["codex", "exec", "--ephemeral", "--skip-git-repo-check",
            "--sandbox", "read-only", "--ignore-user-config", "--no-subagents",
            "--web-search", "disabled"]
    if model:
        args.extend(["--model", model])
    try:
        with TemporaryDirectory() as cwd:
            result = subprocess.run([*args, "-"], cwd=cwd, input=prompt, text=True,
                                    capture_output=True, timeout=240)
    except FileNotFoundError as exc:
        raise ValueError("Install and sign in to the Codex CLI, or use --provider audio.") from exc
    except subprocess.TimeoutExpired as exc:
        raise ValueError("Codex timed out after four minutes.") from exc
    if result.returncode:
        raise ValueError(f"Codex failed. Check codex login status. {result.stderr[-500:]}")
    return result.stdout.strip()


def responses(prompt, model, recording):
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        raise ValueError("Audio mode needs OPENAI_API_KEY. Use --provider codex for score-only chat.")
    content = [{"type": "input_text", "text": prompt}]
    if recording:
        encoded = base64.b64encode(recording).decode("ascii")
        content.append({"type": "input_audio", "audio_url": "data:audio/wav;base64," + encoded})
    body = {"model": model or "gpt-6.3-astra", "store": False,
            "input": [{"role": "user", "content": content}]}
    req = Request("https://api.openai.com/v1/responses", json.dumps(body).encode(),
                  {"Content-Type": "application/json", "Authorization": "Bearer " + key})
    try:
        with urlopen(req, timeout=240) as response:
            data = json.load(response)
    except HTTPError as exc:
        raise ValueError(f"OpenAI error {exc.code}: {exc.read(400).decode(errors='replace')}") from exc
    return "".join(c["text"] for item in data["output"] for c in item.get("content", [])
                   if c["type"] == "output_text")


def compose(score, recent, request, provider, model, recording, *, review=False):
    from .listener import listen

    if review and not recording:
        raise ValueError("A listening pass needs a rendered recording.")
    context = json.dumps({"recent_edits": recent, "score": score, "request": request})
    prompt = GUIDE + ("\n" + REVIEW if review else "") + "\n" + context
    for attempt in range(2):
        if provider == "audio":
            raw = responses(prompt, model, recording)
        elif review:
            raw = listen(prompt, model, recording)
        else:
            raw = codex(prompt, model)
        try:
            result = json.loads(raw.strip().removeprefix("```json").removesuffix("```"))
            if not isinstance(result, dict) or not isinstance(result.get("reply"), str):
                raise ValueError("Expected a reply string and changes object")
            updated = apply_patch(score, result["changes"])
            parts = compile_score(updated)
            if review:
                if result.get("heard") is not True:
                    raise ValueError("Model did not confirm hearing the draft")
                if any(updated[k] != score[k] for k in ("bars", "bpm")):
                    raise ValueError("Keep the tempo and length unchanged")
                if not any(p.notes for p in parts):
                    raise ValueError("A review cannot silence the entire song")
                instruments = {p.name: p.instrument for p in parts}
                if instruments != {k: v["instrument"] for k, v in score["tracks"].items()}:
                    raise ValueError("Keep all the same instruments and tracks")
            return result["reply"], updated
        except (KeyError, ValueError) as exc:
            if attempt:
                raise ValueError(f"Couldn't apply model edit: {exc}") from exc
            prompt += f"\nInvalid response: {raw[:32000]}\nError: {exc}. Return corrected JSON."


REVIEW = """
LISTENING PASS. The attached audio is the freshly rendered draft in score.
Listen to it from beginning to end. Evaluate how well it realizes the producer's
request. Identify a specific audible moment by bar or time in your reply.
Check pocket, masking, voice leading, dynamics, repetition and the loop boundary.
Use the smallest musical change that addresses the clearest audible problem.
Respect intentional rests and contrasts. Preserve the draft's tempo, bar count,
instrumentation and any explicit constraints. The patch is relative to this
draft. Do not apply the original request a second time. If it already works,
return empty changes and explain what works. If the audio was unavailable,
return {"reply":"Audio unavailable","changes":{},"heard":false}.
Otherwise include "heard":true in addition to reply and changes.
"""
