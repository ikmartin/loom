"""What `loom serve` answers under `/api/library` for the Library view, as JSON unless said.

GETs. `/api/library`: the works as a reference manager lists them (`work`), the works the documents' last good compiles cite (`cited`) and, on each work, how many of the results they cite there are not read (`cited_unread`) and why it must stay (`removal_reason`, empty if `removable`), whether the person's settings allow fetching, the library's tasks, the files that did not read, and the works added by hand whose key a bibliography's entry took (`rekeyed`, `store.rekeyed`). `/api/library/work?id=W`: a work, its entry, its results in the paper's order with how each stands and, where its last digest's compile made its kept PDF, where TeX set each there (`start`, `stop`, and the text `block`), and what waited at its last digest. `/api/library/node?id=N`: a node, its header, body and hash, its file, how it was made, its neighbours, the person's confirmations of it and its work's macros. `/api/library/search?q=…&work=&taxon=&proofs=1`: the results that match. `/api/library/rests`: what each document's last good compile cites in the library, each with the document and the result or proof of it that it stands in (`within`). `/api/library/pdf?id=W`: a work's kept PDF, served sandboxed. `/api/library/scan`: how the scan of the person's folder of PDFs stands (`pdfs.Job`).

POSTs, as the person. `/api/library/gather`: the references and stubs the documents' last good compiles call for, as each compile makes them. `/api/library/digest` with `{work, scope}`, `scope` `used`, `all`, `chosen` with the stubs to read as `nodes`, or `cited`, the stubs the documents cite: a digest, fetching the source where the work has none and the settings allow it. `/api/library/fetch` with `{work}`. `/api/library/attach` with `{work, path}`: a file the quilt lists kept as the work's PDF, or its TeX source. `DROP`, `?work=W` with a PDF's bytes as its body (`serve` reads them, within `LARGEST`): that PDF kept as the work's. Either PDF is refused (`not-pdf`, `too-large`) unless its first bytes say it is one and it is within `LARGEST`, and refused (`unplaces`) where it would replace the PDF the work's digest compiled, which its marks stand on, unless `replace` (`&replace=1` on `DROP`) is said; each answers the hash it replaced (`was`), which `/api/library/restore` with `{work, pdf}` puts back, or with `pdf` '' leaves it none. `/api/library/scan` starts that scan, 409 while one runs; `/api/library/copy` with `{work, pdf}` keeps a PDF it proposed as the work's, read again and checked by its hash, and `/api/library/aside` with the same sets one aside, and with `back` takes that back (`pdfs`). Works added by hand (`add`), whose rows are made without writing: `/api/library/read` with `{text}`, and `file` for a `.bib`'s or `from` for an entry corrected, answers the rows a text makes; `READ_PDF`, a PDF's bytes as its body as `DROP` takes them, the row it makes; `/api/library/lookup` with `{kind, values}` what arXiv or doi.org says of each identifier, asked only while the settings allow it; `/api/library/compare` with `{items}`, the rows not yet added, which of them the library holds and which are the same work as an earlier one; `/api/library/add` with `{items}` adds those chosen, and `/api/library/remove` with `{work}` takes one so added out, where the list says it is `removable`. A work's entry corrected (`correct`): `/api/library/details` with `{work, entry}`, and what was typed as `said`, `was` the entry as last answered and `over` one a look-up gave, answers the entry and its fields and writes nothing; `/api/library/correct` with `{work, entry}` writes it, or answers the `problem`, and `/api/library/uncorrect` with `{work}` puts back the one it had. A JSON body is read up to `TEXT`. `/api/library/confirm` with `{node, kind, lean}` and `/api/library/withdraw` with `{id}`: the person's confirmations (`confirm`). `/api/library/ask` with `{kind, work}`: a task for an agent (`tasks`); `/api/drop` drops one. A work an agent proposed (`proposals`), from Review: `/api/library/proposal/add` with `{id}`, and the `entry` the card showed with where it came `from`, adds it and records it `added`, then keeps the PDF it `gets`, answering the work's `id` and `key`, the PDF's hash (`pdf`, None for none) and, where that was not kept, why (`unkept`, `{error, message}`), which `/api/library/proposal/pdf` with `{id}` tries again; `/api/library/proposal/decide` with `{id, outcome}`, and the `work` for `same` or the `reason` for `declined`, records `same`, `declined` or `later`, and `reopened` takes a decision back, the work an Add made with it where nothing rests on it yet (`removed`). A refusal answers 404 or 409 with `{error, message}`.
"""

from __future__ import annotations

import json
from collections import Counter
from http import HTTPStatus
from pathlib import Path
from typing import Any

from loom import documents, person, records, texreport, texsource
from loom.library import add, bib, confirm, correct, digest, fetch, find, gather, node, pdfs, proposals, store, tasks
from loom.tex import Build

PREFIX = "/api/library"
#: The POST that gives a work a PDF dropped on it, its bytes as the body; and the largest it takes, in bytes.
DROP = f"{PREFIX}/drop"
#: The POST that reads a PDF for the row it would make, its bytes as the body; and the most any other body holds, in bytes.
READ_PDF = f"{PREFIX}/read-pdf"
TEXT = 2 * add.TEXT
LARGEST = pdfs.LARGEST
#: What a PDF is served with, so that one opened by itself runs nothing as the viewer.
SANDBOXED = {"Content-Security-Policy": "sandbox", "X-Content-Type-Options": "nosniff"}


def get(session: Any, path: str, query: dict[str, str]) -> tuple[HTTPStatus, bytes, str, dict[str, str]]:
    """A GET under `PREFIX`: the status, the body, its type and any headers."""
    quilt, lib = session.quilt, store.load(session.quilt)
    if path == PREFIX:
        made, rests = store.written(quilt), _rests(quilt, lib)
        unread = Counter(n.source for n in {n.id: n for _, _, _, n in rests if n.stub}.values())
        cited = _cited(rests)
        reasons = add.removal_reasons(quilt, lib, cited)
        works = [{**_summary(quilt, lib, w, made), "cited_unread": unread[w.id], "removable": not reasons[w.id], "removal_reason": reasons[w.id]} for w in lib.works()]  # fmt: skip
        asked = [{"id": t.id, "kind": t.kind, "work": t.record, "time": t.time, "state": s} for t, s in tasks.standing(quilt)]  # fmt: skip
        body: Any = {"works": works, "cited": cited, "fetch": person.read().settings["library"]["fetch"], "tasks": asked, "problems": lib.problems, "rekeyed": store.rekeyed(quilt, lib)}  # fmt: skip
    elif path == f"{PREFIX}/pdf":
        w = lib.nodes.get(query.get("id", ""))
        file = store.document(quilt, w.pdf, ".pdf") if w is not None and w.pdf else None
        if file is None or not file.is_file():
            return HTTPStatus.NOT_FOUND, b"no such PDF in the library", "text/plain", {}
        return HTTPStatus.OK, file.read_bytes(), "application/pdf", SANDBOXED
    elif path in (f"{PREFIX}/work", f"{PREFIX}/node"):
        n = lib.nodes.get(query.get("id", ""))
        if n is None or (path.endswith("work") and n.kind != node.REFERENCE):
            return HTTPStatus.NOT_FOUND, b'{"error": "no-such-node"}', "application/json", {}
        body = _work(quilt, lib, n) if path.endswith("work") else _node(quilt, lib, n)
    elif path == f"{PREFIX}/search":
        hits = find.search(lib, query.get("q", ""), work=query.get("work", ""), taxon=query.get("taxon", ""), proofs=query.get("proofs") == "1")  # fmt: skip
        body = {"hits": [{**_brief(lib, h.node), "where": h.where, "around": h.around} for h in hits]}
    elif path == f"{PREFIX}/scan":
        body = pdfs.job(quilt).state()
    elif path == f"{PREFIX}/rests":
        body = {"rests": _within(quilt, _rests(quilt, lib), lib)}
    else:
        return HTTPStatus.NOT_FOUND, b"", "text/plain", {}
    return HTTPStatus.OK, json.dumps(body).encode(), "application/json", {}


def post(session: Any, path: str, asked: dict[str, Any]) -> tuple[HTTPStatus, dict[str, Any]]:
    """A POST under `PREFIX`, as the person: the status and the answer."""
    quilt, by = session.quilt, records.PERSON
    try:
        if path == f"{PREFIX}/gather":
            if not (outs := documents.compiled(quilt)):
                raise records.Refused("no-document", "no document of this quilt has compiled, so none cites anything")
            return HTTPStatus.OK, {"written": gather.gather(quilt, outs)}
        if path == f"{PREFIX}/digest":
            work, scope = str(asked["work"]), str(asked.get("scope", "used"))
            cited = tuple(
                {n.id: None for _, _, _, n in _rests(quilt, store.load(quilt)) if n.stub and n.source == work}
            )
            if scope == "cited":  # the results the documents cite and has not read, and what their statements point at
                scope, chosen = "chosen", cited
            else:
                chosen = tuple(map(str, asked.get("nodes", ())))
            done = digest.digest(quilt, work, by=by, scope=scope, chosen=chosen)
            return HTTPStatus.OK, {"written": done.written, "waiting": done.waiting}
        if path == f"{PREFIX}/scan":
            started = pdfs.job(quilt).start(quilt)
            return HTTPStatus.ACCEPTED if started else HTTPStatus.CONFLICT, {**pdfs.job(quilt).state(), **({} if started else {"error": "scanning", "message": "a scan runs already"})}  # fmt: skip
        if path == f"{PREFIX}/copy":
            work = str(asked["work"])
            return HTTPStatus.OK, _give(quilt, work, _pdf(pdfs.copied(quilt, work, str(asked["pdf"]))), False)
        if path == f"{PREFIX}/aside":
            pdfs.set_aside(quilt, str(asked["work"]), str(asked["pdf"]), by=by, back=bool(asked.get("back")))
            return HTTPStatus.OK, {}
        if path == f"{PREFIX}/fetch":
            return HTTPStatus.OK, {"tex": fetch.fetch(quilt, str(asked["work"]), by=by)}
        if path == f"{PREFIX}/attach":
            rel = str(asked["path"])
            if rel not in {f["path"] for f in session.listing()}:
                raise records.Refused("no-such-file", f"{rel} is no file of the quilt")
            pdf = rel.lower().endswith(".pdf")
            if not pdf:
                return HTTPStatus.OK, {"hash": fetch.attach(quilt, str(asked["work"]), fetch.source(quilt / rel), ".tar", by=by)}  # fmt: skip
            return HTTPStatus.OK, _give(quilt, str(asked["work"]), _pdf((quilt / rel).read_bytes()), bool(asked.get("replace")))  # fmt: skip
        if path == f"{PREFIX}/restore":
            if not asked["pdf"]:  # it had none
                fetch.name(quilt, str(asked["work"]), "pdf", "", by=by)
                return HTTPStatus.OK, {"hash": ""}
            data = store.document(quilt, str(asked["pdf"]), ".pdf").read_bytes()
            return HTTPStatus.OK, _give(quilt, str(asked["work"]), _pdf(data), True)
        if path == DROP:
            return HTTPStatus.OK, _give(quilt, str(asked["work"]), _pdf(asked["data"]), bool(asked.get("replace")))
        if path == f"{PREFIX}/read":
            return HTTPStatus.OK, {"rows": add.read(quilt, str(asked["text"]), file=bool(asked.get("file")), origin=str(asked.get("from", "bibtex")))}  # fmt: skip
        if path == READ_PDF:
            return HTTPStatus.OK, {"rows": [add.read_pdf(quilt, _pdf(asked["data"]))]}
        if path == f"{PREFIX}/lookup":
            return HTTPStatus.OK, {"rows": add.look_up(quilt, str(asked["kind"]), list(map(str, asked["values"])))}
        if path == f"{PREFIX}/compare":
            return HTTPStatus.OK, {"rows": add.compare(quilt, [dict(i) for i in asked["items"]])}
        if path == f"{PREFIX}/add":
            return HTTPStatus.OK, {"rows": add.add(quilt, [dict(i) for i in asked["items"]], by=by)}
        if path in (f"{PREFIX}/details", f"{PREFIX}/correct"):
            work, entry, works = str(asked["work"]), str(asked["entry"]), _cited(_rests(quilt, store.load(quilt)))
            if path.endswith("correct"):
                return HTTPStatus.OK, correct.correct(quilt, work, entry, cited=works, by=by)
            said = {str(k): str(v) for k, v in dict(asked.get("said", {})).items()}
            return HTTPStatus.OK, correct.read(quilt, work, entry, cited=works, was=str(asked.get("was", "")), said=said, over=str(asked.get("over", "")))  # fmt: skip
        if path == f"{PREFIX}/uncorrect":
            correct.undo(quilt, str(asked["work"]), by=by)
            return HTTPStatus.OK, {}
        if path == f"{PREFIX}/remove":
            add.remove(quilt, str(asked["work"]), _cited(_rests(quilt, store.load(quilt))), by=by)
            return HTTPStatus.OK, {}
        if path == f"{PREFIX}/confirm":
            made = confirm.confirm(quilt, str(asked["node"]), str(asked["kind"]), by=by, decls=tuple(map(str, asked.get("lean", ()))))  # fmt: skip
            return HTTPStatus.CREATED, {"id": made.id}
        if path == f"{PREFIX}/withdraw":
            confirm.withdraw(quilt, str(asked["id"]), by=by)
            return HTTPStatus.OK, {}
        if path == f"{PREFIX}/proposal/add":
            added = proposals.accept(quilt, str(asked["id"]), by=by, entry=str(asked.get("entry") or ""), origin=str(asked.get("from") or ""))  # fmt: skip
            if proposals.gets(proposals.read(quilt)[str(asked["id"])]) in ("off", "none"):
                return HTTPStatus.OK, {**added, "pdf": None}
            try:
                return HTTPStatus.OK, {**added, "pdf": proposals.keep_pdf(quilt, str(asked["id"]), by=by)}
            except records.Refused as no:
                return HTTPStatus.OK, {**added, "pdf": None, "unkept": {"error": no.code, "message": str(no)}}
        if path == f"{PREFIX}/proposal/pdf":
            return HTTPStatus.OK, {"pdf": proposals.keep_pdf(quilt, str(asked["id"]), by=by)}
        if path == f"{PREFIX}/proposal/decide":
            pid, outcome = str(asked["id"]), str(asked["outcome"])
            if outcome == "reopened":
                return HTTPStatus.OK, {"removed": proposals.take_back(quilt, pid, _cited(_rests(quilt, store.load(quilt))), by=by)}  # fmt: skip
            if outcome == "added":
                raise records.Refused("bad-outcome", "a work is added by /api/library/proposal/add")
            proposals.decide(quilt, pid, outcome, by=by, work=str(asked.get("work", "")), reason=str(asked.get("reason", "")))  # fmt: skip
            return HTTPStatus.OK, {}
        if path == f"{PREFIX}/ask":
            return HTTPStatus.CREATED, {"id": tasks.ask(quilt, str(asked["kind"]), str(asked["work"]), by=by)}
        return HTTPStatus.NOT_FOUND, {"error": "no-such-path", "message": f"loom serves no {path}"}
    except records.Refused as no:
        missing = no.code.startswith("no-such")
        return HTTPStatus.NOT_FOUND if missing else HTTPStatus.CONFLICT, {"error": no.code, "message": str(no)}
    except ValueError as no:
        return HTTPStatus.CONFLICT, {"error": "unreadable", "message": str(no)}
    except (KeyError, TypeError, OSError):
        return HTTPStatus.BAD_REQUEST, {"error": "bad-request", "message": "the request lacks a field or holds one of the wrong kind"}  # fmt: skip


def _give(quilt: Path, work: str, data: bytes, replace: bool) -> dict[str, Any]:
    """Keep `data` as work `work`'s PDF, unless the one it replaces is the PDF its digest compiled, which its marks stand on, and `replace` is not said (`unplaces`); the new hash, and the one it replaced (`was`), which `restore` puts back."""
    lib = store.load(quilt)
    ref = lib.nodes.get(work)
    if ref is not None and not replace and ref.pdf and digest.placed(lib, ref)[1]:
        raise records.Refused("unplaces", "its digest marks stand only on the PDF its source compiled")
    was = ref.pdf if ref is not None else ""
    return {"hash": fetch.attach(quilt, work, data, ".pdf", by=records.PERSON), "was": was or None}


def _pdf(data: bytes) -> bytes:
    """`data`, where its first bytes say it is a PDF and it is within `LARGEST`; refused otherwise."""
    if len(data) > LARGEST:
        raise records.Refused("too-large", f"a work's PDF is at most {LARGEST >> 20} MB")
    if not data.startswith(b"%PDF-"):
        raise records.Refused("not-pdf", "this file is no PDF")
    return data


def _cited(rests: list[tuple[str, str, int, node.Node]]) -> list[str]:
    """The works `_rests` found cited, or a result of which it did."""
    return sorted({n.id if n.kind == node.REFERENCE else n.source for _, _, _, n in rests})


def _rests(quilt: Path, lib: store.Library) -> list[tuple[str, str, int, node.Node]]:
    """What the documents' last good compiles cite in the library (`find.rests`), each with its document."""
    found = []
    for d, out in documents.compiled(quilt).items():
        report = texreport.read(out / f"{Path(d).stem}.loom")
        found += [(d, f, line, n) for f, line, n in find.rests(quilt, report, lib)]
    return found


def _within(quilt: Path, rests: list[tuple[str, str, int, node.Node]], lib: store.Library) -> list[dict[str, Any]]:
    """Each citation `_rests` found, with the result of its document it stands in, or whose proof it stands in (`within`: its head and `proof`); None in prose."""
    out, current = [], {}
    for d in dict.fromkeys(d for d, *_ in rests):
        build = Build(quilt, d)
        current[d] = texsource.read(quilt / d, texreport.read(build.report), build.sources)
    for d, f, line, n in rests:
        within = None
        for r in current[d]:
            if texreport.same_file(f, r.file) and r.begin <= line <= r.end:
                within = _head(r, False)
            for p in r.proofs:
                if texreport.same_file(f, p.file) and p.begin <= line <= p.end:
                    within = _head(r, True)
        out.append({**_brief(lib, n), "document": d, "file": f, "line": line, "within": within})
    return out


def _head(r: texsource.Result, proof: bool) -> dict[str, Any]:
    """A result of the document as its head prints it, its note apart, for the viewer to set as it sets a title."""
    printed = r.report.printed if r.report and r.report.printed else r.env
    return {"result": printed, "note": r.report.note if r.report else "", "proof": proof}


def _brief(lib: store.Library, n: node.Node) -> dict[str, Any]:
    return {"id": n.id, "head": find.head(n, lib), "stub": n.stub, "work": n.source, "number": n.number}


def _summary(quilt: Path, lib: store.Library, w: node.Node, made: dict[str, tuple[str, str]] | None = None) -> dict[str, Any]:  # fmt: skip
    """A work as the list of works shows it: an entry naming no title is titled by its note, as a paper's own bibliography prints it, and one a digest made from such a bibliography says so (`cited_by_work`), apart from those of the person's documents; `whole` once the work has been digested whole."""
    e = (bib.read(w.body) or [bib.Entry("misc", store.entry_key(w.body))])[0]
    mine = [n for n in lib.of(w.id)]
    digests = [x for x in store.events(quilt) if x.get("event") == "digested" and x.get("work") == w.id]
    how = (made if made is not None else store.written(quilt)).get(w.id, ("", ""))[1]
    return {
        "id": w.id,
        "key": e.key,
        "cited_by_work": how == "extracted",
        "title": e.fields.get("title") or e.fields.get("note", ""),
        "authors": e.fields.get("author") or e.fields.get("editor", ""),
        "year": bib.year(e),
        "arxiv": bib.arxiv(e),
        "entry": w.body,
        "pdf": w.pdf or None,
        "tex": bool(w.tex),
        "results": sum(n.kind == node.STATEMENT for n in mine),
        "stubs": sum(n.stub for n in mine),
        "proofs": sum(n.kind == node.PROOF for n in mine),
        "digested": str(digests[-1].get("time")) if digests else None,
        "whole": any(x.get("scope") == "all" for x in digests),
    }


def _work(quilt: Path, lib: store.Library, w: node.Node) -> dict[str, Any]:
    """A work with its entry and its results, each with how the person's confirmations stand on it and where TeX set it on the kept PDF, where that is known (`digest.placed`)."""
    rows = []
    block, at = digest.placed(lib, w)
    for n in find.order(lib, w.id):
        said = confirm.standing(quilt, lib, n.id) if not n.stub else {}
        row = {
            **_brief(lib, n),
            **{k: getattr(n, k) for k in ("taxon", "number", "title", "label", "pages")},
            "proofs": [p.id for p in find.neighbours(lib, n)["proofs"]],
            **{kind: s.state for kind, s in said.items()},
        }
        if (r := at.get(n.id)) and r.start:
            row |= {"start": vars(r.start), "stop": vars(r.stop) if r.stop else None}
        rows.append(row)
    last = [x for x in store.events(quilt) if x.get("event") == "digested" and x.get("work") == w.id]
    shape = dict(zip(("paper", "left", "width", "top", "height"), block, strict=False)) if len(block) >= 5 else None
    return {**_summary(quilt, lib, w), "nodes": rows, "block": shape, "waiting": last[-1].get("waiting", {}) if last else {}}  # fmt: skip


def _node(quilt: Path, lib: store.Library, n: node.Node) -> dict[str, Any]:
    """A node with everything the Library's page of it shows."""
    wrote = store.written(quilt).get(n.id)
    macros = lib.nodes.get(n.source.removesuffix("-ref") + "-macros") if n.source else None
    said = confirm.standing(quilt, lib, n.id) if n.kind in (node.STATEMENT, node.PROOF) and not n.stub else {}
    return {
        **_brief(lib, n),
        "kind": n.kind,
        "header": n.header(),
        "body": n.body,
        "hash": lib.hashes[n.id],
        "file": (store.NODES / f"{n.id}{node.SUFFIX}").as_posix(),
        "made": (wrote[1] if wrote[0] == lib.hashes[n.id] else "edited") if wrote else "another hand",
        "neighbours": {k: [_brief(lib, x) for x in v] for k, v in find.neighbours(lib, n).items()},
        "confirmations": {
            k: {
                "state": s.state,
                "id": s.confirmation.id if s.confirmation else None,
                "changed": list(s.changed),
                "time": s.confirmation.time if s.confirmation else None,
                "lean": list(s.confirmation.lean) if s.confirmation else [],
            }
            for k, s in said.items()
        },  # fmt: skip
        "macros": {"id": macros.id, "body": macros.body} if macros else None,
    }
