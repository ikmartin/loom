"""The `loom` command group, to which each command is added."""

from __future__ import annotations

import shutil
import signal
import sys
import webbrowser
from pathlib import Path
from typing import overload

import click

from loom import __version__

#: What `--main` says, wherever a command takes it.
MAIN = "The document, a .tex file in the quilt. Default: the one .tex file that begins a document, with \\documentclass and \\begin{document}."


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
    help=MAIN,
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
    """Show a quilt's main document as its PDF, compiled again on every save, and its notes, until interrupted.

    The document compiles with latexmk and the TeX on PATH, inside the macOS sandbox where it is up, in a copy of its folder in loom's cache, so nothing is written beside your files. A save that fails to compile keeps the last good PDF on screen and shows TeX's error. Each result TeX reports is outlined on its page, and ⌘K (Ctrl-K) goes to one by its printed number, as in "Lemma 3.2", or its label. A quilt with no document shows its files alone.

    Beside it are the quilt's files: a PDF opens in the same reader, a Markdown or Org file as its page, rendered again on every save, and a notebook, spreadsheet or office document in its own application when you click it. Org renders through Emacs, run with -Q and with no code block run; a file shows as its source where Emacs is not installed. Ctrl-l, then one key, runs a command, and Ctrl-l v switches between a file's rendered page, or the PDF, and its source at the same place; the keys are listed after Ctrl-l, which the viewer's Settings can change.
    """
    from loom import records
    from loom.serve import DEFAULT_PORT, VIEWER, Session, listen, say
    from loom.tex import Build

    quilt = quilt.resolve()
    document = _document(quilt, document, needed=False)
    if document is not None and shutil.which("latexmk") is None:
        raise click.ClickException("latexmk is not on PATH: install TeX Live, or put its programs on PATH")
    viewer = viewer or VIEWER
    if not (viewer / "index.html").is_file():
        raise click.ClickException(f"the viewer is not built at {viewer}: run npm run build in viewer/")
    port = DEFAULT_PORT if port is None else port
    build = None
    if document is not None:
        document = Path(document).as_posix()
        build = Build(quilt, document, carry=records.carry(quilt, document))
    session = Session(build, quilt=quilt, told=say)
    try:
        server = listen(session, viewer, port)
    except OSError as exc:
        raise click.ClickException(
            f"cannot listen on port {port}: {exc.strerror or exc}; pass --port N for another"
        ) from None
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    click.echo(f"loom serve: {url}  ({document or 'no document'}; Ctrl-C to stop)", err=True)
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


@main.command()
@click.argument("what", nargs=-1, required=True)
@click.option(
    "--quilt",
    default=".",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="The quilt's folder. Default: the current one.",
)
@click.option("--main", "document", metavar="FILE", help=MAIN)
def resolve(what: tuple[str, ...], quilt: Path, document: str | None) -> None:
    """Show the result of the main document that WHAT names, what it uses and what uses it.

    WHAT is the head the PDF prints (Lemma 3.2, Theorem A), a number alone (3.2), a label, a fingerprint, or FILE:LINE. The answer gives the result's file and lines, its source as it stands, whether it has changed since the last good compile, the results and works it uses, in its statement or its proof, and the results that use it. Numbers are those of the last good compile, which loom serve makes on every save.
    """
    from loom import resolve as resolving
    from loom import texreport, texsource
    from loom.tex import Build

    quilt = quilt.resolve()
    document = _document(quilt, document)
    build = Build(quilt, document)
    if not build.report.is_file() or not (build.sources / Path(document).name).is_file():
        raise click.ClickException(f"no compile of {document} has reported its results yet: run loom serve {quilt}")
    report = texreport.read(build.report)
    results = texsource.read(quilt / document, report, build.sources)
    query, folder = " ".join(what), Path(document).parent.as_posix().removeprefix(".")
    file, colon, line = query.rpartition(":")
    if colon and line.isdigit() and Path(file).is_absolute() and Path(file).resolve().is_relative_to(quilt):
        query = f"{Path(file).resolve().relative_to(quilt).as_posix()}:{line}"  # as Claude Code's Grep gives it
    named = resolving.find(results, report, query, folder)
    if len(named) != 1:
        click.echo(resolving.refusal(query, named, document, folder), err=True)
        sys.exit(2)
    click.echo(resolving.describe(named[0], results, report, (quilt / document).parent, folder))


@overload
def _document(quilt: Path, document: str | None) -> str: ...
@overload
def _document(quilt: Path, document: str | None, needed: bool) -> str | None: ...
def _document(quilt: Path, document: str | None, needed: bool = True) -> str | None:
    """The quilt's main document, quilt-relative: `--main`'s, checked, else the one .tex file that begins a document; refused where there are several, and where there is none unless the document is not `needed`."""
    from loom.tex import NoMainDocument, main_document

    if document is None:
        try:
            return main_document(quilt)
        except NoMainDocument as none:
            if not none.found and not needed:
                return None
            if not none.found:
                raise click.UsageError(f"no .tex file in {quilt} begins a document; pass --main FILE") from None
            listed = ", ".join(none.found[:5]) + (f" and {len(none.found) - 5} more" if len(none.found) > 5 else "")
            raise click.UsageError(f"{len(none.found)} files begin a document: {listed}; pass --main FILE") from None
    if not (quilt / document).is_file() or not (quilt / document).resolve().is_relative_to(quilt):
        raise click.BadParameter(f"{document} is not a file in {quilt}", param_hint="--main")
    return document
