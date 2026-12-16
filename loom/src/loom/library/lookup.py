"""What names a work, recognised without the network, and its details, asked of the one service that has them: an arXiv number of arXiv's API, a DOI of doi.org, each only while the person's settings allow it (`[library] fetch` and `doi`).

A request says the identifier, loom and its version, and nothing else. doi.org answers by sending the request on to the DOI's registry: loom follows it to https addresses alone, never to one on this machine or a private network, and reads an answer only within `MOST` bytes and `SECONDS`. What a service answers is text to be checked, never trusted: its markup is dropped and its braces balanced before it is set in an entry.
"""

from __future__ import annotations

import html
import http.client
import ipaddress
import itertools
import json
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any

from loom import __version__, person
from loom.library import bib, pdfs
from loom.library.fetch import stand_in

#: The services, and what names a stand-in for doi.org, as `fetch.STAND_IN` does arXiv's, taken on this machine's own address alone.
ARXIV = "https://export.arxiv.org"
DOI = "https://doi.org"
DOI_STAND_IN = "LOOM_DOI"
#: The most bytes an answer may hold, and the seconds it may take.
MOST, SECONDS = 4 * 1024 * 1024, 30
#: The most numbers arXiv is asked for at once.
BATCH = 50
#: The most characters of a title it gives that are kept.
TITLE = 1000
#: The setting each kind of identifier is looked up under.
SWITCH = {"arxiv": "fetch", "doi": "doi"}

_NUMBER = r"(?:\d{2}(?:0[1-9]|1[0-2])\.\d{4,5}|[a-z][a-z-]*(?:\.[a-z]{2})?/\d{7})(?:v\d+)?"
_ARXIV = re.compile(rf"(?:arxiv:\s*|(?:https?://)?(?:www\.|export\.)?arxiv\.org/(?:abs|pdf|html|e-print)/)?({_NUMBER})(?:\.pdf)?/?(?:[?#]\S*)?(?:\s*\[[\w.-]+\])?", re.I)  # fmt: skip
_DOI = re.compile(r"(?:doi:?\s*|(?:https?://)?(?:dx\.|www\.)?doi\.org/)?(10\.\d{4,9}/\S+)", re.I)
#: Where a list of identifiers breaks: at a space, unless a label stands before it, and at a comma or semicolon an identifier follows.
_BREAK = re.compile(rf"(?<!arxiv:)(?<!doi:)\s+|[,;]\s*(?=(?:https?:|doi|arxiv|10\.\d{{4}}|{_NUMBER}))", re.I)
#: What is written as an identifier, whether or not it is one.
_LIKE = re.compile(
    r"(?=.*\d)(?:.*\barxiv(?:\.org/|:)|.*\bdoi(?:\.org/|:)|.*\b10\.\d{4,9}/|\W*\d{4}\.\d{3,6}(?:v\d+)?\W*$)", re.I
)
_TAG = re.compile(r"</?(?:\w+:)?[a-z][a-z0-9]*(?:\s[^<>]*)?/?>", re.I)
_ATOM = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom"}
_TYPES = {"article-journal": "article", "journal-article": "article", "book": "book", "monograph": "book", "chapter": "incollection", "book-chapter": "incollection", "paper-conference": "inproceedings", "proceedings-article": "inproceedings", "thesis": "phdthesis", "dissertation": "phdthesis", "report": "techreport"}  # fmt: skip


def recognise(text: str) -> tuple[str, str] | None:
    """What one identifier, bare, labelled or a link, names: `arxiv` and the number with any version, or `doi` and the DOI; None for anything else. A DOI arXiv mints is its number."""
    text = text.strip().strip("<>\"'").lstrip("([")
    if m := _ARXIV.fullmatch(text) or _ARXIV.fullmatch(text.rstrip(".,;:)]")):
        return "arxiv", re.sub(r"(?<=[a-z])\.[a-z]{2}(?=/)", "", m[1].lower())
    if not (m := _DOI.fullmatch(urllib.parse.unquote(text) if "doi.org/" in text.lower() else text)):
        return None
    doi = m[1]
    while doi[-1] in ".,;:" or any(doi[-1] == b and doi.count(b) > doi.count(a) for a, b in ("()", "[]", "{}")):
        doi = doi[:-1]
    if doi.lower().startswith(bib.MINTED):
        return recognise(doi[len(bib.MINTED) :])
    return ("doi", doi) if re.fullmatch(r"10\.\d{4,9}/[^\s{}\\%\x00-\x1f]+", doi) else None


def identifiers(text: str) -> tuple[list[tuple[str, str]], list[str]]:
    """Every identifier a text holds, each once, in order; and each line that holds none, with what is written as one on any other line and is none."""
    found: dict[tuple[str, str], None] = {}
    other = list[str]()
    for line in filter(None, map(str.strip, text.splitlines())):
        parts = [(part, recognise(part)) for part in _BREAK.split(line) if part]
        got = [g for _, g in parts if g]
        found.update(dict.fromkeys(got))
        other += [part for part, g in parts if not g and _LIKE.match(part)] if got else [line]
    return list(found), other


def look_up(kind: str, values: list[str]) -> list[tuple[str, str, dict[str, str]]]:
    """Ask the service for the details of identifiers of one kind, as `recognise` gives them.

    Parameters
    ----------
    kind : str
        `arxiv` or `doi`.
    values : list of str
        The identifiers; arXiv is asked for up to `BATCH` at once, doi.org for one at a time.

    Returns
    -------
    list of tuple
        For each, in order: `found`, `off` (the person's settings allow no request, and none was made), `missing` (the service knows none such) or `unanswered`; then, where found, the BibTeX type and the fields of its entry.
    """
    if not person.read().settings["library"][SWITCH[kind]]:
        return [("off", "", {})] * len(values)
    out: list[tuple[str, str, dict[str, str]]] = []
    for at in range(0, len(values), BATCH if kind == "arxiv" else 1):
        some = values[at : at + (BATCH if kind == "arxiv" else 1)]
        try:
            got = _arxiv(some) if kind == "arxiv" else [_doi(some[0])]
        except urllib.error.HTTPError as no:
            got = [None] * len(some) if no.code in (404, 410) else ["unanswered"] * len(some)
        except (
            OSError,
            ValueError,
            http.client.HTTPException,
            ET.ParseError,
            AttributeError,
            TypeError,
            LookupError,
            RecursionError,
        ):
            got = ["unanswered"] * len(some)  # no network, or an answer that is not what the service gives
        out += [("missing", "", {}) if g is None else ("unanswered", "", {}) if isinstance(g, str) else ("found", *g) for g in got]  # fmt: skip
    return out


def _arxiv(numbers: list[str]) -> list[Any]:
    """arXiv's details of each number, its type and fields; None for one it has no paper of."""
    base = stand_in()
    asked = urllib.parse.urlencode({"id_list": ",".join(numbers), "max_results": len(numbers)})
    data = _get(f"{base or ARXIV}/api/query?{asked}", base or "", "application/atom+xml", "arxiv.org")
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise ValueError("arXiv's feed declares entities")
    found = {}
    for entry in ET.fromstring(data).iterfind("a:entry", _ATOM):  # noqa: S314 (no entities, as just checked)

        def said(name: str, entry: ET.Element = entry) -> str:
            return plain(entry.findtext(name, "", _ATOM))

        named = re.search(rf"arxiv\.org/abs/({_NUMBER})", said("a:id"), re.I)
        if named and said("a:title"):
            primary = entry.find("x:primary_category", _ATOM)
            names = [_name(plain(a.text or "")) for a in entry.iterfind("a:author/a:name", _ATOM)]
            fields = {"author": " and ".join(filter(None, names)), "title": plain(entry.findtext("a:title", "", _ATOM)[:TITLE]), "year": said("a:published")[:4], "eprint": "", "archiveprefix": "arXiv", "primaryclass": plain(primary.get("term", "")) if primary is not None else "", "doi": said("x:doi"), "note": said("x:journal_ref")}  # fmt: skip
            found[re.sub(r"v\d+$", "", named[1].lower())] = fields
    out: list[Any] = []
    for n in numbers:
        got = found.get(re.sub(r"v\d+$", "", n))
        out.append(("misc", {k: v for k, v in {**got, "eprint": n}.items() if v}) if got else None)
    return out


def _doi(doi: str) -> tuple[str, dict[str, str]] | None:
    """The details a DOI's registry gives through doi.org, as CSL JSON: its type and fields; None where they name nothing."""
    base = stand_in(DOI_STAND_IN)
    data = json.loads(_get(f"{base or DOI}/{urllib.parse.quote(doi, safe='/')}", base or "", "application/vnd.citationstyles.csl+json"))  # fmt: skip

    def said(name: str) -> str:
        value = data.get(name) or ""
        return plain(str(value[0] if isinstance(value, list) else value)[:TITLE])

    def people(name: str) -> str:
        each = []
        for a in data.get(name) or []:
            family, given = (plain(a.get(k) or "") for k in ("family", "given"))
            whole = plain(a.get("literal") or a.get("name") or "")
            family = f"{{{family}}}" if re.search(r",|\band\b", family) else family
            each.append(", ".join(filter(None, (family, given))) or (f"{{{whole}}}" if whole else ""))
        return " and ".join(filter(None, each))

    kind = _TYPES.get(str(data.get("type")), "misc")
    when = data.get("issued") or data.get("published") or {}
    year = str(((when.get("date-parts") or [[]])[0] or [""])[0] or "")
    venue = {"article": "journal", "incollection": "booktitle", "inproceedings": "booktitle"}.get(kind, "howpublished")
    fields = {"author": people("author"), "editor": people("editor"), "title": said("title"), venue: said("container-title"), "volume": said("volume"), "number": said("issue"), "pages": re.sub(r"(?<=\d)-(?=\d)", "--", said("page")), "publisher": said("publisher") if kind != "article" else "", "year": year if re.fullmatch(r"\d{4}", year) else "", "doi": doi}  # fmt: skip
    return (kind, {k: v for k, v in fields.items() if v}) if fields["title"] else None


def plain(value: object) -> str:
    """A service's text as a field of an entry holds it: its HTML dropped, spaces single, BibTeX's and TeX's own characters made safe, and no brace but in pairs."""
    text = html.unescape(_TAG.sub("", str(value)))
    text = " ".join(re.sub(r"[\x00-\x1f\x7f-\x9f\ud800-\udfff]", " ", text).split())
    text = re.sub(r"(?<!\\)([&%#])", r"\\\1", text)
    depth = list(itertools.accumulate((c == "{") - (c == "}") for c in text))
    if depth and (min(depth) < 0 or depth[-1]):
        text = re.sub(r"\\?[{}]", "", text)
    return text.rstrip("\\ ")


def _name(name: str) -> str:
    """A name written first name first as BibTeX's `Last, First`, the surname from its first particle (`van der Berg, Jane`)."""
    words = name.split()
    at = next((i for i, w in enumerate(words[1:-1], 1) if w in pdfs.PARTICLES), len(words) - 1)
    return ", ".join(filter(None, (" ".join(words[at:]), " ".join(words[:at]))))


class _Redirects(urllib.request.HTTPRedirectHandler):
    """Follows a redirect to an https address alone, of `host` or its subdomains where one is given, or within a stand-in's own."""

    def __init__(self, base: str, host: str) -> None:
        self.base, self.host = base, host

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        to = urllib.parse.urlsplit(newurl)
        name = (to.hostname or "").rstrip(".")
        own = bool(self.base) and newurl.startswith(self.base + "/")
        if not own and (to.scheme != "https" or (self.host and not f".{name}".endswith(f".{self.host}"))):
            raise OSError(f"it was sent on to {to.scheme}://{name}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class _Public(http.client.HTTPSConnection):
    """An https connection that reaches public addresses alone, checked as they are connected to; one through the person's own proxy is the proxy's to make."""

    def connect(self) -> None:
        if not getattr(self, "_tunnel_host", None):
            setattr(self, "_create_connection", _reach)  # noqa: B010 (http.client's own hook, which its types leave out)
        super().connect()


def _reach(address: tuple[str, int], timeout: Any = None, source: Any = None) -> socket.socket:
    """A connection to the first address of a host's that answers, every one this machine's or a private network's passed over."""
    why = OSError(f"{address[0]} is no public address")
    for *_, at in socket.getaddrinfo(*address, type=socket.SOCK_STREAM):
        if ipaddress.ip_address(str(at[0]).split("%")[0]).is_global:
            try:
                return socket.create_connection((str(at[0]), int(at[1])), timeout, source)
            except OSError as no:
                why = no
    raise why


class _Https(urllib.request.HTTPSHandler):
    def https_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        return self.do_open(_Public, req)


def _get(url: str, base: str, accept: str, host: str = "") -> bytes:
    """What `url` answers, within `MOST` bytes and `SECONDS`, its redirects as `_Redirects` takes them."""
    until = time.monotonic() + SECONDS
    request = urllib.request.Request(url, headers={"User-Agent": f"loom/{__version__}", "Accept": accept})
    data = b""
    with urllib.request.build_opener(_Redirects(base, host), _Https()).open(request, timeout=SECONDS / 2) as answer:
        while chunk := answer.read1(1 << 16):
            data += chunk
            if len(data) > MOST or time.monotonic() > until:
                raise OSError("the answer is too long or too slow")
    return data
