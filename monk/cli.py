"""Monk command line and listening loop."""
from __future__ import annotations

import shutil
from functools import wraps
from pathlib import Path

import click

from . import __version__
from .preview import play_audio, PreviewError
from .studio import Studio


def friendly(fn):
    @wraps(fn)
    def run(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except (ValueError, OSError, PreviewError) as exc:
            raise click.ClickException(str(exc)) from exc
    return run


project_option = click.option("--project", "-p", type=click.Path(exists=True, path_type=Path),
                              default=".", help="Project directory (default: here).")


def chat_options(fn):
    fn = click.option("--model", envvar="MONK_MODEL", help="Override the provider model.")(fn)
    fn = click.option("--provider", type=click.Choice(["codex", "audio"]), default="codex",
                      help="Use Codex, or send the score and WAV to the OpenAI API.")(fn)
    return project_option(fn)


@click.group()
@click.version_option(version=__version__)
def cli():
    """Make music with words, MIDI and an offline stereo synth."""


@cli.command()
@click.argument("name", type=click.Path(path_type=Path))
@click.option("--demo", is_flag=True, help="Start with After Hours, a 16-bar jazz beat.")
@click.option("--template", "-t", help="Create a legacy REAPER project, e.g. -t minimal.")
@friendly
def init(name, demo, template):
    """Create a project directory, optionally with a playable demo."""
    if template is not None:
        if template != "minimal" or demo:
            raise ValueError("The legacy template is minimal and cannot be combined with --demo.")
        from .rpp import ReaperProject

        name.mkdir(parents=True)
        for sub in ("audio", "midi", "renders"):
            (name / sub).mkdir()
        path = name / f"{name.name}.rpp"
        shutil.copy(Path(__file__).parent / "templates" / "minimal.rpp", path)
        project = ReaperProject.load(path)
        project.set_render_file(f"renders/{name.name}")
        project.save()
        click.echo(f"Created {path}")
        return
    studio = Studio(name)
    studio.init(demo)
    click.echo(f"Created {studio.song}")
    if demo:
        click.echo(studio.status())
        click.echo(studio.wav)
    click.echo(f'Run monk chat -p "{name}" to start.')


def preview(studio, play):
    if not studio.wav.is_file():
        return
    click.echo(f"{studio.wav}\n{studio.midi}")
    if play:
        try:
            play_audio(studio.wav)
        except KeyboardInterrupt:
            click.echo("Stopped.")


@cli.command()
@project_option
@click.option("--play", is_flag=True, help="Play after rendering.")
@friendly
def render(project, play):
    """Bounce song.json to stereo WAV and multitrack MIDI offline."""
    studio = Studio(project)
    studio.render()
    preview(studio, play)


@cli.command()
@project_option
@click.option("--kit", type=click.Path(path_type=Path), required=True,
              help="Trusted local GuitarGeorgeKit package to build with Swift.")
@click.option("--tone", multiple=True, help="TRACK=acoustic, TRACK=twelve or TRACK=trigger.")
@click.option("--room", type=click.FloatRange(0, 2), default=1., show_default=True,
              help="Chamber return level. Set to zero to bypass the chamber.")
@click.option("--play", is_flag=True, help="Play the alternate take.")
@friendly
def george(project, kit, tone, room, play):
    """Audition Guitar George guitars in renders/george.wav. Leave the mix intact."""
    from .george import render_george

    studio = Studio(project)
    output = studio.wav.with_name("george.wav")
    choices = {}
    for pair in tone:
        name, sep, preset = pair.partition("=")
        if not sep:
            raise ValueError("Expected --tone 'Track name=trigger'")
        choices[name] = preset
    render_george(studio, kit, choices, room, output)
    click.echo(output)
    if play:
        play_audio(output)


@cli.command()
@project_option
@friendly
def status(project):
    """Show the tempo, length and parts."""
    click.echo(Studio(project).status())


@cli.command()
@project_option
@friendly
def undo(project):
    """Restore the previous score and re-render."""
    studio = Studio(project)
    click.echo(f"Undid {studio.undo()}")
    click.echo(studio.status())


REVIEW_DEFAULT = "Review this loop for musical and mix improvements. Retain its character."
review_option = click.option("--review/--no-review", default=True, show_default=True,
                             help="Send the rendered draft to the selected model for one listening pass.")


def make_edit(studio, request, provider, model, play, review=True, review_only=False):
    if not review_only:
        click.echo("Composing…" if provider == "codex" else "Requesting an edit from the OpenAI API…")
    reply, changed = studio.edit(request, provider, model, review=review,
                                 review_only=review_only, progress=click.echo)
    click.echo(reply)
    if changed or review_only:
        if studio.draft.exists():
            click.echo(f"First take: {studio.draft}")
        preview(studio, play)


@cli.command()
@click.argument("request")
@chat_options
@review_option
@click.option("--play", is_flag=True, help="Play after editing.")
@friendly
def ask(request, project, provider, model, play, review):
    """Make one natural-language request and render any changes."""
    make_edit(Studio(project), request, provider, model, play, review)


@cli.command()
@click.argument("focus", required=False, default=REVIEW_DEFAULT)
@chat_options
@click.option("--play", is_flag=True, help="Play the reviewed mix.")
@friendly
def review(focus, project, provider, model, play):
    """Send this score and WAV for a listening pass and apply any revisions."""
    make_edit(Studio(project), focus, provider, model, play, review_only=True)


HELP = "/render  preview    /review [focus]  listen and revise    /status    /undo    /quit"


@cli.command()
@chat_options
@review_option
@click.option("--no-play", is_flag=True, help="Write previews without starting a player.")
@friendly
def chat(project, provider, model, no_play, review):
    """Open a music session. Existing .rpp projects use the legacy chat."""
    studio = Studio(project)
    if not studio.song.exists():
        files = [project] if project.is_file() and project.suffix == ".rpp" else list(project.glob("*.rpp"))
        if len(files) > 1:
            raise ValueError("Multiple REAPER projects. Choose one with -p FILE.rpp.")
        if files:
            from .chat import run_chat
            return run_chat(files[0])

    click.echo(f"Monk  ·  {studio.root.name}  ·  {provider}")
    click.echo(studio.status())
    if provider == "audio":
        click.echo("Audio mode sends the current mix and score to the OpenAI API on each request.")
    if review:
        click.echo("Auto-review sends each new draft WAV to the selected model. Use --no-review to skip.")
    click.echo(HELP)
    while True:
        try:
            request = input("\nYou › ").strip()
            if not request:
                continue
            cmd = request.lower()
            if cmd in ("/quit", "/q", "/exit"):
                break
            if cmd == "/status":
                click.echo(studio.status())
            elif cmd == "/render":
                studio.render()
                preview(studio, not no_play)
            elif cmd == "/undo":
                click.echo(f"Undid {studio.undo()}")
                preview(studio, not no_play)
            elif cmd == "/review" or cmd.startswith("/review "):
                focus = request[len("/review"):].strip() or REVIEW_DEFAULT
                make_edit(studio, focus, provider, model, not no_play, review_only=True)
            elif cmd.startswith("/"):
                click.echo(HELP)
            else:
                make_edit(studio, request, provider, model, not no_play, review)
        except (KeyboardInterrupt, EOFError):
            click.echo()
            break
        except (ValueError, OSError, PreviewError) as exc:
            click.echo(f"Monk: {exc}", err=True)


@cli.command()
def version():
    """Show version information."""
    click.echo(f"Monk Music v{__version__}")


if __name__ == "__main__":
    cli()
