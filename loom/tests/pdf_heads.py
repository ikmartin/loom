"""What a PDF prints as results, read from its text alone: the check on TeX's report.

A head is a line that opens with a result word, an optional number or letter, an optional (note) and perhaps a period, set in a bold or slanted font other than the words after it on its line, or alone on its line (an empty statement). Proofs are left out, since the PDF cannot tell `proof` from a theorem-like `pf`. A paragraph head a paper sets in bold by hand (`\\textbf{Convention.}`) reads as a result; the caller names those.
"""

from __future__ import annotations

import ctypes
import re
from pathlib import Path

import pypdfium2 as pdfium  # type: ignore[import-untyped]
import pypdfium2.raw as raw  # type: ignore[import-untyped]

WORDS = (
    "Proposition-Definition|Lemma-Definition|Preliminary-Definition|Theorem|Lemma|Proposition|Corollary|Definition|Remark|"
    "Examples|Example|Construction|Notation|Conjecture|Claim|Question|Task|Idea|Exercise|Assumption|Discussion|Note|Problem|"
    "Hypothesis|Setting|Condition|Convention|Observation|Fact|Acknowledgements"
)
HEAD = re.compile(r"[ \t]*(" + WORDS + r")(?:\s+([A-Z](?:\.\d+)*|\d+(?:\.\d+)*)\b)?(?:\s*\(.{0,300}?\))?\.?", re.S)
STYLED = re.compile(r"BX|TI|IT|SL|SC|Bold|Medi|Italic|Ital|Oblique", re.I)


def printed(pdf: Path) -> list[tuple[int, str, float]]:
    """Each result head the PDF prints: its page, its name and number (`Lemma 3.2`), and its baseline in points from the page's foot."""
    out = []
    buf, n = ctypes.create_string_buffer(256), ctypes.c_int()
    for pno, page in enumerate(pdfium.PdfDocument(str(pdf)), start=1):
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
                font = fonts[m.start(1)]
                alone = j >= len(text) or text[j] in "\r\n"
                if STYLED.search(font) and (alone or fonts[j] != font):
                    out.append((pno, f"{m.group(1)} {m.group(2) or ''}".strip(), tp.get_charbox(m.start(1))[1]))
            start += len(line) + 1
    return out


def glyphs(pdf: Path) -> list[list[tuple[str, tuple[float, ...]]]]:
    """Each page's characters with their boxes, to a hundredth of a point: what a change that alters nothing on the page leaves equal."""
    out = []
    for page in pdfium.PdfDocument(str(pdf)):
        tp = page.get_textpage()
        out.append(
            [
                (chr(raw.FPDFText_GetUnicode(tp.raw, i)), tuple(round(v, 2) for v in tp.get_charbox(i)))
                for i in range(tp.count_chars())
            ]
        )
    return out
