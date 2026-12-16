"""A work's entry corrected by the person, as a form shows it: its title, authors, year, arXiv number, DOI and key beside the whole BibTeX, the two one thing (`read`); then written at once, `how` `corrected`, in the place of the one the work had (`correct`), which `undo` puts back.

The work keeps its id, documents and results. What the person does not change stays as the entry writes it, braces and commands included. The key of a work no document cites and no bibliography gave is the person's, and follows the corrected author, title and year while it is the one loom made of them (`add.key_for`); any other work's stays. A reference so written is no longer loom's own, so a compile leaves it as the person has it (`gather`), but for one added by hand that a bibliography comes to name.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import replace
from itertools import accumulate
from pathlib import Path
from typing import Any

from loom import door, records
from loom.library import add, bib, lookup, node, store

#: What an entry states its arXiv number in, the first two as loom writes one.
NUMBER = ("eprint", "archiveprefix", "eprinttype", "primaryclass", "arxiv")


def read(quilt: Path, work: str, entry: str, *, cited: Iterable[str], was: str = "", said: dict[str, str] | None = None, over: str = "") -> dict[str, Any]:  # fmt: skip
    """A work's entry as its form has it, with what was typed in its fields set in it; nothing is written.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    work : str
        The reference's id.
    entry : str
        The BibTeX as the form has it.
    cited : iterable of str
        The works the quilt's documents cite.
    was : str, default ''
        The entry as last read here, whose key, where loom made it, follows what has changed since; '' for none.
    said : dict of str to str, optional
        The fields typed in, by name: `title`, `people` with one name a line, `year`, `arxiv`, `doi` and `key`, '' taking one out, and an empty `key` asking loom for one.
    over : str, default ''
        An entry a service gave, whose fields are set first.

    Returns
    -------
    dict
        The `entry` as it now is; its `fields`, and whether its people are its `author` or its `editor` (`who`); why its key stays (`fixed`: `cited`, `bib` where a bibliography gave it, `paper` where a digested work's did; '' where it is the person's to change); and the work the library holds that it is (`held`, as `add` says one), never `work` itself. Whether a key written for one that stays was passed over (`kept`), and the names typed that are no such thing or whose braces do not pair (`unset`), which the entry is without. The `problem` that keeps it from being saved, if any: the first of those names; `no-title`; `taken`, its key another work's, named `by`; or `entry`, alone, where the text is not one entry loom reads.
    """
    held, said = add.Shelf(quilt, without=work), said or {}
    ref = held.lib.nodes.get(work)
    if ref is None or ref.kind != node.REFERENCE:
        raise records.Refused("no-such-work", f"the library holds no work {work}")
    e, first, before = _one(entry), _one(ref.body), _one(was)
    if e is None:
        return {"problem": "entry"}
    key, unset = e.key, list[str]()
    if (found := _one(over)) is not None:
        kind = e.type if found.type == "misc" else found.type
        e = _set(re.sub(r"^\s*@\s*\w+", f"@{kind}", e.text), {k: v for k, v in found.fields.items() if v}) or e
    for name, value in said.items():
        if name == "key":
            continue
        fields = _typed(e, name, value)
        if fields is None or (done := _set(e.text, fields) if fields else e) is None:
            unset.append(name)
        else:
            e = done
    fixed, typed = _fixed(quilt, work, cited), said.get("key", key).strip()
    if fixed:
        key = store.entry_key(ref.body)
    elif typed and not re.fullmatch(r"[^\s{}(),=\"#%'~\\]+", typed):
        unset.append("key")
    elif "key" in said:
        key = typed
    elif before and key == before.key and _made(before) and add.key_for(before) != add.key_for(e):
        key = ""
    if not key or key == add.UNNAMED:
        key = bib.free(add.key_for(e), set(held.keys))
    e = _one(bib.rekey(e.text, key))
    assert e is not None
    same, other = held.same(e, key=False), held.keys.get(key.casefold())
    out = {"entry": e.text, "fields": _fields(e), "who": _who(e), "fixed": fixed, "kept": bool(fixed) and typed != key, "unset": unset, "held": add._held(*same) if same and same[0].id not in held.copies else None}  # fmt: skip
    if unset:
        return {**out, "problem": unset[0]}
    had = first is not None and first.fields.get("title", "").strip()
    if not any(e.fields.get(k, "").strip() for k in (("title",) if had else ("title", "booktitle", "note"))):
        return {**out, "problem": "no-title"}
    return {**out, "problem": "taken", "by": add._held(other, "key")} if other and not fixed else out


def correct(quilt: Path, work: str, entry: str, *, cited: Iterable[str], by: str) -> dict[str, Any]:
    """Write a work's entry as the person corrected it; what `read` says of it, nothing written where that is a `problem` or the entry is the one it has."""
    with door.lock(quilt):
        now = read(quilt, work, entry, cited=cited)
        lib = store.load(quilt)
        ref = lib.nodes[work]
        if "problem" in now or now["entry"] == ref.body:
            return now
        made = store.written(quilt).get(work, ("", ""))
        how = made[1] if made[0] == lib.hashes[work] else "corrected"
        new = replace(ref, body=now["entry"])
        if node.problems(new, {**lib.nodes, work: new}):
            return {"problem": "entry"}
        store.write(quilt, [new], how="corrected", by=by, before={work: {"entry": ref.body, "how": how}})
        return now


def undo(quilt: Path, work: str, *, by: str) -> None:
    """Put back the entry a work had before it was last corrected, loom's own again where it was; refused (`changed`) where the work was written since."""
    with door.lock(quilt):
        lib = store.load(quilt)
        last = next((e for e in reversed(store.events(quilt)) if work in e.get("nodes", {})), {})
        before = last.get("before", {}).get(work)
        if before is None or last["nodes"][work] != lib.hashes.get(work):
            raise records.Refused("changed", "the work was written again since")
        store.write(quilt, [replace(lib.nodes[work], body=before["entry"])], how=before["how"], by=by)


def _one(text: str) -> bib.Entry | None:
    """The one entry a text holds, as a node's body may; None for anything else."""
    got = [e for _, e in bib.pieces(add.clean(text))] if text and len(text) <= add.ENTRY else []
    return got[0] if len(got) == 1 else None


def _set(text: str, fields: dict[str, str]) -> bib.Entry | None:
    """An entry with `fields` set in it (`bib.put`); None where one's braces do not pair, so that it would not read so."""
    for value in fields.values():
        depth = list(accumulate((c == "{") - (c == "}") for c in value))
        if depth and (min(depth) < 0 or depth[-1]):
            return None
    return _one(bib.put(text, fields))


def _typed(e: bib.Entry, name: str, value: str) -> dict[str, str] | None:
    """The entry's fields that what was typed in the form's `name` sets; none where it says what the entry does, however that is spaced, and None where it is no such thing."""
    value = re.sub(
        r"\s+", " ", re.sub(r"(?:\s+and)?\s*\n\s*(?:and\s+)?", " and ", value.strip()) if name == "people" else value
    ).strip()
    now = _fields(e)
    if value == " ".join(now[name].replace("\n", " and ").split() if name == "people" else now[name].split()):
        return {}
    if name in ("arxiv", "doi") and value:
        kind, number = lookup.recognise(value) or ("", "")
        if name == "doi" and kind == "arxiv" and bib.MINTED in value.lower():
            return {"doi": f"10.48550/arXiv.{number}"}
        if kind != name:
            return None
        if kind == "doi":
            return {"doi": number}
        of = "eprinttype" if "eprinttype" in e.fields else "archiveprefix"
        return {"eprint": number, of: "arXiv", "primaryclass": ""}
    if name == "arxiv":
        return dict.fromkeys(NUMBER, "")
    if name == "year":
        return {"date" if "date" in e.fields and "year" not in e.fields else "year": value}
    if name in ("title", "people"):
        value = re.sub(r"(?<!\\)([&%#])", r"\\\1", value)
    return {_who(e) if name == "people" else name: value}


def _fields(e: bib.Entry) -> dict[str, str]:
    """The fields the form shows of an entry, each as the entry writes it on one line, its people one a line."""
    people = re.sub(r"\s+and\s+(?![^{}]*\})", "\n", re.sub(r"\s+", " ", e.fields.get(_who(e), "")))
    said = {"title": e.fields.get("title", ""), "year": bib.year(e), "arxiv": bib.arxiv(e), "doi": e.fields.get("doi", ""), "key": e.key}  # fmt: skip
    return {"people": people.strip(), **{k: " ".join(v.split()) for k, v in said.items()}}


def _who(e: bib.Entry) -> str:
    return "editor" if not e.fields.get("author", "").strip() and e.fields.get("editor", "").strip() else "author"


def _made(e: bib.Entry) -> bool:
    """Whether an entry's key is the one loom makes of it, with any suffix that told it from another's."""
    return bool(re.fullmatch(re.escape(add.key_for(e)) + r"[a-z]?\d*", e.key))


def _fixed(quilt: Path, work: str, cited: Iterable[str]) -> str:
    if work in store.added(quilt):
        return "cited" if work in set(cited) else ""
    gathered = any(e.get("how") == "gathered" and work in e.get("nodes", {}) for e in store.events(quilt))
    return "bib" if gathered else "paper"
