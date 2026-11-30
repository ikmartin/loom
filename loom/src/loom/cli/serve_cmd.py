"""`loom serve [--port N] [--open] [--no-compile]`, and for work on the viewer `--viewer PATH`."""

from __future__ import annotations

import time
import webbrowser
from pathlib import Path

import click

from loom.cli._common import note
from loom.cli._quilt import open_quilt, quilt_option
from loom.errors import EnvError
from loom.render.serve import BUILD_URL, DEFAULT_PORT, CannotBind, ServeSession, locate_bundle, open_url


@click.command()
@click.option(
    "--port",
    type=int,
    default=None,
    help=f"Port to listen on; fails if busy. Default: the one this quilt keeps on loom's home, else {DEFAULT_PORT}.",
)
@click.option("--open", "open_browser", is_flag=True, help="Open the browser.")
@click.option(
    "--no-compile",
    is_flag=True,
    help="Run no TeX: compile nothing, neither after a change nor on starting, and make no snippets.",
)
@click.option(
    "--viewer",
    default=None,
    metavar="PATH",
    hidden=True,
    help="Serve the built viewer at PATH from where it lies, read on every request, so a rebuild of it shows on a reload: for trying a change to the viewer.",
)
@quilt_option
def serve(port: int | None, open_browser: bool, no_compile: bool, viewer: str | None, quilt_path: str | None) -> None:
    """Serve the viewer for this quilt and keep it current: it republishes on every change until interrupted.

    The viewer is at /, and what it reads at /build/. One server runs per quilt. At rest after each build it removes what loom keeps for no purpose any more, as a whole loom build does: from .loom/cache/ what its last build does not name, a picture of the publication before a minute after it was replaced, and anything a build does not make, or anything at all while another build runs, once nothing has written it for an hour; expired scratch and old saved previews. Every document a change reaches compiles in the background, the one being read first, as does on starting each one never compiled or edited since; a compile that makes no PDF leaves the last good one, and `loom status` lists it.

    A quilt an earlier loom made is served waiting: the viewer offers to bring it forward, as loom upgrade does, and nothing is built until it has.
    """
    from loom.viewer_bundle import BundleEnvError

    quilt = open_quilt(quilt_path, older=True)
    if port is None:
        from loom.app.registry import port_of

        # the port the home keeps for this quilt: its viewer's preferences and layout are kept per port
        port = port_of(quilt.root) or DEFAULT_PORT
    try:
        bundle = Path(viewer).expanduser().resolve() if viewer else locate_bundle()
    except BundleEnvError as e:
        raise EnvError(f"{e}: point it at a built viewer (the directory holding index.html), or unset it") from None
    if viewer and (bundle is None or not (bundle / "index.html").is_file()):
        raise EnvError(f"--viewer {viewer} has no index.html; build the viewer there first, then start loom serve")
    if bundle is None:
        raise EnvError(
            "the viewer bundle is not installed: set LOOM_VIEWER_BUNDLE, or use a loom checkout with the vendored bundle"
        )
    running = open_url(quilt.root)
    if running:
        # two servers on one quilt rebuild after each other's writes and hand out two tokens for one write API
        raise EnvError(f"loom serve is already running for this quilt at {running}; open that, or stop it first")
    session = ServeSession(quilt, bundle, port, compile_masters=not no_compile, live=bool(viewer))
    try:
        session.listen()
    except CannotBind as exc:
        raise EnvError(
            f"cannot listen on port {port}: {exc.why}; pass --port N for another, or stop what holds it"
        ) from exc
    except OSError as exc:
        # anything else the start could not do: the quilt's record of the server, a folder of the machine's
        where = f" ({exc.filename})" if exc.filename else ""
        raise EnvError(f"cannot start the server: {exc.strerror or exc}{where}") from exc
    from loom.app.registry import join

    # on the home's list from now on, keeping the port it listens on where no other quilt was given it
    join(quilt.root)
    # the URL first: a cold first build compiles every block the converter cannot translate, and a silent wait looks like a hang
    said = (
        "this quilt was made by an earlier loom: the viewer offers to bring it forward"
        if session.older is not None
        else f"build directory at {session.url.rstrip('/')}{BUILD_URL}"
    )
    note(f"loom serve: {session.url}  ({said}; Ctrl-C to stop)")
    if open_browser:
        webbrowser.open(session.url)
    # A terminal closed or a `kill` stops a server with SIGTERM, not Ctrl-C; either way it stops cleanly, so `.loom/local/serve.json` never tells a command that something is still listening.
    import signal

    def _term(*_: object) -> None:
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, _term)
    try:
        # inside: a stop that comes during the first build, as the home's can, is a clean stop too
        session.start()
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        note("loom serve: stopping")
    finally:
        session.stop()
