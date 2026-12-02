"""Score how selections on a compiled paper's PDF map back to its source (`loom.pdfmap.pick`), as V002 measured its prototype: chosen selections against the source each should give, and unchosen ones.

Usage: uv run python tests/tools/selection/score.py OUT DOCUMENT [--seed N] [--show] [--no-macros]

OUT is a build's last good output (`tex.Build.out`, holding the PDF, its report and the sources it read) and DOCUMENT the main file's quilt-relative name. A selection is made as a reader's drag would make it, from the page's characters as pypdfium2 reads them: its text, and the middle of the box round its characters. Chosen cases (`CHOSEN`, relloc's) are right when the source is exactly what they expect; an unchosen selection, a seeded run of three to eight words in each result that ends on the page it begins on, is right when it maps into that result and its source holds every word of three letters or more it selected, in order (V002's measure); fairly right when it holds every such word the result's source holds anywhere, since a paper's macro (`\\St` printing `St`) or a citation's printed label (`[Rom05`) puts on the page a word no source holds.
"""

from __future__ import annotations

import argparse
import random
import re
import sys
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[3] / "src"))

import pypdfium2 as pdfium  # noqa: E402
import pypdfium2.raw as raw  # noqa: E402

from loom import markup, pdfmap, records  # noqa: E402

#: relloc's chosen selections, V002's: the page, the text a drag starts and ends on (after `after`, where given), and the source it must give, at `line` where given.
CHOSEN = [
    ("words with inline math", 5, "Let", "algebraic space", None, "Let \\(\\mathcal X\\) be a stack over a scheme \\(S\\) and let \\(G\\) be a group algebraic space", None),
    ("across a line, arrows printed as !", 5, "multiplication", "unit section", None, "multiplication of \\(G\\) and \\(e:S\\to G\\) its unit section", None),
    ("a citation and a label", 5, "[Rom05", "Let", "Definition 2.1.", "\\cite[Definition 2.1]{romagny_GroupActionsStacks2005}\n  \\label{defn:group-action-on-a-stack}\n  Let", None),
    ("words that recur in the statement", 5, "of", "-stacks", "2-morphism", "of \\(G\\)-stacks", 145),
    ("inside a displayed formula", 28, "∩", "∈", None, "\\begin{align}\\label{eqn:main-localization-formula-virtual-pullback-version}\n    e_T(N_1)\\cap (\\pi^T)^!_{\\mathbb E^!}(\\alpha) = j^!\\big(\\tilde \\pi^!_{\\widetilde{\\mathbb E}}(\\alpha)\\big) \\quad \\in A^T_*(M^T),\n  \\end{align}", None),
    ("a theorem's first words", 28, "For all", "we have", None, "For all \\(\\alpha\\in A^T_*(\\mathcal Z)\\), we have", None),
]  # fmt: skip


@dataclass
class Page:
    """A page's characters as a drag selects them, and each one's box."""

    text: str
    boxes: list[tuple[float, float, float, float]]


def read_pages(pdf: Path) -> list[Page]:
    out = []
    doc = pdfium.PdfDocument(pdf)
    for page in doc:
        tp = page.get_textpage()
        n = tp.count_chars()
        text = "".join(chr(raw.FPDFText_GetUnicode(tp.raw, i)) for i in range(n))
        out.append(Page(text, [tp.get_charbox(i) for i in range(n)]))
    doc.close()
    return out


def drag(page: Page, a: int, b: int) -> tuple[str, float, float]:
    """The text a drag over characters `a` to `b` selects, and the middle of their box."""
    boxes = [page.boxes[i] for i in range(a, b) if not page.text[i].isspace() and page.boxes[i][2] > page.boxes[i][0]]
    x = (min(q[0] for q in boxes) + max(q[2] for q in boxes)) / 2
    y = (min(q[1] for q in boxes) + max(q[3] for q in boxes)) / 2
    return page.text[a:b].replace("\r\n", "\n"), x, y


def flat(text: str) -> str:
    return " ".join(text.split())


def chosen(now: records.Compiled, pages: list[Page], known: pdfmap.Macros | None = None) -> list[tuple[str, bool, str]]:
    """Each chosen case: its name, whether it gave exactly the source it expects, and what it gave."""
    out = []
    for name, n, start, end, after, expect, line in CHOSEN:
        page = pages[n - 1]
        a = page.text.find(start, page.text.find(after) + len(after) if after else 0)
        b = page.text.find(end, a) + len(end)
        got = pdfmap.pick(now.results, now.report, n, *_point(page, a, b), known)
        quote = now.results[got.statement].text[got.span[0] : got.span[1]] if got and got.span else ""
        at = (
            now.results[got.statement].begin + now.results[got.statement].text.count("\n", 0, got.span[0])
            if got and got.span
            else None
        )
        out.append((name, flat(quote) == flat(expect) and (line is None or at == line), quote))
    return out


def _point(page: Page, a: int, b: int) -> tuple[float, float, str]:
    text, x, y = drag(page, a, b)
    return x, y, text


def sweep(
    now: records.Compiled, pages: list[Page], seed: int = 1, known: pdfmap.Macros | None = None
) -> list[tuple[str, bool, bool, str, str]]:
    """One unchosen selection in each result that ends on its head's page: its result, whether it mapped right and fairly right, what it selected and the source it gave."""
    rand = random.Random(seed)
    words = re.compile(r"[a-z]{3,}")
    out = []
    for k, r in enumerate(now.results):
        rep = r.report
        if rep is None or rep.start is None or rep.stop is None or rep.stop.page != rep.start.page:
            continue
        page = pages[rep.start.page - 1]
        top = rep.start.y + 8
        bottom = rep.stop.y - 2
        spans = [
            m.span()
            for m in re.finditer(r"\S+", page.text)
            if bottom <= (page.boxes[m.start()][1] + page.boxes[m.start()][3]) / 2 <= top
        ]
        if len(spans) < 3:
            continue
        i = rand.randrange(len(spans) - 2)
        j = min(len(spans) - 1, i + 2 + rand.randrange(6))
        text, x, y = drag(page, spans[i][0], spans[j][1])
        got = pdfmap.pick(now.results, now.report, rep.start.page, x, y, text, known)
        quote = now.results[got.statement].text[got.span[0] : got.span[1]] if got and got.span else ""
        inside = got is not None and got.statement == k
        held = set(words.findall(r.text.lower()))
        want = words.findall(text.lower())
        fair = inside and _in_order([w for w in want if w in held], quote)
        out.append((rep.printed, inside and _in_order(want, quote), fair, text, quote))
    return out


def _in_order(want: list[str], quote: str) -> bool:
    """Whether `quote`'s words of three letters or more hold `want`, in order."""
    n = 0
    for w in re.findall(r"[a-z]{3,}", quote.lower()):
        n += n < len(want) and w == want[n]
    return n == len(want)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out", type=Path)
    ap.add_argument("document")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--show", action="store_true", help="print every selection that mapped wrong")
    ap.add_argument("--no-macros", action="store_true", help="read the paper's macros as printing nothing")
    args = ap.parse_args()
    now = records.compiled(args.out, args.document)
    if now is None:
        sys.exit(f"no compile of {args.document} in {args.out}")
    pages = read_pages(args.out / f"{Path(args.document).stem}.pdf")
    stage = args.out.parent / "stage"
    known = (
        markup.macros(stage, [p.relative_to(stage).as_posix() for p in stage.rglob("*.sty")])
        if not args.no_macros
        else None
    )
    if Path(args.document).stem == "draft3":
        done = chosen(now, pages, known)
        print(f"chosen: {sum(ok for _, ok, _ in done)} of {len(done)} exact")
        for name, ok, quote in done:
            if not ok or args.show:
                print(f"  {'ok ' if ok else 'MISS'} {name}: {quote!r}")
    swept = sweep(now, pages, args.seed, known)
    right, fair = sum(s[1] for s in swept), sum(s[2] for s in swept)
    print(f"unchosen: {right} of {len(swept)} right, {fair} fairly right")
    for printed, ok, fairly, text, quote in swept:
        if not ok and args.show:
            print(f"  {'fair' if fairly else 'MISS'} {printed}: selected {flat(text)!r} gave {flat(quote)!r}")


if __name__ == "__main__":
    main()
