"""Local project operations. Validate and render before publishing an edit."""
from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .midi import export_song
from .score import compile_score, EMPTY


def pretty(value, depth=0):
    """Keep event tuples on one line in an otherwise indented score."""
    if isinstance(value, dict):
        items = [json.dumps(k) + ": " + pretty(v, depth+1) for k, v in value.items()]
        left, right = "{}"
    elif isinstance(value, list) and value and isinstance(value[0], list):
        items = [json.dumps(event) for event in value]
        left, right = "[]"
    else:
        return json.dumps(value)
    if not items:
        return left + right
    pad = "\n" + "  "*depth
    return left + pad + "  " + ("," + pad + "  ").join(items) + pad + right


def bounce(score):
    from .synth import mix, wav_bytes

    return wav_bytes(mix(score, compile_score(score)))


class Studio:
    def __init__(self, path):
        self.root = Path(path).resolve()
        self.song = self.root / "song.json"
        self.history = self.root / ".monk_history.json"
        self.wav = self.root / "renders" / "mix.wav"
        self.draft = self.root / "renders" / "draft.wav"
        self.midi = self.root / "midi" / "song.mid"

    def init(self, demo=False):
        if self.root.exists():
            raise ValueError(f"{self.root} already exists")
        score = EMPTY
        if demo:
            score = json.loads(Path(__file__).with_name("after_hours.json").read_text())
        self.root.mkdir(parents=True)
        self.publish(score, [])

    def read(self):
        if not self.song.is_file():
            raise ValueError(f"No song.json in {self.root}. Run monk init NAME first.")
        score = json.loads(self.song.read_text())
        compile_score(score)
        return score

    def edits(self):
        if not self.history.exists():
            return []
        data = json.loads(self.history.read_text())
        if not isinstance(data, dict) or not isinstance(data.get("edits"), list):
            raise ValueError(f"Unexpected history format in {self.history}")
        return data["edits"]

    def status(self):
        score = self.read()
        summary = [f"{score['bars']} bars · {score['bpm']} BPM · "
                   f"{score.get('swing', 0):.1%} swing · {len(score['tracks'])} tracks"]
        for part in compile_score(score):
            summary.append(f"  {part.name}  {part.instrument}  {len(part.notes)} notes"
                           f"  {part.settings.get('db', 0):+g} dB")
        return "\n".join(summary)

    def publish(self, score, history=None, *, draft=None, rendered=None):
        parts = compile_score(score)
        with TemporaryDirectory(dir=self.root) as folder:
            stage = Path(folder)
            if history is not None:
                (stage / "song").write_text(pretty(score) + "\n")
                (stage / "history").write_text(json.dumps({"edits": history[-20:]}))
            if parts:
                export_song(stage / "midi", score, parts)
                (stage / "mix").write_bytes(rendered if rendered is not None else bounce(score))
            if draft is not None:
                (stage / "draft").write_bytes(draft)
            self.midi.parent.mkdir(exist_ok=True)
            self.wav.parent.mkdir(exist_ok=True)
            if parts:
                (stage / "midi").replace(self.midi)
                (stage / "mix").replace(self.wav)
            else:
                self.midi.unlink(missing_ok=True)
                self.wav.unlink(missing_ok=True)
            if draft is not None:
                (stage / "draft").replace(self.draft)
            elif history is not None:
                self.draft.unlink(missing_ok=True)
            if history is not None:
                (stage / "history").replace(self.history)
                (stage / "song").replace(self.song)

    def render(self):
        score = self.read()
        if not score["tracks"]:
            raise ValueError("Add a track before rendering.")
        self.publish(score)

    def edit(self, request, provider, model, *, review=True, review_only=False, progress=None):
        """Stage a draft and one listening pass, then publish a single undoable edit."""
        from .composer import compose

        score = self.read()
        history = self.edits()
        recent = [[e["request"], e["reply"]] for e in history[-6:]]
        if review_only:
            if not any(p.notes for p in compile_score(score)):
                raise ValueError("Add music before requesting a listening pass.")
            reply, first = "", score
        else:
            current = bounce(score) if provider == "audio" and score["tracks"] else None
            reply, first = compose(score, recent, request, provider, model, current)

        updated = first
        draft = None
        rendered = None
        if review_only or (review and first != score and any(p.notes for p in compile_score(first))):
            recording = bounce(first)
            if progress:
                progress("Listening to the draft and checking it against your request…")
            try:
                critique, updated = compose(first, recent, request, provider, model,
                                            recording, review=True)
            except (OSError, ValueError) as exc:
                if review_only:
                    raise
                reply += f"\nReview unavailable. Kept the unreviewed draft. {exc}"
            else:
                reply = f"{reply}\nReview: {critique}".strip()
                if updated != first:
                    draft = recording
            if updated == first:
                rendered = recording

        if self.read() != score or self.edits() != history:
            raise ValueError("Project changed while composing. Please retry.")
        entry = {"request": request, "reply": reply}
        history.append(entry)
        changed = updated != score
        if changed:
            entry["before"] = score
        if changed or review_only or draft is not None:
            self.publish(updated, history, draft=draft, rendered=rendered)
        else:
            with TemporaryDirectory(dir=self.root) as folder:
                stage = Path(folder) / "history"
                stage.write_text(json.dumps({"edits": history[-20:]}))
                stage.replace(self.history)
        return reply, changed

    def undo(self):
        self.read()
        history = self.edits()
        while history and "before" not in history[-1]:
            history.pop()
        if not history:
            raise ValueError("No edits to undo.")
        last = history.pop()
        self.publish(last["before"], history)
        return last["request"]
