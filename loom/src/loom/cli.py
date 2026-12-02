"""The `loom` command group, to which each command is added."""

from __future__ import annotations

import shutil
import signal
import sys
import webbrowser
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn, overload

import click

from loom import __version__

if TYPE_CHECKING:
    from loom.records import Compiled
    from loom.texsource import Result

#: What `--main` says, wherever a command takes it.
MAIN = "The document, a .tex file in the quilt. Default: the one .tex file that begins a document, with \\documentclass and \\begin{document}."
#: The commands an agent may run; the modes name no other. Keep, undo and a check are the person's, in the viewer, and no command performs any of them.
AGENT_COMMANDS = ("resolve", "note", "suggest")
#: Who a record filed by a command is by: an agent, whoever runs it; the person files in the viewer.
AGENT = "agent"


class _Group(click.Group):
    """The command group, whose help lists the person's commands first and then those an agent may run (K6)."""

    def format_commands(self, ctx: click.Context, formatter: click.HelpFormatter) -> None:
        listed = [(n, c) for n in self.list_commands(ctx) if (c := self.get_command(ctx, n)) and not c.hidden]
        width = formatter.width - 6 - max(len(n) for n, _ in listed)
        for title, agents in (("Commands", False), ("An agent's commands", True)):
            rows = [(n, c.get_short_help_str(width)) for n, c in listed if (n in AGENT_COMMANDS) == agents]
            with formatter.section(title):
                formatter.write_dl(rows)


@click.group(cls=_Group, context_settings={"help_option_names": ["-h", "--help"]})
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

    The document compiles with latexmk and the TeX on PATH, inside the macOS sandbox where it is up, in a copy of its folder in loom's cache, so nothing is written beside your files. A save that fails to compile keeps the last good PDF on screen and shows TeX's error. Each result TeX reports is outlined on its page, and ⌘K (Ctrl-K) goes to one by its printed number, as in "Lemma 3.2", or its label. A result's name in the margin opens your check of it: Check records that you checked it, and from then on the name says whether your check still stands, has gone stale since an edit to it, its proof or a result it uses, or waits on a \todo in it. A quilt with no document shows its files alone.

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

    WHAT is the head the PDF prints (Lemma 3.2, Theorem A), a number alone (3.2), a label, a fingerprint, or FILE:LINE. The answer gives the result's file and lines, its source as it stands, whether it has changed since the last good compile, how the person's check of it stands (current, stale with what changed, blocked by a \todo, or none), the results and works it uses, in its statement or its proof, and the results that use it. Numbers are those of the last good compile, which loom serve makes on every save. Only the person checks a result, in loom's viewer.
    """
    from loom import checks, texreport, texsource
    from loom import resolve as resolving
    from loom.tex import Build

    quilt = quilt.resolve()
    document = _document(quilt, document)
    build = Build(quilt, document)
    if not build.report.is_file() or not (build.sources / Path(document).name).is_file():
        raise click.ClickException(f"no compile of {document} has reported its results yet: run loom serve {quilt}")
    report = texreport.read(build.report)
    results = texsource.read(quilt / document, report, build.sources)
    query, folder = _query(quilt, what), Path(document).parent.as_posix().removeprefix(".")
    named = resolving.find(results, report, query, folder)
    if len(named) != 1:
        click.echo(resolving.refusal(query, named, document, folder), err=True)
        sys.exit(2)
    at = next(i for i, r in enumerate(results) if r is named[0])
    standing = checks.standings(quilt, document, results, report)[0].get(at, checks.Standing("none"))
    click.echo(resolving.describe(named[0], results, report, (quilt / document).parent, folder, standing.said()))


@main.command()
@click.argument("what", nargs=-1, required=True)
@click.option("--says", default="", metavar="TEXT", help="What the note says. Default: nothing, a highlight.")
@click.option(
    "--quote",
    default="",
    metavar="TEXT",
    help="Words of the result's statement, copied exactly from its source and long enough to stand there once. Default: the whole result.",
)
@click.option(
    "--quilt",
    default=".",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="The quilt's folder. Default: the current one.",
)
@click.option("--main", "document", metavar="FILE", help=MAIN)
def note(what: tuple[str, ...], says: str, quote: str, quilt: Path, document: str | None) -> None:
    """File an agent's note on the result of the main document that WHAT names, on words of its statement or on the whole result.

    WHAT is what loom resolve takes: the head the PDF prints (Lemma 3.2), a number, a label, a fingerprint or FILE:LINE. The quote is LaTeX source from between the result's \\begin and \\end; a note on its proof goes on the whole result and says where. A text given as - is read from stdin. The note shows on the result in loom's viewer as an agent's, filed on the last good compile, which loom serve makes on every save.
    """
    from loom import records

    says, quote = _stdin(says=says, quote=quote)
    quilt = quilt.resolve()
    document = _document(quilt, document)
    at, i, r = _named(quilt, document, what, "loom note")
    try:
        records.file_note(quilt, document, at, i, says, quote=quote, by=AGENT)
    except records.Refused as no:
        _refused(no, quilt, document, at.results[i], r, quote, "note")
    on = "on the words quoted" if quote else "on the whole result"
    click.echo(f"Filed a note on {_head(r, document)}, {on}.")


@main.command()
@click.argument("what", nargs=-1, required=True)
@click.option(
    "--old",
    required=True,
    metavar="TEXT",
    help="The words to replace, copied exactly from the result's statement and standing there once.",
)
@click.option("--new", required=True, metavar="TEXT", help="What they become; '' deletes them.")
@click.option("--why", default="", metavar="TEXT", help="Why, in a sentence or two.")
@click.option(
    "--quilt",
    default=".",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="The quilt's folder. Default: the current one.",
)
@click.option("--main", "document", metavar="FILE", help=MAIN)
def suggest(what: tuple[str, ...], old: str, new: str, why: str, quilt: Path, document: str | None) -> None:
    """File an agent's suggested edit on the result of the main document that WHAT names: its words OLD to become NEW.

    WHAT is what loom resolve takes: the head the PDF prints (Lemma 3.2), a number, a label, a fingerprint or FILE:LINE. OLD is LaTeX source from between the result's \\begin and \\end, never its proof. A text given as - is read from stdin. The person keeps the edit or leaves it in loom's viewer; keeping and undoing are theirs alone, and no command does either.
    """
    from loom import records

    old, new, why = _stdin(old=old, new=new, why=why)
    quilt = quilt.resolve()
    document = _document(quilt, document)
    at, i, r = _named(quilt, document, what, "loom suggest")
    try:
        records.file_suggestion(quilt, document, at, i, old, new, body=why, by=AGENT)
    except records.Refused as no:
        _refused(no, quilt, document, at.results[i], r, old, "suggestion")
    click.echo(f"Filed a suggested edit on {_head(r, document)}; the person keeps or leaves it in loom's viewer.")


@main.command("add-modes")
@click.argument("quilt", default=".", type=click.Path(exists=True, file_okay=False, path_type=Path))
def add_modes(quilt: Path) -> None:
    """Place loom's modes in a quilt as skills its agents read, in .claude/skills, or bring them up to date.

    The modes are referee, review, simplify, flow, audit, question, quick, draft and ingest. An agent works in one when you ask for it ("referee Section 2"), or as /loom-referee in Claude Code, and files what it finds as notes and suggested edits on the page. A mode you have edited is yours: it is kept as you left it, and loom's text is written beside it as SKILL.md.new.
    """
    from loom import modes

    done = modes.place(quilt.resolve())
    said = {"placed": "placed", "updated": "updated", "unchanged": "up to date", "kept": "yours, kept"}
    groups = {word: [n for n, s in done.items() if s == state] for state, word in said.items()}
    kept = len(groups["yours, kept"])
    click.echo(
        f"loom's {len(done)} modes are skills in {modes.SKILLS.as_posix()}"
        + (
            f"; {kept} you edited {'is' if kept == 1 else 'are'} kept, loom's text beside each as SKILL.md.new"
            if kept
            else ""
        )
        + ":"
    )
    wide = max(len(word) for word, names in groups.items() if names)
    for word, names in groups.items():
        if names:
            click.echo(f"  {word:<{wide}}  {', '.join(names)}")


def _query(quilt: Path, what: tuple[str, ...]) -> str:
    """WHAT's words as one query; a FILE:LINE with the file's absolute path, as Claude Code's Grep gives it, made quilt-relative."""
    query = " ".join(what)
    file, colon, line = query.rpartition(":")
    if colon and line.isdigit() and Path(file).is_absolute() and Path(file).resolve().is_relative_to(quilt):
        query = f"{Path(file).resolve().relative_to(quilt).as_posix()}:{line}"
    return query


def _named(quilt: Path, document: str, what: tuple[str, ...], command: str) -> tuple[Compiled, int, Result]:
    """The last good compile, the index there of the result WHAT names as loom resolve finds it, and that result as the source has it now.

    Refused as resolve refuses (none or several named, exit 2; no compile yet), and for a result no compile has numbered.
    """
    from loom import records, texsource
    from loom import resolve as resolving
    from loom.tex import Build

    build = Build(quilt, document)
    at = records.compiled(build.out, document)
    if at is None:
        raise click.ClickException(f"no compile of {document} has reported its results yet: run loom serve {quilt}")
    results = texsource.read(quilt / document, at.report, build.sources)
    query, folder = _query(quilt, what), Path(document).parent.as_posix().removeprefix(".")
    named = resolving.find(results, at.report, query, folder)
    if len(named) != 1:
        click.echo(resolving.refusal(query, named, document, folder, command), err=True)
        sys.exit(2)
    r = named[0]
    i = next((k for k, c in enumerate(at.results) if r.report is not None and c.report is r.report), None)
    if i is None:
        raise click.ClickException(
            f"the {r.env} at {_head(r, document)} was written since the last good compile, which has not numbered it: file on it once a compile has read it"
        )
    return at, i, r


def _head(r: Result, document: str) -> str:
    """A result as the agent's commands name it: its printed head and its first line, `Lemma 2.8 (draft.tex:120)`; its file and line alone for one no compile has numbered."""
    from loom import resolve as resolving

    place = f"{resolving.shown(r.file, Path(document).parent.as_posix().removeprefix('.'))}:{r.begin}"
    return f"{resolving.title(r)} ({place})" if r.report is not None else place


def _refused(no: Exception, quilt: Path, document: str, then: Result, r: Result, words: str, kind: str) -> NoReturn:
    """Say why a note or suggested edit was refused, then what to do instead, and exit 2.

    The words stand in the result's proof, not in its statement as the last good compile read it, or more than once there; any other refusal is the records' own words.
    """
    code, head = getattr(no, "code", ""), _head(r, document)
    root = (quilt / document).parent
    proofs = [(root / p.file).read_text(encoding="utf-8", errors="replace")[p.span[0] : p.span[1]] for p in r.proofs]
    n, instead = then.text.count(words), ""
    if code != "not-there":
        said = str(no)
    elif n == 0 and any(words in p for p in proofs):
        said = f"those words are in the proof of {head}, not its statement"
        instead = (
            "A note on a proof goes on its whole result: leave out --quote and say where in the proof"
            if kind == "note"
            else "A suggested edit stands only in a statement: file a note on the result instead, saying where in the proof and what to write there"
        )
    elif n == 0 and r.state == "changed":
        said = f"{head} has changed since the last good compile, which does not hold those words"
        instead = "File once a compile has read the save"
    elif n == 0:
        said = f"{head} does not hold those words in its statement"
        instead = f"Copy them exactly from its source, lines {r.begin}–{r.end}"
    else:
        said, instead = f"those words stand {n} times in {head}", "Give more of them, so that they stand once"
    click.echo(f"Refused: {said}." + (f"\n  {instead}." if instead else ""), err=True)
    sys.exit(2)


def _stdin(**texts: str) -> tuple[str, ...]:
    """The texts given, one of which may be `-`, read from stdin with its last line break dropped; two `-` are refused."""
    piped = [name for name, value in texts.items() if value == "-"]
    if len(piped) > 1:
        raise click.UsageError(f"only one text can be read from stdin, and {' and '.join(piped)} both ask for it")
    if piped:
        texts[piped[0]] = sys.stdin.read().removesuffix("\n")
    return tuple(texts.values())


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
