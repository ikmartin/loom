"""Map a selection made on the PDF back to the LaTeX source it came from.

The statement is chosen by where the selection sits on the page (from the sidecar's positions); the words are then aligned against that statement's source by a local alignment that lets source tokens which print nothing (\\mathcal, braces) pass for free. A span that touches a displayed formula grows to the whole display, and one that cuts inline math grows to the whole formula, so the quote is always whole LaTeX.
"""

import hashlib
import re
import subprocess
import unicodedata
from pathlib import Path

TL = "/usr/local/texlive/2024/bin/universal-darwin"
TOKEN = re.compile(r"\\[A-Za-z@]+|\\.|[^\W\d_]+|\d+|[^\s\w{}$&^_~\\]")
SYMBOLS = {
    "to": "→", "rightarrow": "→", "mapsto": "↦", "times": "×", "subseteq": "⊆", "subset": "⊂", "cap": "∩", "cup": "∪", "otimes": "⊗", "oplus": "⊕",
    "infty": "∞", "leq": "≤", "le": "≤", "geq": "≥", "ge": "≥", "in": "∈", "circ": "◦", "cdot": "·", "cong": "∼", "simeq": "≃", "sim": "∼", "partial": "∂",
    "neq": "≠", "ne": "≠", "pm": "±", "vee": "∨", "wedge": "∧", "bullet": "•", "ell": "ℓ", "varepsilon": "ε", "epsilon": "ε", "varphi": "ϕ", "phi": "φ",
}
GREEK = "alpha beta gamma delta zeta eta theta iota kappa lambda mu nu xi pi rho sigma tau upsilon chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Phi Psi Omega".split()
for g in GREEK:
    SYMBOLS[g] = unicodedata.lookup(("GREEK CAPITAL LETTER " if g[0].isupper() else "GREEK SMALL LETTER ") + g.upper().replace("LAMBDA", "LAMDA"))
DISPLAY = re.compile(r"\\\[.*?\\\]|\$\$.*?\$\$|\\begin\{(equation|align|gather|multline|flalign|alignat|eqnarray|displaymath)(\*?)\}.*?\\end\{\1\2\}", re.S)
KEYS = re.compile(r"\\(?:label|ref|eqref|cref|Cref|autoref|pageref|cite[a-zA-Z]*|begin|end|uses|lean)\*?(?:\[[^\]]*\])*(\{[^}]*\})")
COMMAND = re.compile(r"\\(?:ref|eqref|cref|Cref|autoref|pageref|cite[a-zA-Z]*)\*?(?:\[[^\]]*\])*\{[^}]*\}")
INLINE = re.compile(r"\\\(.*?\\\)|(?<!\\)\$[^$]+\$", re.S)


def norm(tok: str) -> str | None:
    """A token as the PDF's text layer would carry it; None for one that prints nothing of its own."""
    if tok.startswith("\\"):
        return SYMBOLS.get(tok[1:]) if tok[1:2].isalpha() else (tok[1] if tok[1] in "%&$#_{}" else None)
    t = unicodedata.normalize("NFKC", tok).lower()
    return t or None


def tokens(text: str, base: int = 0) -> list[tuple[str | None, int, int]]:
    """Source tokens with their offsets; the keys of labels, references and citations and the names of environments print nothing."""
    quiet = [m.span(1) for m in KEYS.finditer(text)]
    out = []
    for m in TOKEN.finditer(text):
        silent = any(a <= m.start() < b for a, b in quiet)
        out.append((None if silent else norm(m.group()), base + m.start(), base + m.end()))
    return out


def same(q: str, t: str) -> bool:
    """Equal, or a PDF glyph that stands for the source's symbol (old-arrows' fonts carry an arrow as "!")."""
    return q == t or (q == "!" and t == "→")


def blank_comments(text: str) -> str:
    return re.sub(r"(?<!\\)%[^\n]*", lambda m: " " * len(m.group()), text)


def align(query: list[str], target: list[tuple[str | None, int, int]]) -> list[tuple[int, int]]:
    """Smith-Waterman: every best-scoring run of target tokens for the query, as (first, last); more than one when the words recur."""
    m = len(query)
    if not m or not target:
        return []
    MATCH, MISS, GAP = 2, -1, -1
    prev = [0] * (m + 1)
    prev_start = [-1] * (m + 1)
    best, ends = 0, []
    for j, (t, _, _) in enumerate(target):
        cur, cur_start = [0] * (m + 1), [-1] * (m + 1)
        for i in range(1, m + 1):
            if t is None:  # a source token that prints nothing: carried for free
                cur[i], cur_start[i] = prev[i], prev_start[i]
                continue
            hit = same(query[i - 1], t)
            diag = prev[i - 1] + (MATCH if hit else MISS)
            up, left = cur[i - 1] + GAP, prev[i] + GAP
            v = max(0, diag, up, left)
            cur[i] = v
            if v == 0:
                cur_start[i] = -1
            elif v == diag:
                cur_start[i] = prev_start[i - 1] if prev_start[i - 1] >= 0 else j
            elif v == left:
                cur_start[i] = prev_start[i]
            else:
                cur_start[i] = cur_start[i - 1] if cur_start[i - 1] >= 0 else j
            if hit and v >= best and v > 0:
                if v > best:
                    best, ends = v, []
                ends.append((cur_start[i], j))
        prev, prev_start = cur, cur_start
    return sorted(set(ends))


def synctex_line(pdf: Path, page: int, x: float, y_top: float) -> tuple[str, int] | None:
    """The input file and line SyncTeX gives for a point on the page (big points from the top left)."""
    try:
        out = subprocess.run([f"{TL}/synctex", "edit", "-o", f"{page}:{x:.1f}:{y_top:.1f}:{pdf.name}"], cwd=pdf.parent, capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    f, ln = re.search(r"^Input:(.*)$", out, re.M), re.search(r"^Line:(\d+)$", out, re.M)
    return (Path(f.group(1)).name, int(ln.group(1))) if f and ln else None


def grow(text: str, start: int, end: int, base: int) -> tuple[int, int, bool]:
    """Widen [start, end) to whole displays, inline formulas and references it touches; says whether a display was taken."""
    took = False
    for rx, is_display in ((DISPLAY, True), (INLINE, False), (COMMAND, False)):
        for m in rx.finditer(text):
            a, b = base + m.start(), base + m.end()
            if a < end and b > start and not (is_display is False and a >= start and b <= end):
                start, end = min(start, a), max(end, b)
                took = took or is_display
    return start, end, took


def fingerprint(text: str) -> str:
    return hashlib.sha1(" ".join(text.split()).encode()).hexdigest()[:12]


def on_page(s: dict, page: int, y: float) -> bool:
    """Whether a selection at PDF height y on page lies in the statement's extent."""
    if "b" not in s or "e" not in s:
        return False
    b, e = s["b"], s["e"]
    top = b["y"] + 14 if page == b["page"] else 1e9
    bottom = e["y"] - 6 if page == e["page"] else -1e9
    return b["page"] <= page <= e["page"] and bottom <= y <= top


def line_offsets(src: str, first: int, last: int) -> tuple[int, int]:
    """Character offsets from the start of line `first` to the end of line `last`."""
    lines = src.splitlines(keepends=True)
    first, last = max(first, 1), min(last, len(lines))
    return sum(len(x) for x in lines[: first - 1]), sum(len(x) for x in lines[:last])


def resolve(paper_dir: Path, report: dict, page: int, x: float, y: float, text: str, pdf: Path) -> dict:
    query = [t for t in (norm(m.group()) for m in TOKEN.finditer(text)) if t]
    hits = [s for s in report["statements"] if on_page(s, page, y)]
    s = max(hits, key=lambda h: h["id"]) if hits else None  # the innermost: the one that begins last
    near = synctex_line(pdf, page, x, report["block"]["paperheight"] - y)
    file = s["file"] if s else (near[0] if near else report["statements"][0]["file"])
    src = (paper_dir / file).read_text(errors="replace")
    clean = blank_comments(src)
    # A statement is searched whole; prose first near the line SyncTeX names, then the whole file (a footnote prints far from where it is written).
    windows = [line_offsets(src, s["begin"], s["end"])] if s else ([line_offsets(src, near[1] - 30, near[1] + 30)] if near else []) + [(0, len(src))]
    for a, b in windows:
        target = tokens(clean[a:b], a)
        runs = align(query, target)
        if runs:
            span = {t for run in runs[:1] for t, _, _ in target[run[0]: run[1] + 1]}
            matched = sum(1 for q in query if q in span or (q == "!" and "→" in span))
            if matched * 2 >= len(query):
                break
    if not runs:
        return {"ok": False, "statement": s and s["printed"]}
    line_of = lambda off: src.count("\n", 0, off) + 1
    # Equal runs (the words recur in the statement): the one nearest the line SyncTeX gives for the selection.
    run = min(runs, key=lambda r: abs(line_of(target[r[0]][1]) - near[1]) if near and near[0] == file else 0)
    start, end = target[run[0]][1], target[run[1]][2]
    start, end, display = grow(clean[a:b], start, end, a)
    body = src[a:b] if s else ""
    return {
        "ok": True, "file": file,
        "statement": s and {"id": s["id"], "printed": s["printed"], "env": s["src_env"] or s["env"], "label": (s["labels"] or [None])[0], "fingerprint": fingerprint(body)},
        "start": start, "end": end, "line": line_of(start), "quote": src[start:end], "display": display,
        "words": len(query), "matched": matched, "runs": len(runs), "synctex": near,
    }
