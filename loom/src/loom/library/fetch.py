"""A work's documents: its TeX source, or its PDF, fetched from arXiv where the person's settings allow it, or a file of theirs attached, and either kept by hash in `.loom/library/documents/`; and the source unpacked again in loom's cache to be compiled.

A source is kept as one uncompressed tar of its files, names sorted and every owner, mode and time fixed, so the same source hashes alike however it came. Whatever comes in is unpacked by loom alone, never by a tool of the archive's choosing: regular files only, no link, no name outside its folder, and no more than `FILES` files or `TOTAL` bytes. Nothing fetched is run, but by a TeX compile inside the fence.
"""

from __future__ import annotations

import gzip
import io
import os
import posixpath
import shutil
import tarfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from loom import __version__, fence, person, records
from loom.library import bib, pdfs, store
from loom.library.node import Node

#: Where arXiv serves a paper's source, `<ARXIV>/e-print/<number>`; `STAND_IN` in the environment names a stand-in for a test or a check by hand, taken only on this machine's own address, so no one who sets the environment can send a fetch to another host.
ARXIV = "https://arxiv.org"
STAND_IN = "LOOM_ARXIV"
#: The most a fetch reads, and an unpacked source may hold, in bytes and files.
DOWNLOAD = 64 * 1024 * 1024
TOTAL = 256 * 1024 * 1024
FILES = 4000
#: Seconds a fetch may wait on arXiv.
TIMEOUT = 60


def stand_in(name: str = STAND_IN) -> str | None:
    """The stand-in `name` names in the environment, where it is an http address on this machine's own loopback; None otherwise."""
    named = os.environ.get(name, "")
    host = urllib.parse.urlsplit(named).hostname if named else None
    return named.rstrip("/") if host in ("127.0.0.1", "localhost", "::1") else None


def fetch(quilt: Path, work: str, *, by: str, base: str | None = None) -> str:
    """Fetch work `work`'s TeX source from arXiv and keep it as its `tex`.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    work : str
        The reference's id; its entry must state an arXiv number (`bib.arxiv`).
    by : str
        Who asked.
    base : str, optional
        arXiv's address; default `STAND_IN`'s where the environment sets it, else `ARXIV`.

    Returns
    -------
    str
        The source's hash.

    Raises
    ------
    records.Refused
        `fetch-off` where the person's `[library] fetch` is off; `no-arxiv` where the entry states no number; `fetch-failed` where arXiv did not answer with a source, which the log records.
    """
    number = _number(quilt, work)
    try:
        files = unpack(_download(f"{base or stand_in() or ARXIV}/e-print/{number}", DOWNLOAD), number.replace("/", "-") + ".tex")  # fmt: skip
    except (OSError, ValueError, urllib.error.URLError) as why:
        store.log(quilt, "fetched", by, work=work, arxiv=number, outcome="failed", why=str(why))
        raise records.Refused("fetch-failed", f"arXiv gave no TeX source for {number}: {why}") from None
    made = attach(quilt, work, pack(files), ".tar", by=by)
    store.log(quilt, "fetched", by, work=work, arxiv=number, outcome="fetched", tex=made)
    return made


def pdf(quilt: Path, work: str, *, by: str, base: str | None = None) -> str:
    """Fetch work `work`'s PDF from arXiv (`<ARXIV>/pdf/<number>`) and keep it as its `pdf`.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    work : str
        The reference's id; its entry must state an arXiv number.
    by : str
        Who asked.
    base : str, optional
        arXiv's address; default as `fetch`'s.

    Returns
    -------
    str
        The PDF's hash.

    Raises
    ------
    records.Refused
        As `fetch` refuses: `fetch-off`, `no-arxiv`, or `fetch-failed` where arXiv gave no PDF, which the log records.
    """
    number = _number(quilt, work)
    try:
        data = _download(f"{base or stand_in() or ARXIV}/pdf/{number}", pdfs.LARGEST)
        if not data.startswith(b"%PDF-"):
            raise ValueError("its answer is no PDF")
    except (OSError, ValueError, urllib.error.URLError) as why:
        store.log(quilt, "fetched", by, work=work, arxiv=number, outcome="failed", why=str(why), pdf=True)
        raise records.Refused("fetch-failed", f"arXiv gave no PDF of {number}: {why}") from None
    made = attach(quilt, work, data, ".pdf", by=by)
    store.log(quilt, "fetched", by, work=work, arxiv=number, outcome="fetched", pdf=made)
    return made


def _number(quilt: Path, work: str) -> str:
    """The arXiv number work `work`'s entry states, where the person's `[library] fetch` allows asking arXiv; refused (`fetch-off`, `no-arxiv`) otherwise."""
    if not person.read().settings["library"]["fetch"]:
        raise records.Refused(
            "fetch-off", "fetching from arXiv is off in your settings (Library), so loom fetches nothing"
        )
    ref = _reference(quilt, work)
    number = bib.arxiv(bib.read(ref.body)[0]) if bib.read(ref.body) else ""
    if not number:
        raise records.Refused("no-arxiv", f"{store.entry_key(ref.body)}'s entry states no arXiv number to fetch")
    return number


def _download(url: str, most: int) -> bytes:
    """What `url` answers, refused (`ValueError`) past `most` bytes."""
    request = urllib.request.Request(url, headers={"User-Agent": f"loom/{__version__}"})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as answer:  # noqa: S310 (an https address, or a test's)
        data: bytes = answer.read(most + 1)
    if len(data) > most:
        raise ValueError(f"arXiv's answer is over {most >> 20} MB")
    return data


def attach(quilt: Path, work: str, data: bytes, suffix: str, *, by: str) -> str:
    """Keep a document of work `work` by its hash, a PDF (`.pdf`) or a source as `pack` makes it (`.tar`), and name it in the reference's `pdf` or `tex`; its hash."""
    made = store.keep(quilt, data, suffix)
    name(quilt, work, "pdf" if suffix == ".pdf" else "tex", made, by=by)
    return made


def name(quilt: Path, work: str, key: str, made: str, *, by: str) -> None:
    """Name the document of hash `made`, kept already, in work `work`'s reference as its `key`, `pdf` or `tex`; '' for none."""
    ref = _reference(quilt, work)
    if getattr(ref, key) != made:
        lib, mine = store.load(quilt), store.written(quilt)
        own = mine.get(work, ("", ""))
        how = own[1] if own[0] == lib.hashes.get(work) else "attached"
        fields: dict[str, Any] = {"pdf": ref.pdf, "tex": ref.tex, key: made}
        store.write(quilt, [Node(ref.id, "reference", ref.body, **fields)], how=how, by=by)


def source(path: Path) -> bytes:
    """A source the person has at `path`, packed as the store keeps it: a folder, a `.tar`, `.tar.gz` or `.tgz`, or a lone `.tex` or `.gz`."""
    if path.is_dir():
        files = {}
        for p in sorted(path.rglob("*")):
            if p.is_symlink() or not p.is_file() or any(x.startswith(".") for x in p.relative_to(path).parts):
                continue
            files[p.relative_to(path).as_posix()] = p.read_bytes()
        return pack(_checked(files))
    return pack(unpack(path.read_bytes(), path.name.removesuffix(".gz")))


def unpack(data: bytes, name: str) -> dict[str, bytes]:
    """The files an archive holds, by path: a tar, gzipped or not, or a gzipped lone file, which is named `name`.

    Raises
    ------
    ValueError
        Where it holds a link, a device, a name outside its folder, more than `FILES` files or `TOTAL` bytes, or is a PDF or nothing loom reads as a source.
    """
    if data[:2] == b"\x1f\x8b":
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as z:
            data = z.read(TOTAL + 1)
        if len(data) > TOTAL:
            raise ValueError(f"it unpacks to over {TOTAL >> 20} MB")
    if data[:5] == b"%PDF-":
        raise ValueError("it is a PDF, not a TeX source")
    if not _tar(data):
        return _checked({name: data})
    files: dict[str, bytes] = {}
    total = 0
    with tarfile.open(
        fileobj=io.BytesIO(data), mode="r:"
    ) as tar:  # uncompressed: a gzip is undone above, within bounds
        for m in tar:
            if m.isdir():
                continue
            if not m.isreg():
                raise ValueError(f"it holds {m.name}, which is a link or a device, not a file")
            total += m.size
            if total > TOTAL:
                raise ValueError(f"it unpacks to over {TOTAL >> 20} MB")
            got = tar.extractfile(m)
            files[m.name] = got.read() if got else b""
            if len(files) > FILES:
                raise ValueError(f"it holds over {FILES} files")
    return _checked(files)


def pack(files: dict[str, bytes]) -> bytes:
    """An uncompressed tar of `files`, names sorted and every owner, mode and time fixed."""
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name in sorted(files):
            info = tarfile.TarInfo(name)
            info.size, info.mode, info.mtime = len(files[name]), 0o644, 0
            tar.addfile(info, io.BytesIO(files[name]))
    return out.getvalue()


def unpacked(quilt: Path, tex: str) -> Path:
    """The kept source of hash `tex` unpacked in loom's cache, once: its folder."""
    folder = fence.cache_dir() / "library" / tex.removeprefix("sha256:")[:16] / "src"
    if not (folder.parent / ".unpacked").is_file():
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        for name, data in unpack(store.document(quilt, tex, ".tar").read_bytes(), "main.tex").items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_bytes(data)
        (folder.parent / ".unpacked").write_text(tex, encoding="utf-8")
    return folder


def _checked(files: dict[str, bytes]) -> dict[str, bytes]:
    """`files` with each name made plain, refused where one leaves its folder or they hold too much."""
    out = {}
    for name, data in files.items():
        plain = posixpath.normpath(name.replace("\\", "/"))
        if name.startswith("/") or plain in (".", "..") or plain.startswith("../"):
            raise ValueError(f"it names {name!r}, a place outside its folder")
        out[plain] = data
    if sum(map(len, out.values())) > TOTAL or len(out) > FILES:
        raise ValueError(f"it holds over {FILES} files or {TOTAL >> 20} MB")
    return out


def _tar(data: bytes) -> bool:
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:"):
            return True
    except tarfile.TarError:
        return False


def _reference(quilt: Path, work: str) -> Node:
    ref = store.load(quilt).nodes.get(work)
    if ref is None or ref.kind != "reference":
        raise records.Refused("no-such-work", f"the library holds no work {work}")
    return ref
