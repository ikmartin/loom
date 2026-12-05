"""The variants a comment or a suggestion may carry, kept in the quilt's `quilt.toml` as a table each under `[variants]`, by an id a rename keeps: a name, the kind it marks, a look (a colour; highlight, underline or strike; a line's thickness) and a line telling agents when to use it.

A variant only tells marks apart, so nothing else depends on one: an annotation names one by its id, and one whose variant is gone is drawn in its kind's plain look. A quilt whose file names none has `DEFAULTS`. The person alone changes them, in Settings, which writes them line by line (`save`) so the rest of the file survives; agents name one with `--variant`, and the orientation lists them with their lines.
"""

from __future__ import annotations

import copy
import json
import os
import re
import tomllib
from pathlib import Path
from typing import Any

from loom import person

#: The kinds a variant marks, and the colours, styles and thicknesses of its look, as the viewer draws them (`looks.ts`).
KINDS = ("comment", "suggestion")
COLOURS = ("yellow", "orange", "red", "pink", "purple", "blue", "green", "grey")
STYLES = ("highlight", "underline", "strike")
THICKNESSES = (1, 2, 3, 4)
#: A variant's fields, in the order loom writes them.
FIELDS = ("name", "kind", "colour", "style", "thickness", "when")
#: A kind's look where its variant leaves one out, and of an annotation that carries none.
PLAIN: dict[str, dict[str, Any]] = {
    "comment": {"colour": "yellow", "style": "highlight", "thickness": 2},
    "suggestion": {"colour": "orange", "style": "underline", "thickness": 2},
}
#: The variants of a quilt whose file names none, by id: Comment and Revision for comments, and one for suggestions.
DEFAULTS: dict[str, dict[str, Any]] = {
    "comment": {
        "name": "Comment",
        "kind": "comment",
        **PLAIN["comment"],
        "when": "A remark, a question or a finding.",
    },
    "revision": {
        "name": "Revision",
        "kind": "comment",
        "colour": "purple",
        "style": "underline",
        "thickness": 2,
        "when": "Words to rewrite, where you do not give the new text.",
    },
    "suggestion": {
        "name": "Suggestion",
        "kind": "suggestion",
        **PLAIN["suggestion"],
        "when": "Exact old text and its new text.",
    },
}
_LINE = re.compile(r"[^\x00-\x1f\x7f]*")


def read(held: Any) -> tuple[dict[str, dict[str, Any]], list[tuple[str, str]]]:
    """The variants `held`, a parsed `[variants]` table, gives, by id in its order, and what of it loom passed over.

    Parameters
    ----------
    held : Any
        What `quilt.toml` holds under `variants`; None where it holds nothing.

    Returns
    -------
    tuple of dict and list
        Each variant's `FIELDS`, those it leaves out filled from its kind's `PLAIN` look and an empty line; `DEFAULTS` where `held` is None. Then each problem, `("variants", said)`: a variant loom cannot use is left out, a key it does not know passed over.
    """
    if held is None:
        return copy.deepcopy(DEFAULTS), []
    if not isinstance(held, dict):
        return copy.deepcopy(DEFAULTS), [("variants", "variants is not a table; ignored")]
    out: dict[str, dict[str, Any]] = {}
    problems: list[tuple[str, str]] = []
    for vid, given in held.items():
        if not isinstance(given, dict):
            problems.append(("variants", f"variants.{vid} is not a table; ignored"))
            continue
        kind = str(given.get("kind"))
        fields = {**PLAIN.get(kind, {}), "when": "", **{k: v for k, v in given.items() if k in FIELDS}}
        why = why_not(vid, fields, {f["name"].casefold() for f in out.values()})
        if why:
            problems.append(("variants", f"variants.{vid} {why}; ignored"))
            continue
        out[vid] = {k: fields[k] for k in FIELDS}
        problems += [("variants", f"variants.{vid}.{k} is no field of a variant's; ignored") for k in given if k not in FIELDS]  # fmt: skip
    return out, problems


def why_not(vid: str, fields: dict[str, Any], names: set[str]) -> str | None:
    """Why `fields` cannot be variant `vid`, beside the variants named `names` (case folded), said after its name; None where it can."""
    name, when, thickness = fields.get("name"), fields.get("when"), fields.get("thickness")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", vid):
        return "is named by letters, digits, - and _"
    if not isinstance(name, str) or not name.strip():
        return "needs a name"
    if len(name) > 40 or not _LINE.fullmatch(name):
        return "has a name of one line, at most 40 characters"
    if name.casefold() in names:
        return "has the name of another variant"
    for key, values in (("kind", KINDS), ("colour", COLOURS), ("style", STYLES)):
        if fields.get(key) not in values:
            return f"has a {key} of {', '.join(values[:-1])} or {values[-1]}"
    if type(thickness) is not int or thickness not in THICKNESSES:
        return f"has a thickness from {THICKNESSES[0]} to {THICKNESSES[-1]}"
    if not isinstance(when, str) or len(when) > 300 or not _LINE.fullmatch(when):
        return "has a line for agents of one line, at most 300 characters"
    return None


def named(variants: dict[str, dict[str, Any]], kind: str, name: str) -> str | None:
    """The id of the variant of `kind` that `name` names, by its name or its id, whatever their case; None for none."""
    want = name.strip().casefold()
    return next((k for k, v in variants.items() if v["kind"] == kind and want in (k.casefold(), v["name"].casefold())), None)  # fmt: skip


def save(file: Path, given: Any, said: str) -> None:
    """Write `given` as the variants of the TOML file `file`, each changed field on its own line, every other line as it was.

    Parameters
    ----------
    file : Path
        The quilt's `quilt.toml`, which need not exist; one that is a link is written where it leads.
    given : Any
        A list of variants as Settings sends them, each its `FIELDS` and, where it has one, the `id` it is kept by, which one taken out keeps when it is given back; one without an id is given one made from its name. A variant the file holds that `given` lacks is taken out, with its table.
    said : str
        The file as the person reads it, in what a refusal says.

    Raises
    ------
    person.Refused
        A variant that cannot be (`why_not`), a file that does not read, or one laid out so the edit would misread it; nothing is written.
    """
    if not isinstance(given, list) or not all(isinstance(v, dict) for v in given):
        raise person.Refused("variants is a list of variants")
    p = Path(os.path.realpath(file))
    try:
        original = p.read_text(encoding="utf-8") if p.exists() else ""
        data = tomllib.loads(original)
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as unread:
        raise person.Refused(f"{said} does not read ({unread}); fix it, and Settings can change it again") from None
    raw = data.get("variants")
    base: dict[str, Any] = raw if isinstance(raw, dict) else {}
    now, _ = read(raw)
    after: dict[str, dict[str, Any]] = {}
    for v in given:
        fields = {k: v[k].strip() if isinstance(v.get(k), str) and k in ("name", "when") else v.get(k) for k in FIELDS}
        kept = v.get("id") if isinstance(v.get("id"), str) else ""
        back = kept not in base and re.fullmatch(r"[A-Za-z0-9_-]+", kept)  # one taken out and given back keeps its id
        vid = kept if (kept in now or back) and kept not in after else _made(str(fields["name"]), {*now, *base, *after})
        name = str(fields["name"]).casefold()
        twin = next((f["name"] for f in after.values() if f["name"].casefold() == name), None)
        if twin is not None:
            raise person.Refused(f"Another variant is called {twin} already; give this one another name")
        why = why_not(vid, fields, set())
        if why:
            raise person.Refused(f"{fields['name'] or 'A new variant'} {why}")
        after[vid] = fields
    text = original
    for vid in base:
        if vid not in after:
            text = _cut(text, vid)
    order = list(after)
    for i, (vid, fields) in enumerate(after.items()):
        held: dict[str, Any] = base[vid] if isinstance(base.get(vid), dict) else {}
        later = next((v for v in order[i + 1 :] if v in base and _head(text, v)), None)
        if not held and later is not None:  # a new table goes where the list has it, before the next one the file holds
            at = _head(text, later)
            assert at is not None
            table = f"[variants.{vid}]\n" + "".join(
                f"{k} = {json.dumps(fields[k], ensure_ascii=False)}\n" for k in FIELDS
            )
            text = f"{text[: at.start()]}{table}\n{text[at.start() :]}"
            continue
        for k in FIELDS:
            if k not in held or held[k] != fields[k]:
                text = person.edit(text, f"variants.{vid}", k, fields[k])
    if not after and not re.search(r"(?m)^[ \t]*\[[ \t]*variants[ \t]*\]", text):
        text = (text.rstrip() + "\n\n" if text.strip() else "") + "[variants]\n"
    kept = {vid: {**(base[vid] if isinstance(base.get(vid), dict) else {}), **f} for vid, f in after.items()}
    try:
        same = tomllib.loads(text) == {**{k: v for k, v in data.items() if k != "variants"}, "variants": kept}
    except tomllib.TOMLDecodeError:
        same = False
    if not same:
        raise person.Refused(f"{said} is laid out so loom cannot change its variants line by line; change them there")
    person.put(p, original, text)


def _made(name: str, taken: set[str]) -> str:
    """An id for a new variant named `name`: its words in lower case joined by dashes, numbered past those `taken`."""
    base = re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")[:24].strip("-") or "variant"
    made, n = base, 2
    while made in taken:
        made, n = f"{base}-{n}", n + 1
    return made


def _head(text: str, vid: str) -> re.Match[str] | None:
    """Where variant `vid`'s table head stands in `text`, its line whole; None where it has none."""
    return re.search(rf"(?m)^[ \t]*\[[ \t]*variants\.{re.escape(vid)}[ \t]*\][ \t]*(?:#.*)?(?:\n|$)", text)


def _cut(text: str, vid: str) -> str:
    """`text` without variant `vid`'s table, from its head to the next table's, less the comment lines just above that one, which are its."""
    head = _head(text, vid)
    if head is None:
        return text
    after = re.compile(r"(?m)^[ \t]*\[").search(text, head.end())
    end = after.start() if after else len(text)
    above = re.search(r"\n\n((?:[ \t]*#[^\n]*\n)+)$", text[head.start() : end]) if after else None
    return text[: head.start()] + text[end - (len(above[1]) if above else 0) :]
