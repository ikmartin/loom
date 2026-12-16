"""A rendered page rebuilt from an allowlist before it reaches the viewer (P11): Markdown passes raw HTML through, so does Org's `#+begin_export html`, and the viewer's own page holds what a script could misuse.

`clean` parses the page and writes out only the tags and attributes listed here, every value and run of text escaped, so the browser reads what was checked whatever it would have made of the input. A refused tag goes out as its own text. A class is kept under the prefix `m-`, so a page cannot dress as the viewer; an `id` becomes `data-anchor`, so it cannot shadow a name the viewer's scripts use. A link inside the quilt becomes `data-path` (with `data-fragment`, or, to an HTML file, its `?…#…` as `data-state`), which the viewer opens in Docs; one to a result, `loom:LABEL`, `data-label`, which shows it; one to the web opens in a new tab; an image in the quilt is served by `loom serve`. Anything else (`javascript:`, `file:`, a path out of the quilt, a file it does not hold, an image on the web) keeps its words as a span saying why in `data-why`. Where words stand in the file (`data-at`, `loom.places`) is kept only as the renderer said it, by the page's own key.
"""

from __future__ import annotations

import posixpath
import re
from collections.abc import Collection
from html import escape
from html.parser import HTMLParser
from urllib.parse import quote, unquote

from loom.places import trace
from loom.widgets import SUFFIXES

#: What a page may use: the elements GitHub keeps in a README, less those that play or frame something; none of the viewer's own landmarks.
TAGS = frozenset(
    "a abbr b bdi bdo blockquote br caption center cite code col colgroup dd del details dfn div dl dt em figcaption figure "
    "h1 h2 h3 h4 h5 h6 hr i img ins kbd li mark ol p pre q rp rt ruby s samp section small span strike strong sub summary sup "
    "table tbody td tfoot th thead time tr tt u ul var wbr".split()
)
VOID = frozenset({"br", "col", "hr", "img", "wbr"})
#: Attributes every kept tag may carry; `class` and `id` are rewritten, `data-why` is one of `WHY`.
EVERYWHERE = frozenset({"title", "lang", "dir", "class", "id", "data-line", "data-why"})
ATTRIBUTES: dict[str, frozenset[str]] = {
    "a": frozenset({"href"}),
    "col": frozenset({"span"}),
    "colgroup": frozenset({"span"}),
    "details": frozenset({"open"}),
    "img": frozenset({"src", "alt", "width", "height"}),
    "li": frozenset({"value"}),
    "ol": frozenset({"start", "reversed", "type"}),
    "td": frozenset({"colspan", "rowspan", "align"}),
    "th": frozenset({"colspan", "rowspan", "align", "scope"}),
    "time": frozenset({"datetime"}),
}
#: Why a link or an image is not one, as the viewer words it: out of the quilt, not in it, on the web, a scheme loom opens nothing by, an id, a citation or a result's label the quilt does not hold, a macro that would run code.
WHY = frozenset({"outside", "missing", "web", "scheme", "no-id", "no-cite", "no-label", "macro"})
#: What an image in the quilt may be, served by `loom serve`.
IMAGES = frozenset({".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"})
_NUMERIC = frozenset({"width", "height", "span", "start", "value", "colspan", "rowspan", "data-line"})
#: What a browser drops from a URL before it reads the scheme.
_CONTROLS = re.compile(r"[\x00-\x20\x7f-\x9f]+")
_SCHEME = re.compile(r"([A-Za-z][A-Za-z0-9+.-]*):")
_DATA_IMAGE = re.compile(r"data:image/(?:gif|png|jpeg|webp);", re.I)
_NUMBER = re.compile(r"\d{1,7}%?")
_NAME = re.compile(r"[\w:.-]{1,128}")
#: A PDF's fragment that names its page, as browsers read one.
_PAGE = re.compile(r"page=\d{1,9}")
_TOKEN = re.compile(r"[\w-]{1,64}")


def file_url(path: str) -> str:
    """Where `loom serve` serves the quilt's file `path`."""
    return "/api/file?path=" + quote(path, safe="")


class _Cleaner(HTMLParser):
    def __init__(self, page: str, listed: Collection[str], key: str, source: str) -> None:
        super().__init__(convert_charrefs=True)
        self.folder = posixpath.dirname(page)
        self.listed = listed
        self.out: list[str] = []
        self.links: list[bool] = []  # for each <a> open, whether it went out as a span
        self.place = re.compile(re.escape(key) + r"(?:(\d+)-(\d+)|~)") if key else None
        self.source = source
        self.run: tuple[int, int] | None = None  # where the run of words open was made from

    def _target(self, value: str) -> tuple[str, str] | str:
        """A relative URL as the quilt's file and fragment it names, or why not; one that starts with `/` is read from the quilt's root, as GitHub reads a repository's."""
        path, _, fragment = value.partition("#")
        path = unquote(path.partition("?")[0])
        if not path:
            return "", fragment
        if path.startswith(("~", "//")):
            return "outside"
        rel = posixpath.normpath(path.lstrip("/") if path.startswith("/") else posixpath.join(self.folder, path))
        if rel == ".." or rel.startswith("../"):
            return "outside"
        return (rel, fragment) if rel in self.listed else "missing"

    def _attributes(self, tag: str, attrs: list[tuple[str, str | None]]) -> tuple[dict[str, str], str | None]:
        """The attributes `tag` keeps, and why it goes out as a span instead, if it does."""
        kept: dict[str, str] = {}
        why = None
        allowed = EVERYWHERE | ATTRIBUTES.get(tag, frozenset())
        for name, written in attrs:
            value = written or ""
            if name not in allowed or name in kept or (name == "id" and "data-anchor" in kept):
                continue
            if name in _NUMERIC and not _NUMBER.fullmatch(value):
                continue
            if name == "class":
                value = " ".join("m-" + t for t in value.split() if _TOKEN.fullmatch(t))
            elif name == "id":
                if _NAME.fullmatch(value):
                    kept["data-anchor"] = value
                continue
            elif name == "data-why" and value not in WHY:
                continue
            elif name in ("href", "src"):
                why = self._url(tag, value, kept) or why
                continue
            if value:
                kept[name] = value
        return kept, why

    def _url(self, tag: str, value: str, kept: dict[str, str]) -> str | None:
        """Write a link's or an image's URL into `kept`, or say why it is none."""
        compact = _CONTROLS.sub("", value)
        scheme = _SCHEME.match(compact)
        if tag == "img":
            if scheme and _DATA_IMAGE.match(compact):
                kept["src"] = value
                return None
            if scheme:
                return "web" if scheme.group(1).lower() in ("http", "https") else "scheme"
            target = self._target(value)
            if isinstance(target, str):
                return target
            if posixpath.splitext(target[0])[1].lower() not in IMAGES:
                return "missing"
            kept["src"] = file_url(target[0])
            return None
        if scheme and scheme.group(1) == "loom" and _NAME.fullmatch(compact[5:]):
            kept.update({"href": compact, "data-label": compact[5:]})
            return None
        if scheme:
            if scheme.group(1).lower() not in ("http", "https", "mailto"):
                return "scheme"
            kept.update(href=value, target="_blank", rel="noopener noreferrer")
            return None
        target = self._target(value)
        if isinstance(target, str):
            return target
        path, fragment = target
        kept["href"] = (path or "") + (f"#{fragment}" if fragment else "")
        if path:
            kept["data-path"] = path
        if path.lower().endswith(SUFFIXES) and (state := re.search(r"[?#].*", compact)):
            kept["data-state"] = state[0]
            kept["href"] = path + state[0]
        if fragment and (_PAGE if path.lower().endswith(".pdf") else _NAME).fullmatch(fragment):
            kept["data-fragment"] = fragment
        return None

    def _place(self, attrs: list[tuple[str, str | None]], name: str) -> str:
        """Where `name` (`data-at`, `data-run`) says words stand, `s-e`, or `away`; '' where the renderer did not say it."""
        said = self.place.fullmatch(dict(attrs).get(name) or "") if self.place else None
        if said is None or (said[1] and not int(said[1]) < int(said[2]) <= len(self.source)):
            return ""
        return f"{said[1]}-{said[2]}" if said[1] else "away"

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if (run := self._place(attrs, "data-run")) and run != "away":
            a, b = run.split("-")
            self.run = int(a), int(b)
            return
        if tag not in TAGS:
            self.out.append(escape(self.get_starttag_text() or "", quote=False))
            return
        kept, why = self._attributes(tag, attrs)
        at = self._place(attrs, "data-at") or run
        if at:
            kept["data-at"] = at
        if tag == "a":
            self.links.append(why is not None)
        if why is not None and tag in ("a", "img"):
            words = escape(dict(attrs).get("alt") or "", quote=False) if tag == "img" else ""
            said = f' data-at="{at}"' if at else ""
            self.out.append(
                f'<span class="m-refused" data-why="{why}"{said}>{words}' + ("</span>" if tag == "img" else "")
            )
            return
        if tag == "img" and "src" not in kept:
            return
        written = "".join(f' {name}="{escape(value, quote=True)}"' for name, value in kept.items())
        self.out.append(f"<{tag}{written}>")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag in TAGS and tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if self.run:
            self.run = None
            return
        if tag not in TAGS:
            self.out.append(escape(f"</{tag}>", quote=False))
        elif tag == "a":
            if self.links:
                self.out.append("</span>" if self.links.pop() else "</a>")
        elif tag not in VOID:
            self.out.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        if self.run is None:
            self.out.append(escape(data, quote=False))
            return
        for words, a, b in trace(data, self.source, *self.run) or [(data, *self.run)]:
            said = escape(words, quote=False)
            self.out.append(said if a is None else f'<span data-at="{a}{"" if b is None else f"-{b}"}">{said}</span>')


def clean(html: str, page: str, listed: Collection[str], key: str = "", source: str = "") -> str:
    """A rendered page as the viewer may draw it: allowlisted tags and attributes, everything escaped.

    Parameters
    ----------
    html : str
        The page as its renderer wrote it, markers resolved.
    page : str
        The page's file, quilt-relative, against whose folder its relative links and images resolve.
    listed : collection of str
        The quilt's files, quilt-relative; a link or an image to any other is refused.
    key : str, default ''
        What begins the renderer's own word of where things stand (`places`); '' keeps none.
    source : str, default ''
        The file's text as it stands, which those places count in.

    Returns
    -------
    str
        HTML to set as the page's body; comments and declarations are dropped.
    """
    cleaner = _Cleaner(page, listed, key, source)
    cleaner.feed(html)
    cleaner.close()
    return "".join(cleaner.out)
