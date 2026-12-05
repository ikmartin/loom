"""A paper's link to its Lean, how that Lean stands, and the leanblueprint blueprint loom exports from the paper.

A result names the declarations that formalize it by `\\lean{A, B}` in its statement, as leanblueprint writes it; where the mention stands names the result, so no label is needed. Its Lean status is Lean's latest verdict on each of them (`lean.latest`), in the Lean check's words, with whether lean/ is still as that check read it (`status`); the person reads each beside the statement as lean/ writes it (`shown`), to confirm that it says what the paper says (`loom.confirmations`). A paper that uses `\\lean` or `\\uses` without defining either compiles in loom, whose hooks define them as no-ops and say so in TeX's report, and loom offers the paper their definitions as a suggested edit on its preamble (`offer`), which the person keeps or leaves. The blueprint (`blueprint`) is a standard leanblueprint `blueprint/src/`, its content written afresh from the paper on each run, its `\\leanok` set from loom's records alone (`marks`), never from the paper.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from loom import lean, quiltfile, records, resolve, tex, texreport, texsource
from loom.texsource import Mention, Result

#: Who files the suggestion of the definitions.
LOOM = "loom"
#: The no-op definitions loom offers a paper, by the name TeX's report says loom defined.
DEFINITIONS = {
    "lean": "\\providecommand{\\lean}[1]{}  % the Lean declarations that formalize a result, as leanblueprint writes them",
    "uses": "\\providecommand{\\uses}[1]{}  % the results a result uses, by label, as leanblueprint writes them",
}
#: Why, as the suggestion says it.
WHY = "The paper uses \\lean or \\uses and defines neither, so it compiles only in loom, which supplies them. These no-op definitions let it compile anywhere, and leave leanblueprint's own macros as they are where the paper loads them."
#: The mentions by which a result uses another, each written into the blueprint as `\\uses`.
USES = ("ref", "xref", "pageref", "uses")
#: leanblueprint's own macros, defined by the blueprint and never copied from the paper.
_OWN = {"lean", "leanok", "uses", "proves", "notready", "mathlibok", "discussion", "todo"}
#: What the paper may claim that loom computes, left out of the blueprint.
_CLAIMS = re.compile(r"\\(?:leanok|mathlibok)(?![A-Za-z@])")
_COMMENT = re.compile(r"\\.|%[^\n]*", re.S)
#: A definition of the paper's own: `\\newcommand` and its kin, or `\\def`, and the command it defines.
_DEFINES = re.compile(
    r"\\(?P<how>(?:new|renew|provide)command|DeclareMathOperator|DeclareRobustCommand|def)(?![A-Za-z@])\*?\s*(?:\{\s*\\(?P<a>[A-Za-z@]+)\s*\}|\\(?P<b>[A-Za-z@]+))"
)
_OPTIONS = re.compile(r"\s*(?:\[[^\]]*\]\s*)*")
_NOTE = re.compile(r"\s*\[(?:[^\[\]{}]|\{[^{}]*\})*\]")
_TITLE = re.compile(r"\\title\s*(?:\[[^\]]*\]\s*)?(?=\{)")
#: leanblueprint's files, as `leanblueprint new` writes them with its defaults, written where absent so that the person's changes stand: `web.tex` with the paper's environments as those its graph holds (`thms`), both pages with the packages the paper loads, but those they load already or that would clash there.
_FILES = {
    "web.tex": "% The web version, which leanblueprint web builds with plasTeX.\n\\documentclass{report}\n\\usepackage{amssymb, amsthm, amsmath}\n\\usepackage{hyperref, cleveref}\n\\usepackage[showmore, dep_graph, thms=THMS]{blueprint}\nPACKAGES\\input{macros/common}\n\\input{macros/web}\n\\title TITLE\n\\begin{document}\n\\maketitle\n\\input{content}\n\\end{document}\n",
    "print.tex": "% The print version, which leanblueprint pdf builds with xelatex.\n\\documentclass[a4paper]{report}\n\\usepackage{geometry}\n\\usepackage{expl3}\n\\usepackage{amssymb, amsthm, mathtools}\n\\usepackage[unicode,colorlinks=true,linkcolor=blue,urlcolor=magenta,citecolor=blue]{hyperref}\n\\usepackage{cleveref}\n\\usepackage[warnings-off={mathtools-colon,mathtools-overbracket}]{unicode-math}\nPACKAGES\\input{macros/common}\n\\input{macros/print}\n\\title TITLE\n\\begin{document}\n\\maketitle\n\\input{content}\n\\end{document}\n",
    "plastex.cfg": "[general]\nrenderer = HTML5\ncopy-theme-extras = yes\nplugins = plastexdepgraph plastexshowmore leanblueprint\n\n[document]\ntoc-depth = 3\ntoc-non-files = True\n\n[files]\ndirectory = ../web/\nsplit-level = 0\n\n[html5]\nlocaltoc-level = 0\nextra-css = extra_styles.css\nmathjax-dollars = False\n",
    "latexmkrc": "# latexmk's configuration for leanblueprint pdf\n$pdf_mode = 1;\n$pdflatex = 'xelatex -synctex=1';\n@default_files = ('print.tex');\n",
    "blueprint.sty": "\\DeclareOption*{}\n\\ProcessOptions\n\\newcommand{\\graphcolor}[3]{}\n",
    "extra_styles.css": "/* styles for the web version */\n",
    "macros/web.tex": "% macros for the web version alone\n",
    "macros/print.tex": "% leanblueprint's macros, which print nothing\n\\newcommand{\\lean}[1]{}\n\\newcommand{\\discussion}[1]{}\n\\newcommand{\\leanok}{}\n\\newcommand{\\mathlibok}{}\n\\newcommand{\\notready}{}\n\\newcommand{\\uses}[1]{}\n\\newcommand{\\proves}[1]{}\n",
}
#: The blueprint's own files, written afresh from the paper on each run.
DERIVED = ("content.tex", "macros/common.tex")
#: Packages the blueprint's pages load already, or that would clash there or need what they lack.
_SETTLED = {"amsmath", "amssymb", "amsthm", "mathtools", "hyperref", "cleveref", "geometry", "fullpage", "fontenc", "inputenc", "babel", "microtype", "lmodern", "fontspec", "unicode-math", "mathpazo", "mathptmx", "fourier", "times", "newtxtext", "newtxmath", "libertine", "biblatex", "natbib", "amsrefs", "todonotes", "showkeys", "bookmark", "blueprint", "expl3"}  # fmt: skip
_PACKAGE = re.compile(r"\\usepackage\s*(\[[^\]]*\])?\s*\{([^{}]*)\}")
#: A Lean declaration's first line, its indent, keyword and name, after any attribute and modifier; and a namespace or section opened or closed.
_DECLARATION = re.compile(r"(\s*)(?:@\[[^\]]*\]\s*)?(?:(?:private|protected|noncomputable|nonrec|partial|unsafe)\s+)*(theorem|lemma|def|abbrev|instance|structure|class|inductive|axiom|opaque)\s+([^\s:({\[⦃]+)")  # fmt: skip
_SCOPE = re.compile(r"\s*(namespace|section|end)\b[ \t]*(\S*)")


class Refused(Exception):
    """Loom wrote no blueprint, in a sentence for the person or the agent."""


def declarations(r: Result) -> list[str]:
    """The declarations a result's statement names by `\\lean`, each once, in order.

    Parameters
    ----------
    r : texsource.Result
        The result.

    Returns
    -------
    list of str
    """
    return list(dict.fromkeys(k for m in r.mentions if m.kind == "lean" for k in m.keys))


def shown(quilt: Path, results: Sequence[Result]) -> dict[int, list[dict[str, Any]]]:
    """Each result's Lean as the person reads it beside its statement: each declaration its `\\lean` names, with Lean's latest verdict and the Lean as lean/ writes it.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    results : sequence of texsource.Result
        The document's results.

    Returns
    -------
    dict of int to list of dict
        By the result's index, for each one whose `\\lean` names any declaration, one dict per declaration: `name`; `said`, Lean's latest verdict in the Lean check's words with that check's speed and date and whether it is current, lean/ unchanged since, or that no check has read it, or, where none has and lean/ does not hold it, that it does not, or that the quilt has no Lean project; `text`, its statement as lean/ writes it (`written`), '' where no check has placed it; and `uses`, each of the project's own declarations that statement names, by `name` and `text`.
    """
    named = {i: names for i, r in enumerate(results) if (names := declarations(r))}
    held = (quilt / lean.LEAN).is_dir()
    rows = {r["name"]: r for r in lean.latest(quilt)} if named and held else {}
    built = {r["name"]: r for r in lean.latest(quilt, built=True)} if named and held else {}
    out: dict[int, list[dict[str, Any]]] = {}
    for i, names in named.items():
        out[i] = []
        for n in names:
            row, text = rows.get(n, {}), written(quilt, n, rows.get(n, {}).get("module", ""))
            said = _said(n, row or None) if held else f"the quilt has no Lean project in {lean.LEAN}/ to hold {n}"
            said = f"lean/ holds no {n} for a Lean check to read" if held and not row and not text else said
            means = built.get(n, {}).get("means", {})
            uses = [{"name": u, "text": written(quilt, u, m["module"])} for u, m in means.items()]
            out[i].append({"name": n, "said": said, "text": text, "uses": uses})
    return out


def implied(results: Sequence[Result], rows: dict[str, dict[str, Any]]) -> dict[int, list[int]]:
    """Each result's uses that only its Lean knows: the other results whose `\\lean` names a declaration its own Lean statements name, by Lean's latest check.

    Papers seldom `\\ref` the definitions a statement uses, and Lean knows them exactly. `rows` are `lean.latest`'s by name, those of checks that built each declaration (`built`); a declaration two results name stands for neither. Keyed by the result's index, the results it uses in the order Lean names them.
    """
    owner: dict[str, int | None] = {}
    for k, r in enumerate(results):
        for n in declarations(r):
            owner[n] = k if n not in owner else None
    out: dict[int, list[int]] = {}
    for i, r in enumerate(results):
        meant = [u for n in declarations(r) for u in rows.get(n, {}).get("means", {})]
        if got := [j for u in meant if (j := owner.get(u)) is not None and j != i]:
            out[i] = list(dict.fromkeys(got))
    return out


def status(quilt: Path, results: Sequence[Result]) -> dict[int, list[str]]:
    """Each result's Lean status, as `loom resolve` prints it under the person's confirmation: Lean's verdict on each declaration its `\\lean` names, a line each (`shown`'s `said`).

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    results : sequence of texsource.Result
        The document's results.

    Returns
    -------
    dict of int to list of str
    """
    return {i: [d["said"] for d in got] for i, got in shown(quilt, results).items()}


def written(quilt: Path, name: str, module: str = "") -> str:
    """A declaration as lean/ writes it: a theorem's, a lemma's, an axiom's or an instance's statement up to its `:=`, any other whole; '' where lean/ does not hold it.

    It is looked for in `module`'s file, then in each of the project's own files. Each namespace opened before it is followed, so `Small.two` is found as `theorem two` inside `namespace Small`. It starts at its keyword: its docstring, attributes and modifiers (`protected`, `noncomputable`) are left out, as are the section's variables.
    """
    folder = quilt / lean.LEAN
    first = [(folder / Path(*module.split("."))).with_suffix(".lean")] if module else []
    rest = sorted(f for f in folder.rglob("*.lean") if ".lake" not in f.relative_to(folder).parts) if folder.is_dir() else []  # fmt: skip
    for file in dict.fromkeys([*first, *rest]):
        try:
            found = _written(file.read_text(encoding="utf-8").split("\n"), name)
        except (OSError, ValueError):
            continue
        if found:
            return found
    return ""


def _written(lines: list[str], name: str) -> str:
    """Declaration `name` as `lines` of a Lean file write it, as `written` gives it; '' where they do not."""
    spaces: list[list[str]] = []
    for k, line in enumerate(lines):
        if scope := _SCOPE.match(line):
            if scope[1] == "end":
                spaces = spaces[:-1]
            else:
                spaces.append(scope[2].split(".") if scope[1] == "namespace" and scope[2] else [])
            continue
        d = _DECLARATION.match(line)
        rooted = d is not None and d[3].startswith("_root_.")
        if d is None or name != (d[3][7:] if rooted else ".".join([*(p for s in spaces for p in s), d[3]])):
            continue
        indent = len(d[1])
        end = next((j for j in range(k + 1, len(lines)) if not lines[j].strip() or (len(lines[j]) - len(lines[j].lstrip()) <= indent and not lines[j].lstrip().startswith(("|", "where", "deriving")))), len(lines))  # fmt: skip
        text = "\n".join([line[d.start(2) :], *lines[k + 1 : end]]).rstrip()
        return _statement(text) if d[2] in ("theorem", "lemma", "axiom", "instance") else text
    return ""


def _statement(text: str) -> str:
    """A declaration's text up to its first `:=` outside every bracket, trailing space left out."""
    depth = 0
    for k, ch in enumerate(text):
        depth += 1 if ch in "([{⟨⦃" else -1 if ch in ")]}⟩⦄" else 0
        if depth == 0 and text.startswith(":=", k):
            return text[:k].rstrip()
    return text


def confirmed(quilt: Path, document: str, results: list[Result], report: texreport.Report, i: int) -> bool:
    """Whether the person's confirmation that the Lean statements result `i` names say what its statement says stands now: what a statement's `\\leanok` rests on, and a proof's with Lean's verdict.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str
        The main document, quilt-relative.
    results : list of texsource.Result
        The document's results as its source stands now.
    report : texreport.Report
        The last good compile's report.
    i : int
        The result, its index among `results`.

    Returns
    -------
    bool
    """
    return marks(quilt, document, results, report)[i][0]


def marks(quilt: Path, document: str, results: list[Result], report: texreport.Report) -> list[tuple[bool, bool]]:
    """Where the blueprint sets `\\leanok` for each result, from loom's records alone.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str
        The main document, quilt-relative.
    results : list of texsource.Result
        The document's results as its source stands now.
    report : texreport.Report
        The last good compile's report.

    Returns
    -------
    list of (bool, bool)
        For each result, on its statement and on its proof: the statement's once its `\\lean` names a declaration and the person's confirmation of it stands (`confirmations.statuses`); the proof's once, besides, Lean accepted every declaration it names on Lean's standard axioms alone, in a check of lean/ as it stands.
    """
    from loom import confirmations

    got = confirmations.statuses(quilt, document, results, report)
    return [(s.state in ("confirmed", "formalized"), s.state == "formalized") if (s := got.get(i)) else (False, False) for i in range(len(results))]  # fmt: skip


def offer(quilt: Path, document: str, out: Path) -> records.Suggestion | None:
    """File loom's suggested edit of the no-op definitions of `\\lean` and `\\uses`, just before `\\begin{document}`, after a compile whose report says loom defined one the paper uses.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str
        The main document, quilt-relative.
    out : Path
        The build's last good output (`tex.Build.out`).

    Returns
    -------
    records.Suggestion or None
        As filed; None where the paper defines both or uses neither, its main file does not open the document, or a suggestion loom filed on it stands unkept (pending, stale or discarded).
    """
    report = out / f"{Path(document).stem}.loom"
    told = texreport.read(report) if report.is_file() else None  # read alone first: this runs after every compile
    if told is None or not told.provided or not any(m.kind in ("lean", "uses") for m in told.references):
        return None
    at = records.compiled(out, document)
    if at is None:
        return None
    if any(s.by == LOOM and s.document == document and not s.kept for s in records.read(quilt).suggestions.values()):
        return None
    k = len(at.prose.paragraphs) - 1
    text = at.prose.paragraphs[k].text if k >= 0 else ""
    if not texsource.preamble(text):
        return None
    opens = text.rindex("\\begin")
    start = text.rfind("\n", 0, opens) + 1
    while text.count(text[start:]) > 1:  # whole lines back to where the old text stands once
        start = text.rfind("\n", 0, start - 1) + 1
    old, cut = text[start:], opens - start
    added = ("\n" if cut and text[opens - 1] != "\n" else "") + "".join(
        DEFINITIONS[c] + "\n" for c in DEFINITIONS if c in at.report.provided
    )
    return records.file_suggestion(quilt, document, at, f"p{k}", old, old[:cut] + added + old[cut:], body=WHY, by=LOOM)


@dataclass(frozen=True)
class Blueprint:
    """A blueprint written: its `src` folder; for each result written, whether its statement and its proof carry `\\leanok` (`marks`); how many name their Lean; the leanblueprint files kept as they were; and the paper's environments a kept `web.tex` leaves out of its graph."""

    src: Path
    marks: list[tuple[bool, bool]]
    linked: int
    kept: list[str]
    unlisted: list[str]


def blueprint(quilt: Path, document: str, to: Path | None = None, *, agent: bool = False) -> Blueprint:
    """Write the document's leanblueprint blueprint, `blueprint/src/` under `to`, from the paper as it stands and loom's records.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    document : str
        The main document, quilt-relative.
    to : Path, optional
        The folder to hold `blueprint/`, as a Lean project's root holds it for leanblueprint; default the document's folder in loom's cache.
    agent : bool, default False
        Whether an agent asks, which may not write where `quilt.toml` keeps agents out (`quiltfile.keeps`).

    Returns
    -------
    Blueprint
        `content.tex` and `macros/common.tex` are written afresh (`DERIVED`); leanblueprint's other files only where they are not there.

    Raises
    ------
    Refused
        Before a compile of the document has reported its results, where a file it would write is one the document's compile read, and for an agent where it would write a file agents may not.
    """
    build = tex.Build(quilt, document)
    at = records.compiled(build.out, document)
    if at is None:
        raise Refused(
            f"no compile of {document} has reported its results yet: loom serve compiles it on each save, and the person runs it"
        )
    src, inputs = (to or build.folder / "export").resolve() / "blueprint" / "src", sorted(build.inputs())
    read = {(quilt / f).resolve() for f in inputs}
    if clash := [n for n in [*DERIVED, *_FILES] if (src / n).resolve() in read]:
        raise Refused(
            f"{src / clash[0]} is read by the compile of {document}, and the blueprint never touches the paper"
        )
    barred = [(n, by) for n in [*DERIVED, *_FILES] if agent and (by := quiltfile.keeps(quilt, src / n))]
    if barred:
        raise Refused(f"{src / barred[0][0]} is kept from agents by {barred[0][1]} in quilt.toml; write it elsewhere")
    now = records.current(quilt, document, build.out, at)
    results, marked = now.results, marks(quilt, document, now.results, now.report)
    spans = [(r.file, *r.span) for r in results] + [(p.file, *p.span) for r in results for p in r.proofs]
    top = [i for i, r in enumerate(results) if not any(f == r.file and a < r.span[0] < b for f, a, b in spans)]
    envs: dict[str, str] = {}
    for i in top:
        rep = results[i].report
        envs.setdefault(results[i].env, rep.name if rep is not None and rep.name else results[i].env.capitalize())
    last = now.prose.paragraphs[-1].text if now.prose.paragraphs else ""
    preamble = _plain(last) if texsource.preamble(last) else ""
    others = {f: _plain((quilt / f).read_text(encoding="utf-8", errors="replace")) for f in inputs if f != document and f.endswith((".tex", ".sty"))}  # fmt: skip
    first, own = next(iter(envs), ""), {Path(f).stem for f in others if f.endswith(".sty")}
    common = [f"% The environments and macros of {document}, for its blueprint; written by loom on each run.\n"]
    common += [f"\\newtheorem{{{e}}}{'' if e == first else f'[{first}]'}{{{name}}}\n" for e, name in envs.items()]
    common += ["\\providecommand{\\todo}[2][]{\\textbf{[todo: #2]}}\n\\makeatletter\n"]
    common += [*(d for text in [preamble, *others.values()] for d in _macros(text)), "\\makeatother\n"]
    loads = [(m[1] or "", p.strip()) for text in [preamble, *(t for f, t in others.items() if f.endswith(".tex"))] for m in _PACKAGE.finditer(text) for p in m[2].split(",")]  # fmt: skip
    packages = "".join(f"\\usepackage{o}{{{p}}}\n" for o, p in dict.fromkeys(loads) if p and p not in _SETTLED | own)
    title = m.end() if (m := _TITLE.search(preamble)) else -1
    named = preamble[title : _group(preamble, title)] if _group(preamble, title) > 0 else f"{{{document}}}"
    pages = {n: t.replace("THMS", "+".join(envs)).replace("PACKAGES", packages).replace("TITLE", named) for n, t in _FILES.items()}  # fmt: skip
    kept = []
    built = {r["name"]: r for r in lean.latest(quilt, built=True)} if (quilt / lean.LEAN).is_dir() else {}
    known = implied(results, built)
    for name, text in {"content.tex": _content(document, now, top, marked, resolve.holders(results, at.report), known), "macros/common.tex": "".join(common), **pages}.items():  # fmt: skip
        if name not in DERIVED and (src / name).exists():
            kept.append(name)
            continue
        (src / name).parent.mkdir(parents=True, exist_ok=True)
        (src / name).write_text(text, encoding="utf-8")
    graphed = re.search(r"thms=([^,\]]*)", (src / "web.tex").read_text(encoding="utf-8", errors="replace"))
    unlisted = [e for e in envs if graphed is None or e not in graphed[1].strip().split("+")]
    return Blueprint(src, [marked[i] for i in top], sum(bool(declarations(results[i])) for i in top), kept, unlisted)


def _content(
    document: str,
    now: records.Compiled,
    top: list[int],
    marked: list[tuple[bool, bool]],
    holder: Callable[[str], Result | None],
    known: dict[int, list[int]],
) -> str:
    """The blueprint's `content.tex`: the paper's headings and its results not inside another, in reading order, each with its proofs after it; a result's `\\label` (one made from its fingerprint where it has none), its `\\uses` from what its statement and each proof use, the statement's with what only its Lean names (`known`, from `implied`), and `\\leanok` where `marked` sets it."""
    results, prose = now.results, now.prose
    labels = {i: r.label or f"loom:{r.fingerprint}" for i, r in enumerate(results) if r.label or i in top}
    index = {id(r): i for i, r in enumerate(results)}

    def uses(i: int, mentions: Sequence[Mention], lean: Sequence[int] = ()) -> str:
        own = {k for m in mentions if m.kind == "uses" for k in m.keys}
        named = [index[id(t)] for m in mentions if m.kind in USES for k in m.keys if (t := holder(k)) is not None]
        named += lean
        keys = [labels[j] for j in dict.fromkeys(named) if j != i and j in labels and labels[j] not in own]
        return f"\\uses{{{', '.join(keys)}}}" if keys else ""

    heads = [(_where(prose.segments, h.file, h.span[0]), -1 - k) for k, h in enumerate(prose.headings) if h.name in resolve.RANKS]  # fmt: skip
    out = [f"% The results of {document}, written by loom from the paper and its records on each run.\n"]
    for _, n in sorted(heads + [(_where(prose.segments, results[i].file, results[i].span[0]), i) for i in top]):
        if n < 0:
            h = prose.headings[-1 - n]
            out.append(f"\n\\{h.name}{{{h.title}}}" + (f"\\label{{{h.label}}}" if h.label else "") + "\n")
            continue
        r, (stated, proved) = results[n], marked[n]
        lead = (
            ("" if r.label else f"\\label{{{labels[n]}}}")
            + uses(n, r.mentions, known.get(n, ()))
            + ("\\leanok" if stated else "")
        )
        out.append("\n" + _environment(r.env, r.text, lead))
        out += [_environment("proof", p.text, uses(n, p.mentions) + ("\\leanok" if proved else "")) for p in r.proofs]
        out += ["\\begin{proof}\\leanok\\end{proof}\n"] if proved and not r.proofs else []
    return "".join(out)


def _said(name: str, row: dict[str, Any] | None) -> str:
    """One declaration's Lean status: Lean's verdict, the speed and date of its check and whether it is current; or that no check has read it."""
    if row is None:
        return f"no Lean check has read {name}; loom lean check {name} reads it"
    now = "current" if row["current"] else "not current: lean/ changed since"
    return f"{lean.said(row, row['speed'])} ({row['speed']} check of {row['time'][:10]}, {now})"


def _plain(text: str) -> str:
    """A TeX text with its comments left out, an escaped `%` kept."""
    return _COMMENT.sub(lambda m: m[0] if m[0][0] == "\\" else "", text)


def _environment(env: str, text: str, lead: str) -> str:
    """An environment of the blueprint holding `text` as the paper writes it, less any `\\leanok`; `lead` after its note, where loom's `\\label`, `\\uses` and `\\leanok` go."""
    note = _NOTE.match(text)
    cut = note.end() if note else 0
    return f"\\begin{{{env}}}{text[:cut]}{lead}{_CLAIMS.sub('', text[cut:])}\\end{{{env}}}\n"


def _where(segments: list[tuple[str, int, int]], file: str, at: int) -> tuple[int, int]:
    """Where an offset of a file stands in the body's reading order."""
    return next((k for k, (f, a, b) in enumerate(segments) if f == file and a <= at <= b), len(segments)), at


def _macros(preamble: str) -> list[str]:
    """The paper's own definitions at the top level of a text of its preamble, a file its compile read or its own package (comments already left out), each as it writes it but for `\\newcommand`, `\\renewcommand` and `\\DeclareMathOperator`, which define their name whether or not the blueprint's packages do; leanblueprint's own macros left out."""
    out, depth, at = [], 0, 0
    for m in _DEFINES.finditer(preamble):
        if m.start() < at:
            continue
        depth, at, name = _depth(preamble, at, m.start(), depth), m.start(), m["a"] or m["b"]
        options = _OPTIONS.match(preamble, m.end())
        begins = preamble.find("{", m.end()) if m["how"] == "def" or not options else options.end()
        end = _group(preamble, begins)
        if depth or end < 0 or name in _OWN:
            continue
        made = preamble[m.start() : end]
        if m["how"] in ("newcommand", "renewcommand"):
            made = f"\\providecommand{{\\{name}}}{{}}" + re.sub(r"^\\(?:new|renew)", r"\\renew", made)
        elif m["how"] == "DeclareMathOperator":
            star = "*" if "*" in m[0] else ""
            made = f"\\providecommand{{\\{name}}}{{}}\\renewcommand{{\\{name}}}{{\\operatorname{star}{preamble[begins:end]}}}"
        out.append(made + "\n")
        at = end
    return out


def _depth(text: str, a: int, b: int, depth: int) -> int:
    """The brace depth at `b`, from `depth` at `a`; an escaped brace counts for none."""
    k = a
    while k < b:
        depth += {"{": 1, "}": -1}.get(text[k], 0) if text[k] != "\\" else 0
        k += 2 if text[k] == "\\" else 1
    return depth


def _group(text: str, at: int) -> int:
    """Where the brace group opening at `at` closes, past its `}`; -1 where none opens there or it never closes."""
    if at < 0 or at >= len(text) or text[at] != "{":
        return -1
    depth, k = 0, at
    while k < len(text):
        if text[k] == "\\":
            k += 2
            continue
        depth += {"{": 1, "}": -1}.get(text[k], 0)
        k += 1
        if depth == 0:
            return k
    return -1
