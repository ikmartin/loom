"""The person's folder of PDFs (`[library] folder` in their own settings), scanned on their act for the works that lack a PDF, and each match proposed in Review until Copy keeps it as a dropped PDF is kept (`fetch.attach`) or Not this sets it aside (`ASIDE` in the library's log, which Decided can take back, `RESTORED`).

Loom only reads the folder: it follows no link, takes a file as a PDF by its first bytes alone, never reads a file's name as evidence, and writes nothing of the folder into the quilt. Each file is read once for as long as its size and time hold, in loom's cache (`CACHE`); what matched for a quilt is kept beside it (`_found`), so a match is proposed only while its file stands, the folder is still the person's, and its work still lacks a PDF.

Only what a file says of itself counts: an arXiv number or DOI in its metadata, in arXiv's margin stamp, or opening a line of the top block of its first page (`_top`: the lines before an Abstract, Introduction, Contents or References, at most `TOP`), never one it cites further down or in a sentence. A first page that reads as a contents page or a reference list (`_listing`), or whose top block names an erratum or addendum, offers neither ids nor titles from its page. A match is such an id equal to the entry's, or the entry's whole title of at least three words between line breaks of that top block, or as the PDF's whole title field, with its first author's surname in the top block or the PDF's author field.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import threading
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium

from loom import door, fence, pdfmap, person, records
from loom.library import bib, find, node, store

#: The library's log events: a work's PDF set aside by Not this, and that taken back from Decided.
ASIDE, RESTORED = "set-aside", "set-aside-taken-back"
#: The largest PDF loom keeps, in bytes; one larger is never proposed.
LARGEST = 128 * 1024 * 1024
#: Where each file read is remembered, under loom's cache, by its path with its size and time; `READING` marks the shape a reading has, one of another shape being read again.
CACHE, READING = Path("library") / "pdfs.json", 2
#: Files read between two saves of the cache, so a scan cut short keeps what it read.
SAVE = 300
#: The most lines of a first page that its top block holds.
TOP = 25
#: The fewest words a title matched on the page holds; one the PDF's title field gives whole may be shorter.
WORDS = 3
_NUMBER = r"(\d{4}\.\d{4,5}|[a-z-]+(?:\.[a-z]{2})?/\d{7})(v\d+)?"
_ARXIV = re.compile(rf"arxiv(?:\.org/(?:abs|pdf)/|\s*:\s*|\s+){_NUMBER}", re.I)
_STAMP = re.compile(rf"arxiv:\s*{_NUMBER}\s*\[[^\]]+\]", re.I)
_DOI = re.compile(r"\b10\.\d{4,9}/[^\s\"<>]+")
_HEAD = re.compile(r"\s*(?:[\dIVX]+\.?\s+)?(?:abstract\b|(?:introduction|(?:table of )?contents|references|bibliography)\s*(?:[.:—-]|$))", re.I)  # fmt: skip
_OWN = re.compile(r"\s*(?:arxiv\s*:|doi\b|https?://(?:dx\.)?doi\.org/|https?://arxiv\.org/|10\.\d)", re.I)
_AMENDS = re.compile(r"\b(?:errat(?:um|a)|corrigend(?:um|a)|addend(?:um|a))\b", re.I)
#: A PDF's title field that names a file or a program, not a paper; and a word that says a line is an affiliation, not names.
_JUNK = re.compile(r"\.(?:dvi|docx?|pdf|tex|ps|indd)\b|^(?:microsoft word|untitled)\b", re.I)
_PLACE = re.compile(r"\b(?:universi\w+|department|dept|institut\w*|school|college|laborator\w+|faculty|cent(?:re|er)|academy|abstract|e-?mail)\b|@", re.I)  # fmt: skip
#: The volume, year and pages of a journal's running head, where the lines before them break its name.
_VOLUME = re.compile(r"\s*\d+\s*\(\d{4}\)\s*\d+\s*[-–—]\s*\d+")
#: The small words a surname may begin with.
PARTICLES = frozenset("van von der den de da di du del della la le dos das ter zu y".split())
_ENTRY = re.compile(r"\s*\[\d+\]|.*(?:\.\s*){3,}\d+\s*$")


class Job:
    """A scan running in the background for one quilt: its `phase` (`reading` the folder's files, then `matching` them to the works), how far it is (`seen` of `total` files) and what the last one said (`said`: `scan`'s counts, or a refusal's `error`, `message` and the `folder` it named)."""

    def __init__(self) -> None:
        self.running, self.phase, self.seen, self.total = False, "", 0, 0
        self.said: dict[str, Any] | None = None
        self._lock = threading.Lock()

    def start(self, quilt: Path) -> bool:
        """Start a scan of the folder for `quilt`; False where one runs already."""
        with self._lock:
            if self.running:
                return False
            self.running, self.phase, self.seen, self.total, self.said = True, "reading", 0, 0, None
        threading.Thread(target=self._run, args=(quilt,), name="loom-scan", daemon=True).start()
        return True

    def _run(self, quilt: Path) -> None:
        named = folder()
        try:
            self.said = scan(quilt, job=self)
        except records.Refused as no:
            self.said = {"error": no.code, "message": str(no), "folder": shown(named) if named else ""}
        except Exception as why:  # noqa: BLE001 -- whatever stops a scan, the person hears of it
            self.said = {"error": "unreadable", "message": f"{type(why).__name__}: {why}", "folder": shown(named) if named else ""}  # fmt: skip
        finally:
            self.running = False

    def state(self) -> dict[str, Any]:
        return {"running": self.running, "phase": self.phase, "seen": self.seen, "total": self.total, "said": self.said}


_JOBS: dict[str, Job] = {}


def job(quilt: Path) -> Job:
    """The one scan job of `quilt`, for as long as this process runs."""
    return _JOBS.setdefault(str(quilt.resolve()), Job())


def folder() -> Path | None:
    """The person's folder of PDFs, `~` written out; None where they name none."""
    named = str(person.read().settings["library"]["folder"]).strip()
    return Path(named).expanduser() if named else None


def shown(path: Path) -> str:
    """`path` under the person's home folder as `~/…`."""
    home = Path.home()
    return f"~/{path.relative_to(home).as_posix()}" if path.is_relative_to(home) else str(path)


def scan(quilt: Path, *, job: Job | None = None) -> dict[str, Any]:
    """Scan the person's folder for PDFs of the quilt's works that lack one.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    job : Job, optional
        Told the phase, how many files there are and how many are looked at, as the scan goes.

    Returns
    -------
    dict
        The folder as the person reads it, the `files` looked at, those `read` anew, the `pdfs` among them all, the matches `proposed` now, and the works that lack a PDF with none proposed (`missing`).

    Raises
    ------
    records.Refused
        `no-folder` where the person names none; `no-such-folder` where it is not a folder.
    """
    root = folder()
    if root is None:
        raise records.Refused("no-folder", "name a folder of PDFs in Settings › Library first")
    if not root.is_dir():
        raise records.Refused("no-such-folder", f"{shown(root)} is no folder")
    root = root.resolve()
    paths = _walk(root)
    if job is not None:
        job.total = len(paths)
    cache, fresh, readings = _load(fence.cache_dir() / CACHE), 0, {}
    cache = {k: v for k, v in cache.items() if v.get("reading") == READING or not Path(k).is_relative_to(root)}
    for p in paths:
        with contextlib.suppress(OSError):
            st = p.stat()
            got = cache.get(str(p))
            if not got or got.get("size") != st.st_size or got.get("mtime") != st.st_mtime_ns:
                got = cache[str(p)] = {"reading": READING, "size": st.st_size, "mtime": st.st_mtime_ns, **_read(p, st.st_size)}  # fmt: skip
                fresh += 1
                if fresh % SAVE == 0:
                    _save(fence.cache_dir() / CACHE, cache)
            readings[str(p)] = got
        if job is not None:
            job.seen += 1
    kept = {k: v for k, v in cache.items() if not Path(k).is_relative_to(root)}
    _save(fence.cache_dir() / CACHE, kept | readings)
    if job is not None:
        job.phase = "matching"
    lib = store.load(quilt)
    works = _wanting(quilt, lib)
    wanted = [(w.id, x) for w in works if (x := wants(w))]
    shows = ("heading", "pages", "version")
    matches = {(w, r["hash"]): {"work": w, "pdf": r["hash"], "file": f, **{k: r.get(k) for k in shows}, **m} for w, x in wanted for f, r in readings.items() if r.get("pdf") and (m := match(x, r))}  # fmt: skip
    _save(_found(quilt), {"folder": str(root), "matches": sorted(matches.values(), key=lambda m: (m["work"], m["file"]))})  # fmt: skip
    standing = proposals(quilt)
    said = {"folder": shown(root), "files": len(paths), "read": fresh, "pdfs": sum(bool(r.get("pdf")) for r in readings.values())}  # fmt: skip
    return said | {"proposed": len(standing), "missing": len({w.id for w in works} - {p["work"] for p in standing})}


def proposals(quilt: Path) -> list[dict[str, Any]]:
    """The matches the last scan of the person's folder, as it is named now, found that wait for the person: their work still lacks a PDF, their file stands, and Not this has not set them aside. Each says its `work`, its `pdf` by hash, its `file` and its path inside the folder (`inside`), the file's own `heading`, `pages` and arXiv `version`, how it matched (`how`: `arxiv`, `doi` or `title`, and `what`), the other works its file matches (`also`) and the other files its work matches (`rivals`)."""
    found, named = _load(_found(quilt)), folder()
    if named is None or found.get("folder") != str(named.resolve()):
        return []
    lib, gone = store.load(quilt), aside(quilt)
    out = []
    for m in found.get("matches", []):
        w = lib.nodes.get(m.get("work", ""))
        if w is not None and w.kind == node.REFERENCE and not w.pdf and (m["work"], m["pdf"]) not in gone and Path(m["file"]).is_file():  # fmt: skip
            out.append({**m, "inside": Path(m["file"]).relative_to(found["folder"]).as_posix()})
    for m in out:
        m["also"] = [x["work"] for x in out if x["pdf"] == m["pdf"] and x["work"] != m["work"]]
        m["rivals"] = len({x["pdf"] for x in out if x["work"] == m["work"]}) - 1
    return out


def aside(quilt: Path) -> dict[tuple[str, str], str]:
    """The PDFs Not this set aside and Decided has not taken back, by work and hash: when each was set aside."""
    out: dict[tuple[str, str], str] = {}
    for e in store.events(quilt):
        pair = (str(e.get("work")), str(e.get("pdf")))
        if e.get("event") == ASIDE:
            out[pair] = str(e.get("time", ""))
        elif e.get("event") == RESTORED:
            out.pop(pair, None)
    return out


def proposed(quilt: Path, work: str, pdf: str) -> dict[str, Any]:
    """The proposal of PDF `pdf` for work `work`; refused (`no-such-proposal`) where none waits."""
    got = next((m for m in proposals(quilt) if m["work"] == work and m["pdf"] == pdf), None)
    if got is None:
        raise records.Refused("no-such-proposal", "loom proposes no such PDF for this work now")
    return got


def copied(quilt: Path, work: str, pdf: str) -> bytes:
    """The bytes of the PDF proposed for `work`, read again; refused (`changed`) where the file no longer has the hash it was proposed by."""
    data = Path(proposed(quilt, work, pdf)["file"]).read_bytes()
    if node.digest(data) != pdf:
        raise records.Refused("changed", "the file changed since loom read it; scan again")
    return data


def set_aside(quilt: Path, work: str, pdf: str, *, by: str, back: bool = False) -> None:
    """Not this: PDF `pdf` is not proposed for work `work` again; with `back`, Decided takes that back, refused (`no-such-record`) where it is not set aside."""
    if back and (work, pdf) not in aside(quilt):
        raise records.Refused("no-such-record", "that PDF is not set aside")
    if not back:
        proposed(quilt, work, pdf)
    store.log(quilt, RESTORED if back else ASIDE, by, work=work, pdf=pdf)


def wants(work: node.Node) -> dict[str, Any] | None:
    """What a work's entry is matched by: its arXiv number and DOI (`ids`), its title's words and its first author's surname's; None for a body that holds no entry."""
    entries = bib.read(work.body)
    if not entries:
        return None
    e = entries[0]
    ids = {k: v for k, v in (("arxiv", _arxiv(bib.arxiv(e))), ("doi", _doi(e.fields.get("doi", "")))) if v}
    return {"ids": ids, "title": words_of(e.fields.get("title", "")), "said": e.fields.get("title", ""), "surname": words_of(surname_of(e.fields.get("author", "")))}  # fmt: skip


def match(want: dict[str, Any], reading: dict[str, Any]) -> dict[str, str] | None:
    """How a file read (`_read`) matches a work's entry as `wants` gives it: `how` (`arxiv`, `doi`, `title`) and `what` matched; None where it does not."""
    ids = set(reading.get("ids", []))
    for how, what in want["ids"].items():
        if f"{how}:{what}" in ids:
            return {"how": how, "what": what}
    title, surname, lines = want["title"], want["surname"], reading.get("top", [])
    field = reading.get("title", "").split()
    if not title or not surname or f" {' '.join(title)} " not in f" {' '.join(lines)} | {' '.join(field)} ":
        return None  # cheaply, before the words are compared
    if field != title and _run(field, title, None):  # the PDF names itself by a longer title holding this one
        return None
    words, breaks = " ".join(lines).split(), {0}
    for line in lines:
        breaks.add(max(breaks) + len(line.split()))
    named = _run(words, surname, None) or _run(reading.get("author", "").split(), surname, None)
    if named and (field == title or (len(title) >= WORDS and _run(words, title, breaks))):
        return {"how": "title", "what": want["said"]}
    return None


def _run(words: list[str], want: list[str], breaks: set[int] | None) -> bool:
    """Whether `want` stands in `words` as a run, beginning and ending at `breaks` where they are given."""
    k = len(want)
    return any(words[i : i + k] == want and (breaks is None or {i, i + k} <= breaks) for i in range(len(words) - k + 1))


def _read(path: Path, size: int) -> dict[str, Any]:
    """What a file says of itself, for matching and for Review: whether it is a PDF by its first bytes, its hash and pages, its own arXiv numbers and DOIs (`ids`) and arXiv version, its title and author fields' words, its first page's top block as words (`top`), and its title as it prints (`heading`)."""
    with path.open("rb") as f:
        if f.read(5) != b"%PDF-" or size > LARGEST:
            return {"pdf": False}
        f.seek(0)
        h = hashlib.sha256()
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    got = said(path)
    words = {k: " ".join(words_of(got[k])) for k in ("title", "author")}
    top = [" ".join(w) for x in got["top"] if (w := words_of(x))]
    heading = got["title"].strip() or _heading(got["top"])
    return {"pdf": True, "hash": f"sha256:{h.hexdigest()}", **got, **words, "top": top, "heading": heading}


def said(source: Path | bytes) -> dict[str, Any]:
    """What a PDF says of itself, as it says it: its `pages`, its own arXiv numbers and DOIs (`ids`) and arXiv `version`, its `title` and `author` fields, and the lines of its first page's top block (`top`); nothing of each where it does not open."""
    out: dict[str, Any] = {"pages": 0, "ids": [], "version": "", "title": "", "author": "", "top": []}
    with pdfmap.PDFIUM:
        try:
            doc = pdfium.PdfDocument(source)
        except pdfium.PdfiumError:
            return out
        try:
            meta, out["pages"] = doc.get_metadata_dict(), len(doc)
            text = doc[0].get_textpage().get_text_range() if len(doc) else ""
        except pdfium.PdfiumError:
            meta, text = {}, ""
        finally:
            doc.close()
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    stamp = next((m for x in lines if (m := _STAMP.search(x))), None)
    top = [] if _listing(lines) else [x for x in _top(lines) if not _STAMP.search(x)]
    if head := next((i for i, x in enumerate(top[:5]) if _VOLUME.match(x)), 0):
        if all(len(x.split()) <= 3 for x in top[:head]):  # a journal's running head broken over lines, no title
            top = top[head + 1 :]
    if any(_AMENDS.search(x) for x in top):  # an erratum or addendum names the paper it amends, not itself
        top = []
    own = "\n".join([*(meta.get(k, "") for k in ("Title", "Subject", "Keywords")), *(x for x in top if _OWN.match(x))])
    ids = {f"arxiv:{_arxiv(m[1])}" for m in _ARXIV.finditer(own)} | {f"doi:{_doi(m[0])}" for m in _DOI.finditer(own)}
    out |= {"ids": sorted(ids | ({f"arxiv:{_arxiv(stamp[1])}"} if stamp else set())), "version": (stamp[2] or "") if stamp else ""}  # fmt: skip
    return out | {"title": meta.get("Title", ""), "author": meta.get("Author", ""), "top": top}


def printed(told: dict[str, Any]) -> tuple[str, str]:
    """The title and the authors, as BibTeX writes them, that a PDF's own fields (`said`) or else its first page's top block gives, for the person to check; '' for either it does not.

    On the page the title is the lines from its heading to the first line that is names alone, and the authors that line and those like it after it.
    """
    top, title = told["top"], " ".join(told["title"].split())
    if len(title.split()) < 2 or _JUNK.search(title):
        title = ""
    start = next((i for i, x in enumerate(top) if x.startswith(_heading(top)[:20])), 0)
    first = next((i for i in range(start + 1, min(start + 5, len(top))) if _names(top[i])), None)
    authors = _names(told["author"])
    if first is not None:
        title = title or " ".join(top[start:first])
        for x in top[first:] if not authors else ():
            if not (more := _names(x)):
                break
            authors += more
    return re.sub(r"[{}\\]|[*†‡∗⋆]+$", "", title or _heading(top)), " and ".join(authors)


def _names(line: str) -> list[str]:
    """The people's names a line holds, footnote marks and a leading "by" dropped; [] for a line that is not names alone, each of two to five words, capitalised but for a particle."""
    plain = re.sub(r"[*†‡§¶∗⋆\d{}\\]+", " ", re.sub(r"^\s*by\s+", "", line, flags=re.I))
    names = [" ".join(x.split()) for x in re.split(r"\s+and\s+|\s*[&,;·]\s*", plain, flags=re.I) if x.strip()]
    ok = all(2 <= len(n.split()) <= 5 and not _PLACE.search(n) and all(w[0].isupper() or w in PARTICLES for w in n.split()) for n in names)  # fmt: skip
    return names if ok else []


def _heading(top: list[str]) -> str:
    """A first page's title as it prints: its first line of two words or more and few digits, which a journal's running head has, with the next where it ends on a word that carries on."""
    at = next((i for i, x in enumerate(top) if len(x.split()) > 1 and sum(c.isdigit() for c in x) < 3), None)
    if at is None:
        return ""
    on = at + 1 < len(top) and top[at].split()[-1].lower() in {
        "a",
        "an",
        "and",
        "for",
        "in",
        "of",
        "on",
        "the",
        "to",
        "with",
    }
    return " ".join(top[at : at + 1 + on])


def _top(lines: list[str]) -> list[str]:
    """A first page's top block: its lines before the first that heads an Abstract, Introduction, Contents or References, at most `TOP`."""
    out = []
    for x in lines[:TOP]:
        if _HEAD.match(x):
            break
        out.append(x)
    return out


def _listing(lines: list[str]) -> bool:
    """Whether a first page reads as a contents page or a reference list: three of its lines open with `[n]` or end in dots and a page number."""
    return sum(bool(_ENTRY.match(x)) for x in lines) >= 3


def _walk(root: Path) -> list[Path]:
    """Every regular file under `root`, no link followed or read, hidden names passed over, in order."""
    out = []
    for at, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and not os.path.islink(os.path.join(at, d)))
        out += [Path(at, n) for n in sorted(names) if not n.startswith(".") and not os.path.islink(os.path.join(at, n))]
    return [p for p in out if p.is_file()]


def _wanting(quilt: Path, lib: store.Library) -> list[node.Node]:
    """The works the Library lists that lack a PDF: none a digest took from another work's bibliography alone."""
    made = store.written(quilt)
    return [w for w in lib.works() if not w.pdf and made.get(w.id, ("", ""))[1] != "extracted"]


def surname_of(authors: str) -> str:
    """The first author's surname, as BibTeX writes the field: `Last, First` or `First Last`, braces kept whole."""
    first = re.split(r"\s+and\s+", authors.strip(), maxsplit=1)[0]
    parts, depth, cut = [], 0, 0
    for i, c in enumerate(first + " "):
        depth += (c == "{") - (c == "}")
        if depth == 0 and c in ", ":
            parts.append((first[cut:i], c))
            cut = i + 1
    if any(c == "," for _, c in parts):
        return " ".join(p for p, _ in parts[: next(i for i, (_, c) in enumerate(parts) if c == ",") + 1])
    named = [p for p, _ in parts if p]
    return named[-1] if named else ""


def words_of(text: str) -> list[str]:
    """A text's words as a title or a name is compared by them, `&` one of them."""
    return find.plain(re.sub(r"\\?&", " and ", text), commands=False).split()


def _arxiv(number: str) -> str:
    return re.sub(r"v\d+$", "", number.strip().lower())


def _doi(doi: str) -> str:
    doi = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", doi.strip(), flags=re.I)
    return doi.rstrip(".,;:)]}'").lower()


def _found(quilt: Path) -> Path:
    """Where the last scan's matches for `quilt` are kept, in loom's cache."""
    return fence.cache_dir() / "library" / "found" / f"{hashlib.sha256(str(quilt.resolve()).encode()).hexdigest()[:16]}.json"  # fmt: skip


def _load(path: Path) -> dict[str, Any]:
    try:
        got = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def _save(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}{door.TEMP}")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, path)
