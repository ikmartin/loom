"""Text normalisation and hashing.

Own text is hashed after: comment lines that are not directives removed, trailing whitespace stripped, tabs to spaces, blank runs collapsed, newlines normalised. A child cut out of a parent's region leaves a `% !LOOM child: KEY` line so structural changes change the hash.
"""

from __future__ import annotations

import hashlib
import re

from loom.scan.memo import Memo

_DIRECTIVE = re.compile(r"^\s*%\s*!LOOM\b")


def normalize(text: str) -> str:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out: list[str] = []
    blank = False
    for raw in lines:
        line = raw.replace("\t", "    ").rstrip()
        stripped = line.lstrip()
        if stripped.startswith("%") and not _DIRECTIVE.match(line):
            continue
        if not line:
            if out and not blank:
                out.append("")
            blank = True
            continue
        blank = False
        out.append(line)
    while out and out[-1] == "":
        out.pop()
    return "\n".join(out) + "\n" if out else ""


def sha256(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def hash_text(text: str) -> str:
    """`sha256` of `text` normalised, made once for each text while builds ask for it (`_hashed`): a save hashes every key's own text again, and a word changes one or two.

    Keyed by a digest of the text, so the memo names a key's whole text without holding it; a lone surrogate, which only a comment line `normalize` drops can carry into a hash, is digested as it stands.
    """
    return _hashed.get(
        hashlib.blake2b(text.encode("utf-8", "surrogatepass"), digest_size=16).digest(), lambda: sha256(normalize(text))
    )


#: Each text's hash, by a digest of the text.
_hashed: Memo[bytes, str] = Memo(built=True)


def child_marker(key: str) -> str:
    return f"% !LOOM child: {key}\n"


def _without_names(text: str) -> str:
    """`text` without its display-name directives, which `mathematical_hash` leaves out; one inside a protected range stays."""
    from loom.scan.source import _protected_ranges

    protected = _protected_ranges(text)
    pattern = re.compile(r"^[ \t]*%[ \t]*!LOOM[ \t]+name[ \t]*:[^\r\n]*(?:\r?\n|$)", re.M)
    return pattern.sub(lambda m: m.group() if any(a <= m.start() < b for a, b in protected) else "", text)


def mathematical_hash(text: str) -> str:
    """Hash a node's mathematics without its display-name directives; source snapshots retain them."""
    return hash_text(_without_names(text))


def words_hash(text: str) -> str:
    """`mathematical_hash` with the spaces inside each paragraph folded, so a line broken anew, which TeX reads as a space, changes nothing; a blank line, which ends a paragraph, still does."""
    paragraphs = (" ".join(p.split()) for p in re.split(r"\n[ \t]*\n", normalize(_without_names(text))))
    return sha256("\n\n".join(p for p in paragraphs if p))


def pair_hash(text: str) -> str:
    """The hash compare pairs by: `mathematical_hash` with every derived label made plain, so an agent document's copy of a node it has not changed hashes as its counterpart does."""
    from loom.scan.labels import rename_labels

    return mathematical_hash(rename_labels(text, plain=True))
