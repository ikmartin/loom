"""A document's results as its current source has them, read lightly and matched to TeX's last report.

TeX's report (`loom.texreport`) says what the last good compile ran; between compiles the source moves on, and this reader fills the gap. Which environments are results it learns from the report alone, parsing no preamble: their names, and a wrapper's (`named` opening `namedthm`) where the report has a result begin on a line that opens it. It reads the body from the main file, following `\\input` and `\\include` from the document's own folder as TeX does, and gives each result its text, character span, labels and the `\\ref`, `\\cite`, `\\uses`, `\\lean` and `\\todo` in it. Each is matched to the report through the source that compile read: by label, else by environment and text (`anchoring.follow`). A matched result carries the report's result, so its number is the last compile's; one written since is `unconfirmed` until a compile reports it; one TeX did not run (in `\\iffalse`, in a definition) is left out while it follows one the report lacks.
"""

from __future__ import annotations

import bisect
import os
import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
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
class Result:
    """A result as the current source has it.

    `env` is the environment as the report names it (a wrapper's inner one); `file` is relative to the document's folder; `text` is everything between `\\begin{…}` and `\\end{…}`, at `span`, offsets into the file's text; `begin` and `end` are the lines of those two. `labels` name the result itself, not an equation, item or result inside it. `state` is `compiled` (its text as the last good compile read it), `changed` (since then) or `unconfirmed` (written since, with no `report`); `report` is the result TeX reported for it.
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

    @property
    def label(self) -> str:
        """Its first label, '' for none."""
        return self.labels[0] if self.labels else ""

    @property
    def number(self) -> str:
        """Its number as of the last good compile; '' for one unnumbered or unconfirmed."""
        return self.report.number if self.report else ""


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
        placed = anchoring.follow(before, statements(new), [anchoring.Note(s.key, s.key) for s in before])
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
        self.envs: list[_Env] = []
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
        breaks = [m.start() for m in re.finditer("\n", text)]
        stack: list[tuple[str, int, int, int]] = []
        for m in _EVENT.finditer(masked):
            if self._done:
                return
            if m["inc"]:
                target = self._resolve(
                    (m["file"] if m["file"] is not None else m["bare"]).strip(), m["inc"] == "include"
                )
                if target is not None and target not in reading:
                    self._read(target, reading | {target})
            elif (name := m["env"].strip()) == "document":
                self._body, self._done = m["be"] == "begin", m["be"] == "end"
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
    """The source's results, each with its labels and mentions: those inside an environment it holds name that environment's contents, and a result's mentions are not its parent's."""
    out = []
    for e in src.envs:
        if e.name not in names:
            continue
        labels: list[str] = []
        mentions: list[Mention] = []
        inside: list[str] = []
        for m in _INNER.finditer(src.masked[e.file], e.body, e.close):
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
        text = src.texts[e.file][e.body : e.close]
        out.append(
            Result(names[e.name], e.file, (e.body, e.close), e.begin, e.end, text, tuple(labels), tuple(mentions))
        )
    return out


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
