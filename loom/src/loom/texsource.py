"""A document's results as its current source has them, read lightly and matched to TeX's last report.

TeX's report (`loom.texreport`) says what the last good compile ran; between compiles the source moves on, and this reader fills the gap. Which environments are results it learns from the report alone, parsing no preamble: their names, and a wrapper's (`named` opening `namedthm`) where the report has a result begin on a line that opens it. It reads the body from the main file, following `\\input` and `\\include` from the document's own folder as TeX does, and gives each result its text, character span, labels, proofs and the `\\ref`, `\\cite`, `\\uses`, `\\lean` and `\\todo` in it; and the prose outside every result and proof (`prose`), in paragraphs under the sectioning commands TeX reported running, the main file's preamble last. Each is matched to the report through the source that compile read: by label, else by environment and text (`anchoring.follow`). A matched result carries the report's result, so its number is the last compile's; one written since is `unconfirmed` until a compile reports it; one TeX did not run (in `\\iffalse`, in a definition) is left out while it follows one the report lacks.
"""

from __future__ import annotations

import bisect
import hashlib
import os
import re
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from difflib import SequenceMatcher
from pathlib import Path

from loom import anchoring, texreport

#: A control symbol, skipped so that `\\%` starts no comment, or a comment.
_COMMENT = re.compile(r"\\.|%[^\n]*", re.S)
#: An environment's `\\begin` or `\\end`, or a file TeX reads: `\\input{name}`, `\\input name`, `\\include{name}`.
_EVENT = re.compile(
    r"\\(?:(?P<be>begin|end)\s*\{(?P<env>[^{}]*)\}"
    r"|(?P<inc>input|include)(?![A-Za-z@])\s*(?:\{(?P<file>[^{}]*)\}|(?P<bare>[^\s{}\\%]+)))"
)
#: Inside a result: an environment's `\\begin` or `\\end`, a `\\label`, or a mention with its star, up to two [options] and its argument.
_INNER = re.compile(
    r"\\(?:(?P<be>begin|end)\s*\{(?P<env>[^{}]*)\}"
    r"|label(?![A-Za-z@])\s*(?:\[[^\]]*\]\s*)?\{(?P<label>[^{}]*)\}"
    r"|(?P<cmd>[A-Za-z]*cite[A-Za-z]*|[cC]?ref|eqref|pageref|[cC]pageref|labelcref|autoref|nameref|uses|lean|todo)"
    r"(?![A-Za-z@])\*?\s*(?:\[[^\]]*\]\s*){0,2}\{(?P<arg>(?:[^{}]|\{[^{}]*\})*)\})"
)
#: An environment's `\\end{…}`, where it stops.
_END = re.compile(r"\\end\s*\{[^{}]*\}")
#: A sectioning command, its title and a label right after it: `\\section*[short]{Title}\\label{sec:x}`.
_HEADING = re.compile(
    r"\\(?P<name>part|chapter|section|subsection|subsubsection|paragraph|subparagraph)(?![A-Za-z@])\s*\*?\s*"
    r"(?:\[(?:[^\[\]{}]|\{[^{}]*\})*\]\s*)?\{(?P<title>(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*)\}"
    r"(?:\s*\\label\s*\{(?P<label>[^{}]*)\})?"
)
#: Lines that end a paragraph: one blank line or more.
_BLANK = re.compile(r"\n[ \t]*\n\s*")
#: The end of a preamble, as a unit of prose holds it.
_OPENED = re.compile(r"\\begin\s*\{document\}\Z")
#: What prints nothing of its own in a paragraph: a control word, an environment's name, a label's, reference's or citation's key.
_SILENT = re.compile(
    r"\\(?:begin|end|label|[a-zA-Z]*ref|[a-zA-Z]*cite[a-zA-Z]*)\*?(?:\[[^\]]*\])*\{[^{}]*\}|\\[A-Za-z@]+|[{}]"
)
#: A proof's optional argument, `[Proof of Lemma~\\ref{a}]`, and each label a reference in it names.
_OPTION = re.compile(r"\s*\[((?:[^\[\]{}]|\{[^{}]*\})*)\]")
_NAMED = re.compile(r"\\(?:[cC]?ref|eqref|autoref)\*?\s*\{([^{}]*)\}")


@dataclass(frozen=True)
class Mention:
    """A `\\ref` (`pageref`, or `xref` for cleveref's and hyperref's own), `\\cite`, `\\uses`, `\\lean` or `\\todo` in a result, its kind as the report names it.

    `keys` are the labels, citation keys or Lean names it names (none for a `\\todo`, whose words are `text`); `span` is where it stands in the result's file. A paper's own macro around `\\ref` is seen by the report only.
    """

    kind: str
    keys: tuple[str, ...]
    span: tuple[int, int]
    text: str = ""


@dataclass(frozen=True)
class Proof:
    """A result's proof, attached as v0.1 attached one: to the result a reference in its optional argument names (`[Proof of Lemma~\\ref{a}]`), else to the result, or a proof of it, that it follows with nothing but space and comments between.

    `file`, `span`, `begin`, `end` and `text` as a result's; `mentions` are those of its text after the optional argument.
    """

    file: str
    span: tuple[int, int]
    begin: int
    end: int
    mentions: tuple[Mention, ...]
    text: str = ""


@dataclass(frozen=True)
class Result:
    """A result as the current source has it.

    `env` is the environment as the report names it (a wrapper's inner one); `file` is relative to the document's folder; `text` is everything between `\\begin{…}` and `\\end{…}`, at `span`, offsets into the file's text; `begin` and `end` are the lines of those two. `labels` name the result itself, not an equation, item or result inside it. `state` is `compiled` (its text as the last good compile read it), `changed` (since then) or `unconfirmed` (written since, with no `report`); `report` is the result TeX reported for it. Its proofs are not in its text but in `proofs`.
    """

    env: str
    file: str
    span: tuple[int, int]
    begin: int
    end: int
    text: str
    labels: tuple[str, ...]
    mentions: tuple[Mention, ...]
    state: str = "unconfirmed"
    report: texreport.Result | None = None
    proofs: tuple[Proof, ...] = ()

    @property
    def label(self) -> str:
        """Its first label, '' for none."""
        return self.labels[0] if self.labels else ""

    @property
    def number(self) -> str:
        """Its number as of the last good compile; '' for one unnumbered or unconfirmed."""
        return self.report.number if self.report else ""

    @property
    def fingerprint(self) -> str:
        """Twelve hex digits of the SHA-256 of its text with its spacing collapsed: what names it where no label does."""
        return fingerprint(self.text)


@dataclass(frozen=True)
class Heading:
    """A sectioning command of the body that TeX reported running: its name (`section`, `subsection`, …), file, span and line, its title and label as written, and the number the last good compile printed, '' for one unnumbered or written since."""

    name: str
    file: str
    span: tuple[int, int]
    line: int
    title: str
    label: str
    number: str = ""


@dataclass(frozen=True)
class Paragraph:
    """A paragraph of prose outside every result and proof: lines between blank ones, cut where a result, a proof or a heading stands. `file`, `span`, `begin`, `end` and `text` as a result's; `section` is the index of the heading it stands under among `Prose.headings`, -1 before the first."""

    file: str
    span: tuple[int, int]
    begin: int
    end: int
    text: str
    section: int

    @property
    def fingerprint(self) -> str:
        """Twelve hex digits of the SHA-256 of its text with its spacing collapsed, as a result's."""
        return fingerprint(self.text)


@dataclass(frozen=True)
class Prose:
    """A document's prose: its headings in reading order, and its paragraphs, each under one of them or before the first, then the main file's preamble through `\\begin{document}` as one more before the first (`preamble`), where the main file opens the document; and its body's text in reading order, as (file, start, end), which orders anything in it."""

    headings: list[Heading]
    paragraphs: list[Paragraph]
    segments: list[tuple[str, int, int]] = field(default_factory=list)


def read(main: Path, report: texreport.Report | None, compiled: Path | None = None) -> list[Result]:
    """The results of a document's current source, each matched to the last good compile's report.

    Parameters
    ----------
    main : Path
        The document's main file, as it stands now.
    report : texreport.Report or None
        The last good compile's report; None where no compile has succeeded, and then no environment is known to be a result.
    compiled : Path, optional
        The folder holding the document's files as that compile read them, which a failed compile leaves as it was; default `main`'s own folder, right only while nothing has changed since.

    Returns
    -------
    list of Result
        In reading order. A result the report lacks is `unconfirmed`, and one following a result TeX did not run is left out.

    See Also
    --------
    statements : the results as `anchoring.follow` takes them.
    """
    if report is None:
        return []
    now = then = _Source(main)
    if compiled is not None and (compiled / main.name).resolve() != main.resolve():
        then = _Source(compiled / main.name)
    at: dict[tuple[str, int], list[texreport.Result]] = {}
    for r in report.results:
        at.setdefault((os.path.normpath(r.file), r.begin), []).append(r)
    names = {n: n for n in [*report.environments, *(r.env for r in report.results)]}
    names.update(_wrappers(then, names, at))
    old = _results(then, names)
    new = old if then is now else _results(now, names)
    told = _reported(old, at)
    # the results left as they were pair in order, so that a block a paper restates is no ambiguity; the rest are followed
    pairs: dict[int, int] = {}
    diff = SequenceMatcher(None, [(r.env, r.text) for r in old], [(r.env, r.text) for r in new], autojunk=False)
    for a, b, n in diff.get_matching_blocks():
        pairs.update((b + k, a + k) for k in range(n))
    if len(pairs) < min(len(old), len(new)):
        before = statements(old)
        placed = anchoring.follow(before, statements(new), [anchoring.Comment(s.key, s.key) for s in before])
        paired = set(pairs.values())
        for s in before:
            if int(s.key) not in paired and (key := placed[s.key].statement) is not None:
                pairs.setdefault(int(key), int(s.key))
    out = []
    for j, res in enumerate(new):
        i = pairs.get(j)
        if i is None:
            out.append(res)
        elif (rep := told[i]) is not None:
            out.append(replace(res, state="compiled" if res.text == old[i].text else "changed", report=rep))
    return out


def prose(
    main: Path, report: texreport.Report | None, results: Sequence[Result], compiled: Path | None = None
) -> Prose:
    """The prose of a document's current source: its headings, and its paragraphs outside `results` and their proofs.

    Parameters
    ----------
    main : Path
        The document's main file, as it stands now.
    report : texreport.Report or None
        The last good compile's report, whose sections say which headings TeX ran and their numbers; None, and the document has no prose loom reads.
    results : sequence of Result
        The results of the same source (`read`), which no paragraph overlaps.
    compiled : Path, optional
        The folder holding the document's files as that compile read them, as `read` takes it.

    Returns
    -------
    Prose
        A heading TeX did not report running is left out, its lines read as no paragraph; one written since the last good compile has no number.
    """
    if report is None:
        return Prose([], [])
    now = then = _Source(main)
    if compiled is not None and (compiled / main.name).resolve() != main.resolve():
        then = _Source(compiled / main.name)
    told = {(os.path.normpath(s.file), s.line, s.name): s.number for s in report.sections}
    old = _headings(then)
    ran = [told.get((h.file, h.line, h.name)) for h in old]
    new = old if then is now else _headings(now)
    pairs = SequenceMatcher(None, [(h.name, h.title) for h in old], [(h.name, h.title) for h in new], autojunk=False)
    paired = {b + k: a + k for a, b, n in pairs.get_matching_blocks() for k in range(n)}
    kept: list[Heading] = []
    for j, h in enumerate(new):
        if (i := paired.get(j)) is None or ran[i] is not None:
            kept.append(h if i is None else replace(h, number=ran[i] or ""))
    cuts = [(h.file, *h.span) for h in new]
    for r in results:
        for file, (body, close) in [(r.file, r.span), *((p.file, p.span) for p in r.proofs)]:
            masked = now.masked[file]
            cuts.append((file, masked.rfind("\\begin", 0, body), _match(_END, masked, close)))
    under = {(h.file, h.span[0]): k for k, h in enumerate(kept)}
    paragraphs: list[Paragraph] = []
    section = -1
    for file, a, b in now.segments:
        at = a
        for _, lo, hi in sorted(c for c in cuts if c[0] == file and a <= c[1] < b):
            paragraphs += _paragraphs(now, file, at, lo, section)
            section = under.get((file, lo), section)
            at = max(at, hi)
        paragraphs += _paragraphs(now, file, at, b, section)
    if now.opened is not None and now.opened[0] == main.name:
        end = now.opened[1]
        paragraphs.append(Paragraph(main.name, (0, end), 1, now.line(main.name, end), now.texts[main.name][:end], -1))
    return Prose(kept, paragraphs, now.segments)


def preamble(text: str) -> bool:
    """Whether a unit's text is a document's preamble, which `prose` gives as its last paragraph, ending at `\\begin{document}`.

    Parameters
    ----------
    text : str
        A result's, proof's or paragraph's text.

    Returns
    -------
    bool
    """
    return _OPENED.search(text) is not None


def statements(results: Sequence[Result]) -> list[anchoring.Statement]:
    """The results as `anchoring.follow` takes them, keyed and ordered by their place in `results`.

    Parameters
    ----------
    results : sequence of Result
        One version's results, in reading order.

    Returns
    -------
    list of anchoring.Statement
        One for each, its key its index as a string, with its environment, text and first label.
    """
    return [anchoring.Statement(str(i), r.env, r.text, i, r.label) for i, r in enumerate(results)]


@dataclass(frozen=True)
class _Env:
    """An environment closed in the body: its name, file, reading order, offsets of `\\begin`, of its text and of `\\end`, and its lines."""

    name: str
    file: str
    order: int
    start: int
    body: int
    close: int
    begin: int
    end: int


class _Source:
    """A document's files as TeX reads them from its main file, and every environment closed in its body."""

    def __init__(self, main: Path) -> None:
        self.folder = main.parent
        self.texts: dict[str, str] = {}
        self.masked: dict[str, str] = {}
        self.breaks: dict[str, list[int]] = {}
        self.envs: list[_Env] = []
        self.segments: list[tuple[str, int, int]] = []  # the body's text, (file, start, end) in reading order
        self.opened: tuple[str, int] | None = None  # the file and offset where `\\begin{document}` ends
        self._body = self._done = False
        self._order = 0
        self._read(main.name, frozenset({main.name}))
        self.envs.sort(key=lambda e: e.order)

    def _read(self, rel: str, reading: frozenset[str]) -> None:
        """Read one file, following its `\\input` and `\\include` where they stand; a file already being read is not read inside itself."""
        with open(self.folder / rel, encoding="utf-8", errors="replace", newline="") as f:
            text = f.read()
        masked = _COMMENT.sub(lambda m: m[0] if m[0][0] == "\\" else " " * len(m[0]), text)
        self.texts[rel], self.masked[rel] = text, masked
        self.breaks[rel] = breaks = [m.start() for m in re.finditer("\n", text)]
        stack: list[tuple[str, int, int, int]] = []
        cut = 0 if self._body else None  # where the body's text in this file resumes
        for m in _EVENT.finditer(masked):
            if self._done:
                return
            if m["inc"]:
                target = self._resolve(
                    (m["file"] if m["file"] is not None else m["bare"]).strip(), m["inc"] == "include"
                )
                if target is not None and target not in reading:
                    if cut is not None:
                        self.segments.append((rel, cut, m.start()))
                    self._read(target, reading | {target})
                    cut = m.end() if self._body and not self._done else None
            elif (name := m["env"].strip()) == "document":
                self._body, self._done = m["be"] == "begin", m["be"] == "end"
                self.opened = (rel, m.end()) if self._body and self.opened is None else self.opened
                if self._done and cut is not None:
                    self.segments.append((rel, cut, m.start()))
                cut = m.end() if self._body else None
            elif self._body and m["be"] == "begin":
                self._order += 1
                stack.append((name, self._order, m.start(), m.end()))
            elif self._body:
                k = next((k for k in range(len(stack) - 1, -1, -1) if stack[k][0] == name), None)
                if k is not None:  # an \end with no \begin, or a \begin never ended, is no environment
                    _, order, start, body = stack[k]
                    del stack[k:]
                    lines = bisect.bisect_left(breaks, start) + 1, bisect.bisect_left(breaks, m.start()) + 1
                    self.envs.append(_Env(name, rel, order, start, body, m.start(), *lines))
        if cut is not None and not self._done:
            self.segments.append((rel, cut, len(text)))

    def line(self, rel: str, at: int) -> int:
        """The line of `rel` that offset `at` stands on, counted from 1."""
        return bisect.bisect_left(self.breaks[rel], at) + 1

    def _resolve(self, name: str, include: bool) -> str | None:
        """The file `\\input{name}` or `\\include{name}` reads, relative to the document's folder: `name.tex`, else, for `\\input`, `name` as it stands; None for one not there."""
        for candidate in [name + ".tex"] if include else [name + ".tex", name]:
            if candidate and (self.folder / candidate).is_file():
                return Path(os.path.normpath(candidate)).as_posix()
        return None


def _wrappers(src: _Source, names: dict[str, str], at: dict[tuple[str, int], list[texreport.Result]]) -> dict[str, str]:
    """Environments that open a result under another name, each with the result's: learnt where the report has a result begin on a line that opens no environment of its name, and kept only where every one of them begins on a line the report has such a result on."""
    opened: dict[tuple[str, int], list[str]] = {}
    for e in src.envs:
        opened.setdefault((e.file, e.begin), []).append(e.name)
    found: dict[str, str] = {}
    for where, results in at.items():
        for r in results:
            here = opened.get(where, [])
            if r.env not in here and (other := next((n for n in here if n not in names), None)):
                found.setdefault(other, r.env)
    return {
        name: env
        for name, env in found.items()
        if all(any(r.env == env for r in at.get((e.file, e.begin), ())) for e in src.envs if e.name == name)
    }


def _results(src: _Source, names: dict[str, str]) -> list[Result]:
    """The source's results, each with its labels, mentions and proofs: those inside an environment it holds name that environment's contents, and a result's mentions are not its parent's."""
    found = [(e, *_contents(src, e.file, e.body, e.close, names)) for e in src.envs if e.name in names]
    proofs = _proofs(
        src, [e for e, _, _ in found], {k: i for i, (_, labels, _) in enumerate(found) for k in labels}, names
    )
    return [
        Result(
            names[e.name],
            e.file,
            (e.body, e.close),
            e.begin,
            e.end,
            src.texts[e.file][e.body : e.close],
            tuple(labels),
            tuple(mentions),
            proofs=tuple(proofs.get(i, ())),
        )
        for i, (e, labels, mentions) in enumerate(found)
    ]


def _contents(src: _Source, file: str, start: int, stop: int, names: dict[str, str]) -> tuple[list[str], list[Mention]]:
    """The labels and mentions between `start` and `stop` of `file` that are its own, not an environment's inside it."""
    labels: list[str] = []
    mentions: list[Mention] = []
    inside: list[str] = []
    for m in _INNER.finditer(src.masked[file], start, stop):
        if m["be"]:
            env = m["env"].strip()
            if m["be"] == "begin":
                inside.append(env)
            elif env in inside:
                del inside[len(inside) - 1 - inside[::-1].index(env) :]
        elif m["label"] is not None:
            if not inside:
                labels.append(m["label"].strip())
        elif not any(env in names for env in inside):
            kind = _kind(m["cmd"])
            keys = () if kind == "todo" else tuple(k.strip() for k in m["arg"].split(",") if k.strip())
            mentions.append(Mention(kind, keys, (m.start(), m.end()), m["arg"] if kind == "todo" else ""))
    return labels, mentions


def _proofs(
    src: _Source, results: list[_Env], labelled: dict[str, int], names: dict[str, str]
) -> dict[int, list[Proof]]:
    """Each `proof` outside every result, by the index of the result it proves in `results`; one it neither names nor follows is left out."""
    out: dict[int, list[Proof]] = {}
    ends = {(e.file, _match(_END, src.masked[e.file], e.close)): i for i, e in enumerate(results)}
    for p in src.envs:
        if (
            p.name != "proof"
            or "proof" in names
            or any(r.file == p.file and r.body <= p.start < r.close for r in results)
        ):
            continue
        masked = src.masked[p.file]
        option = _OPTION.match(masked, p.body)
        named = [k.strip() for m in _NAMED.finditer(option[1] if option else "") for k in m[1].split(",")]
        before = p.start
        while before and masked[before - 1].isspace():
            before -= 1
        i = next((labelled[k] for k in named if k in labelled), ends.get((p.file, before)))
        if i is not None:
            ends[(p.file, _match(_END, masked, p.close))] = i
            mentions = _contents(src, p.file, option.end() if option else p.body, p.close, names)[1]
            text = src.texts[p.file][p.body : p.close]
            out.setdefault(i, []).append(Proof(p.file, (p.body, p.close), p.begin, p.end, tuple(mentions), text))
    return out


def _headings(src: _Source) -> list[Heading]:
    """The sectioning commands of the body, each with its title and label as written, in reading order."""
    out = []
    for file, a, b in src.segments:
        for m in _HEADING.finditer(src.masked[file], a, b):
            title = " ".join(src.texts[file][m.start("title") : m.end("title")].split())
            out.append(Heading(m["name"], file, m.span(), src.line(file, m.start()), title, (m["label"] or "").strip()))
    return out


def _paragraphs(src: _Source, file: str, a: int, b: int, section: int) -> list[Paragraph]:
    """The paragraphs between `a` and `b` of `file`: runs of lines between blank ones, trimmed, each holding something printed, two letters or digits at least."""
    text, out, at = src.texts[file], [], a
    for m in [*_BLANK.finditer(text, a, b), None]:
        end = m.start() if m else b
        lead = len(text[at:end]) - len(text[at:end].lstrip())
        start, stop = at + lead, at + len(text[at:end].rstrip())
        if len(re.findall(r"[^\W_]", _SILENT.sub(" ", src.masked[file][start:stop]))) >= 2:
            out.append(
                Paragraph(file, (start, stop), src.line(file, start), src.line(file, stop), text[start:stop], section)
            )
        at = m.end() if m else b
    return out


def fingerprint(text: str) -> str:
    """Twelve hex digits of the SHA-256 of a text with its spacing collapsed."""
    return hashlib.sha256(" ".join(text.split()).encode()).hexdigest()[:12]


def _match(pattern: re.Pattern[str], text: str, at: int) -> int:
    """Where `pattern`, matching at `at`, stops; `at` where it does not match."""
    m = pattern.match(text, at)
    return m.end() if m else at


def _kind(command: str) -> str:
    """A mention's kind, as the report names it: `cite` for every citation, `xref` for cleveref's and hyperref's references."""
    if "cite" in command:
        return "cite"
    if command in ("ref", "eqref"):
        return "ref"
    return command if command in ("pageref", "uses", "lean", "todo") else "xref"


def _reported(
    results: list[Result], at: dict[tuple[str, int], list[texreport.Result]]
) -> list[texreport.Result | None]:
    """For each result of the source a compile read, the one its report has begin on the same line with the same environment, in order; None for one TeX did not run."""
    queues: dict[tuple[str, int, str], list[texreport.Result]] = {}
    for (file, line), results_there in at.items():
        for r in results_there:
            queues.setdefault((file, line, r.env), []).append(r)
    return [q.pop(0) if (q := queues.get((r.file, r.begin, r.env))) else None for r in results]
