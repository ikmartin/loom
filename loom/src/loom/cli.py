"""The `loom` command group, to which each command is added."""

from __future__ import annotations

import shutil
import signal
import sys
import webbrowser
from pathlib import Path

import click

from loom import __version__


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(__version__, "--version", "-V", prog_name="loom", message="%(prog)s %(version)s")
def main() -> None:
    """loom: a research workspace in which papers, notes, references, code and agents meet at the level of individual statements."""


@main.command()
@click.argument("quilt", default=".", type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.option(
    "--main",
    "document",
    metavar="FILE",
    help="The document to compile, a .tex file in the quilt. Default: the one .tex file that begins a document, with \\documentclass and \\begin{document}.",
)
@click.option(
    "--port",
    type=click.IntRange(0, 65535),
    default=None,
    help="The port to listen on; 0 for any free one. Default: 8930.",
)
@click.option("--open", "open_browser", is_flag=True, help="Open the viewer in the browser.")
@click.option(
    "--viewer",
    type=click.Path(file_okay=False, path_type=Path),
    hidden=True,
    help="The built viewer to serve, for work on it.",
)
def serve(quilt: Path, document: str | None, port: int | None, open_browser: bool, viewer: Path | None) -> None:
    """Show a quilt's main document as its PDF, compiled again on every save, until interrupted.

    The document compiles with latexmk and the TeX on PATH, inside the macOS sandbox where it is up, in a copy of its folder in loom's cache, so nothing is written beside your files. A save that fails to compile keeps the last good PDF on screen and shows TeX's error. Each result TeX reports is outlined on its page, and ⌘K (Ctrl-K) goes to one by its printed number, as in "Lemma 3.2", or its label.
    """
    from loom.serve import DEFAULT_PORT, VIEWER, Session, listen, say
    from loom.tex import Build, NoMainDocument, main_document

    quilt = quilt.resolve()
    if document is None:
        try:
            document = main_document(quilt)
        except NoMainDocument as none:
            if not none.found:
                raise click.UsageError(f"no .tex file in {quilt} begins a document; pass --main FILE") from None
            listed = ", ".join(none.found[:5]) + (f" and {len(none.found) - 5} more" if len(none.found) > 5 else "")
            raise click.UsageError(f"{len(none.found)} files begin a document: {listed}; pass --main FILE") from None
    elif not (quilt / document).is_file() or not (quilt / document).resolve().is_relative_to(quilt):
        raise click.BadParameter(f"{document} is not a file in {quilt}", param_hint="--main")
    if shutil.which("latexmk") is None:
        raise click.ClickException("latexmk is not on PATH: install TeX Live, or put its programs on PATH")
    viewer = viewer or VIEWER
    if not (viewer / "index.html").is_file():
        raise click.ClickException(f"the viewer is not built at {viewer}: run npm run build in viewer/")
    port = DEFAULT_PORT if port is None else port
    session = Session(Build(quilt, Path(document).as_posix()), told=say)
    try:
        server = listen(session, viewer, port)
    except OSError as exc:
        raise click.ClickException(
            f"cannot listen on port {port}: {exc.strerror or exc}; pass --port N for another"
        ) from None
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    click.echo(f"loom serve: {url}  ({document}; Ctrl-C to stop)", err=True)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    session.start()
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except (KeyboardInterrupt, SystemExit):
        pass
    finally:
        server.server_close()
        session.stop()
