"""The `loom` command group, to which each command is added."""

from __future__ import annotations

import contextlib
import os
import shutil
import signal
import sys
import threading
import time
import unicodedata
import webbrowser
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn

import click

from loom import __version__

if TYPE_CHECKING:
    from loom.records import Compiled, Unit
    from loom.tex import Build
    from loom.texsource import Heading, Paragraph

#: What `--quilt` says, wherever a command takes it.
QUILT = "The quilt's folder. Default: the one the current folder stands in, the nearest from it upward that holds quilt.toml or .loom/; where none does, the current folder."
#: What `--document` says, wherever a command takes it.
DOCUMENT = "The document meant, a .tex file of the quilt that begins one. Default: the one document it can be; where several fit, the one the person has open in loom's viewer, and where that does not settle it the command refuses and lists them."
#: The same where the command takes a Markdown or Org file too.
ON_NOTES = DOCUMENT + " A Markdown or Org file of the quilt is named here too, or by WHAT as FILE:LINE."
#: The commands an agent may run, by their path after `loom`: under an agent marker every other command refuses, `loom mcp`, which the agent's client starts, offers the others as its tools, and the modes and the orientation name no other. Keep, undo and a confirmation are the person's, in the viewer, and no command performs any of them.
AGENT_COMMANDS = ("resolve", "comment", "comments", "suggest", "suggestions", "tasks", "tasks done", "tasks decline", "here", "lean", "lean check", "blueprint", "mcp", "library", "library search", "library rests", "library digest", "library propose", "library proposals")  # fmt: skip
#: Why a command of the person's refuses an agent, where there is more to say than that it is theirs.
_PERSONS = {"lean fetch": "fetching uses the network, which is the person's to allow"}
#: What an agent's client sets in the shells it runs; under any of them a command that is the person's alone refuses.
AGENT_MARKERS = ("AI_AGENT", "CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CODEX_SANDBOX", "CODEX_THREAD_ID", "CURSOR_AGENT", "GEMINI_CLI")  # fmt: skip
#: Who a record filed by a command is by: an agent, whoever runs it; the person files in the viewer.
AGENT = "agent"
#: What `--variant` says, on `loom comment` and `loom suggest`.
VARIANT = "One of the quilt's variants for {}, by its name, which only tells marks apart; the orientation lists them with when to use each. Default: none."


def _quilt(ctx: click.Context, param: click.Parameter, given: Path | None) -> Path:
    """The quilt a command acts on: the one given; else its group's, as `loom lean --quilt Q check` has it; else the one the current folder stands in (`quiltfile.around`).

    Says which on stderr where the command runs in a folder of it, since every file is named from the quilt's own.
    """
    from loom import quiltfile

    if given is None and ctx.parent is not None and "quilt" in ctx.parent.params:
        return Path(ctx.parent.params["quilt"])
    here = Path.cwd()
    quilt = quiltfile.around(here) if given is None else given.resolve()
    if quilt in here.parents and not ctx.resilient_parsing:
        click.echo(f"loom: the quilt is {quilt}, and files are named from there", err=True)
    return quilt


class _Group(click.Group):
    """A command group whose commands outside `AGENT_COMMANDS` refuse under an agent marker, before anything is read; the top one's help lists the person's commands first and then those an agent may run (K6)."""

    def resolve_command(
        self, ctx: click.Context, args: list[str]
    ) -> tuple[str | None, click.Command | None, list[str]]:
        name, cmd, rest = super().resolve_command(ctx, args)
        path = str(cmd and (cmd.name if ctx.parent is None else f"{ctx.command.name} {cmd.name}"))
        marked = [m for m in AGENT_MARKERS if os.environ.get(m)]
        if cmd is not None and marked and path not in AGENT_COMMANDS:
            why = _PERSONS.get(path, f"loom {path} is the person's to run")
            *some, last = AGENT_COMMANDS
            _say(
                f"{why}, and {marked[0]} is set, as an agent's client sets it",
                f"Ask the person to run loom {path}; an agent runs loom {', '.join(some)} or {last}",
            )
        return name, cmd, rest

    def format_commands(self, ctx: click.Context, formatter: click.HelpFormatter) -> None:
        listed = [(n, c) for n in self.list_commands(ctx) if (c := self.get_command(ctx, n)) and not c.hidden]
        width = formatter.width - 6 - max(len(n) for n, _ in listed)
        group = "" if ctx.parent is None else f"{ctx.command.name} "
        for title, agents in (("Commands", False), ("An agent's commands", True)):
            rows = [(n, c.get_short_help_str(width)) for n, c in listed if (group + n in AGENT_COMMANDS) == agents]
            if rows:  # a group may hold none of one kind
                with formatter.section(title):
                    formatter.write_dl(rows)


@click.group(cls=_Group, context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(__version__, "--version", "-V", prog_name="loom", message="%(prog)s %(version)s")
def main() -> None:
    """loom: a research workspace in which papers, notes, references, code and agents meet at the level of individual statements."""


@main.command()
@click.argument("source", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--to", "--output", "-o", "target", required=True, type=click.Path(dir_okay=False, path_type=Path), help="Write the cleaned source to this new file; an existing file is refused.")  # fmt: skip
def deloom(source: Path, target: Path) -> None:
    r"""Write a LaTeX source with Loom's tags and macros removed.

    Removes % !LOOM directives, the loom package and macro block, and uses and definitions of \uses, \lean, \leanok and the legacy \incomplete (including its hidden argument). Ordinary labels and references, comments and verbatim examples stay as written. Reads one file, leaving \input and \include unchanged; legacy \nest must be expanded first. No quilt or TeX installation is needed. SOURCE stays untouched and the output must be a new file.
    """
    from loom.deloom import strip

    if target.resolve() == source.resolve():
        raise click.UsageError("the output must differ from SOURCE, which stays untouched")
    try:
        text = strip(source.read_bytes().decode("utf-8"))
        with target.open("x", encoding="utf-8", newline="") as output:
            output.write(text)
    except FileExistsError:
        raise click.ClickException(f"{target} already exists; choose a new output file") from None
    except (OSError, UnicodeError, ValueError) as exc:
        raise click.ClickException(f"{source}: {exc}") from None
    click.echo(f"Wrote {target} with Loom's tags and macros removed; {source} is unchanged.")


@main.command()
@click.argument("quilt", required=False, callback=_quilt, type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.option(
    "--port",
    type=click.IntRange(0, 65535),
    default=None,
    help="The port to listen on; 0 for any free one. Default: 8930. The next one up serves the quilt's HTML files, or any free one where it is taken.",
)
@click.option(
    "--research-parent",
    help="Allow this exact HTTPS or loopback HTTP origin to frame /?research=1 only. The viewer retains its editing controls.",
)
@click.option(
    "--public-origin",
    help="Also accept this HTTPS viewer origin behind an authenticating private proxy that preserves Host. The listener stays on loopback.",
)
@click.option("--open", "open_browser", is_flag=True, help="Open the viewer in the browser.")
@click.option(
    "--viewer",
    type=click.Path(file_okay=False, path_type=Path),
    hidden=True,
    help="The built viewer to serve, for work on it.",
)
def serve(
    quilt: Path,
    port: int | None,
    open_browser: bool,
    viewer: Path | None,
    research_parent: str | None,
    public_origin: str | None,
) -> None:
    r"""Show a quilt in loom's viewer: its files, and each LaTeX document you open as its PDF, compiled again on every save, with its comments and suggestions, until interrupted.

    A document is any .tex file that holds \begin{document}, with \documentclass in it or in a file it reads by \input or \include. Each opens from the file tree in a tab of its own, compiled when you open it and after each save of a file it reads while its tab is open, one document at a time, the one on screen first; one you have not open costs nothing, unless one you have prints its numbers. A tab's button, or a drag to the page's side, puts it in a second pane beside the others. The tabs are kept for the quilt: each browser tab keeps its own, and a new one starts with those of the one you last used. The quilt opens on the file Settings › Documents names, where it names one; with none, a quilt with one document opens it the first time. A document compiles with latexmk, pdfLaTeX, XeLaTeX or LuaLaTeX as quilt.toml or its own % !TEX program line says, and the TeX on PATH, inside the macOS sandbox where it is up, in a copy of its folder in loom's cache, so nothing is written beside your files. One that prints another's numbers with xr or xr-hyper names it by its path from its own folder, as \externaldocument{../drafts/paper} does for drafts/paper.tex: the numbers are those of that document's last good compile, which loom makes first where there is none, and it compiles again when they change; a path out of the quilt gives none. A save that fails to compile keeps the last good PDF on screen and shows TeX's error. ⌘K (Ctrl-K) goes to a result TeX reports by its printed number, as in "Lemma 3.2", or its label, and outlines it a moment. A result whose statement names its Lean by \lean has a glyph in the page's right margin by its first line, which opens its Lean beside its statement, with Lean's verdict from loom lean check: a faint ○ while you have not confirmed that its Lean states what it states, which Confirm records and Withdraw takes back; ◐ once you have, until Lean accepts it, or its proof, on its standard axioms in a check of lean/ as it stands; ✓ once Lean has; ↻ when the statement, a result it uses, the Lean statement or a definition that statement uses changed since you confirmed it; and ! while a \todo stands in its statement.

    Beside it are the quilt's files: a PDF opens in the same reader and a Markdown or Org file as its page, rendered again on every save, and an HTML file runs, loaded again when it or a file it loaded is saved, an image shows as itself and any other text file as its source, a long one its beginning alone, each in a tab of its own beside the documents', and a notebook, spreadsheet or office document in its own application when you click it. A file that is not text stays grey. Org renders through Emacs, run with -Q and with no code block run; a file shows as its source where Emacs is not installed. Ctrl-l, then one key, runs a command, and Ctrl-l v switches between a file's rendered page, or the PDF, and its source at the same place; the keys are listed after Ctrl-l, which the viewer's Settings can change.

    The scripts of an HTML file fetch the quilt's files by relative path, such as ../data/rows.json, those the file tree lists and so none git ignores, and those under the folders a quilt's `[widgets] read` names even where git ignores them, each such folder's address ending in / giving its listing in JSON; they reach no website unless Settings › Web connections lets them, any https site or the sites a quilt's `[widgets] sites` lists to fetch from. It starts again each time its tab is shown, so what it should keep belongs in its address, as ?k=1#top, which a link from a note can give it. A link in it to a file of the quilt opens that file's tab, one to a result, loom:LABEL, shows it as a note's link does, one to a work, cited:KEY, opens the library's copy, and one to a website opens in the browser. In loom its script finds window.loom: open(href) does what a click on a link to href does, and theme is light or dark, with the viewer's colours and faces set on the page's root as --loom-* custom properties beside data-loom-theme, and a loom:theme event at each change; outside loom window.loom is undefined. A button in it may ask for a run: the bar over the page says so, Show there gives what it asks, and you leave it for an agent or dismiss it, as loom itself runs nothing.
    """
    from loom import documents, here
    from loom.serve import DEFAULT_PORT, VIEWER, Session, listen, say, unbuilt

    quilt = quilt.resolve()
    found = len(documents.listed(quilt))
    if found and shutil.which("latexmk") is None:
        click.echo("loom serve: latexmk is not on PATH, so no document compiles: install TeX Live, or put its programs on PATH", err=True)  # fmt: skip
    viewer = viewer or VIEWER
    if line := unbuilt(viewer):
        click.echo(line, err=True)
    port = DEFAULT_PORT if port is None else port
    session = Session(quilt, told=say)
    restart = threading.Event()
    try:
        server = listen(
            session, viewer, port, research_parent=research_parent, public_origin=public_origin, restart=restart
        )
    except ValueError as exc:
        raise click.BadParameter(str(exc), param_hint="--research-parent or --public-origin") from exc
    except OSError as exc:
        raise click.ClickException(
            f"cannot listen on port {port}: {exc.strerror or exc}; pass --port N for another"
        ) from None
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    click.echo(f"loom serve: {url}  ({found or 'no'} document{'' if found == 1 else 's'}; Ctrl-C to stop)", err=True)
    _ended(lambda _: sys.exit(0))
    session.start()
    announced = here.announce(quilt, server.server_address[1])
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except (KeyboardInterrupt, SystemExit):
        return
    finally:
        here.withdraw(announced)
        server.server_close()
        session.stop()
    if restart.is_set():
        # Reuse the bound port even for --port 0. Never open a second tab, and never import Python from the quilt.
        args = [
            sys.executable,
            "-I",
            "-m",
            "loom",
            "serve",
            "--port",
            str(server.server_address[1]),
            "--viewer",
            str(viewer.resolve()),
        ]
        if research_parent:
            args.extend(["--research-parent", research_parent])
        if public_origin:
            args.extend(["--public-origin", public_origin])
        os.execv(sys.executable, [*args, str(quilt)])


@main.command("here")
@click.option(
    "--quilt",
    callback=_quilt,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help=QUILT,
)
def here_(quilt: Path) -> None:
    """Say where the person is reading in loom's viewer: the page, each result and proof in view by the head the PDF prints, with its file and lines, the words they selected with the source those came from, and a crop of the region, a PNG outside the quilt. On a Markdown or Org file, or any file shown as its source, it says the file and the words they selected, with the file's lines those stand on, written out. Of two files side by side it says so of the one in the pane they last used, and names the other.

    The viewer tells loom serve, which keeps it in memory alone and forgets it when it stops; nothing of it is written into the quilt. Exit 1 where nothing serves the quilt.
    """
    from loom import here

    quilt = quilt.resolve()
    got = here.ask(quilt, crop=True)
    if got is None:
        click.echo("Nothing serves this quilt, so loom cannot say where the person is reading: they read it in the viewer loom serve shows.", err=True)  # fmt: skip
        sys.exit(1)
    click.echo("\n".join(here.said(got, quilt)))


@main.command()
@click.argument("what", nargs=-1, required=True)
@click.option(
    "--quilt",
    callback=_quilt,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help=QUILT,
)
@click.option("--document", metavar="FILE", help=ON_NOTES)
def resolve(what: tuple[str, ...], quilt: Path, document: str | None) -> None:
    r"""Show the result of a document that WHAT names, what it uses, what uses it and the person's notes that link to it; or the section or paragraph of prose it names; or one of the person's notes; or the library's node.

    WHAT is the head the PDF prints (Lemma 3.2, Theorem A), a number alone (3.2), a label, a fingerprint, or FILE:LINE in the result or its proof, FILE named from the quilt's top or the document's folder, or by a name only one file of the quilt has. The answer gives the result's file and lines, its source as it stands, whether it has changed since the last good compile; where its \lean names its Lean, the person's confirmation that the Lean states what it states (none, current, stale with what changed, or blocked by a \todo in the statement) and, for each declaration, Lean's latest verdict from loom lean check and whether lean/ has changed since; the results and works it uses, in its statement or its proof, and the results that use it. Where WHAT names no result, it may name a section by its label, its number (Section 3.1) or its title, and the answer gives the lines of its prose; or a paragraph by FILE:LINE, and the answer gives its source. Numbers are those of the last good compile: a document that has none here, or whose files changed since, is compiled first, and where it does not compile loom gives TeX's error and answers from the compile before. Only the person confirms a result's Lean, in loom's viewer. Where several documents hold what WHAT names, as drafts of one paper do, the answer is the one's the person has open in loom's viewer, else a list of them, each to be named with --document. Where WHAT names nothing in any document, it may name one of the person's notes, a Markdown or Org file of the quilt, by its Org id, its title or its path, and the answer gives the results and notes it links to and the notes that link to it; or a node of the library (loom library --help says how), and the answer gives the node with what it uses and what uses it.

    With --document naming a Markdown or Org file, WHAT is one of its headings by its title or its Org :ID:, or words of it copied exactly from its source, and the answer gives where they stand; FILE:LINE names a paragraph of such a file by itself.
    """
    from loom import confirmations, documents, files, formal, notes, records, texreport, texsource
    from loom import resolve as resolving
    from loom.tex import Build

    quilt = quilt.resolve()
    query = _query(quilt, what, document)
    if query in records.read(quilt).comments:
        _say(f"{query} is a comment, and loom resolve finds a result or a place", f"To close one an agent may: loom comment --resolve {query} --says 'what was done'")  # fmt: skip
    if (note := _noted(quilt, document, query)) is not None:
        now, held = _blocks(quilt, note, query, "loom resolve")
        folder = Path(note).parent.as_posix().removeprefix(".")
        return click.echo("\n\n".join(resolving.describe_prose(f, now.prose, (quilt / note).parent, folder) for f in held))  # fmt: skip
    document = _document(quilt, document, query, "loom resolve")
    if document is None:
        _in_notes(quilt, query)
        _in_library(quilt, query)
        _nowhere(quilt, query, "loom resolve")
    build = Build(quilt, document)
    folder = Path(document).parent.as_posix().removeprefix(".")
    if not build.current() and not documents.fitting(quilt, [document], query):  # a compile need not come first
        _in_notes(quilt, query)
        _in_library(quilt, query)
    _readied(quilt, document)
    report = texreport.read(build.report)
    results = texsource.read(quilt / document, report, build.sources)
    named = resolving.find(results, report, query, folder)
    if not named:
        prose = texsource.prose(quilt / document, report, results, build.sources)
        if len(found := resolving.find_prose(prose, query, folder)) == 1:
            return click.echo(resolving.describe_prose(found[0], prose, (quilt / document).parent, folder))
    if not named:
        _in_notes(quilt, query)
        _in_library(quilt, query)
    if len(named) != 1:
        click.echo(resolving.refusal(query, named, document, folder), err=True)
        sys.exit(2)
    at = next(i for i, r in enumerate(results) if r is named[0])
    status = confirmations.statuses(quilt, document, results, report).get(at)
    lean = formal.status(quilt, results).get(at, [])
    if lean:
        n = len(formal.declarations(named[0]))
        lean = [f"Lean, for the {n} declaration{'s' if n != 1 else ''} its \\lean names:", *(f"  {x}" for x in lean)]
    root = (quilt / document).parent
    said = resolving.describe(named[0], results, report, root, folder, status.said() if status else "", lean)
    if resolving.shown(named[0].file, folder) != document:  # a file several documents may read
        head, *rest = said.split("\n")
        said = "\n".join([f"{head}, in {document}", *rest])
    click.echo(said)
    mine = notes.index(quilt, files.shown(quilt))
    linked = list(dict.fromkeys(n for key in named[0].labels for n in notes.linking(mine, label=key)))
    if linked:
        click.echo(f"Linked from {len(linked)} of the person's notes:")
        click.echo("\n".join(f"  {n.path}  {n.title}" for n in linked))


@main.command()
@click.argument("what", nargs=-1)
@click.option(
    "--says", default="", metavar="TEXT", help="What the comment says, or the reply. Default: nothing, a highlight."
)
@click.option(
    "--quote",
    default="",
    metavar="TEXT",
    help="Words of what WHAT names, copied exactly from its source and long enough to stand there once. Default: the whole result, proof or paragraph.",
)
@click.option("--variant", default="", metavar="NAME", help=VARIANT.format("comments"))
@click.option(
    "--reply",
    default="",
    metavar="ID",
    help="Reply in the thread of comment or suggestion ID (m-… or s-…, as loom comments and .loom/suggestions.jsonl name them) with --says, in place of WHAT.",
)
@click.option(
    "--resolve",
    "done",
    default="",
    metavar="ID",
    help="Resolve comment ID, one filed for agents or one on a document `[agents] deny` does not name, with --says saying what was done, in place of WHAT. Any other is the person's, and is refused.",
)
@click.option(
    "--discard",
    "dropped",
    default="",
    metavar="ID",
    help="Discard suggestion ID (s-…), one on a document `[agents] deny` does not name, with --says saying why, in place of WHAT; the reason goes in its thread. Keeping and undoing are the person's, and so is a suggestion on a document kept from agents.",
)
@click.option(
    "--for",
    "to",
    type=click.Choice(["person", "agents"]),
    help="Whom the comment is for: the person, who alone resolves it where its document is kept from agents, or agents, for what one can settle without them anywhere. With --reply, person passes a comment filed for agents to the person. Default: person.",
)
@click.option(
    "--as",
    "called",
    default="",
    metavar="NAME",
    help="What you call yourself, at most 40 characters, shown as your own word for yourself. Default: none.",
)
@click.option(
    "--quilt",
    callback=_quilt,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help=QUILT,
)
@click.option("--document", metavar="FILE", help=ON_NOTES)
def comment(
    what: tuple[str, ...],
    says: str,
    quote: str,
    variant: str,
    reply: str,
    done: str,
    dropped: str,
    to: str | None,
    called: str,
    quilt: Path,
    document: str | None,
) -> None:
    """File an agent's comment on words of a document, or on a result, a proof or a paragraph whole; or, with --reply, reply in a comment's or a suggestion's thread; or, with --resolve, resolve a comment filed for agents or on a document agents may write; or, with --discard, discard a suggestion on one.

    WHAT is what loom resolve takes. A result's head (Lemma 3.2), number, label or fingerprint takes words of its statement or its proofs; a section's label, number (Section 3.1) or title takes words of its prose outside its results and proofs; FILE:LINE takes words of the statement, proof or paragraph holding that line. The quote is LaTeX source, copied exactly. Without it the comment is on the result, the proof or the paragraph FILE:LINE names, whole. A text given as - is read from stdin. The comment shows on its words in loom's viewer as an agent's, filed on the last good compile: a document that has none here, or whose files changed since, is compiled first, and nothing is filed on one that does not compile. A reply goes in its record's flat thread, which the person reads on its card; the person's reply to an agent is a task for one, in .loom/tasks.jsonl.

    A comment on a document `[agents] deny` names is the person's to resolve, unless --for agents files it for agents, as what another agent, or you later, can settle without them; a finding they must judge is theirs. One on any other document an agent may resolve, whoever filed it. loom comments lists those open. An agent resolves one with --resolve once its finding no longer holds, fixed in a file it may edit or shown to be wrong, saying which; where the fix is a suggestion, only once the person keeps that. The person reads why under Decided in Review, where they can reopen it. Where its document is kept from agents, once the person has written in its thread or reopened it, or --reply with --for person has passed it to them, it is theirs. An agent discards a pending suggestion with --discard ID on a document `[agents] deny` does not name, as one whose old text no longer stands or that another replaces, saying why in --says, which goes in the suggestion's thread; keeping and undoing are the person's alone.

    On a Markdown or Org file, named by --document, WHAT is one of its headings, by its title or its Org :ID:, or FILE:LINE, or is left out where the quote stands once in the file; the quote is the file's own source, copied exactly, and needs no compile.
    """
    from loom import records

    says, quote = _stdin(says=says, quote=quote)
    quilt = quilt.resolve()
    if sum(map(bool, (reply, done, dropped))) > 1:
        raise click.UsageError("--reply, --resolve and --discard each stand in place of WHAT, and no two go together")
    if reply or done or dropped:
        flag = "--reply" if reply else "--resolve" if done else "--discard"
        if what or quote or variant or document is not None:
            raise click.UsageError(f"{flag} takes --says alone, with --as{' and --for person' if reply else ''}: it goes in its record's thread, whatever document that is on")  # fmt: skip
        if to == "agents" or ((done or dropped) and to):
            raise click.UsageError("--for agents goes with a new comment alone: none is made one for agents after" if reply else f"{flag} takes no --for")  # fmt: skip
        try:
            if done:
                records.resolve_own(quilt, done, says, by=AGENT, called=called)
            elif dropped:
                records.discard_own(quilt, dropped, says, by=AGENT, called=called)
            else:
                records.reply(quilt, reply, says, by=AGENT, to=to or "", called=called)
        except records.Refused as no:
            _say(str(no), f"Leave it to them, and say what you have to with loom comment --reply {done}" if no.code == "not-yours" else "")  # fmt: skip
        if dropped:
            return click.echo(
                f"Discarded {dropped}; the person reads why in its thread, under Decided in loom's viewer."
            )
        if done:
            return click.echo(f"Resolved {done}; the person reads why under Decided in loom's viewer.")
        click.echo(f"Replied in the thread of {reply}; the person reads it on its card in loom's viewer.")
        return click.echo("It is theirs, and waits for them in Review.") if to and reply.startswith("m-") else None
    note = _noted(quilt, document, "")
    if not what and not (quote and note):
        alone = f"; or --quote, words that stand once in {note}" if note else ""
        raise click.UsageError(
            f"Missing argument 'WHAT...': what the comment is on, or --reply ID for a reply, or --resolve ID, or --discard ID{alone}"
        )
    document = _aimed(quilt, document, what, "loom comment")
    kept = _variant(quilt, "comment", variant)
    at, u = _target(quilt, document, what, quote, "loom comment")
    try:
        made = records.file_comment(quilt, document, at, u.key, says, quote=quote, variant=kept, by=AGENT, to=to or records.PERSON, called=called)  # fmt: skip
    except records.Refused as no:
        _refused(no)
    on = (
        "on the words quoted"
        if quote
        else f"on the whole {'paragraph' if u.result is None else 'proof' if u.proof is not None else 'result'}"
    )
    whose = f", for agents, as {made.id}" if made.agents else ""
    click.echo(f"Filed a comment on {_head(u, document)}, {on}{whose}.")


@main.command()
@click.option(
    "--for",
    "to",
    type=click.Choice(["person", "agents"]),
    default="agents",
    help="Whose to list: those an agent may resolve, or the rest, the person's alone. Default: agents.",
)
@click.option(
    "--quilt",
    callback=_quilt,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help=QUILT,
)
@click.option("--document", metavar="FILE", help="One document, a .tex file of the quilt that begins one or a Markdown or Org file. Default: every one.")  # fmt: skip
def comments(to: str, quilt: Path, document: str | None) -> None:
    """List the open comments an agent may resolve, those filed for agents and those on a document `[agents] deny` does not name, in the whole quilt or on one document: what is left for an agent to settle.

    Each comes with its id, its file and place, the words it stands on as they are now, what it says and its replies. One that has lost its place, or whose document is gone or not compiled here, is listed and says so, as does a line of the log that does not read, so an empty list says that none is left in the quilt it names. loom comment --resolve ID closes one, saying why, and --reply ID --for person passes it to the person. With --for person, the rest instead, on documents agents may not write, which only the person resolves. It changes nothing.
    """
    from loom import comments as listing
    from loom import records

    quilt = quilt.resolve()
    if document is not None:
        document = _from_quilt(quilt, document)
        if document not in {c.document for c in records.read(quilt).comments.values()}:
            document = _noted(quilt, document, "") or _document(quilt, document, None, "loom comments")
    click.echo(listing.listed(quilt, to == "agents", document))


@main.command()
@click.argument("what", nargs=-1)
@click.option(
    "--quilt",
    callback=_quilt,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help=QUILT,
)
@click.option("--document", metavar="FILE", help="One document, a .tex file of the quilt that begins one or a Markdown or Org file. Default: every one, or the one WHAT names.")  # fmt: skip
def suggestions(what: tuple[str, ...], quilt: Path, document: str | None) -> None:
    """List the suggestions filed in the quilt, on one document, or on what WHAT names in one, so that none is filed twice: each with its id and state, waiting for the person, kept, discarded or redone, and while it waits whether its old text still stands once, as Keep needs, or it is stale; then where it stands, its old and new text, why, and its thread.

    WHAT is what loom resolve takes: a result, for those on it and its proofs, a section, for those on its prose, or FILE:LINE. The document is read as it stands against its last good compile, compiling nothing. It changes nothing: the person keeps or discards each in loom's viewer, and an agent may discard one with loom comment --discard where agents may write its document.
    """
    from loom import comments as listing
    from loom import records

    quilt = quilt.resolve()
    query = _query(quilt, what, document) if what else ""
    named = _from_quilt(quilt, document) if document is not None else None
    if query or (named is not None and named not in {s.document for s in records.read(quilt).suggestions.values()}):
        named = _noted(quilt, document, query) or _document(quilt, document, query or None, "loom suggestions")
        named = named or _nowhere(quilt, query, "loom suggestions")
    try:
        click.echo(listing.suggested(quilt, named, query))
    except LookupError as no:
        _say(str(no), "Ask with a result's head, a label, a section or FILE:LINE")


@main.command()
@click.argument("what", nargs=-1)
@click.option(
    "--old",
    required=True,
    metavar="TEXT",
    help="The words to replace, copied exactly from the source of what WHAT names and standing there once.",
)
@click.option("--new", required=True, metavar="TEXT", help="What they become; '' deletes them.")
@click.option("--why", default="", metavar="TEXT", help="Why, in a sentence or two.")
@click.option(
    "--redoes",
    default="",
    metavar="ID",
    help="The suggestion this one replaces: a stale one the person asked an agent to redo, or a pending one whose thread ends in their reply, as when they ask for a change. Filing it retires that one and closes the task.",
)
@click.option("--variant", default="", metavar="NAME", help=VARIANT.format("suggestions"))
@click.option(
    "--quilt",
    callback=_quilt,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help=QUILT,
)
@click.option("--document", metavar="FILE", help=ON_NOTES)
def suggest(
    what: tuple[str, ...], old: str, new: str, why: str, redoes: str, variant: str, quilt: Path, document: str | None
) -> None:
    """File an agent's suggestion on words of a document: its words OLD to become NEW.

    WHAT is what loom resolve takes, as loom comment takes it: a result for words of its statement or its proofs, a section for words of its prose, FILE:LINE for words of the statement, proof or paragraph holding that line. OLD is LaTeX source, copied exactly. A text given as - is read from stdin. The person keeps the suggestion or leaves it in loom's viewer; keeping and undoing are theirs alone, and no command does either; loom comment --discard drops one on a document agents may write. The document is compiled first as for loom comment, and nothing is filed on one that does not compile.

    On a Markdown or Org file, named by --document, WHAT is one of its headings, by its title or its Org :ID:, or FILE:LINE, or is left out where OLD stands once in the file; OLD and NEW are the file's own source, and need no compile.
    """
    from loom import records

    old, new, why = _stdin(old=old, new=new, why=why)
    quilt = quilt.resolve()
    if document is None and (was := records.read(quilt).suggestions.get(redoes)) is not None:
        document = str(quilt / was.document)
    if not old or old == new:
        _say("a suggestion whose old text is empty or whose new text is the same says nothing", "Give --old the words to replace and --new what they become; to add words, include those beside them in both")  # fmt: skip
    if not _noted(quilt, document, "") and not what:
        raise click.UsageError("Missing argument 'WHAT...': what the suggestion is on")
    document = _aimed(quilt, document, what, "loom suggest")
    kept = _variant(quilt, "suggestion", variant)
    at, u = _target(quilt, document, what, old, "loom suggest")
    try:
        records.file_suggestion(quilt, document, at, u.key, old, new, body=why, redoes=redoes, variant=kept, by=AGENT)
    except records.Refused as no:
        _refused(no)
    click.echo(f"Filed a suggestion on {_head(u, document)}; the person keeps or leaves it in loom's viewer.")


@main.command("add-modes")
@click.argument("quilt", required=False, callback=_quilt, type=click.Path(exists=True, file_okay=False, path_type=Path))
def add_modes(quilt: Path) -> None:
    """Place loom's modes in a quilt as skills its agents read, and its orientation, for each agent's client Settings › Agents ticks; or bring them up to date.

    For Claude Code the modes go in .claude/skills and the orientation is .claude/rules/loom.md, which it gives every agent, or, where the quilt's settings have it read only on request, a skill, .claude/skills/loom. For Codex the modes and the orientation are skills in .agents/skills, and a few lines of loom's at the end of AGENTS.md, between its marks, tell every Codex session that loom's rules bind and where to read them; the rest of that file is left byte for byte. A client unticked has what loom wrote for it taken back.

    The modes are referee, review, simplify, flow, audit, question, quick, draft, formalize, ingest and tasks, the last doing what you left for an agent in Review. An agent works in one only when you name it ("referee Section 2"), or as /loom-referee in Claude Code and $loom-referee in Codex, and files what it finds as comments and suggestions on the page. The orientation tells an agent, in a few lines, which of loom's commands it may run, where its findings go and what it may not write. A file of these you have edited is yours: it is kept as you left it, and loom's text is written beside it with .new added to its name.
    """
    from loom import modes

    said = {"placed": "placed", "updated": "updated", "unchanged": "up to date", "kept": "yours, kept"}
    for client, done in modes.place(quilt.resolve()).items():
        groups = {word: [n for n, s in done.items() if s == state] for state, word in said.items()}
        kept = len(groups["yours, kept"])
        if client == "claude":
            at = modes.ON_REQUEST if modes.on_request(quilt) else modes.ORIENTATION
            where = (
                f"loom's {len(done) - 1} modes are skills in {modes.SKILLS.as_posix()}, its orientation {at.as_posix()}"
            )
        else:
            told = "" if modes.on_request(quilt) else f", and loom's lines in {modes.AGENTS} send every session there"
            where = f"For Codex, the modes are skills in {modes.CODEX_SKILLS.as_posix()}, its orientation {modes.CODEX_ORIENTATION.as_posix()}{told}"  # fmt: skip
        mine = f"; {kept} you edited {'is' if kept == 1 else 'are'} kept, loom's text beside each with .new added"
        click.echo(f"{where}{mine if kept else ''}:")
        wide = max(len(word) for word, names in groups.items() if names)
        for word, names in groups.items():
            if names:
                click.echo(f"  {word:<{wide}}  {', '.join(names)}")


@main.command()
@click.argument("quilt", required=False, callback=_quilt, type=click.Path(exists=True, file_okay=False, path_type=Path))
def status(quilt: Path) -> None:
    """Say, for each agent's client, what loom wrote for it and which of loom's rules the client enforces and which rest on the agent.

    The rules are two: no agent writes quilt.toml, .loom/ outside .loom/agents/, or a place Settings › Agents denies; and no agent runs a command of yours. Ticks in Settings › Agents › Clients choose the clients loom writes files for. The clients' permission files are brought into line with quilt.toml first, as loom serve does. Its last line names the files loom's rules bind, Settings › Agents' scope.
    """
    from loom import modes, quiltfile

    quilt = quilt.resolve()
    ticked, lags = quiltfile.clients(quilt), quiltfile.held(quilt)
    globbed = [p.text for p in quiltfile.patterns(quiltfile.read(quilt)) if not quiltfile.exact(p)]
    for client, name in quiltfile.CLIENTS.items():
        if client not in ticked:
            click.echo(f"{name}: not ticked, so loom writes nothing for it; every rule rests on the agent")
            continue
        placed = "placed" if modes.placed(quilt, client) else "not placed yet (loom add-modes)"
        click.echo(f"{name}: orientation and modes {placed}")
        if client == "claude":
            file = quiltfile.CLAUDE.as_posix()
            click.echo(f"  enforced: its file tools are refused the denied places by {file}" + (f" (lags: {lags})" if lags and file in lags else "") + "; loom refuses your commands where it sets CLAUDECODE")  # fmt: skip
            click.echo("  on the agent: a script it runs, unless its sandbox is on")
        else:
            file = quiltfile.CODEX.as_posix()
            click.echo(f"  enforced: its sandbox refuses every write to the denied places by the profile in {file}, which Codex reads only once you trust this project" + (f" (lags: {lags})" if lags and file in lags else "") + "; loom refuses your commands where it sets CODEX_THREAD_ID")  # fmt: skip
            click.echo("  on the agent: every write where Codex runs with --sandbox (or --full-auto), sandbox_mode in your Codex config, or in full access, each of which takes the place of loom's profile; and a write you allow outside its sandbox")  # fmt: skip
            if globbed:
                click.echo(f"  on the agent: a file made since loom last wrote the profile that {', '.join(globbed)} names; loom serve writes it again as files change")  # fmt: skip
    scoped = [p.text for p in quiltfile.scope(quiltfile.read(quilt))]
    if scoped:
        click.echo(f"Scope: loom's rules bind work on the files under {', '.join(scoped)}; elsewhere the quilt is a plain repository, where only the denied places still hold")  # fmt: skip
    else:
        click.echo("Scope: loom's rules bind work on every file of the quilt")


@main.command()
@click.argument("out", required=False, type=click.Path(file_okay=False, path_type=Path))
@click.option(
    "--quilt",
    callback=_quilt,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help=QUILT,
)
@click.option("--document", metavar="FILE", help=DOCUMENT)
def blueprint(out: Path | None, quilt: Path, document: str | None) -> None:
    r"""Write a document's leanblueprint blueprint, OUT/blueprint/src, from its results and loom's records.

    content.tex holds each result as the paper writes it, under the paper's sections, with its label, its \lean, and as \uses the results its statement and its proof use (by \uses or a reference); macros/common.tex holds the paper's environments and its own macros. Both are written afresh on each run, from the paper as it stands against its last good compile, made first where the paper has none here or changed since; the paper is never touched. \leanok is set from loom's records alone, never from the paper: on a statement once the person has confirmed that its Lean statement says what the paper says, and on its proof once, besides, Lean accepted every declaration its \lean names on Lean's standard axioms alone, in a check of lean/ as it stands. Beside them, the files leanblueprint web and leanblueprint pdf read (web.tex, print.tex, plastex.cfg, latexmkrc, macros/) are written where they are not there, loading the packages the paper loads, and are yours to change after. OUT is the folder that holds blueprint/, as a Lean project's root holds it for leanblueprint; default a folder in loom's cache, which the answer names. A blueprint inside the quilt adds two documents to it that hold the paper's labels, so a command may then ask which document you mean.
    """
    from loom import formal

    quilt = quilt.resolve()
    document = _document(quilt, document, None, "loom blueprint")
    if document is None:
        raise click.UsageError(f"no .tex file in {quilt} begins a document")
    _readied(quilt, document)
    try:
        done = formal.blueprint(quilt, document, out, agent=any(os.environ.get(m) for m in AGENT_MARKERS))
    except formal.Refused as no:
        _refused(no)
    stated, proved = sum(s for s, _ in done.marks), sum(p for _, p in done.marks)
    click.echo(f"Wrote the blueprint of {document} to {done.src}: {len(done.marks)} results, {done.linked} naming their Lean, \\leanok on {stated} statements and {proved} proofs.")  # fmt: skip
    if done.kept:
        click.echo(f"Kept as they were: {', '.join(done.kept)}.")
    if done.unlisted:
        click.echo(f"web.tex's thms= leaves out {', '.join(done.unlisted)}, so leanblueprint's graph does not hold them; add them there.")  # fmt: skip


@main.command()
@click.argument("quilt", required=False, callback=_quilt, type=click.Path(exists=True, file_okay=False, path_type=Path))
def mcp(quilt: Path) -> None:
    """Offer an agent's client the agent's commands as MCP tools over stdio, for QUILT, by default the quilt the current folder stands in, until the client closes the connection.

    Each tool is the command of its name, loom_comment for loom comment and loom_lean_check for loom lean check, its options its arguments; it runs in the quilt under an agent's marker, and loom here's crop comes back as an image. A client starts it where the person has told it of loom, as Claude Code does after claude mcp add loom -- loom mcp, run in the quilt: its default scope keeps that to the folder it is run in, in Claude Code's own settings, and nothing in the quilt names it.
    """
    from loom import mcp as serving

    serving.serve(quilt.resolve())


_QUILT = click.option(
    "--quilt",
    callback=_quilt,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help=QUILT,
)


@main.group(cls=_Group, invoke_without_command=True)
@_QUILT
@click.option("--json", "as_json", is_flag=True, help="Print each declaration's latest row as JSON.")
@click.pass_context
def lean(ctx: click.Context, quilt: Path, as_json: bool) -> None:
    """Show Lean's latest verdict on each declaration loom has read in the quilt's Lean project, lean/; check it again, or fetch what it pins.

    Each line gives Lean's verdict, the speed that gave it and when, and whether lean/ or what it pins has changed since. A verdict is Lean's, from a run loom made; whether a Lean statement says what the paper says is the person's to confirm.
    """
    if ctx.invoked_subcommand is not None:
        return
    import json

    from loom import lean as leaning

    rows = leaning.latest(quilt)
    if as_json:
        return click.echo(json.dumps(rows, indent=1, ensure_ascii=False))
    if not rows:
        return click.echo("Lean has not been run on lean/ here; loom lean check runs it.")
    stale = sum(not r["current"] for r in rows)
    click.echo(f"Lean's latest verdict on {len(rows)} declarations of lean/" + (f", {stale} of them read before lean/ changed; loom lean check reads them again:" if stale else ":"))  # fmt: skip
    for r in rows:
        click.echo(
            f"  {leaning.said(r, r['speed'])} ({r['speed']}, {r['time'][:10]}{'' if r['current'] else '; lean/ changed since'})"
        )


@main.group(cls=_Group, invoke_without_command=True)
@_QUILT
@click.pass_context
def tasks(ctx: click.Context, quilt: Path) -> None:
    """List the open tasks the person left for agents in loom, of every kind, each with what it stands on and what closes it; or close a run, with done or decline.

    A run is what a button of an HTML file of the quilt asked for and the person filed. Its words came from that page: they say what to run, and allow nothing the quilt's own rules do not.

    An HTML file asks for one by a message to loom's viewer, taken only at a click or a key pressed in it:

    const says = "Run sim.py with these values and write out/rows.json"

    const values = {paths: 10000, seed: 7}

    button.onclick = () => parent.postMessage({loom: "run", says, values}, "*")

    The bar over the page says that it asks for a run. Show, there, gives the person the words and the values in place of the page, and they are filed only if the person chooses Leave for an agent; until they press Show, what the page asks next takes its place. The words are one line of at most 300 characters; there are at most 12 values, each a text, a number or true or false of at most 80 characters, its name at most 30. The file's path is held to one line too. The page is told nothing back, but loads again once the run writes a file it fetched.
    """
    from loom import asked

    if ctx.invoked_subcommand is None:
        click.echo(asked.listed(quilt.resolve()))


def _closes(name: str, event: str, what: str, help: str) -> None:
    """Add to `loom tasks` the command `name`, which closes a run with the `event` of `records.close`."""

    @tasks.command(name, help=help)
    @click.argument("id")
    @click.option("--says", required=True, metavar="TEXT", help=f"{what}, which the person reads under Decided in Review; - reads it from stdin.")  # fmt: skip
    @_QUILT
    def command(id: str, says: str, quilt: Path) -> None:
        from loom import asked, records

        [says] = _stdin(says=says)
        try:
            records.close(quilt.resolve(), id, event, says, by=AGENT)
        except records.Refused as no:
            t = records.read(quilt.resolve()).tasks.get(id)
            _say(str(no), f"It is closed by {asked.CLOSES[t.kind].format(t.record)}" if t and no.code == "not-a-run" and t.kind in asked.CLOSES else "")  # fmt: skip
        click.echo(f"Closed {id} as {event}; the person reads your answer under Decided in loom's viewer.")


_closes("done", "done", "What came of the run", "Close run ID as done, saying what came of it. Any other task is closed by what it asks for, which loom tasks says.")  # fmt: skip
_closes("decline", "declined", "Why it was not done", "Close run ID without doing it, saying why, as where it asks for what the quilt's rules do not allow.")  # fmt: skip


@lean.command("check")
@click.argument("names", nargs=-1, metavar="[DECL]...")
@click.option("--record", is_flag=True, help="Build lean/ from clean and replay every declaration in Lean's kernel, as loom keeps it for the record. Default: build incrementally, reusing what is built.")  # fmt: skip
@_QUILT
@click.option("--json", "as_json", is_flag=True, help="Print the record as appended, as JSON.")
def lean_check(names: tuple[str, ...], record: bool, quilt: Path, as_json: bool) -> None:
    """Build the quilt's Lean project, lean/, inside the sandbox, and record Lean's verdict on each DECL, or on every declaration of the project where none is named.

    By default Lake builds incrementally, as your own lake build would, only the modules Lean last found each DECL in where they still hold it, and loom reads each declaration from the build: the axioms it rests on, naming sorryAx and any axiom beyond Lean's standard three (propext, Classical.choice, Quot.sound). With --record Lake builds lean/ from clean and Lean's kernel replays every declaration. Either way the result is one line of .loom/lean.jsonl, with the toolchain and a hash of what lean/ pins. The run reads lean/ and its toolchain, writes only Lake's own output in lean/.lake, never its packages, and loom's cache, and reaches no network: a dependency not fetched here is refused, and the person fetches it with loom lean fetch. Exit 0 when Lean built lean/ and accepted every declaration read on the standard axioms, 1 when it did not, 2 when loom refused and recorded nothing.
    """
    import json

    from loom import lean as leaning

    began = time.monotonic()

    def say(step: str) -> None:
        click.echo(f"loom lean: {step} ({time.monotonic() - began:.0f} s)", err=True)

    try:
        done = leaning.check(quilt, names, record=record, say=say)
    except leaning.Refused as no:
        _refused(no)
    rows = done["declarations"]
    clean = sum(r["verdict"] == "accepted" for r in rows)
    if as_json:
        click.echo(json.dumps(done, indent=1, ensure_ascii=False))
    else:
        speed = "from clean, replayed in Lean's kernel" if record else "incrementally"
        click.echo(f"Lean accepted {clean} of {len(rows)} declarations on the standard axioms, built {speed} in {time.monotonic() - began:.0f} s; recorded as {done['id']}.")  # fmt: skip
        for r in rows:
            click.echo(f"  {leaning.said(r, done['speed'])}")
        if done["errors"]:
            click.echo(f"Lean's errors ({len(done['errors'])}):")
            for e in done["errors"][:5]:
                click.echo("  " + e.replace("\n", "\n  "))
    sys.exit(0 if clean == len(rows) and done["build"] == 0 else 1)


@lean.command("fetch")
@_QUILT
def lean_fetch(quilt: Path) -> None:
    """Fetch what the quilt's Lean project pins, using the network: its toolchain through elan, each dependency at the revision lean/lake-manifest.json pins, Mathlib's build from Mathlib's cache, and the build of what lean/ imports from them.

    The person's command: the network is theirs to allow, so an agent asks them to run it, and under an agent's marker it refuses. Lake runs inside the sandbox with the network open for this act alone, writing only lean/.lake and Mathlib's cache folder; the manifest is never rewritten, so no revision it does not pin is fetched. loom lean check never fetches.
    """
    from loom import lean as leaning

    try:
        got = leaning.fetch(quilt, say=lambda step: click.echo(f"loom lean: {step}", err=True))
    except leaning.Refused as no:
        _refused(no)
    click.echo(f"Fetched what lean/ pins ({len(got)}):")
    for line in got:
        click.echo(f"  {line}")


def _in_notes(quilt: Path, query: str) -> None:
    """Say the note a query names and exit, 0 for one and 2 for several; return where it names none."""
    from loom import documents, files, notes

    listed = files.shown(quilt)
    found = notes.index(quilt, listed)
    named = notes.found(found, query)
    if len(named) == 1:
        click.echo(notes.described(named[0], found, documents.held(quilt, documents.listed(quilt, listed))))
        sys.exit(0)
    if named:
        click.echo(f"{query!r} names {len(named)} of the person's notes; ask again with one's path:", err=True)
        click.echo("\n".join(f"  {n.path}  {n.title}" for n in named), err=True)
        sys.exit(2)


def _in_library(quilt: Path, query: str) -> None:
    """Say the library's node a query names and exit, 0 for one and 2 for several; return where it names none."""
    from loom.library.cli import resolved

    if (got := resolved(quilt, query)) is not None:
        click.echo(got[0], err=not got[1])
        sys.exit(0 if got[1] else 2)


def _query(quilt: Path, what: tuple[str, ...], document: str | None = None) -> str:
    """WHAT's words as one query, the file of a FILE:LINE (`_located`), or a note's path, named from the quilt (`_from_quilt`)."""
    from loom.markup import MARKUP

    query = " ".join(what)
    file, colon, line = query.rpartition(":")
    if colon and line.isdigit():
        return f"{_located(quilt, file, document)}:{line}"
    return _from_quilt(quilt, query) if Path(query).suffix.lower() in MARKUP else query


def _located(quilt: Path, file: str, document: str | None) -> str:
    """The file of a FILE:LINE, named from the quilt: as `_from_quilt` names it; where no file is there, from the folder of `document`, else the one file of the quilt of that name; refused, exit 2, where several are."""
    from loom import files

    rel = _from_quilt(quilt, file)
    near = os.path.normpath(Path(_from_quilt(quilt, document)).parent / file) if document else rel
    if (quilt / rel).is_file() or (quilt / near).is_file():
        return rel if (quilt / rel).is_file() else _spelt(quilt, near)
    named = [f for f in files.shown(quilt) if f.rpartition("/")[2] == file]
    if len(named) > 1:
        _say(f"{file} names {len(named)} files of the quilt", f"Ask with its path from the quilt: {', '.join(named)}")
    return named[0] if named else rel


def _from_quilt(quilt: Path, file: str) -> str:
    """A path as an agent has it, named from the quilt: absolute, as Claude Code's Grep gives it, or from the current folder, where it names a file of the quilt there; any other as given, from the quilt already."""
    at = Path(os.path.normpath(Path.cwd() / file))
    if Path(file).is_absolute():
        at = at if at.is_relative_to(quilt) else at.resolve()
    elif not at.is_file():
        return _spelt(quilt, file)
    return _spelt(quilt, at.relative_to(quilt).as_posix()) if at.is_relative_to(quilt) else file


def _spelt(quilt: Path, rel: str) -> str:
    """A quilt-relative path as its folders spell it, where the disk also takes it in another case or another Unicode form, as macOS does; as given where no file has it."""

    def plain(name: str) -> str:
        return unicodedata.normalize("NFC", name).casefold()

    at, parts = quilt, []
    for part in rel.split("/") if (quilt / rel).is_file() else []:
        names = os.listdir(at)
        parts.append(part if part in names else next((n for n in names if plain(n) == plain(part)), part))
        at /= parts[-1]
    return "/".join(parts) or rel


def _noted(quilt: Path, document: str | None, query: str) -> str | None:
    """The Markdown or Org file a command is about, quilt-relative: the one `document` names, else the one of a FILE:LINE; None where it is about neither, and refused where the quilt lists no such file, or `document` is of a kind no comment stands on."""
    from loom import blocks, files

    named = document if document is not None else query.rpartition(":")[0] if query.rpartition(":")[2].isdigit() else ""
    if document is not None and Path(named).suffix not in ("", ".tex") and not blocks.holds(named):
        raise click.BadParameter(f"{named} is no .tex, Markdown or Org file: no other takes comments and suggestions", param_hint="--document")  # fmt: skip
    if not blocks.holds(named):
        return None
    path = Path(os.path.normpath(quilt / _from_quilt(quilt, named)))
    rel = path.relative_to(quilt).as_posix() if path.is_relative_to(quilt) else named
    if rel not in files.shown(quilt) or not path.resolve().is_relative_to(quilt):
        raise click.BadParameter(f"{named} is no file of {quilt} that loom lists", param_hint="--document" if document else "WHAT")  # fmt: skip
    return rel


def _blocks(quilt: Path, note: str, query: str, command: str) -> tuple[Compiled, list[Heading | Paragraph]]:
    """A Markdown or Org file as it stands, and what `query` names in it: the paragraph at a FILE:LINE, the heading of a title or an `:ID:`, or, for `loom resolve`, each paragraph holding words of it; everything for ''. Refused, exit 2, where it names nothing, or several headings."""
    from loom import records
    from loom import resolve as resolving

    now = records.compiled(records.seen(quilt, note), note)
    assert now is not None, note
    if not query:
        return now, [*now.prose.paragraphs]
    folder = Path(note).parent.as_posix().removeprefix(".")
    found = resolving.find_prose(now.prose, query, folder) or resolving.find_prose(now.prose, query.lower(), folder)
    if query.rpartition(":")[2].isdigit() and found:
        found = found[-1:]  # a heading's own line is a paragraph too
    if not found and command == "loom resolve":
        found = [g for g in now.prose.paragraphs if query in g.text]
    if len(found) > 1 and command != "loom resolve":
        _say(f"{query!r} names {len(found)} headings of {note}", "Ask with FILE:LINE")
    if not found:
        _say(f"{query!r} names nothing in {note}", "Ask with a heading's title or :ID:, words copied exactly from the file, or FILE:LINE")  # fmt: skip
    return now, found


def _in_note(quilt: Path, note: str, query: str, words: str, command: str) -> tuple[Compiled, Unit]:
    """The paragraph of a Markdown or Org file that WHAT and `words` name, as `_target` finds one of a document."""
    from loom.texsource import Heading

    now, found = _blocks(quilt, note, query, command)
    held: list[int] = []
    for f in found:
        at = now.prose.headings.index(f) if isinstance(f, Heading) else -1
        held += [j for j, g in enumerate(now.prose.paragraphs) if g is f or (at >= 0 and g.section == at)]
    if not words and (len(held) != 1 or isinstance(found[0], Heading)):
        _say("a comment on a heading's prose quotes its words", "Give --quote, or name one paragraph by FILE:LINE")
    mine = [j for j in held if words in now.prose.paragraphs[j].text]
    count = sum(now.prose.paragraphs[j].text.count(words) for j in mine) if words else 1
    if count == 1:
        return now, _unit(now, f"p{mine[0]}")
    where = f"{query!r} of {note}" if query else note
    if not count:
        _say(f"no paragraph of {where} holds those words", "Copy them exactly from its source, from within one paragraph")  # fmt: skip
    _say(f"those words stand {count} times in {where}", "Give more of them, so that they stand once, or name FILE:LINE")


def _target(quilt: Path, document: str, what: tuple[str, ...], words: str, command: str) -> tuple[Compiled, Unit]:
    """The last good compile and the unit of it that WHAT and `words` name: the one of WHAT's units holding the words once, or, with no words, the result, proof or paragraph WHAT names whole.

    WHAT's units are a result and its proofs, the proof a FILE:LINE stands in, the paragraph one stands in, or the paragraphs of a section and of the sections inside it, a paragraph found in that compile by its text. Refused, exit 2, where WHAT names nothing or several, where the words stand in none of its units or more than once, and for words written since that compile.
    """
    from loom import blocks, records
    from loom import resolve as resolving
    from loom.tex import Build
    from loom.texsource import Heading

    if blocks.holds(document):
        return _in_note(quilt, document, _query(quilt, what, document), words, command)
    if why := _compiled(quilt, document):
        raise click.ClickException(f"{why}\nNothing was filed; a compile that makes its PDF comes first")
    build = Build(quilt, document)
    at = _last(build)
    now = records.current(quilt, document, build.out, at)
    query, folder = _query(quilt, what, document), Path(document).parent.as_posix().removeprefix(".")
    named = resolving.find(now.results, at.report, query, folder)
    found = resolving.find_prose(now.prose, query, folder) if not named else []
    if len(named) == 1:
        r = named[0]
        i = next((k for k, c in enumerate(at.results) if r.report is not None and c.report is r.report), None)
        if i is None:
            raise click.ClickException(
                f"the {r.env} at {_where(r.file, r.begin, document)} was written since the last good compile, which has not numbered it: ask again, and loom compiles the document first"
            )
        j, line = now.results.index(r), query.rpartition(":")[2]
        mine = [k for k, q in enumerate(r.proofs) if line.isdigit() and q.begin <= int(line) <= q.end][:1]
        keys = [f"/{k}" for k in mine] or ["", *(f"/{k}" for k in range(len(r.proofs)))]
        units, current = [at.unit(f"{i}{k}") for k in keys], [now.unit(f"{j}{k}") for k in keys]
        head = _head(_unit(now, f"{j}{keys[0]}"), document)
    elif len(found) == 1:
        texts = [g.text for g in at.prose.paragraphs]
        f = found[0]
        if isinstance(f, Heading):
            if not words:
                _say(
                    f"a comment on {resolving.section(f)} quotes its words",
                    "Give --quote, or name one paragraph by FILE:LINE",
                )
            mine = resolving.within(now.prose, now.prose.headings.index(f))
            head = f"{resolving.section(f)} ({_where(f.file, f.line, document)})"
        else:
            mine = [now.prose.paragraphs.index(f)]
            head = f"a paragraph of {_head(_unit(now, f'p{mine[0]}'), document)}"
        current = [now.unit(f"p{j}") for j in mine]
        same = [g.text for g in (now.prose.paragraphs[j] for j in mine)]
        units = [at.unit(f"p{texts.index(s)}") if texts.count(s) == 1 else None for s in same]
    elif found:
        _say(f"{query!r} names {len(found)} sections or paragraphs of {document}", "Ask with a label or FILE:LINE")
    else:
        if not named:
            _headed(quilt, query)
        click.echo(resolving.refusal(query, named, document, folder, command), err=True)
        sys.exit(2)
    held = [u for u in units if u is not None]
    if not words:
        if units[0] is None:
            _say(f"{head} has changed since the last good compile", "Ask again, and loom compiles it first")
        return at, units[0]
    count = sum(u.text.count(words) for u in held)
    if count == 1:
        return at, next(u for u in held if words in u.text)
    if count == 0 and any(u is not None and words in u.text for u in current):
        _say(
            f"{head} has changed since the last good compile, which does not hold those words",
            "Ask again, and loom compiles it first",
        )
    if count == 0:
        shown = [f"{resolving.shown(u.file, folder)} lines {u.begin}–{u.end}" for u in current[:4] if u is not None]
        _say(f"{head} does not hold those words", f"Copy them exactly from its source, {', '.join(shown)}")
    _say(f"those words stand {count} times in {head}", "Give more of them, so that they stand once")


def _variant(quilt: Path, kind: str, name: str) -> str:
    """The id of the quilt's variant for `kind` that `name` names, '' for none named; refused, exit 2, where it names none of them."""
    from loom import quiltfile, variants

    held = quiltfile.read(quilt).settings["variants"]
    found = variants.named(held, kind, name) if name.strip() else ""
    if found is None:
        names = [v["name"] for v in held.values() if v["kind"] == kind]
        _say(f"this quilt has no variant {name!r} for {kind}s", f"Name one of {', '.join(names)}, or leave --variant out" if names else "It has none; leave --variant out")  # fmt: skip
    return found or ""


def _unit(c: Compiled, key: str) -> Unit:
    """The unit `key` names in `c`, which the caller knows it holds."""
    u = c.unit(key)
    assert u is not None, key
    return u


def _head(u: Unit, document: str) -> str:
    """A unit as the agent's commands name it, with its first line: `Lemma 2.8 (draft.tex:120)`, `the proof of Lemma 2.8 (draft.tex:124)`; and the document it is of where its file is another, which several may read: `Lemma 2.8 (sections/cycles.tex:4) in draft.tex`."""
    from loom import resolve as resolving

    where = _where(u.file, u.begin, document)
    return f"{resolving.named(u)} ({where})" + ("" if where.rpartition(":")[0] == document else f" in {document}")


def _where(file: str, line: int, document: str) -> str:
    """A file of the document's folder and a line, as the quilt names them: `draft.tex:120`."""
    from loom import resolve as resolving

    return f"{resolving.shown(file, Path(document).parent.as_posix().removeprefix('.'))}:{line}"


def _refused(no: Exception) -> NoReturn:
    """Say why the records refused a comment or a suggestion, and exit 2."""
    _say(str(no), "")


def _say(said: str, instead: str) -> NoReturn:
    """Print a refusal and what to do instead, and exit 2."""
    click.echo(f"Refused: {said}." + (f"\n  {instead}." if instead else ""), err=True)
    sys.exit(2)


def _stdin(**texts: str) -> tuple[str, ...]:
    """The texts given, one of which may be `-`, read from stdin with its last line break dropped; two `-` are refused, and one that is not UTF-8, which no log could hold."""
    piped = [name for name, value in texts.items() if value == "-"]
    if len(piped) > 1:
        raise click.UsageError(f"only one text can be read from stdin, and {' and '.join(piped)} both ask for it")
    if piped:
        try:
            texts[piped[0]] = sys.stdin.read().removesuffix("\n")
        except UnicodeDecodeError:
            raise click.UsageError(f"the text of --{piped[0]} read from stdin is not UTF-8") from None
    for name, value in texts.items():
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:  # bytes of the shell's that are none reach Python as lone surrogates
            raise click.UsageError(f"the text of --{name} is not UTF-8") from None
    return tuple(texts.values())


def _ended(leave: Callable[[int], NoReturn]) -> None:
    """Have the process `leave`, given the signal's number, which stops a compile under way, when it is told to end or its terminal closes; one that ignores that, as nohup has it do, goes on."""
    signal.signal(signal.SIGTERM, lambda n, _: leave(n))
    if signal.getsignal(signal.SIGHUP) != signal.SIG_IGN:
        signal.signal(signal.SIGHUP, lambda n, _: leave(n))


def _compiled(quilt: Path, document: str) -> str:
    """Compile a document whose last good compile is not of it as it stands (`Build.current`), as the server does and never beside it, but with the numbers the documents it names now give, none where one has no compile, saying so and how long it took on stderr; why it did not compile, TeX's error, or '' once it has."""
    from loom import records
    from loom.tex import Build, Outcome, Unwritable

    def say(said: str) -> None:
        click.echo(f"loom: {said}", err=True)

    build = Build(quilt, document, carry=records.carry(quilt, document))
    if build.current():
        return ""
    say(
        f"compiling {document}, changed, or given new numbers by another document, since its last good compile, or never compiled here; a long paper takes a minute"
    )
    with contextlib.suppress(ValueError):  # a client that gives up ends latexmk too; in a thread, none can ask
        _ended(lambda n: sys.exit(128 + n))
    try:
        done = build.compile(anew=False, waits=lambda: say("another loom is compiling it; waiting for that one"))
    except Unwritable as no:
        return str(no)
    except OSError as exc:
        done = Outcome(False, 0.0, f"loom could not compile it: {exc}")
    if done.ok:
        say(f"compiled {document} {'by another loom' if done.by_another else f'in {done.seconds:.0f} s'}")
        return ""
    where = f" ({done.file}, line {done.line})" if done.file and done.line else ""
    return f"{document} did not compile{where}:\n  " + done.message.replace("\n", "\n  ")


def _last(build: Build) -> Compiled:
    """The last good compile, all of one: read again where the server replaced its folder meanwhile."""
    from loom import records

    for _ in range(20):
        with contextlib.suppress(OSError):
            folder = build.out.stat().st_ino
            at = records.compiled(build.out, build.document)
            if at is not None and build.out.stat().st_ino == folder:
                return at
        time.sleep(0.05)
    raise click.ClickException(f"the last compile of {build.document} reported no results loom can read")


def _readied(quilt: Path, document: str) -> None:
    """Compile a document for a command that only reads (`_compiled`): where it does not compile, say why and leave the last good compile to answer; exit 1 where there is none."""
    from loom.tex import Build

    if not (why := _compiled(quilt, document)):
        return
    if not Build(quilt, document).report.is_file():
        raise click.ClickException(why)
    click.echo(f"{why}\nThis answers from its last good compile.", err=True)


def _aimed(quilt: Path, document: str | None, what: tuple[str, ...], command: str) -> str:
    """The document a command files on (`_document`), a document never compiled here counted among those WHAT may name; refused, exit 2, where none fits, or WHAT is a file itself."""
    from loom import blocks, files

    query = _query(quilt, what, document)
    if (note := _noted(quilt, document, query)) is not None:
        return note
    if document is None and Path(query).suffix and query in files.shown(quilt):
        takes = "leave WHAT out, or name a heading of it" if blocks.holds(query) else "name what the words stand in as WHAT, a result, a section or FILE:LINE"  # fmt: skip
        _say(f"{query} is a file, not what the words stand in", f"Ask with --document {query}, and {takes}")
    return _document(quilt, document, query, command, sure=False) or _nowhere(quilt, query, command)


def _headed(quilt: Path, query: str) -> None:
    """Refuse a WHAT that names nothing in a document but a heading of a Markdown or Org file, exit 2, naming the file for `--document`."""
    from loom import blocks, files, resolve
    from loom.texsource import Heading

    held = []
    for rel in filter(blocks.holds, sorted(files.shown(quilt))):
        with contextlib.suppress(OSError, ValueError):
            found = resolve.find_prose(blocks.prose((quilt / rel).read_text(encoding="utf-8"), rel), query)
            held += [rel] if any(isinstance(x, Heading) for x in found) else []
    if held:
        _say(
            f"{query!r} is a heading of {' and '.join(held)}, not of a document", f"Ask again with --document {held[0]}"
        )


def _nowhere(quilt: Path, query: str, command: str) -> NoReturn:
    """Say that a query names nothing in any document of the quilt, and exit 2."""
    from loom import documents, resolve

    if command != "loom resolve":
        _headed(quilt, query)
    found = documents.listed(quilt)
    if not found:
        raise click.UsageError(f"no .tex file in {quilt} begins a document")

    def some(of: list[str], word: str) -> str:
        return ", ".join(of[:5]) + (f" {word} {len(of) - 5} more" if len(of) > 5 else "")

    done = documents.compiled(quilt)
    if read := [d for d in found if d in done]:
        click.echo(resolve.refusal(query, [], some(read, "or"), "", command), err=True)
    if fresh := [d for d in found if d not in done]:
        them = "they print are" if len(fresh) > 1 else "it prints are"
        click.echo(f"{some(fresh, 'and')} {'have' if len(fresh) > 1 else 'has'} not compiled here, so the numbers {them} not known, and {query!r} may be among them. Ask by a label or FILE:LINE, or name one with --document, and loom compiles it.", err=True)  # fmt: skip
    sys.exit(2)


def _document(quilt: Path, document: str | None, query: str | None, command: str, *, sure: bool = True) -> str | None:
    """The document a command means, quilt-relative: `--document`'s, checked; else the quilt's only one; else the one the `query` fits (`documents.fitting`), or any for None, the one the person has open settling several (`documents.settled`). Refused, exit 2, with each listed, where that settles none; None where none fits."""
    from loom import documents, here

    if document is not None:
        path = Path(os.path.normpath(quilt / _from_quilt(quilt, document)))
        rel = path.relative_to(quilt).as_posix() if path.is_relative_to(quilt) else document
        if not documents.holds(quilt, rel):
            raise click.BadParameter(f"{document} is no .tex file of {quilt} that begins a document", param_hint="--document")  # fmt: skip
        return rel
    every = documents.listed(quilt)
    fit = every if query is None or len(every) < 2 else documents.fitting(quilt, every, query, sure=sure)
    if len(fit) < 2:
        return fit[0] if fit else None
    opened, shown = here.has_open(quilt)
    if meant := documents.settled(fit, opened, shown):
        return meant
    several = "has more than one of them open" if set(opened) & set(fit) else "has none of them open"
    heads = documents.held(quilt, fit).get(query or "", {})
    said = [(d, heads.get(d) or ("" if d in documents.compiled(quilt) else "not compiled here yet")) for d in fit]
    wide = max(len(d) for d in fit)
    which = f"{query!r} may be in any of {len(fit)} documents" if query else f"the quilt has {len(fit)} documents"
    click.echo(f"Refused: {which}, and the person {several} in loom's viewer. Ask again with one named, as {command} --document {fit[0]}:", err=True)  # fmt: skip
    click.echo("\n".join(f"  {d:<{wide}}  {head}".rstrip() for d, head in said), err=True)
    sys.exit(2)


def _add_library() -> None:
    """Add `loom library`, whose module builds on this one's group."""
    from loom.library.cli import library

    main.add_command(library)


_add_library()
