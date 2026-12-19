"""Works an agent proposes for the library, for the person to decide: events in `store.PROPOSALS`, one JSON line each, appended under the door's lock and replayed in order.

`proposed` opens a proposal with the work as the agent gave it and its first use, `used` adds another use, and `decided` records the person's act, the last one standing. A proposal is matched as `add.Shelf.same` matches works, by the entry any of its uses gave: arXiv number or DOI, then whole title with first author, or a PDF's hash. Nothing here asks a service but the person's acts from Review: `accept` looks the work up where the viewer has not, and `keep_pdf` fetches its PDF from arXiv where no use named one of the quilt, each under the person's switches.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from loom import door, person, records
from loom.library import add, alike, bib, fetch, lookup, node, pdfs, store
from loom.library.node import Node

LOG = store.PROPOSALS
#: What of a work the agent read, as `--checked` says it.
CHECKED = ("abstract", "full-text", "metadata")
#: The person's acts on a proposal, each a `decided` event's `outcome`, with what it names beside it: `added` (the work V059's add path made) and `same` (a work the library held) its `work` id and `key`, `declined` its `reason`; `later` keeps it waiting, below the rest, and `reopened` takes a decision back.
OUTCOMES = {"added": ("work", "key"), "same": ("work", "key"), "declined": ("reason",), "later": (), "reopened": ()}
#: The outcomes that settle a proposal.
DECIDED = ("added", "same", "declined")


@dataclass
class Use:
    """One agent's use of a work: when, who and its client, why, what it read of the work (`checked`), `where` in it, and `at`, where in the quilt, as given; the entry it gave, and the hash and quilt path of the PDF it named."""

    time: str
    by: str
    client: str
    why: str
    checked: str
    where: str
    at: str
    entry: str
    pdf: str
    file: str


@dataclass
class Proposal:
    """A proposal as its events leave it: its uses, oldest first, the person's last `decided` event, and the earlier proposal of the same work it was made `again` after."""

    id: str
    again: str
    uses: list[Use]
    outcome: dict[str, str] = field(default_factory=dict)

    @property
    def status(self) -> str:
        """`decided` once an outcome of `DECIDED` stands, else `waiting`."""
        return "decided" if self.outcome.get("outcome") in DECIDED else "waiting"


def read(quilt: Path) -> dict[str, Proposal]:
    """Every proposal by its id, in the order proposed; a line that does not read, or names no proposal, passed over."""
    out: dict[str, Proposal] = {}
    for e in store.events(quilt, LOG):
        pid, event = str(e.get("id", "")), e.get("event")
        said = Use(**{k: str(e.get(k, "")) for k in Use.__dataclass_fields__})
        if event == "proposed" and pid not in out:
            out[pid] = Proposal(pid, str(e.get("again", "")), [said])
        elif event == "used" and pid in out:
            out[pid].uses.append(said)
        elif event == "decided" and pid in out and e.get("outcome") in OUTCOMES:
            out[pid].outcome = {k: str(e[k]) for k in ("outcome", "work", "key", "reason", "time", "by", records.NAME) if k in e}  # fmt: skip
    return out


def work(quilt: Path, what: str) -> tuple[str, str, str]:
    """The one work WHAT names, read without the network: the text of its entry, and, for a PDF of the quilt, named from its top, its hash and path.

    Raises
    ------
    records.Refused
        `no-pdf` for a PDF that is not a file of the quilt, `unknown` for what names no work, `several` for what names more than one.
    """
    if what.lower().endswith(".pdf") and not lookup.recognise(what):
        path = Path(os.path.normpath(quilt / what))
        if not path.is_relative_to(quilt) or not path.resolve().is_relative_to(quilt.resolve()) or not path.is_file():
            raise records.Refused("no-pdf", f"{what} is no PDF of the quilt")
        data = path.read_bytes()
        if not data.startswith(b"%PDF-") or len(data) > pdfs.LARGEST:
            raise records.Refused("no-pdf", f"{what} is no PDF loom reads, or is over {pdfs.LARGEST >> 20} MB")
        row = add.read_pdf(quilt, data)
        return _bare(row["entry"]), row["pdf"], path.relative_to(quilt).as_posix()
    rows = [r for r in add.read(quilt, what) if "problem" not in r]
    if len(rows) > 1:
        raise records.Refused("several", f"that names {len(rows)} works; propose one at a time")
    if not rows or (rows[0]["untitled"] and not bib.ids(bib.read(rows[0]["entry"])[0])):
        raise records.Refused(
            "unknown", "that is no arXiv number, DOI, link to either, BibTeX entry with a title, or PDF"
        )
    return _bare(rows[0]["entry"]), "", ""


def propose(quilt: Path, what: str, why: str, *, by: str, checked: str = "", where: str = "", at: str = "", again: bool = False) -> dict[str, Any]:  # fmt: skip
    """Propose the work WHAT names (`work`), or add this use to the proposal that waits for it.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    what : str
        An arXiv number, a DOI, a link to either, a BibTeX entry, or a PDF's path from the quilt's top.
    why : str
        Why the work is wanted.
    by : str
        Who proposes it.
    checked : str, default ''
        One of `CHECKED`, or '' for not said.
    where : str, default ''
        Where in the work, as `p. 5`.
    at : str, default ''
        Where in the quilt it would be used, as given.
    again : bool, default False
        Propose a work the person declined.

    Returns
    -------
    dict
        `answer` `held`, with the work's `id`, `key` and `by` what it was known; or `joined` or `new`, with the proposal's `id` and its number of `uses`.

    Raises
    ------
    records.Refused
        As `work` does; `no-why` for an empty `why`; `declined`, with the person's reason, for a work they declined, unless `again`.
    """
    if not why.strip():
        raise records.Refused("no-why", "say why the work is wanted")
    entry, pdf, file = work(quilt, what)
    use = {k: v.strip() for k, v in {"why": why, "checked": checked, "where": where, "at": at, "entry": entry, "pdf": pdf, "file": file}.items() if v.strip()}  # fmt: skip
    with door.lock(quilt):
        shelf, known = add.Shelf(quilt), read(quilt)
        if w := held(shelf, [entry], pdf):
            return {"answer": "held", "id": w[0].id, "key": store.entry_key(w[0].body), "by": w[1]}
        p = matched(known, entry, pdf)
        if (
            p
            and p.outcome.get("outcome") in ("added", "same")
            and (w_ := shelf.lib.nodes.get(p.outcome.get("work", "")))
        ):
            return {"answer": "held", "id": w_.id, "key": store.entry_key(w_.body), "by": "proposal"}
        if p and p.outcome.get("outcome") == "declined" and not again:
            raise records.Refused("declined", f"the person declined it ({p.id}) on {p.outcome.get('time', '')[:10]}: {p.outcome.get('reason', '')}")  # fmt: skip
        stamp = datetime.now(UTC).isoformat(timespec="seconds")
        if p and p.status == "waiting":
            door.append(quilt / LOG, {"id": p.id, "event": "used", "time": stamp, **records.signed(by), **use})
            return {"answer": "joined", "id": p.id, "uses": len(p.uses) + 1}
        made = door.draw("p", known)
        door.append(quilt / LOG, {"id": made, "event": "proposed", "time": stamp, **records.signed(by), **use, **({"again": p.id} if p else {})})  # fmt: skip
        return {"answer": "new", "id": made, "uses": 1}


def decide(quilt: Path, pid: str, outcome: str, *, by: str, work: str = "", reason: str = "") -> None:
    """Record the person's act on proposal `pid`, one of `OUTCOMES`: `work`, a reference's id, for `added` and `same`, whose key is read from it; `reason` for `declined`.

    Raises
    ------
    records.Refused
        `no-such-proposal`; `bad-outcome`; `no-such-work`; `no-reason`; `decided` for any but `reopened` on a proposal decided; `not-decided` for `reopened` on one that waits.
    """
    with door.lock(quilt):
        p = read(quilt).get(pid)
        if p is None:
            raise records.Refused("no-such-proposal", f"no proposal {pid}")
        if outcome not in OUTCOMES:
            raise records.Refused("bad-outcome", f"an outcome is {', '.join(OUTCOMES)}, not {outcome}")
        if outcome != "reopened" and p.status == "decided":
            raise records.Refused("decided", f"{pid} is decided already; take that back first")
        fields = {}
        if outcome in ("added", "same"):
            w = store.load(quilt).nodes.get(work)
            if w is None or w.kind != node.REFERENCE:
                raise records.Refused("no-such-work", f"the library holds no work {work}")
            fields = {"work": w.id, "key": store.entry_key(w.body)}
        elif outcome == "declined":
            if not reason.strip():
                raise records.Refused("no-reason", "a work is declined with a reason")
            fields = {"reason": reason.strip()}
        elif outcome == "reopened" and p.status != "decided":
            raise records.Refused("not-decided", f"{pid} waits, so there is no decision to take back")
        stamp = datetime.now(UTC).isoformat(timespec="seconds")
        door.append(quilt / LOG, {"id": pid, "event": "decided", "time": stamp, **records.signed(by), "outcome": outcome, **fields})  # fmt: skip


def start(p: Proposal) -> tuple[str, str, tuple[str, str] | None]:
    """The entry a proposal's card starts from, as the agents gave it: the latest use's naming a title, else the latest's, with an arXiv number or DOI another use gave set in it.

    Parameters
    ----------
    p : Proposal

    Returns
    -------
    tuple
        The entry's text ('' for none); where it came from as `add` says it (`pdf`, `agent`, or `hand` for one to fill in); and what to look its details up by, `arxiv` or `doi` with the identifier, an arXiv number first, or None.
    """
    entries = [(u, e) for u in p.uses for e in bib.read(u.entry)[:1]]
    if not entries:
        return "", "hand", None
    titled = [x for x in entries if x[1].fields.get("title", "").strip()]
    use, e = (titled or entries)[-1]
    number = next((n for _, x in entries if (n := bib.arxiv(x))), "")
    doi = next((d for _, x in entries if (d := bib.ids(x).get("doi", ""))), "")
    more = {**({"eprint": number, "archiveprefix": "arXiv"} if number and not bib.arxiv(e) else {}), **({"doi": doi} if doi and not bib.ids(e).get("doi") else {})}  # fmt: skip
    named = ("arxiv", number) if number else ("doi", doi) if doi else None
    return bib.having(e.text, more) if more else e.text, "pdf" if use.file else "agent" if titled else "hand", named


def pdf_of(p: Proposal) -> tuple[str, str]:
    """The PDF the latest use naming one named.

    Parameters
    ----------
    p : Proposal

    Returns
    -------
    tuple of str
        Its hash and its path from the quilt's top; '' and '' for none.
    """
    return next(((u.pdf, u.file) for u in reversed(p.uses) if u.pdf and u.file), ("", ""))


def gets(p: Proposal) -> str:
    """Which PDF `keep_pdf` would keep.

    Parameters
    ----------
    p : Proposal

    Returns
    -------
    str
        `file`, the quilt's a use named; `arxiv`, arXiv's, or `off` while the person's `[library] fetch` is; or `none`.
    """
    if pdf_of(p)[0]:
        return "file"
    if not (named := start(p)[2]) or named[0] != "arxiv":
        return "none"
    return "arxiv" if person.read().settings["library"]["fetch"] else "off"


def likely(shelf: add.Shelf, p: Proposal, most: int = 5, known: list[tuple[Node, set[str], str]] | None = None) -> list[Node]:  # fmt: skip
    """The works the Library lists that the proposal's may be, likeliest first: the one `held` finds, then those sharing most of the words of its title, a shared first author's surname counting as one more.

    Parameters
    ----------
    shelf : add.Shelf
        The library's works.
    p : Proposal
    most : int, default 5
        How many to give.
    known : list, optional
        `index(shelf)`, made once for many proposals; default made here.

    Returns
    -------
    list of Node
    """
    entries = [e for u in p.uses for e in bib.read(u.entry)[:1]]
    found = held(shelf, [u.entry for u in p.uses], pdf_of(p)[0])
    mine, names = set().union(*map(_words, entries)), {pdfs.surname_of(e.fields.get("author", "")) for e in entries} - {""}  # fmt: skip
    scored = []
    for w, words, surname in index(shelf) if known is None else known:
        score = len(mine & words) + (surname in names) + 100 * (found is not None and found[0].id == w.id)
        if score:
            scored.append((-score, w.id, w))
    return [w for *_, w in sorted(scored)[:most]]


def index(shelf: add.Shelf) -> list[tuple[Node, set[str], str]]:
    """Each work the Library lists with the words of its title `likely` compares and its first author's surname."""
    out = []
    for w in shelf.lib.works():
        e = (bib.read(w.body) or [bib.Entry("misc", "")])[0]
        if w.id not in shelf.copies:
            out.append((w, _words(e), pdfs.surname_of(e.fields.get("author", ""))))
    return out


def _words(e: bib.Entry) -> set[str]:
    return {w for w in alike.title(e.fields.get("title", "")).split() if len(w) > 2 and w not in add.FUNCTION_WORDS}


def accept(quilt: Path, pid: str, *, by: str, entry: str = "", origin: str = "") -> dict[str, Any]:
    """Add the work of waiting proposal `pid` by `add.add` and record it `added`.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    pid : str
        The proposal's id.
    by : str
        Who adds it.
    entry : str, default ''
        The entry the viewer showed; '' for the one `start` gives, looked up as `add.look_up` would.
    origin : str, default ''
        Where `entry` came from, as `add` says it.

    Returns
    -------
    dict
        The work's `id` and `key`.

    Raises
    ------
    records.Refused
        `no-such-proposal`; `decided` for one decided; `lookup-failed` where the service gave no answer; `held`, `no-title` or `entry` as `add.add` refuses the entry.
    """
    p = read(quilt).get(pid)
    if p is None:
        raise records.Refused("no-such-proposal", f"no proposal {pid}")
    if p.status == "decided":
        raise records.Refused("decided", f"{pid} is decided already")
    if not entry:
        entry, origin, named = start(p)
        got = add.look_up(quilt, named[0], [named[1]])[0] if named else {"state": "none"}
        if got["state"] == "unanswered":
            raise records.Refused("lookup-failed", f"{'arXiv' if named and named[0] == 'arxiv' else 'doi.org'} gave no answer loom could read; try again")  # fmt: skip
        entry, origin = (got["entry"], got["from"]) if got["state"] == "found" else (entry, origin)
    (made,) = add.add(quilt, [{"entry": entry, "from": origin or "bibtex"}], by=by)
    if (no := made.get("error")) == "held":
        raise records.Refused("held", f"the library holds it already, as {made['row']['held']['key']}: choose Same as")
    if no:
        raise records.Refused(no, "its entry names no title: fill it in" if no == "no-title" else "its entry is not one BibTeX entry loom reads")  # fmt: skip
    decide(quilt, pid, "added", by=by, work=made["id"])
    return made


def keep_pdf(quilt: Path, pid: str, *, by: str) -> str:
    """Give the work proposal `pid` was added as the PDF `gets` names, unless it has one: the quilt's file a use named, read again and checked by its hash, or arXiv's, fetched under the person's switch.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    pid : str
        The proposal's id.
    by : str
        Who keeps it.

    Returns
    -------
    str
        The PDF's hash.

    Raises
    ------
    records.Refused
        `not-added` for a proposal whose outcome is not `added`; `changed` for a file gone or changed since it was named; as `fetch.pdf` refuses where none was named (`fetch-off`, `no-arxiv`, `fetch-failed`).
    """
    p = read(quilt).get(pid)
    w = store.load(quilt).nodes.get(p.outcome.get("work", "")) if p and p.outcome.get("outcome") == "added" else None
    if p is None or w is None:
        raise records.Refused("not-added", f"{pid} was not added to the library")
    if w.pdf:
        return w.pdf
    made, file = pdf_of(p)
    if not made:
        return fetch.pdf(quilt, w.id, by=by)
    path = quilt / file
    data = path.read_bytes() if path.is_file() and path.resolve().is_relative_to(quilt.resolve()) else b""
    if node.digest(data) != made:
        raise records.Refused("changed", f"{file} is gone or has changed since the agent named it")
    return fetch.attach(quilt, w.id, data, ".pdf", by=by)


def take_back(quilt: Path, pid: str, cited: list[str], *, by: str) -> bool:
    """Take the person's decision on `pid` back (`reopened`), and with an `added` the work it made, where `add.removable` allows and no other proposal's decision names it, since nothing rests on it yet.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    pid : str
        The proposal's id.
    cited : list of str
        The works the documents cite, as `add.removable` takes them.
    by : str
        Who takes it back.

    Returns
    -------
    bool
        Whether the work went.

    Raises
    ------
    records.Refused
        As `decide` refuses `reopened`.
    """
    with door.lock(quilt):
        known = read(quilt)
        p = known.get(pid)
        work = p.outcome.get("work", "") if p and p.outcome.get("outcome") == "added" else ""
        decide(quilt, pid, "reopened", by=by)
        if any(q.id != pid and q.status == "decided" and q.outcome.get("work") == work for q in known.values()):
            return False
        if work and work in add.removable(quilt, store.load(quilt), cited):
            add.remove(quilt, work, cited, by=by)
            return True
    return False


def held(shelf: add.Shelf, entries: list[str], pdf: str = "") -> tuple[Node, str] | None:
    """The work of the library one of `entries`, or the PDF of hash `pdf`, is, and how that shows; never by key, and never a copy the Library does not list."""
    for text in entries:
        for e in bib.read(text)[:1]:
            if (found := shelf.same(e, key=False, pdf=pdf)) and found[0].id not in shelf.copies:
                return found
    return None


def matched(known: dict[str, Proposal], entry: str, pdf: str = "") -> Proposal | None:
    """The proposal of the work `entry` or the PDF of hash `pdf` is: one that waits first, else the latest decided."""
    shelf = add.Shelf()
    waiting = [p for p in known.values() if p.status == "waiting"]
    for p in [*waiting, *reversed([p for p in known.values() if p.status == "decided"])]:
        for u in p.uses:
            shelf.take(Node(p.id, node.REFERENCE, u.entry, pdf=u.pdf))
    found = next((shelf.same(e, key=False, pdf=pdf) for e in bib.read(entry)[:1]), None)
    return known[found[0].id] if found else None


def head(p: Proposal) -> str:
    """A proposal's work in a few words: the title one of its uses gave, its identifiers, else its PDF's file."""
    entries = [e for u in p.uses for e in bib.read(u.entry)[:1]]
    title = next((t for e in entries if (t := e.fields.get("title", "").strip())), "")
    ids = {k: v for e in reversed(entries) for k, v in bib.ids(e).items()}
    named = [f"{'arXiv' if k == 'arxiv' else 'doi'}:{v}" for k, v in sorted(ids.items())]
    return ", ".join(filter(None, [title, *named])) or next((u.file for u in p.uses if u.file), p.id)


def _bare(entry: str) -> str:
    """An entry without the empty fields of loom's own blank one."""
    return re.sub(r"(?m)^ *\w+ = \{\},\n", "", entry)
