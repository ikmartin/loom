"""One node's file (`docs/specs/nodes.md` §1–5, §11): a line `+++`, a TOML header, a line `+++`, and the body, LaTeX to the end of the file; its id's grammar, and the pointers its body makes.

Loom writes one form of header (`dump`), so a file it wrote reads and writes back byte for byte; a header in another valid TOML form is read as it is. Reading takes checks 1 to 5 (`Unreadable`); `problems` adds the checks that need the rest of the library.
"""

from __future__ import annotations

import hashlib
import re
import tomllib
from dataclasses import dataclass, field
from typing import Any

#: The format's number; a file of any other is refused.
SCHEMA = 1
#: A node file's name is its id and this: a suffix Claude Code's Read takes as text.
SUFFIX = ".tex"
FENCE = "+++"
STATEMENT, PROOF, REFERENCE, MACROS = "statement", "proof", "reference", "macros"
_STEM = r"[A-Za-z0-9]+-[0-9A-Z]{4}"
_ID = re.compile(rf"(?P<stem>{_STEM})(?:-(?P<suffix>ref|macros|proof[0-9A-Z]{{2}}))?")
_ANCHOR = re.compile(rf"(?P<owner>{_STEM}(?:-proof[0-9A-Z]{{2}})?)-(?:eq|it)[0-9A-Z]{{2}}")
#: Each header key in the order loom writes it, with its type and the kinds of node it is allowed on.
KEYS: dict[str, tuple[type, tuple[str, ...]]] = {
    "number": (str, (STATEMENT,)),
    "title": (str, (STATEMENT,)),
    "source": (str, (STATEMENT, PROOF)),
    "label": (str, (STATEMENT,)),
    "pages": (str, (STATEMENT, PROOF)),
    "found": (str, (STATEMENT,)),
    "anchors": (dict, (STATEMENT, PROOF)),
    "awaiting": (list, (STATEMENT, PROOF)),
    "uses": (list, (STATEMENT, PROOF)),
    "mentions": (list, (STATEMENT, PROOF)),
    "pdf": (str, (REFERENCE,)),
    "tex": (str, (REFERENCE,)),
}
#: The taxon of each kind but a statement's, whose taxa are an open set of words.
TAXA = {REFERENCE: "reference", MACROS: "macros", PROOF: "proof"}
TAXON = re.compile(r"[a-z]+(-[a-z]+)*")
#: The referencing commands whose argument is one id or anchor, a list of them, or two (§4 rule 1).
SINGLE = {
    "ref",
    "eqref",
    "autoref",
    "pageref",
    "vref",
    "Vref",
    "vpageref",
    "fullref",
    "nameref",
    "Nameref",
    "autopageref",
}
LISTS = {"cref", "Cref", "cpageref", "Cpageref", "labelcref", "labelcpageref", "namecref", "nameCref", "lcnamecref"}
LISTS |= {c + "s" for c in ("namecref", "nameCref", "lcnamecref")}
RANGES = {"crefrange", "Crefrange", "cpagerefrange", "Cpagerefrange", "vrefrange", "vpagerefrange"}
#: A pointer in a body: a command named as a reference or a citation, or `\\label`, its options and up to two arguments.
_POINTER = re.compile(
    r"\\(?P<cmd>[A-Za-z]*(?:ref|refs|refrange|Ref)|[A-Za-z]*[cC]ite[A-Za-z]*|label)(?![A-Za-z@])\*?"
    r"(?P<opts>(?:\s*\[(?:[^\[\]{}]|\{[^{}]*\})*\])*)(?:\s*\{(?P<a>[^{}]*)\})?(?:\s*\{(?P<b>[^{}]*)\})?"
)
_COMMENT = re.compile(r"\\.|%[^\n]*", re.S)


class Unreadable(Exception):
    """A file that fails a check reading it takes (§11, 1 to 5); the message says which."""


def kind(text: str) -> str | None:
    """The kind of node `text` names by its suffix (§5); None where it is no id."""
    m = _ID.fullmatch(text)
    if m is None:
        return None
    suffix = m["suffix"] or ""
    return {"": STATEMENT, "ref": REFERENCE, "macros": MACROS}.get(suffix, PROOF)


def parent(text: str) -> str | None:
    """A proof's statement or a macros node's reference, read from the id; None for the others."""
    m, k = _ID.fullmatch(text), kind(text)
    return None if m is None else m["stem"] if k == PROOF else m["stem"] + "-ref" if k == MACROS else None


def owner(anchor: str) -> str | None:
    """The node an anchor (`owner-eqNN`, `owner-itNN`) is a place inside; None where `anchor` is none."""
    m = _ANCHOR.fullmatch(anchor)
    return m["owner"] if m else None


@dataclass(frozen=True)
class Node:
    """A node as its file says it: the header's keys, absent ones empty, and the body exactly."""

    id: str
    taxon: str
    body: str = ""
    number: str = ""
    title: str = ""
    source: str = ""
    label: str = ""
    pages: str = ""
    found: str = ""
    anchors: dict[str, str] = field(default_factory=dict)
    awaiting: tuple[str, ...] = ()
    uses: tuple[str, ...] = ()
    mentions: tuple[str, ...] = ()
    pdf: str = ""
    tex: str = ""

    @property
    def kind(self) -> str:
        """Statement, proof, reference or macros, by the id's suffix."""
        return kind(self.id) or STATEMENT

    @property
    def stub(self) -> bool:
        """Whether it is a statement whose text has not been read: its body is empty."""
        return self.kind == STATEMENT and not self.body.strip()

    def header(self) -> dict[str, Any]:
        """The header's keys as the file states them, in loom's order, those with nothing to say left out."""
        out: dict[str, Any] = {"schema": SCHEMA, "id": self.id, "taxon": self.taxon}
        for key in KEYS:
            value = getattr(self, key)
            if value:
                out[key] = dict(sorted(value.items())) if isinstance(value, dict) else value
        return out


def parse(data: bytes, name: str) -> Node:
    """The node file `name` holds.

    Parameters
    ----------
    data : bytes
        The file's bytes.
    name : str
        Its name, `<id>.tex`, which its `id` must be.

    Returns
    -------
    Node
        Every key of the header, and the body exactly.

    Raises
    ------
    Unreadable
        Where its fences, its encoding, its TOML, its schema, its id, its taxon or a key's place or type fail §11's checks 1 to 5.
    """
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise Unreadable(f"{name} is not UTF-8 text") from None
    first, _, rest = text.partition("\n")
    m = re.search(r"^\+\+\+\n", rest, re.M)
    if first != FENCE or m is None or "\r" in text or "\x00" in text:
        raise Unreadable(f"{name} is not a line +++, a header, a line +++ and a body, with line feeds alone")
    try:
        header = tomllib.loads(rest[: m.start()])
    except tomllib.TOMLDecodeError as why:
        raise Unreadable(f"{name}'s header is not TOML: {why}") from None
    node_id, taxon = header.pop("id", None), header.pop("taxon", None)
    k = kind(node_id) if isinstance(node_id, str) else None
    if header.pop("schema", None) != SCHEMA:
        raise Unreadable(f"{name} is not schema {SCHEMA}, the one this loom reads")
    if k is None or name != node_id + SUFFIX:
        raise Unreadable(f"{name}'s id is not its file's name, or no node's id")
    if not isinstance(taxon, str) or (taxon != TAXA[k] if k in TAXA else not TAXON.fullmatch(taxon) or taxon in TAXA.values()):  # fmt: skip
        raise Unreadable(f"{name}'s taxon {taxon!r} does not agree with its id")
    for key, value in header.items():
        typ, kinds = KEYS.get(key, (type(None), ()))
        typed = isinstance(value, typ) and all(isinstance(v, str) for v in (value.values() if isinstance(value, dict) else value if isinstance(value, list) else [value]))  # fmt: skip
        if k not in kinds or not typed or not value:
            raise Unreadable(f"{name} has `{key}`, which a {k} node does not have, or not of its type, or empty")
        if key in ("pdf", "tex") and not re.fullmatch(r"sha256:[0-9a-f]{64}", value):
            raise Unreadable(f"{name}'s `{key}` is not `sha256:` and 64 hexadecimal digits")
    keys: dict[str, Any] = {key: tuple(v) if isinstance(v, list) else v for key, v in header.items()}
    return Node(node_id, taxon, rest[m.end() :], **keys)


def dump(node: Node) -> bytes:
    """The file loom writes for `node`: the keys in `KEYS`' order, one `key = value` a line, a list or table on one line, and the body, nothing where it holds only whitespace."""
    lines = [FENCE, *(f"{key} = {_toml(value)}" for key, value in node.header().items()), FENCE]
    return ("\n".join(lines) + "\n" + (node.body if node.body.strip() else "")).encode("utf-8")


def digest(data: bytes) -> str:
    """A node's hash, or a document's: `sha256:` and the hexadecimal SHA-256 of its bytes, which records name it by."""
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _toml(value: Any) -> str:
    if isinstance(value, int):
        return str(value)
    if isinstance(value, dict):
        return "{" + ", ".join(f"{k} = {_toml(v)}" for k, v in value.items()) + "}"
    if isinstance(value, list | tuple):
        return "[" + ", ".join(_toml(v) for v in value) + "]"
    if "\\" in value and "'" not in value and not re.search(r"[\x00-\x1f\x7f]", value):
        return f"'{value}'"  # a literal string, so LaTeX reads as LaTeX
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return '"' + re.sub(r"[\x00-\x1f\x7f]", lambda m: f"\\u{ord(m[0]):04x}", escaped) + '"'


@dataclass(frozen=True)
class Pointer:
    """A pointer in a body (§4): `cmd`, its `kind` (`ref`, `cite`, `label` or `unread`, a command named as a pointer that loom does not read), the ids, anchors or keys it names, and where the keys stand (`spans`) and the command (`span`)."""

    cmd: str
    kind: str
    keys: tuple[str, ...]
    spans: tuple[tuple[int, int], ...]
    span: tuple[int, int]


def pointers(body: str) -> list[Pointer]:
    """Every pointer of a body, outside its comments, in order: rule 1's referencing commands with their ids, citations with their keys, `\\label` with its anchor, and anything else named as a pointer as `unread` (rule 5; `\\href` apart)."""
    masked = _COMMENT.sub(lambda m: m[0] if m[0][0] == "\\" else " " * len(m[0]), body)
    out = []
    for m in _POINTER.finditer(masked):
        cmd = m["cmd"]
        if cmd == "href":
            continue
        groups = [g for g in ("a", "b") if m[g] is not None][: 2 if cmd in RANGES else 1]
        what = "label" if cmd == "label" else "cite" if "cite" in cmd.lower() else "ref"
        if what == "ref" and cmd not in SINGLE | LISTS | RANGES | {"hyperref"}:
            what = "unread"
        spans: list[tuple[int, int]] = []
        if cmd == "hyperref" and (opt := re.match(r"\s*\[([^\[\]]*)\]", m["opts"])):
            spans.append((m.start("opts") + opt.start(1), m.start("opts") + opt.end(1)))
        for g in groups if cmd != "hyperref" else ():
            spans += [(m.start(g) + k.start(), m.start(g) + k.end()) for k in re.finditer(r"[^,\s]+", m[g])]
        end = m.end(groups[-1]) + 1 if groups else m.end("opts")
        what = what if spans else "unread"
        out.append(Pointer(cmd, what, tuple(body[a:b] for a, b in spans), tuple(spans), (m.start(), end)))
    return out


def problems(n: Node, nodes: dict[str, Node]) -> list[str]:
    """What fails §11's checks 6 to 11 in node `n`, read against the library's `nodes` (by id); [] where nothing does."""
    out, k = [], n.kind
    if (p := parent(n.id)) is not None and p not in nodes:
        out.append(f"{n.id}'s {'statement' if k == PROOF else 'reference'} {p} is no node")
    if k in (STATEMENT, PROOF) and (not n.source or kind(n.source) != REFERENCE or n.source not in nodes):
        out.append(f"{n.id}'s source {n.source or '(none)'} is no reference of the library")
    for key in ("uses", "mentions"):
        ids = getattr(n, key)
        if list(ids) != sorted(set(ids)) or n.id in ids or any(x not in nodes or kind(x) == MACROS for x in ids):
            out.append(f"{n.id}'s {key} is not a sorted list of other nodes, none a macros node")
    if set(n.uses) & set(n.mentions):
        out.append(f"{n.id} both uses and mentions {', '.join(sorted(set(n.uses) & set(n.mentions)))}")
    if k == REFERENCE and not re.match(r"\s*@\w+\s*[{(]\s*[^,\s]+\s*,", n.body):
        out.append(f"{n.id}'s body is not one BibTeX entry with a key")
    if k == MACROS and not n.body.strip():
        out.append(f"{n.id} holds no macros")
    exempt = {n.id, parent(n.id) if k == PROOF else n.id}
    defined: list[str] = []
    for p_ in pointers(n.body) if k in (STATEMENT, PROOF) else []:
        if p_.kind == "unread":
            out.append(f"{n.id}'s body points by \\{p_.cmd}, which loom cannot read as a pointer")
        for key in p_.keys:
            target = owner(key) or key
            if p_.kind == "label":
                defined.append(key)
                if owner(key) != n.id:
                    out.append(f"{n.id}'s body labels {key}, which is not one of its anchors")
            elif p_.kind == "cite" and kind(key) != REFERENCE or target not in nodes and target not in exempt:
                out.append(f"{n.id}'s body points at {key}, which is no node of the library")
            elif target not in exempt and target not in n.uses and target not in n.mentions:
                out.append(f"{n.id}'s body points at {target}, which its uses and mentions do not list")
    if len(defined) != len(set(defined)) or any(a not in defined for a in (*n.anchors, *n.awaiting)):
        out.append(f"{n.id} defines an anchor twice, or numbers one its body does not define")
    return out
