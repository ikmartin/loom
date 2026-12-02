# /// script
# dependencies = ["pypdfium2"]
# ///
"""What a PDF prints as results, read from its text alone, against what the sidecar reports.

A head is a line that opens with a result word, an optional number or letter, an optional (note) and a period, set in a bold or slanted font other than the words after it on its line, or bold and alone on its line (an empty statement). Proofs are left out on both sides, since the PDF cannot tell `proof` from a theorem-like `pf`.
Usage: uv run truth.py <pdf> <report.json>
"""

import ctypes
import json
import re
import sys
from collections import Counter

import pypdfium2 as pdfium
import pypdfium2.raw as raw

WORDS = "Proposition-Definition|Lemma-Definition|Preliminary-Definition|Theorem|Lemma|Proposition|Corollary|Definition|Remark|Examples|Example|Construction|Notation|Conjecture|Claim|Question|Task|Idea|Exercise|Assumption|Discussion|Note|Problem"
HEAD = re.compile(r"[ \t]*(" + WORDS + r")(?:\s+([A-Z](?:\.\d+)*|\d+(?:\.\d+)*))?(?:\s*\(.{0,300}?\))?\.", re.S)

STYLED = re.compile(r"BX|TI|IT|SL|SC|Bold|Italic|Oblique", re.I)
BOLD = re.compile(r"BX|Bold", re.I)


def heads(pdf: str) -> list[tuple[int, str, float]]:
    out = []
    buf, n = ctypes.create_string_buffer(256), ctypes.c_int()
    for pno, page in enumerate(pdfium.PdfDocument(pdf), start=1):
        tp = page.get_textpage()
        chars, fonts = [], []
        for i in range(tp.count_chars()):
            chars.append(chr(raw.FPDFText_GetUnicode(tp.raw, i)))
            raw.FPDFText_GetFontInfo(tp.raw, i, buf, 256, ctypes.byref(n))
            fonts.append(buf.value.decode(errors="replace"))
        text = "".join(chars)
        start = 0
        for line in text.split("\n"):
            m = HEAD.match(text, start)
            if m:
                j = m.end()
                while j < len(text) and text[j] == " ":
                    j += 1
                head_font = fonts[m.start(1)]
                alone = j >= len(text) or text[j] in "\r\n"
                if (alone and BOLD.search(head_font)) or (not alone and STYLED.search(head_font) and fonts[j] != head_font):
                    out.append((pno, f"{m.group(1)} {m.group(2) or ''}".strip(), tp.get_charbox(m.start(1))[1]))
            start += len(line) + 1
    return out


def main() -> None:
    printed = heads(sys.argv[1])
    rep = json.load(open(sys.argv[2]))
    found = [(s["b"]["page"] if "b" in s else 0, s["printed"], s["b"]["y"] if "b" in s else 0) for s in rep["statements"] if s.get("name") != "Proof"]
    want, got = Counter(p for _, p, _ in printed), Counter(p for _, p, _ in found)
    missing, extra = want - got, got - want
    at = {(pg, name): y for pg, name, y in printed}
    same_page = [abs(at[(pg, name)] - y) for pg, name, y in found if (pg, name) in at]
    print(f"PDF prints {sum(want.values())} results; sidecar reports {sum(got.values())}; matched by printed name and number {sum((want & got).values())}, on the same page {len(same_page)}")
    if same_page:
        print(f"  outline top against the head's baseline: {sum(d <= 1 for d in same_page)} within 1pt, worst {max(same_page):.1f}pt")
    print("  printed, not reported:", sorted(missing.elements())[:20])
    print("  reported, not printed:", sorted(extra.elements())[:20])


if __name__ == "__main__":
    main()
