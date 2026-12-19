"""`loom library`: the library's works, a search of its results, what the documents rest on, digesting a work, an agent's proposing a work and the list of those proposed, and the person's adding a work by hand and scan of their folder of PDFs; and how `loom resolve` describes a node."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import click

from loom import documents, records
from loom.cli import AGENT, QUILT, _compiled, _document, _Group, _quilt, _say
from loom.library import bib, confirm, find, node, store, tasks
from loom.library.node import Node

_QUILT = click.option(
    "--quilt",
    callback=_quilt,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help=QUILT,
)


_SERVICE = {"arxiv": "arXiv", "doi": "doi.org"}
#: What showed that a work is one the library holds (`add.Shelf.same`).
_BY = {"arxiv": "arXiv number", "doi": "DOI", "title": "title and first author", "key": "key", "pdf": "PDF, the same file"}  # fmt: skip


def resolved(quilt: Path, query: str) -> tuple[str, bool] | None:
    """What `loom resolve` says of the library's nodes a query names (`find.resolve`): one described, with True; several listed, with False; None for none."""
    lib = store.load(quilt)
    got = find.resolve(lib, query) if lib.nodes else []
    if len(got) == 1:
        return describe(quilt, lib, got[0]), True
    if got:
        listed = "".join(f"\n  {find.head(n, lib)} ({n.id})" for n in got)
        return f"{query} names {len(got)} nodes of the library; give one's id:{listed}", False
    return None


def describe(quilt: Path, lib: store.Library, n: Node) -> str:
    """A node as `loom resolve` prints it: what it is, its file and how it was made; a statement's or a proof's text, what it uses and what uses it, its proofs and the person's confirmations; a work's entry, documents, results and the tasks open on it."""
    file = (store.NODES / f"{n.id}{node.SUFFIX}").as_posix()
    wrote = store.written(quilt).get(n.id)
    made = (f"{wrote[1]} by the person" if wrote[1] in ("added", "corrected") else f"loom's, {wrote[1]}" if wrote[0] == lib.hashes[n.id] else "written since loom wrote it") if wrote else "written by another hand"  # fmt: skip
    if n.kind == node.REFERENCE:
        return _work(quilt, lib, n, file, made)
    where = ", ".join(x for x in (f"page {n.pages}" if n.pages else "", f"its work's label {n.label}" if n.label else "") if x)  # fmt: skip
    out = [f"{find.head(n, lib)} ({n.id}){', ' + where if where else ''}; its file {file}, {made}."]
    if n.stub:
        work = store.entry_key(lib.nodes[n.source].body) if n.source in lib.nodes else n.source
        out.append(f"A stub: its text has not been read. loom library digest {work} reads it from the work's TeX source.")  # fmt: skip
    else:
        out += ["", *n.body.rstrip("\n").splitlines(), ""]
    for say, near in find.neighbours(lib, n).items():
        if near and say != "results":
            out.append(f"{say.capitalize()}: " + "; ".join(f"{find.head(x, lib)} ({x.id})" for x in near))
    if n.kind in (node.STATEMENT, node.PROOF) and not n.stub:
        standing = confirm.standing(quilt, lib, n.id)
        said = {"extracted": "extracted from TeX source, so it matches", "unconfirmed": "not confirmed by the person"}
        for kind, s in standing.items():
            what = "Its match with the paper" if kind == "matches" else "That its Lean says what it says"
            out.append(f"{what}: {said.get(s.state, s.state)}" + (f", since {'; '.join(s.changed)} changed" if s.changed else "") + ".")  # fmt: skip
    macros = n.source.removesuffix("-ref") + "-macros"
    if macros in lib.nodes:
        out.append(f"Typeset with {find.head(lib.nodes[macros], lib)} ({macros}).")
    return "\n".join(out)


def _work(quilt: Path, lib: store.Library, n: Node, file: str, made: str) -> str:
    results = find.order(lib, n.id)
    stubs = sum(x.stub for x in results)
    held = [w for w, k in (("its PDF", n.pdf), ("its TeX source", n.tex)) if k]
    out = [f"{find.head(n, lib)} ({n.id}), a work; its file {file}, {made}."]
    out.append(f"Loom keeps {' and '.join(held)}." if held else "Loom keeps no document of it.")
    out.append(f"{len(results)} results read from it, {stubs} of them stubs, whose text has not been read:")
    out += [f"  {find.head(x, lib).rpartition(' of ')[0] or x.taxon} ({x.id}){' ' + x.title if x.title else ''}{', a stub' if x.stub else ''}" for x in results]  # fmt: skip
    asked = [f"{tasks.KINDS[t.kind]} ({t.id})" for t, s in tasks.standing(quilt) if s == "open" and t.record == n.id]
    if asked:
        out.append("The person asks an agent to " + "; ".join(asked) + ".")
    return "\n".join([*out, "", *n.body.rstrip("\n").splitlines()])


@click.group(cls=_Group, invoke_without_command=True)
@_QUILT
@click.pass_context
def library(ctx: click.Context, quilt: Path) -> None:
    """The quilt's library: its works and the results read from them, each a node, a file in .loom/library/nodes/ you read with your own tools and never write. With no command, the works.

    A work's results are read from its TeX source by loom library digest. loom resolve takes a node's id, a work's citekey, or a citekey with a result's number or label (Man12 Definition 2.30, Man12 2.30), and shows the node with what it uses and what uses it.
    """
    if ctx.invoked_subcommand is not None:
        return
    lib = store.load(quilt.resolve())
    if not lib.works():
        return click.echo("The library holds no work yet: loom serve makes one for each entry of the bibliographies the documents read, and the person adds others with loom library add.")  # fmt: skip
    click.echo(f"The library holds {len(lib.works())} works:")
    for w in lib.works():
        results = [x for x in lib.of(w.id) if x.kind == node.STATEMENT]
        held = "TeX source" if w.tex else "PDF" if w.pdf else "no document"
        click.echo(f"  {find.head(w, lib)} ({w.id}): {len(results)} results, {sum(x.stub for x in results)} stubs; {held}")  # fmt: skip
    for moved in store.rekeyed(quilt, lib):
        click.echo(f"A bibliography has another work under the key {moved['was']}, so the one you added is now {moved['key']} ({moved['id']}).")  # fmt: skip
    for problem in lib.problems:
        click.echo(f"Unreadable: {problem}", err=True)


@library.command("search")
@click.argument("words", nargs=-1, required=True)
@click.option("--work", default="", metavar="KEY", help="A work's citekey or id, to search it alone.")
@click.option("--taxon", default="", metavar="TAXON", help="Results of one kind alone: lemma, theorem, definition and the like.")  # fmt: skip
@click.option("--proofs", is_flag=True, help="Find a statement by its proofs' words too.")
@_QUILT
def search(words: tuple[str, ...], work: str, taxon: str, proofs: bool, quilt: Path) -> None:
    """Search the library's results, stubs among them, for WORDS: each must match, ignoring case and accents, among a result's kind and number, title, work and text; the last may start a longer word, and a LaTeX command's name is a word (Hom, otimes)."""
    lib = store.load(quilt.resolve())
    hits = find.search(lib, " ".join(words), work=work, taxon=taxon, proofs=proofs)
    if not hits:
        return click.echo("No result of the library matches.")
    for h in hits[:40]:
        click.echo(f"{find.head(h.node, lib)} ({h.node.id}), in its {h.where}{': … ' + h.around + ' …' if h.around else ''}")  # fmt: skip
    if len(hits) > 40:
        click.echo(f"and {len(hits) - 40} more; narrow it with --work or --taxon")


@library.command("rests")
@_QUILT
@click.option("--document", metavar="FILE", help="One document, a .tex file of the quilt that begins one. Default: every document.")  # fmt: skip
def rests(quilt: Path, document: str | None) -> None:
    """What the quilt's documents rest on in the library, as the last good compile of each cites it: each work cited and each result a citation locates (\\cite[Lemma 2.1]{key}), with where, and which are stubs, whose text has not been read. A document that has no compile here, or whose files changed since, is compiled first."""
    from loom import texreport
    from loom.tex import Build

    quilt = quilt.resolve()
    named = [_document(quilt, document, None, "loom library rests")] if document else documents.listed(quilt)
    asked = [d for d in named if d is not None]
    if not asked:
        raise click.UsageError(f"no .tex file in {quilt} begins a document")
    lib = store.load(quilt)
    for d in asked:
        build, why = Build(quilt, d), _compiled(quilt, d)
        if why:
            click.echo(why + ("\nThis answers from its last good compile." if build.report.is_file() else ""), err=True)
        if not build.report.is_file():
            continue
        got = find.rests(quilt, texreport.read(build.report), lib)
        if not got:
            click.echo(f"{d} cites no work the library holds.")
            continue
        if len(asked) > 1:
            click.echo(f"{d} cites:")
        seen: dict[str, dict[str, None]] = {}
        for file, line, n in got:
            seen.setdefault(n.id, {})[f"{file}:{line}"] = None  # a line citing it twice is named once
        for nid, at in seen.items():
            n = lib.nodes[nid]
            click.echo(f"{find.head(n, lib)} ({nid}){', a stub' if n.stub else ''}: cited at {', '.join(at)}")
    if not any(Build(quilt, d).report.is_file() for d in asked):
        raise click.exceptions.Exit(1)


@library.command("digest")
@click.argument("work")
@click.option("--all", "whole", is_flag=True, help="Every result of the work. Default: the results the library's stubs name, and what their statements point at.")  # fmt: skip
@_QUILT
def digest_(work: str, whole: bool, quilt: Path) -> None:
    """Digest WORK, a citekey or a work's id, from its TeX source: compiled with loom's hooks inside the sandbox, so each result's node is exact, its kind, number, label and page as TeX printed them.

    A work with no source has it fetched from arXiv first, where its entry states an arXiv number and the person's settings allow fetching; from a PDF alone nothing is digested. The answer says what was written and each result that waits, with why. The last good compile of each of the quilt's documents is read first for the stubs it calls for.
    """
    from loom.library import digest, gather

    quilt = quilt.resolve()
    gather.gather(quilt, documents.compiled(quilt))
    lib = store.load(quilt)
    ref = lib.reference(work) or lib.nodes.get(work)
    if ref is None or ref.kind != node.REFERENCE:
        _say(f"the library holds no work {work}", "loom library lists its works")
    try:
        done = digest.digest(quilt, ref.id, by=AGENT, scope="all" if whole else "used")
    except records.Refused as no:
        _say(str(no), "")
    lib = store.load(quilt)
    click.echo(f"Wrote {len(done.written)} nodes of {find.head(ref, lib)}; loom resolve shows each, and its files are in {store.NODES.as_posix()}.")  # fmt: skip
    for head, why in done.waiting.items():
        click.echo(f"  {head} waits: {why}")


@library.command("add")
@click.argument("what", nargs=-1, required=True)
@click.option("--another", is_flag=True, help="Add each WHAT the library looks to hold already as another work. Default: it is left as it is.")  # fmt: skip
@_QUILT
def add_(what: tuple[str, ...], another: bool, quilt: Path) -> None:
    """Add works to the library: each WHAT an arXiv number, a DOI, a link to either, a BibTeX entry, a .bib file or a PDF. The entries are shown first, and nothing is written until you say so; you may correct them in your editor before.

    An arXiv number is looked up at arXiv and a DOI at doi.org, each while Settings › Library allows it; a PDF by the number or DOI it states of itself, and otherwise its title and authors are read from it, for you to check. A PDF of a work the library holds without one is offered to it.
    """
    from loom.library import add, fetch, lookup, pdfs

    quilt, rows = quilt.resolve(), list[dict[str, Any]]()
    for w in what:
        path = Path(w).expanduser()
        try:
            data = path.read_bytes() if len(w) < 1000 and path.is_file() else None
            if data is None and path.suffix.lower() in (".pdf", ".bib") and "://" not in w and not lookup.recognise(w):
                _say(f"there is no file {w}", "")
            if data is None or not data.startswith(b"%PDF-"):
                got = add.read(quilt, w if data is None else bib.decoded(data), file=data is not None)
                rows += [{**r, "in": f"{path.name}: "} if data is not None else r for r in got]
            elif len(data) > pdfs.LARGEST:
                _say(f"{w} is over {pdfs.LARGEST >> 20} MB", "")
            else:
                rows.append({**add.read_pdf(quilt, data), "file": path, "in": f"{path.name}: "})
        except (OSError, records.Refused) as no:
            _say(f"{w} could not be read: {no}", "")
    for kind in ("arxiv", "doi"):
        asking = [r for r in rows if r.get("lookup", [""])[0] == kind]
        for r, said_ in zip(asking, add.look_up(quilt, kind, [r["lookup"][1] for r in asking]) if asking else [], strict=True):  # fmt: skip
            r.update(said_)
            if said_["state"] != "found":
                said = {"off": "looking it up is off in Settings › Library", "missing": f"{_SERVICE[kind]} knows no such {'number' if kind == 'arxiv' else 'DOI'}"}  # fmt: skip
                click.echo(f"{r.get('in', '')}{r['lookup'][1]}: {said.get(said_['state'], f'{_SERVICE[kind]} gave no answer loom could read')}.")  # fmt: skip
    for r in rows:
        if "problem" in r:
            why = {"entry": " is no BibTeX entry loom reads", "empty": "it holds no BibTeX entry"}.get(r["problem"], " is no arXiv number, DOI or BibTeX entry")  # fmt: skip
            click.echo(f"Passed over: {r.get('in', '')}{r['text'].split(chr(10))[0][:80]}{why}.")
    rows = [r for r in rows if "problem" not in r]
    for r in [r for r in rows if "file" in r]:  # given with its own number or entry, it is that work's PDF
        ids = bib.ids(bib.read(r["entry"])[0]).items()
        if own := next((o for o in rows if "file" not in o and ids & bib.ids(bib.read(o["entry"])[0]).items()), None):
            own.update(file=r["file"])
            rows.remove(r)
    for r in [r for r in rows if r["held"] and not another]:
        click.echo(
            f"{r.get('in', '')}In the library already, as {r['held']['key']} ({r['held']['id']}), by its {_BY[r['held']['by']]}."
        )
        if "file" in r and not r["held"]["pdf"] and click.confirm(f"Keep {r['file'].name} as its PDF?"):
            fetch.attach(quilt, r["held"]["id"], r["file"].read_bytes(), ".pdf", by=records.PERSON)
            click.echo("Kept.")
    rows = [r for r in rows if another or not r["held"]]
    while rows:
        shown = [bib.rekey(r["entry"], r["free"]) for r in rows]
        for r, text in zip(rows, shown, strict=True):
            click.echo(f"\n{text}" + (f"  with {r['file'].name}\n" if "file" in r else ""), nl=False)
        blank = sum(r["untitled"] for r in rows)
        if blank:
            click.echo(f"\n{blank} of these has no title, which a work needs: edit to give one.")
        answer = click.prompt(f"\nAdd {'this work' if len(rows) == 1 else f'these {len(rows)} works'}?", type=click.Choice(["yes", "no", "edit"]), default="no")  # fmt: skip
        if answer == "no":
            return click.echo("Nothing was added.")
        if answer == "edit":
            draft = "\n".join(shown)
            while edited := click.edit(draft, extension=".bib"):
                again = add.read(quilt, edited, file=True, origin="you")
                if len(again) == len(rows) and not any("problem" in g for g in again):
                    rows = [{**r, **g} for r, g in zip(rows, again, strict=True)]
                    break
                draft = edited
                if not click.confirm(f"The edit does not hold {len(rows)} BibTeX {'entry' if len(rows) == 1 else 'entries'} loom reads. Edit it again?", default=True):  # fmt: skip
                    break
            continue
        if blank:
            continue
        done = add.add(quilt, [{"entry": t, "from": r["from"], "another": another and bool(r["held"])} for t, r in zip(shown, rows, strict=True)], by=records.PERSON)  # fmt: skip
        for r, d in zip(rows, done, strict=True):
            if "id" in d and "file" in r:
                fetch.attach(quilt, d["id"], r["file"].read_bytes(), ".pdf", by=records.PERSON)
            why = f"which the library holds already, as {d['row']['held']['key']}" if "row" in d else "whose entry loom does not read"  # fmt: skip
            click.echo(f"Added {d['key']} ({d['id']})." if "id" in d else f"Not added: {r['key']}, {why}.")
        return None


@library.command("attach")
@click.argument("work")
@click.argument("file", type=click.Path(exists=True, path_type=Path))
@_QUILT
def attach(work: str, file: Path, quilt: Path) -> None:
    """Keep FILE as WORK's PDF, or as its TeX source: a .pdf, a folder, a .tar, .tar.gz or .tgz, or a lone .tex or .gz, kept by its hash under .loom/library/documents/."""
    from loom.library import fetch

    quilt = quilt.resolve()
    lib = store.load(quilt)
    ref = lib.reference(work) or lib.nodes.get(work)
    if ref is None or ref.kind != node.REFERENCE:
        _say(f"the library holds no work {work}", "loom library lists its works")
    try:
        pdf = file.suffix.lower() == ".pdf"
        made = fetch.attach(quilt, ref.id, file.read_bytes() if pdf else fetch.source(file), ".pdf" if pdf else ".tar", by=records.PERSON)  # fmt: skip
    except (ValueError, OSError) as why:
        _say(f"{file} is no source loom reads: {why}", "")
    click.echo(f"Kept {file.name} as {find.head(ref, lib)}'s {'PDF' if pdf else 'TeX source'}, {made[:19]}….")


@library.command("scan")
@_QUILT
def scan(quilt: Path) -> None:
    """Scan your folder of PDFs, named in Settings › Library, for the works that lack one; each match waits in Review's Waiting for you, where Copy keeps it and Not this sets it aside. Loom only reads the folder, and reads again only the files whose size or time changed."""
    from loom.library import pdfs

    quilt = quilt.resolve()
    try:
        said = pdfs.scan(quilt)
    except records.Refused as no:
        _say(str(no), "")
    click.echo(f"Looked at {said['files']} files in {said['folder']}, {said['read']} read anew, {said['pdfs']} of them PDFs.")  # fmt: skip
    click.echo(f"{said['proposed']} matches wait in Review; {said['missing']} works lack a PDF and none was found for them.")  # fmt: skip
    lib = store.load(quilt)
    for p in pdfs.proposals(quilt):
        click.echo(f"  {store.entry_key(lib.nodes[p['work']].body)}: {p['inside']}, by its {p['how']} {p['what']}")  # fmt: skip


@library.command("propose")
@click.argument("what")
@click.option("--why", required=True, metavar="TEXT", help="Why the work is wanted, in a sentence or two.")
@click.option("--checked", type=click.Choice(("abstract", "full-text", "metadata")), help="What of the work you read. Default: not said.")  # fmt: skip
@click.option("--where", default="", metavar="TEXT", help="Where in the work, as 'p. 5' or 'Theorem 2.1'. Default: not said.")  # fmt: skip
@click.option("--at", default="", metavar="WHAT", help="Where in the quilt it would be used: a result, a label, FILE:LINE or a note, kept as given, so nothing is compiled. Default: nowhere yet.")  # fmt: skip
@click.option("--again", is_flag=True, help="Propose a work the person declined, for a reason they have not seen. Default: refused, with their reason.")  # fmt: skip
@_QUILT
def propose(what: str, why: str, checked: str | None, where: str, at: str, again: bool, quilt: Path) -> None:
    """Propose a work for the library, which the person adds or declines: WHAT an arXiv number, a DOI, a link to either, a BibTeX entry, or a PDF in the quilt; a text given as - is read from stdin. Nothing is looked up or fetched.

    The answer is one of three: the library holds the work already, with its key to cite; a proposal of it waits, and this use joins it; or a new proposal, with its id. A work is known by its arXiv number or DOI, then by its whole title and first author, and a PDF by its bytes. loom library proposals lists them.
    """
    from loom.cli import _from_quilt, _query, _stdin
    from loom.library import proposals

    quilt = quilt.resolve()
    [what] = _stdin(what=what)
    if what.lower().endswith(".pdf"):
        what = _from_quilt(quilt, what)
    try:
        got = proposals.propose(quilt, what, why, by=AGENT, checked=checked or "", where=where, at=_query(quilt, (at,)) if at else "", again=again)  # fmt: skip
    except records.Refused as no:
        _say(str(no), "If you have a reason they have not seen, propose it again with --again" if no.code == "declined" else "")  # fmt: skip
    if got["answer"] == "held":
        return click.echo(f"In the library already, as {got['key']} ({got['id']}), by its {_BY.get(got['by'], 'earlier proposal')}: cite it as {got['key']}.")  # fmt: skip
    if got["answer"] == "joined":
        return click.echo(f"A proposal of it waits for the person, {got['id']}; this use joins it, which has {got['uses']} uses now.")  # fmt: skip
    click.echo(f"Proposed as {got['id']}; it waits for the person, who adds it or not.")


@library.command("proposals")
@click.option("--status", type=click.Choice(("waiting", "decided")), help="Those waiting for the person, or those they decided. Default: both.")  # fmt: skip
@click.option("--json", "as_json", is_flag=True, help="As JSON, a list of objects.")
@_QUILT
def proposals_(status: str | None, as_json: bool, quilt: Path) -> None:
    """List the works agents proposed, waiting ones first: each with its id, every use with who, why, what was read and where, and, once the person decided, the key the work was given or why it was declined. It changes nothing."""
    import json
    from dataclasses import asdict

    from loom.library import add, proposals

    quilt = quilt.resolve()
    known = proposals.read(quilt).values()
    shown = sorted((p for p in known if status in (None, p.status)), key=lambda p: p.status != "waiting")
    shelf = add.Shelf(quilt)
    now = {p.id: w[0] for p in shown if p.status == "waiting" and (w := proposals.held(shelf, [u.entry for u in p.uses], p.uses[0].pdf))}  # fmt: skip
    if as_json:
        out = [{"id": p.id, "status": p.status, "work": proposals.head(p), **asdict(p), "held": {"id": now[p.id].id, "key": store.entry_key(now[p.id].body)} if p.id in now else None} for p in shown]  # fmt: skip
        return click.echo(json.dumps(out, ensure_ascii=False, indent=1))
    if not shown:
        return click.echo("No work is proposed." if status is None else f"No proposal is {status}.")
    for p in shown:
        o = p.outcome
        said = {"added": f"added as {o.get('key')} ({o.get('work')})", "same": f"the library's {o.get('key')} ({o.get('work')})", "declined": f"declined: {o.get('reason')}"}.get(o.get("outcome", ""), "waiting" + (", set below by the person" if o.get("outcome") == "later" else ""))  # fmt: skip
        if p.id in now:
            said += f"; the library holds it now, as {store.entry_key(now[p.id].body)}"
        click.echo(f"{p.id} {proposals.head(p)}: {said}{f', again after {p.again}' if p.again else ''}")
        for u in p.uses:
            more = "".join(f"; {x}" for x in (u.checked and f"read its {u.checked}", u.where, u.at and f"for {u.at}") if x)  # fmt: skip
            click.echo(f"  {u.time[:10]} {u.client or u.by}: {u.why}{more}")
