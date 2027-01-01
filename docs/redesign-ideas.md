# What changed in Monk 0.2

The [September 2026 proposal](https://github.com/cwooddgr/monk/blob/1df18b5cb0d518ae899ca7116af84083f05ff920/docs/redesign-ideas.md) identified four ways to improve the January prototype. Here is where each landed.

| Original concern | Current approach |
|---|---|
| The model had to list every note of every repeat. | A [score](score.md) defines reusable one-bar patterns, sequences, velocity, swing, track offsets and chord rolls. The model returns JSON edits. |
| Only the user heard the render. | The model gets a rendered WAV for one review pass. It can leave the draft intact or suggest a revision. The user can compare the first take with the result and undo the turn. |
| Timbre and effects depended on REAPER configuration. | Monk synthesizes its own instruments and kit, handles gain and pan, and provides room and echo sends. |
| The prototype pinned one model. | New projects use Codex by default or the OpenAI Responses API. Choose a model with `--model` or `MONK_MODEL`. Review requires audio input. |

## What to listen for

In the first live review of *After Hours*, the model identified a snare fill competing with the vibraphone at the end of bar eight. It lowered the velocity of four snare hits. Because bars four and eight share the fill, both changed. This is a useful test for future edits that should affect a single repetition.

The current workflow has one review per musical edit. The reviewer hears the draft. To have it evaluate the revised take as well, run `monk review` again. Each explicit review can change the score.

[Getting started](../README.md) · [Architecture and legacy projects](../PROJECT.md)
