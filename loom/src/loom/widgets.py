"""A quilt's HTML files, run in tabs of the viewer: each is a page of its own origin, served by a second listener at a port of its own (`listen`), so it stands nowhere in the viewer's and can neither read nor call loom's API.

The listener answers GET and HEAD for the files the tree lists, and for those under the patterns of the quilt's `[widgets] read` wherever git or `[files] ignore` leaves them out of the tree, each folder of those answering its listing in JSON (`contents`), all under `/SECRET/LOAD/`, the secret drawn as it starts and the load a name the viewer gives each page it opens, by which `Loads` knows what that page has loaded and what it was kept from. Every answer carries the policy that keeps the page to this one origin (`policy`), or to the https sites the quilt lists in `[widgets] sites`, to fetch from and nothing else, or to every `https:` site where the person's `library.widget_internet` is on. A policy does not govern WebRTC, nor every browser's early connections, so a page written to can still send something out with the setting off. A page shown in a viewer's frame is given `window.loom` before its own script runs and the bridge to the viewer after it (`bridged`).
"""

from __future__ import annotations

import contextlib
import email.utils
import json
import mimetypes
import os
import re
import secrets
import threading
import time
from collections.abc import Callable, Collection
from dataclasses import dataclass, field
from html import escape
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, BinaryIO, cast
from urllib.parse import quote, unquote, urlsplit

from loom import person, quiltfile

#: The files that open as a widget.
SUFFIXES = (".html", ".htm")
#: What a widget's frame may do, in the viewer's `<iframe>` and in the policy alike: run script, in its own origin so it can fetch what lies beside it, and handle its forms; not navigate the viewer, open a window, show a dialog or download.
SANDBOX = "allow-scripts allow-same-origin allow-forms"
#: Seconds a look at the quilt's files is held, so a page of many files walks the quilt once.
HELD = 1.0
#: The most loads followed, files of one, characters of a file's name, sites named of one, and bytes of a browser's report; and the bytes of a file sent at a time.
LOADS, FILES, NAME, SITES, REPORT, CHUNK = 64, 2000, 1000, 8, 1 << 16, 1 << 16
#: Appended to a page shown in a frame. At the viewer's word it says it heard and loads itself again, which keeps its scroll as no other page can; as it loses the keyboard it says so, for a page beside it may have taken it, and at the viewer's word puts it back in the box last in use, which the browser forgets; and a link the person clicks, where the page left the click alone, it hands to the viewer, as a frame may neither leave for a website nor open a tab, and one to an address such as `mailto:` would leave it empty. One within the page itself, its `?…` and `#…` aside, stays in place, as does one into a frame of the page's own; a link in a frame inside the page, or in a browser tab of its own, is left to the browser.
_BRIDGE = b"""<script>{document.currentScript.remove();
addEventListener("message",e=>{if(e.source===parent&&e.data==="loom:again"){parent.postMessage(e.data,"*");location.reload()}});
{let box;for(const t of["pointerdown","focusin"])addEventListener(t,e=>{box=t==="focusin"&&e.target},true);
addEventListener("message",e=>{if(e.source===parent&&e.data==="loom:back"&&box)box.focus({preventScroll:true})});
addEventListener("blur",e=>{if(e.target===window)parent.postMessage("loom:back","*")})}
if(parent===top&&location.pathname.split("/")[2]!=="tab")addEventListener("click",e=>{const a=e.isTrusted&&!e.defaultPrevented&&e.composedPath().find(n=>n.matches?.("a[href],area[href]"));
let to;try{to=new URL(a.getAttribute("href"),a.baseURI)}catch{return}const t=a.getAttribute("target");
if(/^(javascript|blob|data|about):$/.test(to.protocol)||[...document.querySelectorAll("iframe,frame")].some(f=>t&&f.name===t))return;
if(to.origin+to.pathname===location.origin+location.pathname){if(t){e.preventDefault();location.href=to}return}
e.preventDefault();parent.postMessage({loom:"open",href:to.href},"*")})}</script>"""
#: Set first in a page shown in a viewer's frame, before the page's own script runs, so that `window.loom` is there for it from the start and nowhere else: its `open(href)` hands an address to the viewer as a click on a link to it does, one within the page aside; and `theme`, 'light' or 'dark', null until the viewer says, as it does when asked and on each change, setting `data-loom-theme` and a `--loom-*` custom property for each of the viewer's colours and faces on the page's root, then firing `loom:theme` on the window.
_LOOM = b"""<script>{document.currentScript.remove();if(parent===top&&location.pathname.split("/")[2]!=="tab"){let theme=null;const root=document.documentElement;
addEventListener("message",e=>{const d=e.data;if(e.source!==parent||d?.loom!=="theme"||!/^(light|dark)$/.test(d.theme))return;theme=d.theme;root.dataset.loomTheme=theme;
for(const[k,v]of Object.entries(d.vars??{}))if(/^[a-z-]{1,32}$/.test(k)&&typeof v==="string")root.style.setProperty("--loom-"+k,v);dispatchEvent(new CustomEvent("loom:theme",{detail:{theme}}))});
window.loom=Object.freeze({open(href){let to;try{to=new URL(href,document.baseURI)}catch{return}if(/^(javascript|blob|data|about):$/.test(to.protocol))return;
if(to.origin+to.pathname===location.origin+location.pathname)location.href=to;else parent.postMessage({loom:"open",href:to.href},"*")},get theme(){return theme}});
parent.postMessage("loom:theme","*")}}</script>"""
#: Where `_LOOM` goes: after a page's doctype, with what may stand before it, so the page keeps its mode; else at its start.
_HEAD = re.compile(rb"(?:\xef\xbb\xbf)?(?:\s|<!--.*?-->)*<!doctype[^>]*>", re.I | re.S)
_LOAD = re.compile(r"/([a-z0-9]{1,16})(?:/(.*))?", re.S)
#: A site as the viewer names it.
_SITE = re.compile(r"(?:https?|wss?)://[A-Za-z0-9.:\[\]-]{1,100}")


def internet() -> bool:
    """Whether the person lets widgets reach the internet."""
    return person.read().settings["library"]["widget_internet"] is True


def policy(viewers: Collection[str], report: str, own: str, sites: Collection[str] = ()) -> str:
    """The content policy of everything a widget loads: what stands under its own address `own` alone, and `https:` sites where the person lets it; inline script, `eval` and WebAssembly run. The `sites` the quilt lists may be fetched from, by `fetch`, XHR and WebSocket (`connect-src`), and nothing else loads from them; with every `https:` site let, they add nothing. Only the viewer's origins `viewers`, and the widget itself, frame it, and the browser posts what it refused to `report`. `own` is a path and never `'self'`, the whole origin: a widget left open outlives this listener, and the next loom on its port may hold its viewer there."""
    anywhere = internet()
    connect = f"connect-src {own} data: blob: {' '.join(sites)}; " if sites and not anywhere else ""
    return f"default-src {own} 'unsafe-inline' 'unsafe-eval' data: blob:{' https:' if anywhere else ''}; {connect}form-action {own}; base-uri {own}; frame-ancestors 'self' {' '.join(viewers)}; sandbox {SANDBOX}; report-uri {report}"


def bridged(page: bytes) -> bytes:
    """`page` as a frame shows it: `_LOOM` at its head (`_HEAD`), `_BRIDGE` at its end."""
    head = found.end() if (found := _HEAD.match(page)) else 0
    return page[:head] + _LOOM + page[head:] + _BRIDGE


def contents(folder: Path, follows: Callable[[str, bool], bool]) -> list[dict[str, Any]]:
    """What `folder` holds, as its listing answers it, by name: each entry's name, whether it is a folder, its size in bytes (None for a folder) and when it was last saved, in milliseconds since 1970.

    A name under a dot is left out, and a link unless `follows` says of its name, and whether it leads to a folder, that it may be served.
    """
    held = []
    with os.scandir(folder) as entries:
        for entry in entries:
            try:
                is_dir, st = entry.is_dir(), entry.stat()
            except OSError:
                continue
            if not entry.name.startswith(".") and (not entry.is_symlink() or follows(entry.name, is_dir)):
                held.append({"name": entry.name, "folder": is_dir, "size": None if is_dir else st.st_size, "modified": st.st_mtime_ns // 1_000_000})  # fmt: skip
    return sorted(held, key=lambda e: str(e["name"]))


def shell(title: str, src: str, under: str) -> tuple[bytes, dict[str, str]]:
    """A page holding the widget at `src` alone, for a browser tab of its own, and its headers: framed, since nothing stops a page at a tab's top from leaving for another site with what it read."""
    page = f'<!doctype html><meta charset="utf-8"><title>{escape(title)}</title><style>:root{{color-scheme:light dark}}html,body,iframe{{display:block;width:100%;height:100%;margin:0;border:0;background:Canvas}}</style><iframe title="{escape(title)}" sandbox="{SANDBOX}" src="{escape(src)}"></iframe>'
    held = f"default-src 'none'; style-src 'unsafe-inline'; frame-src {under}; frame-ancestors 'none'"
    return page.encode(), {"Content-Security-Policy": held}


def _stamp(path: Path) -> tuple[int, int] | None:
    try:
        st = path.stat()
    except OSError:
        return None
    return st.st_mtime_ns, st.st_size


@dataclass
class Load:
    """One page as the viewer opened it: the file it began at, each file asked for by its time and size then (None for none there), how many saves of them since, and the sites it was kept from."""

    page: str = ""
    files: dict[str, tuple[int, int] | None] = field(default_factory=dict)
    saved: int = 0
    blocked: list[str] = field(default_factory=list)


class Loads:
    """What each widget opened has loaded, the last `LOADS` of them; `told` is called as the viewer has something new to hear."""

    def __init__(self, quilt: Path, told: Callable[[], None]) -> None:
        self._quilt, self._told = quilt, told
        self._lock = threading.Lock()
        self._held: dict[str, Load] = {}

    def asked(self, name: str, rel: str) -> None:
        """Hold that load `name` asks for the file `rel`, before it is read; the page it began at, asked for again, begins it anew. A name longer than any file's is not held, since a page may ask for thousands."""
        if len(rel) > NAME:
            return
        stamp = _stamp(self._quilt / rel)
        with self._lock:
            load = self._held.pop(name, None) or Load(page=rel)
            self._held[name] = load
            if rel == load.page:
                load.files, load.blocked = {}, []
            if len(load.files) < FILES:
                load.files[rel] = stamp
            while len(self._held) > LOADS:
                del self._held[next(iter(self._held))]

    def kept(self, name: str, site: str) -> None:
        """Hold that the browser kept load `name` from `site`."""
        with self._lock:
            load = self._held.get(name)
            if load is None or site in load.blocked or len(load.blocked) >= SITES:
                return
            load.blocked.append(site)
        self._told()

    def look(self) -> None:
        """Look once at each file a load asked for, and tell where one was saved, removed or made."""
        saved = False
        with self._lock:
            now = {rel: _stamp(self._quilt / rel) for rel in {f for load in self._held.values() for f in load.files}}
            for load in self._held.values():
                if any(now[rel] != was for rel, was in load.files.items()):
                    load.files = {rel: now[rel] for rel in load.files}
                    load.saved, saved = load.saved + 1, True
        if saved:
            self._told()

    def state(self) -> dict[str, Any]:
        """The saves and the sites of each load that has any, as `/api/state` gives them."""
        with self._lock:
            return {
                k: {"saved": v.saved, "blocked": list(v.blocked)} for k, v in self._held.items() if v.saved or v.blocked
            }


class Listener(ThreadingHTTPServer):
    """The second listener, and the path its files stand under, which no other site can guess."""

    daemon_threads = True
    secret = ""

    def under(self, viewer: str) -> str:
        """The address under which the viewer reached at the host `viewer` finds the widgets: by this machine's other name, so that to a browser the two are different sites, and cookies other programs here set for the one are not the other's."""
        name = "127.0.0.1" if viewer.startswith("localhost") else "localhost"
        return f"http://{name}:{self.server_port}/{self.secret}/"

    def url(self, viewer: str, load: str, rel: str) -> str:
        """Where the file `rel` is served to `load`."""
        return f"{self.under(viewer)}{load}/{quote(rel)}"


def listen(quilt: Path, listing: Callable[[], Collection[str]], loads: Loads, port: int, viewers: Collection[str]) -> Listener:  # fmt: skip
    """The second listener, bound and not yet serving.

    Parameters
    ----------
    quilt : Path
        The quilt's folder.
    listing : callable
        The files the tree lists now, quilt-relative: what is served, and nothing else.
    loads : Loads
        Where what each page loads is held.
    port : int
        The port tried first, so that what a widget keeps in the browser outlasts a restart; any free one where it is held.
    viewers : collection of str
        The viewer's origins, which alone may frame a widget.

    Returns
    -------
    Listener
    """
    root = quilt.resolve()
    hosts: set[str] = set()
    walked: tuple[float, frozenset[str]] = (-HELD, frozenset())
    walking, began = threading.Lock(), 0.0

    def listed(rel: str) -> bool:
        nonlocal walked, began
        if rel in walked[1] and time.monotonic() - walked[0] < HELD:
            return True
        asked = time.monotonic()
        with (
            walking
        ):  # one walk at a time, which answers everyone who asked before it began, so a file just made is found
            if began < asked:
                began = time.monotonic()
                now = frozenset(listing())
                walked = (time.monotonic(), now)
            return rel in walked[1]

    def readable(rel: str, folder: bool = False) -> bool:
        """Whether `rel`, a folder where `folder`, stands under `[widgets] read`: a pattern names it or a folder it is in, and none of its names is empty or starts with a dot."""
        if "\0" in rel or any(not part or part.startswith(".") for part in rel.split("/")):
            return False
        return any(p.hits(rel, folder) for p in quiltfile.reads(quiltfile.read(quilt)))

    def found(rel: str, folder: bool = False) -> Path | None:
        """The file to serve for `rel`, or the folder where `folder`: one the tree lists, or one under `[widgets] read` (`readable`), asked first, so that it wins over git and `[files] ignore`, which leave a file out of the tree, and no walk of the tree is waited on; a link's target must be in the quilt, and one of those too."""
        if not readable(rel, folder) and (folder or not listed(rel)):
            return None
        path = (root / rel).resolve()
        if not (path.is_dir() if folder else path.is_file()) or not path.is_relative_to(root):
            return None
        leads = path.relative_to(root).as_posix()
        return path if leads == rel or readable(leads, folder) or (not folder and listed(leads)) else None

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            pass

        def _asked(self) -> tuple[str, str | None] | None:
            """The load a request names and its file, None for none, where its host and secret are right."""
            path, under = urlsplit(self.path).path, f"/{server.secret}"
            found = _LOAD.fullmatch(path.removeprefix(under)) if path.startswith(under) else None
            return (found[1], found[2]) if found and self.headers.get("Host") in hosts else None

        def do_GET(self) -> None:
            asked, site = self._asked(), self.headers.get("Sec-Fetch-Site", "none")
            dest = self.headers.get("Sec-Fetch-Dest", "empty")
            # a service worker could answer for a page with no policy; a tab's own page could leave for another site; and another site may only be the viewer, opening a frame
            if asked is None or dest in ("document", "serviceworker") or (site not in ("same-origin", "none") and dest != "iframe"):  # fmt: skip
                return self._send(HTTPStatus.FORBIDDEN, b"", "text/plain", "")
            load, rel = asked[0], unquote(asked[1] or "")
            held = f"/{server.secret}/{load}"
            file = found(rel + "index.html" if rel.endswith("/") else rel)
            folder = found(rel[:-1], folder=True) if rel.endswith("/") and not file else None
            rel += "index.html" if rel.endswith("/") and not folder else ""
            if not rel.startswith(("/", ".")) and "/." not in rel and "\0" not in rel:
                loads.asked(load, rel)
            if folder:
                with contextlib.suppress(OSError):
                    shown = contents(folder, lambda name, is_dir: bool(found(rel + name, is_dir)))
                    return self._send(HTTPStatus.OK, json.dumps(shown).encode(), "application/json", held)
            kind = mimetypes.guess_type(rel)[0] or "application/octet-stream"
            if file:
                with contextlib.suppress(OSError), file.open("rb") as f:
                    if dest == "iframe" and kind == "text/html":
                        return self._send(HTTPStatus.OK, bridged(f.read()), f"{kind}; charset=utf-8", held)
                    return self._send(HTTPStatus.OK, f, f"{kind}; charset=utf-8" if kind.startswith("text/") else kind, held)  # fmt: skip
            self._send(HTTPStatus.NOT_FOUND, b"the quilt's file tree lists no such file", "text/plain", held)

        do_HEAD = do_GET

        def do_POST(self) -> None:
            """A browser's report of what the policy refused, known by its kind alone, since Safari sends it as any request; anything else is refused. A page can write one itself, and gains a few names of sites in its own bar: the size, the sites and their length are bounded."""
            asked, kind = self._asked(), self.headers.get("Content-Type", "")
            size = int(said) if (said := self.headers.get("Content-Length", "")).isdecimal() else REPORT + 1
            if asked is None or asked[1] is not None or kind != "application/csp-report" or size > REPORT:
                return self._send(HTTPStatus.FORBIDDEN, b"", "text/plain", "")
            try:
                kept = json.loads(self.rfile.read(size))["csp-report"]["blocked-uri"]
            except (ValueError, KeyError, TypeError, RecursionError):
                kept = ""
            if site := _SITE.match(str(kept)):
                loads.kept(asked[0], site[0])
            self._send(HTTPStatus.NO_CONTENT, b"", "text/plain", "")

        def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
            """What the base class refuses by itself, an address too long among it, answered as the rest is: a page of its own would stand at this origin with no policy, for a widget to frame and write into."""
            self._send(HTTPStatus(code), b"", "text/plain", "")

        def _send(self, status: HTTPStatus, body: bytes | BinaryIO, kind: str, report: str) -> None:
            """Answer with `body`, or a file open on it, sent `CHUNK` by `CHUNK` and only as long as it was when this began, so a file of any size is never held whole; a file's answer says when it was last saved (`Last-Modified`)."""
            st = None if isinstance(body, bytes) else os.fstat(body.fileno())
            size = st.st_size if st is not None else len(cast(bytes, body))
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(size))
            if st is not None:
                self.send_header("Last-Modified", email.utils.formatdate(st.st_mtime, usegmt=True))
            self.send_header("Cache-Control", "no-store")
            host = headers.get("Host") if (headers := getattr(self, "headers", None)) else None
            own = f"http://{host}/{server.secret}/" if host in hosts else "'none'"
            self.send_header(
                "Content-Security-Policy",
                policy(viewers, report or "/", own, quiltfile.read(quilt).settings["widgets"]["sites"]),
            )
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("Referrer-Policy", "same-origin")
            self.send_header("X-DNS-Prefetch-Control", "off")  # no policy stops a name being looked up for a link
            try:
                self.end_headers()
                if self.command == "HEAD":
                    return
                if isinstance(body, bytes):
                    self.wfile.write(body)
                while size > 0 and not isinstance(body, bytes) and (chunk := body.read(min(CHUNK, size))):
                    self.wfile.write(chunk)
                    size -= len(chunk)
                self.close_connection |= size > 0 and not isinstance(body, bytes)  # it shrank as it was sent
            except OSError:
                self.close_connection = True

    try:
        server = Listener(("127.0.0.1", port), Handler)
    except (OSError, OverflowError):
        server = Listener(("127.0.0.1", 0), Handler)
    server.secret = secrets.token_urlsafe(24)
    hosts.update(f"{name}:{server.server_port}" for name in ("127.0.0.1", "localhost"))
    return server
