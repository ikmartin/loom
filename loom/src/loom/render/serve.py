"""`loom serve`: one loop with three jobs, watch, serve, compile.

Serves the viewer's bundle at / (with index.html as the fallback for any path that is not a file of the bundle or an asset, so the viewer's routes work, dots in keys included) and .loom/cache/site/ at /build/, the compile folders of .loom/cache/tex/ under it at /build/tex/. The manifest carries an ETag so the viewer's poll costs nothing while unchanged, and `/_api/stream` says each time a new one is published, so a viewer that listens fetches it at once rather than on its next poll.
"""

from __future__ import annotations

import contextlib
import functools
import hashlib
import json
import mimetypes
import os
import re
import sys
import threading
import time
from collections.abc import Callable, Iterator
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from loom import layout, own
from loom.files import FILES_URL, Shown
from loom.paths import COMPILES, LIBRARY_NODES, LOOM, SERVE_JSON, SITE, TEX, TEX_ADDRESS, document_build, document_page
from loom.presence import Watch
from loom.render.build import BuildReport, build
from loom.render.watch import Watcher, scan_unread, snapshot
from loom.scan.quilt import Quilt
from loom.scan.scan import ScanResult
from loom.tex.runner import CompileResult, compile_document, normalise_engine
from loom.version import code_stamp
from loom.viewer_bundle import find_bundle

DEFAULT_PORT = 8791
ASSET_SUFFIXES = {
    ".js",
    ".mjs",
    ".css",
    ".map",
    ".svg",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".ico",
    ".json",
    ".woff",
    ".woff2",
    ".ttf",
    ".txt",
    ".webmanifest",
}


#: The addresses the server answers loom's files at, fixed wherever the directories behind them sit: `/build/` the site (`paths.SITE`), and under it `tex/` the compile folders (`paths.TEX`).
BUILD_URL = "/build/"
TEX_URL = f"{BUILD_URL}{TEX_ADDRESS}/"
#: The library's stored PDFs and their thumbnails, by hash (library-views.md §2, "Bytes"): what never changes once made, served with no token, since pdf.js and an <img> send none.
LIBRARY_PDF_URL = "/_api/library/pdf/"
LIBRARY_THUMB_URL = "/_api/library/thumb/"
#: A node drawn by TeX, by its hash and its macros node's, made on first ask once the person has given their word for its work (`library.drawn`).
LIBRARY_DRAWN_URL = "/_api/library/drawn/"
#: How often an idle stream says it is still open, so a proxy or a sleeping laptop does not drop it unseen.
HEARTBEAT = 15.0
#: The headers everything but the viewer's bundle is served with -- `/build/`, `/_files/` and every JSON answer -- so a page there runs no script and has an opaque origin, never the viewer's: an agent running as the person can write what loom derives and the project's files, and a page that ran as the viewer could read the token and post the author's acts.
CONFINED = {"Content-Security-Policy": "sandbox", "X-Content-Type-Options": "nosniff"}
#: The headers every answer from the frames origin carries. A page there runs its scripts as a page of that origin, so the policy is not `sandbox`; it keeps what those scripts connect to (`fetch`, `XMLHttpRequest`, a WebSocket, an event stream, a beacon) to that origin, which is the project's shown files. It limits nothing else: a frame, an image, a video, a stylesheet or a script from another host still loads, since an embedded player is one, and such an address can carry what the page read, so the policy closes the plainest way out and not every one.
FRAMED = {"Content-Security-Policy": "connect-src 'self' data: blob:", "X-Content-Type-Options": "nosniff"}
#: What the frames origin adds to an HTML page so that the page can ask the viewer to open a link and say what is selected in it, and nothing else. `%s` is the viewer's origin, the only window it posts to.
BRIDGE = """<script>(function(){var V=%s;function post(m){try{parent.postMessage(m,V)}catch(e){}}
document.addEventListener('click',function(e){var a=e.target&&e.target.closest?e.target.closest('a[href]'):null;if(!a)return;var h=a.getAttribute('href')||'';
if(/^(quilt|cited|app):/i.test(h)){e.preventDefault();post({loom:'open',href:h});return}
if(/^https?:/i.test(h)&&!a.target){e.preventDefault();window.open(a.href,'_blank','noopener')}},true);
var t;document.addEventListener('selectionchange',function(){clearTimeout(t);t=setTimeout(function(){post({loom:'selection',text:String(window.getSelection()||'').trim().slice(0,4000)})},150)});
window.addEventListener('hashchange',function(){post({loom:'place',hash:decodeURIComponent(location.hash.slice(1))})});})();</script>"""


def from_elsewhere(request: SimpleHTTPRequestHandler) -> str:
    """Why the browser says this request came from a page that is not this server's, or '' when it does not.

    `Origin` comes on a POST and a cross-origin fetch, `null` from a sandboxed page; `Sec-Fetch-Site` on every request a current browser makes, `none` when the person typed the address. A request with neither came from no browser's page, and is answered.
    """
    port = request.server.server_address[1] if isinstance(request.server.server_address, tuple) else 0
    origin = request.headers.get("Origin")
    if origin and origin not in (f"http://127.0.0.1:{port}", f"http://localhost:{port}"):
        return f"this request came from {origin}, which is not this server"
    site = request.headers.get("Sec-Fetch-Site")
    if site and site not in ("same-origin", "none"):
        return f"this request came from a {site} page, which is not this server"
    return ""


def addressed_here(request: SimpleHTTPRequestHandler) -> bool:
    """Whether the request's `Host` is this server's own: `127.0.0.1` or `localhost`, at its port.

    A browser sends the name its page was loaded by. A domain pointed at 127.0.0.1 (DNS rebinding) is same-origin with this server as the browser sees it, so `from_elsewhere` finds nothing wrong with its page's requests, and they still name the domain here.
    """
    port = request.server.server_address[1] if isinstance(request.server.server_address, tuple) else 0
    return (request.headers.get("Host") or "").lower() in (f"127.0.0.1:{port}", f"localhost:{port}")


def failure(exc: BaseException) -> str:
    """Why a build failed, in one line, for the page that waited on it."""
    return f"{type(exc).__name__}: {exc}".splitlines()[0]


class Publications:
    """Every publication the server makes, counted, how its compiles stand, who is connected, where the library's generation stands and how its builds ended, so `/_api/stream` can say that any of them changed."""

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self.count = 0
        #: Builds ended, published or failed, counted; the number of the last build that published and of the last that failed, and why that one failed, which the stream's `built` event says.
        self.ends = 0
        self.last_published = 0
        self.last_failed = 0
        self.why: str | None = None
        self.compiles = 0
        self.compile_state = b"{}"
        self.connected = 0
        self.connected_state = b"[]"
        self.library = 0
        self.library_state = b""
        #: The blocks the last save changed, as source, and the build that will publish them (`render.quick`).
        self.drafts = 0
        self.drafts_state = b""
        self._closed = False

    def published(self, n: int = 0) -> None:
        """Build `n` published a new manifest; 0 for a publication no build numbers."""
        with self._cond:
            self.count += 1
            if n:
                self.ends += 1
                self.last_published = max(n, self.last_published)
            self._cond.notify_all()

    def failed(self, n: int, why: str) -> None:
        """Build `n` ended without publishing, for `why`: a write it was to publish is recorded, and the page that waits on it is told so."""
        with self._cond:
            self.ends += 1
            self.last_failed = max(n, self.last_failed)
            self.why = why
            self._cond.notify_all()

    @property
    def built_state(self) -> bytes:
        """The stream's `built` event: `{server, published, failed, why}`, `server` this process, so a page tells a server restarted under it."""
        with self._cond:
            return json.dumps(
                {"server": os.getpid(), "published": self.last_published, "failed": self.last_failed, "why": self.why}
            ).encode()

    def compiled(self, state: bytes) -> None:
        """How the compiles stand now, as one line of JSON."""
        with self._cond:
            self.compiles += 1
            self.compile_state = state
            self._cond.notify_all()

    def told_connected(self, state: bytes) -> None:
        """Who is connected now, as one line of JSON: the records `loom.presence` lists."""
        with self._cond:
            self.connected += 1
            self.connected_state = state
            self._cond.notify_all()

    def library_at(self, gen: int) -> None:
        """The library's generation as it now stands (`library.generation`); counted only when it moved."""
        state = json.dumps({"gen": gen}).encode()
        with self._cond:
            if state != self.library_state:
                self.library += 1
                self.library_state = state
                self._cond.notify_all()

    def drafted(self, state: bytes) -> None:
        """A save's changed blocks, as one line of JSON, said before the build that publishes them runs TeX."""
        with self._cond:
            self.drafts += 1
            self.drafts_state = state
            self._cond.notify_all()

    def close(self) -> None:
        """End every stream: the server is stopping."""
        with self._cond:
            self._closed = True
            self._cond.notify_all()

    def counts(self) -> tuple[int, int, int, int, int, int]:
        return (self.count, self.compiles, self.connected, self.library, self.ends, self.drafts)

    def wait(
        self, seen: tuple[int, int, int, int, int, int], timeout: float
    ) -> tuple[int, int, int, int, int, int] | None:
        """The publication, compile, connection, library, build-end and draft counts once any is past `seen`, or as they stand after `timeout`; None once closed."""
        with self._cond:
            self._cond.wait_for(lambda: self._closed or self.counts() != seen, timeout)
            return None if self._closed else self.counts()


def write_serve_json(root: Path, port: int) -> str:
    """Record where this server is listening, and keep the token a write must carry; return the token.

    A command that wants to print an openable link reads the port and the pid in `serve.json` to know whether anything is listening. The **token** is what makes the write API safe to leave running: a browser blocks a cross-origin *response* and never the *request*, so any page the author happens to be reading could otherwise POST into their quilt. A cross-site form post cannot set a custom header, so requiring one closes it. This is CSRF protection and not a login -- it keeps other *pages* out, not other people. It is kept outside the quilt, in the machine's place (`loom.machine`), so a quilt committed or copied whole carries none.
    """
    import os
    import secrets

    from loom.machine import write_token

    token = secrets.token_urlsafe(24)
    try:
        write_token(root, token)
    except OSError as exc:
        from loom.errors import EnvError
        from loom.machine import token_file

        raise EnvError(_could_not("the server's write token", token_file(root).parent, exc)) from exc
    p = root / SERVE_JSON
    own.mkdir(p.parent, root=root)
    own.write_text(
        p,
        json.dumps(
            {
                "port": port,
                "pid": os.getpid(),
                "url": f"http://127.0.0.1:{port}/",
                # a copied quilt carries the file, and a link it printed would open the other quilt's viewer
                "root": str(Path(root).resolve()),
            },
            indent=1,
        )
        + "\n",
        encoding="utf-8",
    )
    return token


def read_serve_json(root: Path) -> dict[str, object]:
    """What the running server said about itself, or {} when nothing is listening."""
    try:
        data = json.loads((root / SERVE_JSON).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def open_url(root: Path, path: str = "") -> str:
    """A link into the running viewer, or '' when nothing is listening.

    Parameters
    ----------
    root : Path
        The quilt root.
    path : str, default ''
        Where in the viewer to land, without a leading slash; '' is the home page.

    Returns
    -------
    str
        An absolute `http://127.0.0.1:<port>/...` URL, or '' when the file's pid is gone, nothing accepts a connection on its port, or the file names another quilt.

    Notes
    -----
    `serve.json` outlives the process that wrote it, so both the pid and the port are checked. The pid alone is not enough: a server that died can keep its pid as a zombie its parent has not reaped, and a restart of the machine can give the pid to another program; neither holds the port.

    See Also
    --------
    write_serve_json : What puts the port and the pid there.
    """
    import os

    data = read_serve_json(root)
    port, pid = data.get("port"), data.get("pid")
    if not isinstance(port, int) or not isinstance(pid, int) or data.get("root") != str(Path(root).resolve()):
        return ""
    try:
        os.kill(pid, 0)
    except (OSError, ProcessLookupError):
        return ""
    if not _accepts(port):
        return ""
    return f"http://127.0.0.1:{port}/{path.lstrip('/')}"


def _accepts(port: int) -> bool:
    """Whether anything accepts a connection on the loopback at `port`.

    Connects and closes without a request, which the server's handler ends on at once; a port out of range accepts nothing.
    """
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.5)
        try:
            return probe.connect_ex(("127.0.0.1", port)) == 0
        except (OSError, OverflowError):
            return False


def viewer_version(bundle: Path) -> str:
    """The version a built viewer names itself by (`_app/version.json`); '' where it names none."""
    try:
        return str(json.loads((bundle / "_app" / "version.json").read_text(encoding="utf-8")).get("version", ""))
    except (OSError, ValueError, AttributeError):
        return ""


class CannotBind(Exception):
    """The server's port could not be bound: taken, or refused; `why` is what the system said."""

    def __init__(self, port: int, why: str) -> None:
        super().__init__(f"cannot bind port {port}: {why}")
        self.port, self.why = port, why


class HeldBundle:
    """The viewer a server started with, held aside and served from there, and whether loom on disk has moved on since.

    `loom serve` keeps the Python it started with, so serving the bundle from where it is vendored would hand a newer viewer to an older server once it is vendored again. What is held is the machine's one copy of that version, shared by every server of it (`hold_viewer`). A server stopped, cleanly or outright, leaves its mark and, where it held the last one, the copy, until the next server to start removes both. `stale()` is what `/_api` reports, so a viewer can say to restart.
    """

    def __init__(self, source: Path) -> None:
        self.source = source
        self.path, self._mark = hold_viewer(source)
        self.version = viewer_version(self.path)
        self.code = code_stamp()

    def stale(self) -> bool:
        """Whether the viewer vendored, or loom's code, has changed since the server started."""
        return viewer_version(self.source) != self.version or code_stamp() != self.code

    def close(self) -> None:
        """Let go of the copy: this server's mark goes, and the copy stays for the next server of its version, or for the next start to remove."""
        self._mark.unlink(missing_ok=True)


#: How many times a start copies a bundle that changes while it is copied, and how long it waits between, before it stops.
_COPIES, _REST = 5, 0.5
#: A folder of `machine.viewers()` named as a version (`_viewer_key`); one being made or being removed, with its maker's pid.
_VERSION = re.compile(r"[a-z0-9][a-z0-9._+-]{0,63}")
_ASIDE = re.compile(r"\.(staged|removing)-([0-9]+)-[0-9a-f]{8}")


def hold_viewer(source: Path) -> tuple[Path, Path]:
    """The machine's copy of the viewer at `source`, made when it is not there, and this process's mark that it holds it.

    Copies are kept in `machine.viewers()`, one folder a version (`viewer_version`) holding the copy, `viewer/`, and a mark for each process that holds it, `held/<pid>`. A folder under a version's name is always whole: a copy is made in a staged folder beside the others, from a bundle that stood still while it was copied (`_copy_at_rest`), and renamed into place; a version is removed by renaming it aside first. Under the folder's lock, a process marks what it holds, then lets go of what no live process holds (`_let_go`). A viewer that names no version is held as a copy of this process's alone, `unversioned-<pid>`, let go the same way.

    Parameters
    ----------
    source : Path
        The bundle as vendored or built.

    Returns
    -------
    tuple of Path
        The copy to serve, and the mark to remove when the server stops (`HeldBundle.close`).

    Raises
    ------
    EnvError
        Where loom cannot write its folder of viewers, where a version's name there is taken by something loom did not make, or where the bundle changed every time it was copied.
    """
    import shutil
    import uuid

    from loom.errors import EnvError
    from loom.locks import locked
    from loom.machine import viewers

    home = viewers()
    pid = os.getpid()
    try:
        home.mkdir(parents=True, exist_ok=True)
        with locked(home / ".lock"):
            key = _viewer_key(viewer_version(source), pid)
            if not _is_version(home / key):
                staged = home / f".staged-{pid}-{uuid.uuid4().hex[:8]}"
                try:
                    _copy_at_rest(source, staged / "viewer")
                except BaseException:
                    # a start that stops leaves nothing of its own behind
                    shutil.rmtree(staged, ignore_errors=True)
                    raise
                # named by what was copied, which a bundle vendored again before it was copied may not have been
                key = _viewer_key(viewer_version(staged / "viewer"), pid)
                if _is_version(home / key):
                    shutil.rmtree(staged, ignore_errors=True)
                elif os.path.lexists(home / key):
                    shutil.rmtree(staged, ignore_errors=True)
                    raise EnvError(
                        f"{home / key} is not a viewer loom kept; move it out of {home}, then start the server again"
                    )
                else:
                    staged.rename(home / key)
            mark = home / key / "held" / str(pid)
            mark.parent.mkdir(exist_ok=True)
            # a link at this pid's own name goes itself, and the mark is made with `O_NOFOLLOW`, so nothing is made where a link leads
            if mark.is_symlink():
                own.unlink(mark, root=home)
            os.close(own.os_open(mark, os.O_WRONLY | os.O_CREAT, 0o666, root=home))
            aside = _let_go(home)
    except OSError as exc:
        raise EnvError(_could_not("the viewer", home, exc, room="about 11 MB")) from exc
    for folder in aside:
        shutil.rmtree(folder, ignore_errors=True)
    return home / key / "viewer", mark


def _copy_at_rest(source: Path, dest: Path) -> None:
    """Copy the bundle at `source` to `dest`, keeping the copy only if the bundle's listing, each file's path, size and modification time, is the same after the copy as before it.

    A bundle being vendored changes under the copy: a listing that differs, or a file of it gone while it is listed or copied, is copied again after a rest, `_COPIES` times at most. A copy that fails while the bundle's listing stands as it was is not the bundle's doing, and its error is raised.
    """
    import shutil

    from loom.errors import EnvError

    def listing() -> list[tuple[str, int, int]]:
        return sorted(
            (os.path.relpath(os.path.join(folder, name), source), st.st_size, st.st_mtime_ns)
            for folder, _dirs, files in os.walk(source)
            for name in files
            for st in [os.lstat(os.path.join(folder, name))]
        )

    def still(before: list[tuple[str, int, int]]) -> bool:
        try:
            return listing() == before
        except OSError:
            return False

    for attempt in range(_COPIES):
        if attempt:
            time.sleep(_REST)
        try:
            before = listing()
        except OSError:
            continue
        try:
            shutil.copytree(source, dest)
        except OSError:
            shutil.rmtree(dest, ignore_errors=True)
            if still(before):
                raise
            continue
        if still(before):
            return
        shutil.rmtree(dest, ignore_errors=True)
    raise EnvError(
        f"the viewer at {source} changed each of the {_COPIES} times loom copied it; start the server again once it has been vendored or built"
    )


def _could_not(what: str, folder: Path, exc: OSError, room: str = "") -> str:
    """What to say when loom cannot keep `what` in `folder`: why, and the step that mends it, by the cause: a file where a folder belongs, the folder's lock unreadable, no room, or no permission."""
    import errno
    import shutil

    where = Path(exc.filename) if isinstance(exc.filename, str) else folder
    if isinstance(exc, shutil.Error) and exc.args and exc.args[0]:
        why = str(exc.args[0][0][2])
    else:
        why = exc.strerror or str(exc)
    said = f"cannot keep {what} in {folder}: {why}"
    if exc.errno in (errno.EEXIST, errno.ENOTDIR):
        # the file in the way is `where` itself (File exists) or the nearest of its folders that is a file (Not a directory)
        blocker = next((p for p in (where, *where.parents) if os.path.lexists(p) and not p.is_dir()), where)
        return f"{said}; a file stands at {blocker} where loom keeps a folder: move it, then start the server again"
    if exc.errno == errno.ENOSPC or "No space left" in why:
        return f"{said}; free {room or 'some room'} there, then start the server again"
    if exc.errno in (errno.EACCES, errno.EPERM) and where.name == ".lock" and os.path.lexists(where):
        return f"{said}; loom cannot open its lock {where}: make it readable, then start the server again"
    if exc.errno in (errno.EACCES, errno.EPERM, errno.EROFS) or "Permission denied" in why:
        return (
            f"{said}; make that folder writable{', with room for ' + room if room else ''}, then start the server again"
        )
    return f"{said}; start the server again once that is mended"


def _viewer_key(version: str, pid: int) -> str:
    """A version's folder in `machine.viewers()`: the version where it is a short plain name in small letters, else a digest of it, so that two versions never share a folder on a disk that does not tell case apart; `unversioned-<pid>` for a viewer that names none."""
    if not version:
        return f"unversioned-{pid}"
    if _VERSION.fullmatch(version):
        return version
    return "v-" + hashlib.sha256(version.encode("utf-8")).hexdigest()[:16]


def _real_folder(path: Path) -> bool:
    """Whether `path` is a folder itself, not a link to one."""
    import stat

    try:
        return stat.S_ISDIR(os.lstat(path).st_mode)
    except OSError:
        return False


def _holds_only(path: Path, names: set[str]) -> bool:
    """Whether `path` is a real folder holding nothing but real folders named in `names`, and files whose names begin with a dot, as Finder leaves (`.DS_Store`): what loom makes, looked at without following a link."""
    if not _real_folder(path):
        return False
    try:
        with os.scandir(path) as entries:
            return all(
                (e.name in names and e.is_dir(follow_symlinks=False))
                or (e.name.startswith(".") and e.is_file(follow_symlinks=False))
                for e in entries
            )
    except OSError:
        return False


def _is_version(path: Path) -> bool:
    """Whether `path` is a version as loom keeps one: a real folder named as a version, holding its whole copy `viewer/` and its marks `held/`, both real folders, and nothing else."""
    return (
        bool(_VERSION.fullmatch(path.name)) and _holds_only(path, {"viewer", "held"}) and _real_folder(path / "viewer")
    )


def _pid(name: str) -> int | None:
    """The process a mark or an aside folder names: a positive decimal pid in range; None for any other name, which names no process."""
    if not (name.isascii() and name.isdigit()) or name.startswith("0") or len(name) > 10:
        return None
    pid = int(name)
    return pid if 0 < pid < 2**31 else None


def _let_go(home: Path) -> list[Path]:
    """Under `home`'s lock, take aside what no live process holds, and return it to be deleted once the lock is let go.

    A version with no mark of a live process, a staged copy whose maker is gone, a folder a remover now gone was deleting: each is renamed to a removing folder of this process's, so a deletion cut short leaves nothing under a version's name and a later start finishes it. A mark of a process gone is removed. Only what has loom's own shape is touched, looked at without following a link; anything else in the folder, a link, a person's file, a mark whose name is no pid, is left where it is, and a folder that is itself a link is left whole. A removal that fails is left for a later start.
    """
    import uuid

    if not _real_folder(home):
        return []
    aside: list[Path] = []

    def take(path: Path) -> None:
        to = home / f".removing-{os.getpid()}-{uuid.uuid4().hex[:8]}"
        try:
            path.rename(to)
        except OSError:
            return
        aside.append(to)

    try:
        with os.scandir(home) as found:
            entries = [e.name for e in found]
    except OSError:
        return []
    for name in entries:
        path = home / name
        side = _ASIDE.fullmatch(name)
        if side is not None:
            owner = _pid(side.group(2))
            if owner is not None and not _alive(owner) and _holds_only(path, {"viewer", "held"}):
                take(path)
            continue
        if not _is_version(path):
            continue
        held = False
        try:
            with os.scandir(path / "held") as marks:
                for mark in list(marks):
                    owner = _pid(mark.name)
                    if owner is None or not mark.is_file(follow_symlinks=False):
                        continue
                    if _alive(owner):
                        held = True
                    else:
                        with contextlib.suppress(OSError):
                            os.unlink(mark.path)
        except FileNotFoundError:
            pass
        except OSError:
            continue
        if not held:
            take(path)
    return aside


def _alive(pid: int) -> bool:
    """Whether a process `pid` is running; another user's counts as running. A pid the system has given again to another process keeps a copy while that process runs. On Windows, where asking a process with a signal ends it, every mark counts as held."""
    if pid == os.getpid() or sys.platform == "win32":
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class LiveBundle:
    """A viewer served from where it is built, for trying a change to it: every request reads the directory as it stands, so a rebuild shows on a reload, with no vendoring and no restart.

    What `HeldBundle` is for does not hold here: the server may be older than the viewer it hands out, which is the price of the loop and why this is asked for by name (`loom serve --viewer`). `version` is the build there now, so `/_api` tells a tab holding an earlier one that it is behind; `stale()` is whether loom's own code has changed since the server started.
    """

    def __init__(self, source: Path) -> None:
        self.source = self.path = source
        self.code = code_stamp()

    @property
    def version(self) -> str:
        return viewer_version(self.path)

    def stale(self) -> bool:
        return code_stamp() != self.code

    def close(self) -> None:
        """Nothing was copied, so nothing is removed."""


class LoomHandler(SimpleHTTPRequestHandler):
    bundle_dir: Path = Path(".")
    #: The viewer held at start (`HeldBundle`) or served from where it lies (`LiveBundle`), which `/_api` reports on; None outside a server.
    held: HeldBundle | LiveBundle | None = None
    build_dir: Path = Path(".")
    #: The compile folders, which `/build/tex/` answers from.
    tex_dir: Path = Path(".")
    #: The quilt to write into. `None` serves the corpus read-only and answers `/_api` with 404, which is the
    #: discovery mechanism working: a viewer that gets 404 shows no editing affordances.
    quilt_root: Path | None = None
    #: Rebuild the manifest, set when the server owns one. A write answers once it is recorded and then publishes; the answer's `publication` is the number of a build that begins after it was recorded (`upcoming`), and the stream's `built` event says when it published or failed. Pending review decisions publish queue metadata only (DR-315-luisa).
    rebuild: Callable[..., None] | None = None
    #: The number of the next build to begin, told whether the write it answers changed records alone (`ServeSession.upcoming`); None outside a server.
    upcoming: Callable[..., int] | None = None
    #: Held around the act of a write that changes records alone (`ServeSession.recording`); None outside a server.
    recording: Callable[[], contextlib.AbstractContextManager[None]] | None = None
    #: Held by every build; a write takes it only when it publishes the site itself (`render.api.PUBLISHES`).
    publication_lock: Any = None
    #: The server's publications, set when it owns a build: what `/_api/stream` reports.
    publications: Publications | None = None
    #: What the viewer shows of the quilt, which `/_files/` answers; None serves no project file.
    shown: Shown | None = None
    #: The frames origin's address, which `GET /_api` gives the viewer; '' when there is none.
    frames: str = ""
    #: The earlier layout the quilt is in while the server waits for it to be brought forward (`ServeSession.older`); None once it is in this loom's.
    older: int | None = None
    #: What the publisher does once `library-upgrade` has answered: `ServeSession.bring_forward`; None outside a server.
    brought_forward: Callable[[], None] | None = None
    #: The library's generation as it stands, said on the stream when it moved: `ServeSession.library_moved`; None outside a server.
    library_gen: Callable[[], int | None] | None = None

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        if os.environ.get("LOOM_SERVE_LOG"):
            super().log_message(format, *args)

    def _held_back(self, path: str) -> bool:
        """Whether a waiting server answers `path` with `format-old`: all but the viewer's own files, `GET /_api` and the stream.

        `/build/`, the project's files and every other `/_api/` address read what this loom's layout names, which an earlier one's quilt does not hold.
        """
        return self.older is not None and path.startswith((BUILD_URL, FILES_URL, "/_api/")) and path != "/_api/stream"

    def _format_old(self) -> None:
        """Answer a request a waiting server does not serve: 409 `format-old`."""
        self._json(
            HTTPStatus.CONFLICT,
            {
                "error": {
                    "code": "format-old",
                    "message": f"this quilt was made by an earlier loom, in format {self.older}, and this loom reads format {layout.NUMBER}: library-upgrade, or loom upgrade, brings it forward",
                }
            },
        )

    def parse_request(self) -> bool:
        """Refuse, before any method answers it, a request that names another host (`addressed_here`): the token at `/_api` and every file the server reads out would otherwise go to a rebinding domain's page."""
        if not super().parse_request():
            return False
        if not addressed_here(self):
            self.send_error(HTTPStatus.FORBIDDEN, "This server answers only as 127.0.0.1 or localhost, at its own port")
            return False
        return True

    def _resolve(self) -> Path | None:
        path = self.path.split("?", 1)[0].split("#", 1)[0]
        if path.startswith(BUILD_URL):
            base, rel = (
                (self.tex_dir, path[len(TEX_URL) :])
                if path.startswith(TEX_URL)
                else (self.build_dir, path[len(BUILD_URL) :])
            )
            target = (base / rel).resolve()
            return target if target.is_relative_to(base.resolve()) and target.is_file() else None
        if path.startswith(FILES_URL):
            # a project file the viewer shows, sandboxed like the build output: an image, a PDF, text, or an HTML page drawn with no script where no frames origin runs
            rel = unquote(path[len(FILES_URL) :])
            if self.shown is None or not self.shown.is_shown(rel):
                return None
            root = self.shown.root.resolve()
            target = (root / rel).resolve()
            return target if target.is_relative_to(root) and target.is_file() else None
        if path.startswith((LIBRARY_PDF_URL, LIBRARY_THUMB_URL, LIBRARY_DRAWN_URL)):
            return self._library_file(path)
        if path == "/_api" or path.startswith("/_api/"):
            return None  # answered by do_GET and do_POST, never from the file tree
        rel = path.lstrip("/")
        target = (self.bundle_dir / rel).resolve() if rel else self.bundle_dir / "index.html"
        if target.is_relative_to(self.bundle_dir.resolve()):
            if target.is_file():
                return target
            if target.is_dir() and (target / "index.html").is_file():
                return target / "index.html"
        # a project file's route in the viewer ends in the file's own suffix, `.png` or `.json` among them, and is a route all the same
        if not rel.startswith("file/") and (rel.startswith("_app/") or Path(rel).suffix.lower() in ASSET_SUFFIXES):
            return None  # a missing asset is a 404, never the app shell
        return (
            self.bundle_dir / "index.html"
        )  # every other path is a viewer route, dots included (`/node/ro-thm-1.0.1`)

    def _library_file(self, path: str) -> Path | None:
        """A stored PDF by its hash's 64 digits, its first page as a PNG, or a node drawn by TeX, the last two made when first asked for; None for any other name, one the store lacks, or a drawing nobody's word allows."""
        from loom.library import documents, drawn, thumbs

        if self.quilt_root is None:
            return None
        if path.startswith(LIBRARY_PDF_URL):
            digits = path[len(LIBRARY_PDF_URL) :]
            if not re.fullmatch(r"[0-9a-f]{64}", digits):
                return None
            target = documents.path_of(self.quilt_root, f"sha256:{digits}", "pdf")
            return target if target.is_file() else None
        if path.startswith(LIBRARY_DRAWN_URL):
            return drawn.drawn(self.quilt_root, path[len(LIBRARY_DRAWN_URL) :])
        m = re.fullmatch(r"([0-9a-f]{64})\.png", path[len(LIBRARY_THUMB_URL) :])
        return thumbs.thumb(self.quilt_root, f"sha256:{m.group(1)}") if m else None

    def _json(self, status: HTTPStatus | int, payload: dict[str, object]) -> None:
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self._confine(True)  # every API answer, and the transcript pages `_page` answers under /build/
        self.end_headers()
        self.wfile.write(data)

    #: Set when the socket binds; every write must carry it (plan 0.13 §8).
    token: str = ""
    #: Which quilt this server serves, as `GET /_api` names it: a digest of where it lies, never the place.
    quilt_id: str = ""

    def _csrf(self) -> str:
        """Why this request must be refused, or '' when it may proceed.

        Three checks, and together they are CSRF protection rather than a login: they keep other *pages* out, not other people. A browser blocks a cross-origin **response** and never the **request**, so any page the author happens to be reading could otherwise POST into their quilt and create, resolve or discard. A cross-site form post cannot set a custom header, so requiring one closes it; requiring JSON closes the simple-form path that needs no header at all; and a request the browser says came from another page (`from_elsewhere`) is refused outright.
        """
        elsewhere = from_elsewhere(self)
        if elsewhere:
            return elsewhere
        kind = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if kind != "application/json":
            return "a write must be application/json"
        if self.token and self.headers.get("X-Loom-Token") != self.token:
            return "this request carries no valid X-Loom-Token"
        return ""

    def do_POST(self) -> None:  # noqa: N802
        """The write API (specs/write-api.md). Localhost only, like everything else this server does."""
        from loom.render.api import NO_REBUILD, PUBLISHES, RECORD_WRITES, UPGRADE, ApiError, handle
        from loom.render.endpoints.library import WRITES, answered

        path = self.path.split("?", 1)[0]
        if not path.startswith("/_api/") or self.quilt_root is None:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        kind = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if path in ("/_api/library-receive", "/_api/paper-receive") and kind == "application/octet-stream":
            self._receive(path.removeprefix("/_api/"))
            return
        refused = self._csrf()
        if refused:
            self._json(HTTPStatus.FORBIDDEN, {"error": {"code": "refused", "message": refused}})
            return
        if self.older is not None and path != f"/_api/{UPGRADE}":
            self._format_old()
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        from loom.render.api import MAX_BODY

        if length > MAX_BODY:
            self._json(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                {"error": {"code": "too-large", "message": f"a write is at most {MAX_BODY // (1024 * 1024)} MB"}},
            )
            return
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw.decode("utf-8") or "{}")
            if not isinstance(body, dict):
                raise ValueError("body must be an object")
        except (UnicodeDecodeError, ValueError) as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"error": {"code": "bad-json", "message": str(exc)}})
            return
        try:
            endpoint = path[len("/_api/") :]
            from contextlib import nullcontext

            # a write that publishes the site itself must not race a build publishing an older one; every other act takes the door's lock alone, so it never waits behind a build's TeX
            lock = (
                self.publication_lock if self.publication_lock is not None and endpoint in PUBLISHES else nullcontext()
            )
            # reads need no rebuild, nor do review decisions, which publish queue metadata themselves
            publishes = self.rebuild is not None and self.upcoming is not None and endpoint not in NO_REBUILD
            records = endpoint in RECORD_WRITES
            acting = self.recording() if records and self.recording is not None else nullcontext()
            with lock, acting:
                answer = handle(self.quilt_root, endpoint, body)
            # the quilt is in this loom's layout now, so the server stops waiting before it answers, and the viewer's next request is served
            if endpoint == UPGRADE and self.brought_forward is not None:
                self.brought_forward()
            # Answered as soon as it is recorded, naming a build that begins after it, then published: by that build, or by the one asked for here once any build in flight has ended.
            n = self.upcoming(records=records) if publishes and self.upcoming is not None else 0
            if n:
                answer = {**answer, "publication": n}
            if endpoint in WRITES and self.library_gen is not None:
                answer = answered(endpoint, answer, self.library_gen())
            try:
                self._json(HTTPStatus.OK, answer)
            finally:
                # published even when the page went before its answer reached it
                if n:
                    self._publish(n, records=records)
        except ApiError as exc:
            self._json(exc.status, exc.answer())
        except Exception as exc:  # noqa: BLE001
            # A write that failed for a reason nobody anticipated is still the publisher's answer, not a dead socket.
            self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": {"code": "failed", "message": str(exc)}})

    def _publish(self, n: int, records: bool) -> None:
        """Build `n`, which publishes a write already answered, unless a build numbered `n` or later has begun since; it ends published or failed, never unsaid, since a page marks itself updating until it hears which (`Publications.built_state`)."""
        pubs = self.publications
        assert self.rebuild is not None
        try:
            self.rebuild(records=records, answered=n)
        except Exception as exc:  # noqa: BLE001 -- the answer is sent; what failed is said on the stream
            print(f"loom serve: a write is recorded, but its publication failed: {failure(exc)}", file=sys.stderr)
            if pubs is not None and pubs.last_published < n and pubs.last_failed < n:
                pubs.failed(n, failure(exc))
            return
        # a build that never began (the server stopping) is said as one that failed
        if pubs is not None and pubs.last_published < n and pubs.last_failed < n:
            pubs.failed(n, "the server stopped before it published")

    def _receive(self, endpoint: str) -> None:
        """`library-receive` and `paper-receive`: a dropped file's bytes, streamed as they arrive to the library's intake (specs/write-api.md §6) or to a drop outside the quilt that `paper-import` brings in, the two writes whose body is not JSON.

        Checked as every write is but for its type, which keeps out what requiring JSON keeps out: a page of another site may not send `application/octet-stream` without asking first. It writes only the drop, so it takes no lock a publication holds, and nothing is rebuilt after it.
        """
        from urllib.parse import parse_qs, urlsplit

        from loom.render.endpoints import paper
        from loom.render.endpoints.base import ApiError
        from loom.render.endpoints.library import answered, receive_stream

        assert self.quilt_root is not None
        refused = from_elsewhere(self) or (
            "this request carries no valid X-Loom-Token"
            if self.token and self.headers.get("X-Loom-Token") != self.token
            else ""
        )
        if refused or self.older is not None:
            from loom.library.intake import _drain

            self.close_connection = True
            told = self.headers.get("Content-Length") or "0"
            _drain(self.rfile, int(told) if re.fullmatch(r"[0-9]+", told) else 0)  # so the sender reads why
            if refused:
                self._json(HTTPStatus.FORBIDDEN, {"error": {"code": "refused", "message": refused}})
            else:
                self._format_old()
            return
        told = (self.headers.get("Content-Length") or "").strip()
        if not re.fullmatch(r"[0-9]+", told):
            self.close_connection = True
            self._json(
                HTTPStatus.LENGTH_REQUIRED,
                {"error": {"code": "length-required", "message": "a file is sent with its Content-Length"}},
            )
            return
        length = int(told)
        query = parse_qs(urlsplit(self.path).query)
        try:
            if endpoint == "paper-receive":
                drop = (query.get("drop") or [""])[0] or None
                self._json(
                    HTTPStatus.OK, paper.receive_stream(drop, (query.get("path") or [""])[0], self.rfile, length)
                )
                return
            answer = receive_stream(self.quilt_root, (query.get("name") or [""])[0], self.rfile, length)
            gen = self.library_gen() if self.library_gen is not None else None
            self._json(HTTPStatus.OK, answered("library-receive", answer, gen))
        except ApiError as exc:
            self.close_connection = True
            self._json(exc.status, exc.answer())
        except Exception as exc:  # noqa: BLE001 -- a receive that failed for a reason nobody anticipated is still an answer
            self.close_connection = True
            self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": {"code": "failed", "message": str(exc)}})

    def _events(self) -> None:
        """`GET /_api/events?session=<id>&since=<seq>`: what has landed in a session's inbox since a sequence number.

        **Fine events for appends, coarse for everything else** (plan 0.13 §8). A message is the smallest unit loom can stream -- it never sees the model, so a "typing" feel could only come from an agent writing partial messages -- and everything else a reader needs still arrives through the manifest it already polls. Rebuilding the whole manifest per message would reintroduce the re-render that closed open boxes under the reader.

        The answer carries `seq`, so a client that finds a gap between what it has and what it is given knows it missed some and resyncs the coarse way rather than stitching a stream together from the middle.
        """
        from urllib.parse import parse_qs, urlsplit

        from loom.mailbox import public, transcript
        from loom.sessions import ID

        if self.quilt_root is None:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        query = parse_qs(urlsplit(self.path).query)
        sid = (query.get("session") or [""])[0]
        try:
            since = int((query.get("since") or ["0"])[0])
        except ValueError:
            since = 0
        if not sid:
            self._json(HTTPStatus.BAD_REQUEST, {"error": {"code": "missing-field", "message": "session is required"}})
            return
        # The id is joined into a path, so it is held to the shape an id has.
        if not ID.match(sid):
            self._json(
                HTTPStatus.BAD_REQUEST, {"error": {"code": "bad-session", "message": f"not a session id: {sid}"}}
            )
            return
        log = transcript(self.quilt_root, sid)
        events = log.since(since)
        self._json(
            HTTPStatus.OK,
            {
                "session": sid,
                "from": since,
                "seq": log.seq,
                "events": [public(e) for e in events],
            },
        )

    def _page(self) -> bool:
        """Answer `/build/transcripts/<session>/<n>.json` from the inbox itself, and say whether this was one.

        The build writes these pages, but a message rebuilds nothing, so under a running server they go stale; the Chat reads the newest page on opening and would otherwise receive the whole tail since the last build in one poll (study F14).
        """
        import re as _re

        from loom.records.ids import SESSION

        m = _re.fullmatch(_re.escape(BUILD_URL) + rf"transcripts/({SESSION})/(\d+)\.json", self.path.split("?", 1)[0])
        if m is None or self.quilt_root is None:
            return False
        from loom.mailbox import page

        self._json(HTTPStatus.OK, page(self.quilt_root, m.group(1), int(m.group(2))))
        return True

    def do_GET(self) -> None:  # noqa: N802
        if self._held_back(self.path.split("?", 1)[0]):
            self._format_old()
            return
        if self._page():
            return
        if self.path.split("?", 1)[0] == "/_api/events":
            self._events()
            return
        if self.path.split("?", 1)[0] == "/_api/stream":
            self._stream()
            return
        if self.path.split("?", 1)[0] == "/_api/here":
            self._here()
            return
        if self.path.split("?", 1)[0] == "/_api":
            from loom.render.api import UPGRADE, discovery

            if self.quilt_root is None:
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            # the token is the viewer's alone: a page in another origin, a sandboxed one's `null` included, is not given it
            elsewhere = from_elsewhere(self)
            if elsewhere:
                self._json(HTTPStatus.FORBIDDEN, {"error": {"code": "refused", "message": elsewhere}})
                return
            frames = {"frames": self.frames} if self.frames else {}
            # the viewer this server serves, and whether loom has been updated under it, so a page can say to reload or to restart
            served = {"viewer": self.held.version, "stale": self.held.stale()} if self.held else {}
            # the agent servers alive as the server last looked, where the stream that says when they change is served; no request waits on `.loom/local/live/`
            connected = (
                {"connected": json.loads(self.publications.connected_state)} if self.publications is not None else {}
            )
            # the layout the quilt is in and the one this loom reads: a waiting server serves `library-upgrade` alone
            found = self.older if self.older is not None else layout.NUMBER
            served_api = discovery() if self.older is None else {**discovery(), "capabilities": [UPGRADE]}
            from loom.app.registry import home_url

            # the home page, so a page whose server stopped can send the person back to it
            home = home_url()
            # the quilt's folder, for the viewer to name where an agent's app should open: answered only to a request carrying the token, which the viewer asks again with, so the place never reaches a caller without it
            carries = bool(self.token) and self.headers.get("X-Loom-Token") == self.token
            self._json(
                HTTPStatus.OK,
                {
                    **served_api,
                    "format": {"found": found, "reads": layout.NUMBER},
                    "token": self.token,
                    **({"quilt": self.quilt_id} if self.quilt_id else {}),
                    # the home stops a server it found at the pid the server gives here, never at one a file names
                    "pid": os.getpid(),
                    **({"root": str(Path(self.quilt_root).resolve())} if carries else {}),
                    "stream": self.publications is not None,
                    **connected,
                    **frames,
                    **served,
                    **({"home": home} if home else {}),
                },
            )
            return
        target = self._resolve()
        if target is None or not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        data = target.read_bytes()
        ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        if target.suffix in (".html", ".js", ".css", ".json", ".svg"):
            ctype += "; charset=utf-8"
        held = self.path.split("?", 1)[0].startswith(
            (BUILD_URL, FILES_URL, LIBRARY_PDF_URL, LIBRARY_THUMB_URL, LIBRARY_DRAWN_URL)
        )
        # a document named by its hash never changes
        forever = self.path.split("?", 1)[0].startswith((LIBRARY_PDF_URL, LIBRARY_THUMB_URL, LIBRARY_DRAWN_URL))
        etag = '"' + hashlib.sha256(data).hexdigest()[:32] + '"'
        if self.headers.get("If-None-Match") == etag:
            self.send_response(HTTPStatus.NOT_MODIFIED)
            self.send_header("ETag", etag)
            self._confine(held)  # a 304's headers replace the cached copy's, which may predate them
            self.end_headers()
            return
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("ETag", etag)
        self.send_header("Cache-Control", "public, max-age=31536000, immutable" if forever else "no-cache")
        self._confine(held)
        self.end_headers()
        self.wfile.write(data)

    def _confine(self, held: bool) -> None:
        """Send `CONFINED` for a file the quilt holds; the viewer's own bundle runs unconfined."""
        if held:
            for name, value in CONFINED.items():
                self.send_header(name, value)

    def _here(self) -> None:
        """`GET /_api/here`: the last place a viewer tab reported, for `loom here`, which reads the token from the machine's place (`loom.machine`).

        Where a person is reading, and the words they selected, are theirs: the token is required, and so is this server's own origin when a browser sends one.
        """
        from loom.render.api import reading_place

        if self.quilt_root is None:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        elsewhere = from_elsewhere(self)
        if elsewhere:
            self._json(HTTPStatus.FORBIDDEN, {"error": {"code": "refused", "message": elsewhere}})
            return
        if not self.token or self.headers.get("X-Loom-Token") != self.token:
            self._json(
                HTTPStatus.FORBIDDEN,
                {"error": {"code": "refused", "message": "this request carries no valid X-Loom-Token"}},
            )
            return
        self._json(HTTPStatus.OK, reading_place(self.quilt_root))

    def _stream(self) -> None:
        """`GET /_api/stream`: a server-sent event, `manifest`, carrying nothing, each time a new manifest is published; `compiles`, carrying how every compile stands, `connected`, carrying the agent servers alive, and `built`, carrying how the builds ended (`Publications.built_state`), each on opening and each time it changes; `library`, carrying `{"gen": N}`, each time the library's generation moves (`library-views.md` §2, "Freshness"); and `drafted`, carrying a save's changed blocks as source before its build runs TeX (`render.quick`), said before a `built` that comes with it.

        The viewer fetches the manifest as it would on a poll and learns nothing of what changed. Held open on its own thread; a comment every `HEARTBEAT` seconds keeps an idle one alive, and the server's stop ends it.
        """
        pubs = self.publications
        if pubs is None or self.quilt_root is None:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        seen = pubs.counts()
        try:
            self.wfile.write(b": open\n\nevent: compiles\ndata: " + pubs.compile_state + b"\n\n")
            self.wfile.write(b"event: connected\ndata: " + pubs.connected_state + b"\n\n")
            self.wfile.write(b"event: built\ndata: " + pubs.built_state + b"\n\n")
            self.wfile.flush()
            while True:
                now = pubs.wait(seen, HEARTBEAT)
                if now is None:
                    return
                if now == seen:
                    self.wfile.write(b": still open\n\n")
                if now[0] != seen[0]:
                    self.wfile.write(b"event: manifest\ndata:\n\n")
                if now[1] != seen[1]:
                    self.wfile.write(b"event: compiles\ndata: " + pubs.compile_state + b"\n\n")
                if now[2] != seen[2]:
                    self.wfile.write(b"event: connected\ndata: " + pubs.connected_state + b"\n\n")
                if now[3] != seen[3]:
                    self.wfile.write(b"event: library\ndata: " + pubs.library_state + b"\n\n")
                if now[5] != seen[5]:
                    self.wfile.write(b"event: drafted\ndata: " + pubs.drafts_state + b"\n\n")
                if now[4] != seen[4]:
                    self.wfile.write(b"event: built\ndata: " + pubs.built_state + b"\n\n")
                seen = now
                self.wfile.flush()
        except OSError:
            return

    def do_HEAD(self) -> None:  # noqa: N802
        if self._held_back(self.path.split("?", 1)[0]):
            self.send_error(HTTPStatus.CONFLICT)
            return
        target = self._resolve()
        if target is None:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        self.send_response(HTTPStatus.OK)
        self.end_headers()


class FramesHandler(SimpleHTTPRequestHandler):
    """The frames origin: the project's shown files on a port of their own, so an HTML page runs as a page of its own origin, never the viewer's.

    It answers GET and HEAD for shown files and nothing else -- no `/_api`, no bundle, no build output, no store -- and only to a request addressed to its own host and port, which keeps a rebinding domain out. An HTML page gets `BRIDGE`, and every answer `FRAMED`. A page here can read the project's other shown files, as any page on a local server can, but never the viewer: the write API refuses this origin (`from_elsewhere`) and sends no CORS headers.
    """

    shown: Shown | None = None
    #: The viewer origins a page may be told to post to: this server's sibling at 127.0.0.1 and at localhost.
    viewers: tuple[str, ...] = ()

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        if os.environ.get("LOOM_SERVE_LOG"):
            super().log_message(format, *args)

    def _target(self) -> Path | None:
        if not addressed_here(self) or self.shown is None:
            return None
        rel = unquote(self.path.split("?", 1)[0].split("#", 1)[0].lstrip("/"))
        if not self.shown.is_shown(rel):
            return None
        root = self.shown.root.resolve()
        target = (root / rel).resolve()
        return target if target.is_relative_to(root) and target.is_file() else None

    def _listing(self) -> bytes | None:
        """`/.loom/files.json`: every shown file's path, the one thing here that is not a shown file, at an address no shown file can have since `.loom` is never shown; so a page can find what the project holds."""
        if self.path.split("?", 1)[0] != "/.loom/files.json" or self.shown is None or not addressed_here(self):
            return None
        return json.dumps({"files": self.shown.walk()}).encode("utf-8")

    def _answer(self, body: bool) -> None:
        from urllib.parse import parse_qs, urlsplit

        listing = self._listing()
        if listing is not None:
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(listing)))
            self.send_header("Cache-Control", "no-cache")
            for name, value in FRAMED.items():
                self.send_header(name, value)
            self.end_headers()
            if body:
                self.wfile.write(listing)
            return
        target = self._target()
        if target is None:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        data = target.read_bytes()
        ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        if target.suffix.lower() in (".html", ".htm"):
            asked = (parse_qs(urlsplit(self.path).query).get("loom-viewer") or [""])[0]
            viewer = asked if asked in self.viewers else (self.viewers[0] if self.viewers else "")
            script = (BRIDGE % json.dumps(viewer)).encode("utf-8")
            at = data.lower().rfind(b"</body>")
            data = data[:at] + script + data[at:] if at != -1 else data + script
            ctype = "text/html; charset=utf-8"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        for name, value in FRAMED.items():
            self.send_header(name, value)
        self.end_headers()
        if body:
            self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802
        self._answer(True)

    def do_HEAD(self) -> None:  # noqa: N802
        self._answer(False)


def give_back() -> None:
    """Collect the cycles the builds left and, on macOS, hand back the pages the allocator holds free.

    A server at rest allocates nothing, so neither happens on its own, and the process would show its last build's leavings for as long as it rests: on a large quilt, tens of megabytes. Costs a few tens of milliseconds, which is why a server does it once it is at rest (`ServeSession.SETTLE_AFTER`).
    """
    import gc

    gc.collect()
    if sys.platform == "darwin":
        relieve = _relief()
        if relieve is not None:
            relieve(None, 0)


@functools.cache
def _relief() -> Any:
    import ctypes

    try:
        fn = ctypes.CDLL("/usr/lib/libSystem.B.dylib").malloc_zone_pressure_relief
    except (OSError, AttributeError):
        return None
    fn.argtypes, fn.restype = [ctypes.c_void_p, ctypes.c_size_t], ctypes.c_size_t
    return fn


class ServeSession:
    #: Seconds after the last rebuild before the server, at rest, gives back what its builds left (`give_back`): long enough that a burst of saves settles once and a write that follows a write does not meet the collection, which holds the interpreter for tens of milliseconds.
    SETTLE_AFTER = 5.0
    #: Seconds a sweep that stopped because a rendering was at work in another process waits before it looks again.
    SWEEP_AGAIN = 60.0

    def __init__(
        self,
        quilt: Quilt,
        bundle_dir: Path,
        port: int = DEFAULT_PORT,
        compile_masters: bool = True,
        interval: float = 1.0,
        live: bool = False,
        unasked: bool = True,
    ) -> None:
        self.quilt = quilt
        self.bundle_dir = bundle_dir
        #: The earlier layout the quilt is in when this loom can bring it forward (`layout.carriable`): the server then waits, serving the viewer's files, `GET /_api`, the stream and `library-upgrade` and answering anything else `format-old`, and builds, compiles and watches nothing until `bring_forward`; None for a quilt in this loom's layout.
        self.older: int | None = int(layout.found(quilt.root) or 0) if layout.carriable(quilt.root) else None
        #: Held while the server stops waiting, and while a start begins its watchers, so that a stop never leaves one running.
        self._starting = threading.Lock()
        self._handler: type[LoomHandler] | None = None
        #: Serve the bundle from where it lies, read on every request (`LiveBundle`), in place of a copy held from the start.
        self.live = live
        self.port = port
        self.compile_masters = compile_masters
        self.interval = interval
        from loom.library.unasked import Unasked

        #: The unasked job: the works the library's stubs name, tried one at a time after each build (`library.unasked`); None where the server runs without it.
        self.unasked = Unasked(quilt.root, online=self._online) if unasked else None
        # held by every build, and by a write that builds or publishes the site itself (`render.api.PUBLISHES`); reentrant, since such a write may then build
        self.lock = threading.RLock()
        self.builds = 0
        #: Writes through the API that changed more than records, counted as each is answered (`upcoming`), and how many had been when the last scan published began; a build from that scan stands for a write only while the two agree. `_counting` holds the count and the builds' numbering together.
        self._wrote = 0
        self._scanned = 0
        self._counting = threading.Lock()
        #: Writes through the API that change records alone, those whose act is under way and those ended, and how many had ended when the last publication's reading began (`recording`); under `_counting`.
        self._acting = 0
        self._recorded = 0
        self._recorded_read = 0
        #: Set as `stop` begins: from then nothing rebuilds, so a compile cut short or a late save publishes nothing.
        self._stopping = False
        self._settling: threading.Timer | None = None
        self._settling_lock = threading.Lock()
        self._keeping = threading.Lock()
        #: Whether the last build succeeded and nothing has been swept since (`lifetimes`), which the server does at rest; and how many builds have begun, so a sweep can tell that one began while it looked.
        self._sweep_due = False
        self._begun = 0
        #: The files as the build under way read them (`snapshot`), None between builds: what a save drawn ahead of it is checked against (`_draft_ahead`). Set and read with the build's number and its report under `_counting`, so a save drawn ahead sees the three of one moment.
        self._building: dict[Path, float] | None = None
        #: What the watcher saw that no build has taken yet, and whether a thread is building it (`_saw`).
        self._seen_since: set[Path] = set()
        self._building_seen = False
        self._queue = threading.Lock()
        self.httpd: ThreadingHTTPServer | None = None
        #: Whether this server asked the library's listener for its quilt (`library.listen`), which `stop` gives back once.
        self._listening = False
        self.frames: ThreadingHTTPServer | None = None
        self.shown = Shown.of(quilt)
        self.watcher: Watcher | None = None
        #: The look at which agent servers are alive (`loom.presence`), started with the watcher.
        self.presence: Watch | None = None
        #: The look at whether the quilt's Lean records went stale, which checks the Lean again on its own where formalization is on here (`formal.again`).
        self.again: Any = None
        self.held: HeldBundle | LiveBundle | None = None
        self.last_report: BuildReport | None = None
        self.published: dict[Path, float] = {}  # the watched files as the last publication read them
        #: A scan made for the write API while the last publication's was not current, with the sources it read as they stood, handed to every request until one of them changes or a build publishes (`_current_scan`); `_fresh_lock` makes it once for requests that arrive together.
        self._fresh: tuple[frozenset[tuple[Path, float]], ScanResult] | None = None
        self._fresh_lock = threading.Lock()
        self.publications = Publications()
        from loom.render.compiles import Compiles

        self.compiles = (
            Compiles(
                self._compile,
                first=self._reading,
                told=self._compiles_told,
                made=lambda doc: self.rebuild(),
                # the log a failed run left is the problem the manifest names on the document
                failed=lambda doc: self.rebuild(),
            )
            if compile_masters
            else None
        )

    def _online(self) -> bool:
        """Whether the quilt lets loom use the network, read each time: `[library] online` set, and true."""
        cfg = self.quilt.config
        return bool(cfg.online_asked and cfg.online)

    def rebuild(
        self,
        changed: list[Path] | None = None,
        records: bool = False,
        progress: Callable[[str, str, int, int | None], None] | None = None,
        answered: int | None = None,
    ) -> None:
        """Publish the quilt as it is now, building only what changed since the last publication.

        The files are read just before the build, and that reading is what the publication answers for: the watcher is set to it, so a write the API has published is not built again when the watcher sees it, and a change made during a build is seen afterwards. A call from the watcher (`changed` given) builds nothing when everything it saw is already published. A change the scan does not read (`records`, or a watcher's change that `scan_unread` judges so: a record, or a Markdown file) builds from the last scan, unless a write that changed more was answered since that scan began (`upcoming`); what a write of records alone moves under `.loom/` (its journal, the history) is no change the scan reads, whether its own build or the watcher's takes it (`recording`), so a tick publishes from the last scan. `answered`, the build a write's answer named, builds nothing once a build of that number or later has begun, since it began after the write. Every file changed since the last publication, whoever wrote it, asks for the compiles it reaches; the first publication leaves that to `first_build`.
        """
        root = self.quilt.root
        if self._stopping:
            return
        if changed is not None:
            if self.lock.acquire(blocking=False):
                self.lock.release()
            else:
                # a build holds the publication: the save is drawn now rather than once that build is done
                self._draft_ahead(changed)
        with self.lock:
            if self._stopping or (answered is not None and self._begun >= answered):
                return
            try:
                if not records:
                    self._reload()
                # a write of records alone that ended before this reading has its files in it (`recording`)
                with self._counting:
                    recorded = self._recorded
                seen = snapshot(root, self.shown)
            except Exception as exc:
                # numbered and said all the same, so no later build is given the number a write already waits on
                with self._counting:
                    self._begun += 1
                self.publications.failed(self._begun, failure(exc))
                raise
            moved = [p for p, m in seen.items() if self.published.get(p) != m] + [
                p for p in self.published if p not in seen
            ]
            first = self.builds == 0
            if changed is not None:
                changed = moved
                if not changed:
                    return
            # a build that fails sweeps nothing, until one succeeds
            self._sweep_due = False
            # numbered, then told how many writes were answered: a write that names this number was counted first (`upcoming`)
            with self._counting:
                self._building = seen
                self._begun += 1
                n, wrote = self._begun, self._wrote
                # a write of records alone under way, or ended and not yet read by a publication, may have moved files this build read (`recording`)
                recording = self._acting > 0 or self._recorded > self._recorded_read
            # a file of the person's that the scan reads, saved since the last publication and not yet built, is read now rather than marked published unread; loom's own files a write moves (its journal, the history) a build from the last scan reads again or never reads
            theirs = [p for p in moved if not p.relative_to(root).as_posix().startswith(f"{LOOM}/")]
            if changed is not None:
                # the watcher's thread may take a write's files before the write's own build does, and judges them as that build would
                records = scan_unread(root, theirs if recording else changed)
            reuse = (
                self.last_report.result
                if records and self.last_report is not None and self._scanned == wrote and scan_unread(root, theirs)
                else None
            )
            # said again against the publication this build follows, which a drawing made while an earlier build ran was not placed in
            if changed is not None and not records:
                self._draft(changed, n)
            try:
                if records and reuse is None:
                    self._reload()
                if progress is None and changed is not None:
                    from loom.cli.report import Progress

                    with Progress("rebuilding") as shown:
                        report = build(self.quilt, reuse=reuse, progress=shown.told, tex=self.compile_masters)
                else:
                    # the first publication shows the documents as soon as their blocks are made; Review's previews follow
                    early = self._published_early if first else None
                    report = build(self.quilt, reuse=reuse, progress=progress, tex=self.compile_masters, early=early)
                self._sweep_due = True
                with self._counting:
                    self._building = None
                    self.last_report = report = report.kept()
                    self._fresh = None
                    self._recorded_read = max(self._recorded_read, recorded)
                if reuse is None:
                    self._scanned = wrote
                self.builds += 1
                # the references and stubs the build itself wrote are no change to build again for
                nodes = root / LIBRARY_NODES
                if nodes.is_dir():
                    seen = {**seen, **{p: p.stat().st_mtime for p in nodes.glob("*.node")}}
                self.published = seen
                if self.watcher is not None:
                    self.watcher.rebaseline(seen)
            except Exception as exc:
                # a page waiting on this build is told it ended, and why
                self.publications.failed(n, failure(exc))
                raise
            finally:
                with self._counting:
                    self._building = None
            self.publications.published(n)
            self.library_moved(report.result)
            if self.unasked is not None:
                from loom.library.unasked import cited
                from loom.library.unasked import due as works_due

                self.unasked.want(works_due(root, cited(report.result)))
        if changed is not None:
            from loom.cli.report import counted

            names = ", ".join(p.relative_to(self.quilt.root).as_posix() for p in changed[:3])
            print(
                f"loom serve: rebuilt after change to {names}{' …' if len(changed) > 3 else ''}; {counted(len(report.rendered), 'block')} re-rendered",
                file=sys.stderr,
            )
        self._keep_typed(report.result)
        if self.compiles is not None and moved and not first:
            from loom.render.compiles import needs_compiling

            # the watcher's change, or a write through the API (a suggested edit taken, a version restored), which the watcher is set past
            due = needs_compiling(report.result, moved, self._built)
            if due:
                self.compiles.want(due)
        self._settle()

    def _keep_typed(self, result: Any) -> None:
        """Have loom keep, in a thread of its own, each suggested edit whose words the published text already reads (`pending.keep_typed`), and publish again when it kept one; one at a time, so a publication it makes finds nothing left to keep."""
        if self._stopping or result is None or not self._keeping.acquire(blocking=False):
            return

        def run() -> None:
            kept: list[str] = []
            try:
                from loom.pending import keep_typed
                from loom.scan.quilt import reviewer_identity

                kept = keep_typed(result, reviewer_identity(self.quilt.root)[0] or "")
            except Exception as exc:  # noqa: BLE001 -- a suggestion left waiting is still drawn and kept by hand
                print(f"loom serve: could not record a typed-in suggestion kept: {failure(exc)}", file=sys.stderr)
            finally:
                self._keeping.release()
            if kept and not self._stopping:
                try:
                    self.rebuild(records=True)
                except Exception as exc:  # noqa: BLE001 -- the next save or write publishes it
                    print(
                        f"loom serve: a suggestion is recorded kept, but its publication failed: {failure(exc)}",
                        file=sys.stderr,
                    )

        threading.Thread(target=run, daemon=True).start()

    def _published_early(self) -> None:
        """The first build published the documents ahead of Review's previews, its manifest marked `preparing`: the stream says so, and the whole publication follows under the same build's number."""
        self.publications.published(0)

    def _draft_ahead(self, changed: list[Path]) -> None:
        """Say the blocks a save changed while a build is under way, against the last publication, the page a viewer shows: numbered for that build where it read the files as they are now, else for the next to begin, which reads them.

        Nothing is said between builds (a write's act, a build's last steps); the build that takes the save says it then. The build after the one under way says the blocks again against the page that one publishes (`rebuild`).
        """
        with self._counting:
            building, last, n = self._building, self.last_report, self._begun
        if building is None or last is None:
            return

        def now(p: Path) -> float | None:
            try:
                return p.stat().st_mtime
            except OSError:
                return None

        self._draft(changed, n if all(building.get(p) == now(p) for p in changed) else n + 1, last)

    def _saw(self, changed: list[Path]) -> None:
        """The watcher's change, built on a thread of its own so the watcher keeps looking while it builds: one build at a time, a change seen meanwhile waiting for the next, and a save seen while a build is under way drawn at once (`_draft_ahead`)."""
        with self._queue:
            self._seen_since.update(changed)
            busy, self._building_seen = self._building_seen, True
        if busy:
            self._draft_ahead(changed)
            return
        threading.Thread(target=self._build_seen, name="loom-build", daemon=True).start()

    def _build_seen(self) -> None:
        """Build what the watcher saw (`_saw`) until nothing waits."""
        while True:
            with self._queue:
                changed = sorted(self._seen_since)
                self._seen_since.clear()
                if not changed or self._stopping:
                    self._building_seen = False
                    return
            try:
                self.rebuild(changed)
            except Exception as exc:  # noqa: BLE001 -- the next change builds again
                print(f"loom serve: watcher error: {exc}", file=sys.stderr)

    def _draft(self, changed: list[Path], n: int, last: BuildReport | None = None) -> None:
        """Say the blocks a save changed, as source, before build `n` publishes them (`render.quick`), against `last`, the publication they are placed in (default the last build's); a failure here says so and builds all the same."""
        last = last or self.last_report
        if last is None:
            return
        from loom.render.quick import drafted

        try:
            said = drafted(last.result, self.quilt.root, changed)
        except Exception as exc:  # noqa: BLE001
            print(f"loom serve: no draft of the save: {failure(exc)}", file=sys.stderr)
            return
        if said["blocks"]:
            self.publications.drafted(json.dumps({"server": os.getpid(), "build": n, **said}).encode())

    @contextlib.contextmanager
    def recording(self) -> Iterator[None]:
        """Held around the act of a write through the API that changes records alone (`render.api.RECORD_WRITES`), the tick of a box among them.

        From the act's start until a publication whose reading began after it ended, a build judges what moved under `.loom/` (the act's journal, its history line) as that write's, as the write's own build does (`rebuild`); so the watcher's thread, which may take the write's files first, builds them from the last scan too. Counted when the act ends, refused or not.
        """
        with self._counting:
            self._acting += 1
        try:
            yield
        finally:
            with self._counting:
                self._acting -= 1
                self._recorded += 1

    def upcoming(self, records: bool = True) -> int:
        """The number of the next build to begin, which a write already recorded names as the one that publishes it: every build counts once it begins, published or failed, and each begins its reading after it is numbered.

        Read without the publication's lock, so the answer never waits on a build in flight; under `_counting`, which a build holds while it takes its number and reads the count, so a write that changed more than records (`records` False) and names a build is counted before that build decides whether to build from the last scan (`rebuild`).
        """
        with self._counting:
            if not records:
                self._wrote += 1
            return self._begun + 1

    def _settle(self) -> None:
        """Sweep what the last build no longer names (`sweep`) and give back what the builds left (`give_back`) once `SETTLE_AFTER` seconds pass with no rebuild, so neither a save nor a write through the API waits for it; nothing is set once the server is stopping, so a build that ends after `stop` leaves no timer behind."""
        with self._settling_lock:
            if self._settling is not None:
                self._settling.cancel()
            if self._stopping:
                return
            self._settling = threading.Timer(self.SETTLE_AFTER, self._at_rest)
            self._settling.daemon = True
            self._settling.start()

    def _at_rest(self) -> None:
        if self._stopping:
            return
        self.sweep()
        give_back()

    def sweep(self) -> None:
        """Sweep the quilt at rest after a build that succeeded (`lifetimes`), so what that build no longer names goes after it: what goes is found outside the publication lock, which a save waits on, and removed under it only when no build began in between, so none is in flight; a build that raised since sweeps nothing, and after another process's build the cache waits for this server's next one. A sweep that kept a superseded publication's pictures for a page still showing it (`lifetimes.SUPERSEDED`), or stopped while another process rendered, looks again later (`_sweep_later`)."""
        from loom.lifetimes import Swept, condemn

        with self.lock:
            if not self._sweep_due or self.last_report is None:
                return
            self._sweep_due = False
            begun, result, index = self._begun, self.last_report.result, self.last_report.index
        swept = Swept()
        try:
            doomed = condemn(self.quilt.root, result, index=index)
            if doomed.stale:
                # another process built since: its index is not this build's, so the cache waits for this server's next build
                with self.lock:
                    if self._begun == begun:
                        self._sweep_due = True
            # a part at a time, so a save waits for one part at most
            for part in doomed.parts():
                with self.lock:
                    if self._begun != begun:
                        # a build began since: one that succeeds names what it names and sweeps once it settles, one that failed sweeps nothing
                        break
                    part.remove(swept)
                if swept.waited:
                    break
        except Exception as exc:  # noqa: BLE001 -- a sweep is housekeeping; the server keeps serving
            print(f"loom serve: the sweep stopped: {type(exc).__name__}: {exc}", file=sys.stderr)
            return
        if swept.said():
            print(f"loom serve: swept .loom/: {swept.said()}", file=sys.stderr)
        later = time.time() + self.SWEEP_AGAIN if swept.waited else doomed.again
        if later is not None and not doomed.stale:
            self._sweep_later(begun, later)

    def _sweep_later(self, begun: int, when: float) -> None:
        """Sweep again at `when`, by the clock, while no build has begun since `begun`: a build that does sets its own sweep as it settles."""
        # under the lock, so no build begins between the look and the timer
        with self.lock, self._settling_lock:
            if self._begun != begun or self._stopping:
                return
            self._sweep_due = True
            if self._settling is not None:
                self._settling.cancel()
            self._settling = threading.Timer(max(0.0, when - time.time()), self._at_rest)
            self._settling.daemon = True
            self._settling.start()

    def _reload(self) -> None:
        """Read `config.toml` again, so a setting saved in the viewer or by hand is what the next build uses; a file that no longer parses keeps the last config, and says so."""
        import tomllib

        from loom.scan.quilt import load_quilt

        try:
            quilt = load_quilt(self.quilt.root)
        except (tomllib.TOMLDecodeError, OSError) as exc:
            print(f"loom serve: config.toml does not parse, so the last config stays: {exc}", file=sys.stderr)
            return
        # what the viewer shows stays as serving began: it follows `[quilt] history`, which Settings never changes
        if quilt.config != self.quilt.config:
            self.quilt = quilt

    def _current_scan(self) -> ScanResult | None:
        """The scan of the quilt as it stands, for the write API to read and annotate against rather than scanning again: the last publication's while nothing the scan reads has changed since, else one made here and handed to every request until a source it read changes or a build publishes.

        A publication can take minutes; without the second, every request made meanwhile (an open Review tab asks again at each event) scanned the quilt afresh and computed its rows anew from that scan, beside the build.
        """
        root = self.quilt.root
        now = snapshot(root, self.shown)
        if self.last_report is not None:
            changed = [p for p, m in now.items() if self.published.get(p) != m] + [
                p for p in self.published if p not in now
            ]
            if scan_unread(root, changed):
                return self.last_report.result
        read = frozenset((p, m) for p, m in now.items() if not scan_unread(root, [p]))
        with self._fresh_lock:
            fresh = self._fresh
            if fresh is not None and fresh[0] == read:
                return fresh[1]
            from loom.scan.scan import scan

            result = scan(self.quilt)
            self._fresh = (read, result)
            return result

    def _built(self, doc: str) -> Path:
        """Where a document's compiled PDF is, as `loom compile` writes it."""
        return self.quilt.root / document_build(doc) / f"{Path(doc).stem}.pdf"

    def _compile(self, doc: str, started: Callable[[Any], None]) -> CompileResult:
        """One run of the compile queue: the document as the last publication's scan read it, carried on past a recoverable error, then its HTML from that compile's aux.

        The PDF is published as soon as it is made, since its pages answer before TeX4ht's longer pass; the page then replaces the translator's rendering at the next publication.
        """
        import shutil

        from loom.scan.scan import scan
        from loom.tex.tex4ht import compile_html

        result = self.last_report.result if self.last_report is not None else scan(self.quilt)
        closure = result.closures.get(doc)
        engine = normalise_engine((closure.engine if closure else None) or self.quilt.config.engine)
        build = self.quilt.root / document_build(doc)
        res = compile_document(
            self.quilt.root, result.base_of(doc), doc, build, engine, halt_on_error=False, started=started
        )
        if res.stopped:
            return res
        said = "ok" if res.pdf is not None and not res.errors else ("with errors" if res.pdf else "FAILED")
        print(f"loom serve: compiled {doc}: {said}{'' if said == 'ok' else ': ' + res.first_error}", file=sys.stderr)
        if res.pdf is not None and shutil.which("make4ht"):
            self.rebuild()
            envs = [*(closure.taxa if closure else ()), "proof"]
            page = compile_html(
                self.quilt.root,
                result.base_of(doc),
                doc,
                self.quilt.root / document_page(doc),
                envs=envs,
                engine=engine,
                seed=build,
                started=started,
            )
            if page.html is None:
                print(f"loom serve: no HTML for {doc}: {page.first_error}", file=sys.stderr)
        return res

    def _reading(self) -> str | None:
        """The document the reader has open, as text or as its PDF, which compiles before any other."""
        from loom.render.api import reading_place

        item = ((reading_place(self.quilt.root).get("place") or {}).get("item")) or {}
        return item.get("id") if item.get("kind") in ("document", "pdf") else None

    def _compiles_told(self) -> None:
        """Say how the compiles stand, on the stream and in `.loom/local/compiles.json` for `loom status`."""
        from loom.render.publish import write_atomic

        if self.compiles is None:
            return
        state = json.dumps(self.compiles.state(), separators=(",", ":"))
        try:
            write_atomic(self.quilt.root / COMPILES, state)
        except OSError:
            pass  # the stream still says it
        self.publications.compiled(state.encode("utf-8"))

    def listen(self) -> None:
        """Bind the port and start serving. The build has not run yet, so until `start` finishes it `/build/` serves what an earlier build left, or 404; a waiting server (`older`) opens no frames origin and no watcher until `bring_forward`."""
        self.held = LiveBundle(self.bundle_dir) if self.live else HeldBundle(self.bundle_dir)
        handler = type(
            "Handler",
            (LoomHandler,),
            {
                "bundle_dir": self.held.path,
                "held": self.held,
                "build_dir": self.quilt.root / SITE,
                "tex_dir": self.quilt.root / TEX,
                # The write API is served for the quilt being served, and only ever over this loopback socket.
                "quilt_root": self.quilt.root,
                "rebuild": self.rebuild,
                "upcoming": self.upcoming,
                "recording": self.recording,
                "publication_lock": self.lock,
                "publications": self.publications,
                "older": self.older,
                "brought_forward": self.bring_forward,
                "library_gen": self.library_moved,
            },
        )
        from loom.render.api import offer_scan

        offer_scan(self.quilt.root, self._current_scan)
        try:
            self.httpd = ThreadingHTTPServer(("127.0.0.1", self.port), handler)
        except OSError as exc:
            raise CannotBind(self.port, exc.strerror or str(exc)) from exc
        self.port = self.httpd.server_address[1]
        from loom.library.listen import listen

        # the library's index then reads again only the node files heard changing, and scans them all after a gap
        listen(self.quilt.root)
        self._listening = True
        from loom.machine import quilt_id

        handler.token = write_serve_json(self.quilt.root, self.port)  # type: ignore[attr-defined]
        # which quilt this is, for a viewer that keeps something per quilt; a digest of where it lies, not the place
        handler.quilt_id = quilt_id(self.quilt.root)  # type: ignore[attr-defined]
        self._handler = handler
        if self.older is None:
            self._open()
        threading.Thread(target=self.httpd.serve_forever, name="loom-http", daemon=True).start()

    def _open(self) -> None:
        """Open the frames origin and take the watcher's first look at the files, before any client can change them.

        From `listen`, or for a waiting server from `bring_forward` once the quilt is in this loom's layout. The watcher's look comes before the first build, so a change made during it is seen afterwards.
        """
        assert self._handler is not None
        shown = self.shown
        frames = type(
            "Frames",
            (FramesHandler,),
            {"shown": shown, "viewers": (f"http://127.0.0.1:{self.port}", f"http://localhost:{self.port}")},
        )
        self.frames = ThreadingHTTPServer(("127.0.0.1", 0), frames)
        self._handler.shown = shown
        self._handler.frames = f"http://127.0.0.1:{self.frames.server_address[1]}"
        threading.Thread(target=self.frames.serve_forever, name="loom-frames", daemon=True).start()
        self.watcher = Watcher(self.quilt.root, self._saw, self.interval, shown)

    def start(self) -> None:
        """Listen, then run the first build and begin watching. A cold first build can take a while, so callers that want the URL early call `listen` first; a waiting server (`older`) only listens, and the rest follows `bring_forward`."""
        if self.httpd is None:
            self.listen()
        if self.older is None:
            self._begin()

    def _begin(self) -> None:
        """What a start runs once the server listens: settle what a crash left, take the first look, build, then start the watcher, the look at who is connected and the look at whether the Lean went stale.

        On the caller's thread from `start`, on its own after `bring_forward`; a server that stopped meanwhile starts no watcher.
        """
        from loom.writes import recover

        # what a crash left is settled before anything is built or written
        for said in recover(self.quilt.root, self.quilt.history_dir):
            print(f"loom serve: {said}", file=sys.stderr)
        self.first_look()
        self.first_build()
        self.fetch_overleaf()
        with self._starting:
            if self._stopping:
                return
            assert self.watcher is not None
            self.watcher.start()
            self.presence = Watch(self.quilt.root, self.publications.told_connected)
            self.presence.start()
            from loom.formal.again import Again

            self.again = Again(
                self.quilt.root, lambda: self.last_report.result if self.last_report is not None else None
            )
            self.again.start()

    def library_moved(self, result: Any = None) -> int | None:
        """The library's generation as it now stands (`library.generation`), from `result` or the last publication's scan, told to the stream, which says it only when it moved; None for a server with no scan yet, or a quilt still waiting to be brought forward."""
        if self.older is not None:
            return None
        scanned = result if result is not None else (self.last_report.result if self.last_report is not None else None)
        if scanned is None:
            return None
        from loom.library.generation import generation

        try:
            gen = generation(scanned)
        except OSError as exc:
            print(f"loom serve: the library's generation could not be read: {exc}", file=sys.stderr)
            return None
        self.publications.library_at(gen)
        return gen

    def bring_forward(self) -> None:
        """Stop waiting, once `library-upgrade` has put the quilt in this loom's layout, and start as a server does.

        The frames origin and the watcher's look are taken and every request is served again before the answer goes out; the first build, the compiles and the watchers follow on a thread of their own, so the stream's usual events come after the answer. Nothing happens on a server that is not waiting, that is stopping, or whose quilt is still not in this loom's layout.
        """
        with self._starting:
            if self.older is None or self._stopping or layout.refusal(self.quilt.root) is not None:
                return
            assert self._handler is not None
            self._open()
            self.older = self._handler.older = None
        print(f"loom serve: the quilt is in format {layout.NUMBER} now; building it", file=sys.stderr, flush=True)
        threading.Thread(target=self._begin, name="loom-start", daemon=True).start()

    def fetch_overleaf(self) -> None:
        """Fetch from Overleaf once, in the background, when the quilt mirrors a project, and publish what it found: the viewer then says when Overleaf has changes, or why it could not be reached. Nothing of the person's is written; only the Update control takes the text in (`loom.overleaf`)."""
        from loom.overleaf import fetch, paired
        from loom.sync import SyncError

        try:
            if paired(self.quilt.root) is None:
                return
        except SyncError:
            return  # a record loom cannot use, which the manifest says

        def run() -> None:
            try:
                fetch(self.quilt)
            except SyncError:
                pass  # kept as this machine's problem, which the manifest shows
            self.rebuild(records=True)

        threading.Thread(target=run, name="loom-overleaf-fetch", daemon=True).start()

    def first_look(self) -> None:
        """Take the reviewer's first look at the open files when they have none, so an agent's first edits show in Review's Proposed edits; nothing without a reviewer name."""
        from loom.looks import first

        first(self.quilt)

    def first_build(self) -> None:
        """The initial publish, reported as it happens: on a cold cache it compiles every block the converter cannot translate."""
        from loom.cli.diagnostics import has_errors, tally
        from loom.cli.report import Progress, counted

        started = time.perf_counter()
        with Progress("scanning") as progress:
            self.rebuild(progress=progress.told)
        if self.compiles is not None and self.last_report is not None:
            import shutil

            from loom.render.compiles import needs_compiling

            # what changed while no server watched: a document never compiled, edited since its PDF, or without the page its text is read from
            self.compiles.want(
                needs_compiling(self.last_report.result, None, self._built, pages=shutil.which("make4ht") is not None)
            )
        errors = [d for d in self.last_report.diagnostics if d.severity == "error"] if self.last_report else []
        blocks = len(self.last_report.rendered) if self.last_report else 0
        # a quilt with errors renders strangely rather than failing, so say so at startup instead of leaving it to be discovered
        result = self.last_report.result if self.last_report else None
        note = f"; {tally(errors, result)}; loom lint lists them" if has_errors(errors, result) else ""
        print(
            f"loom serve: built {counted(blocks, 'block')} in {time.perf_counter() - started:.1f}s{note}",
            file=sys.stderr,
            flush=True,
        )

    def stop(self) -> None:
        with self._starting:
            # a start under way after `bring_forward` starts no watcher from here on
            self._stopping = True
        with self._settling_lock:
            if self._settling is not None:
                self._settling.cancel()

        if self.compiles is not None:
            self.compiles.stop()
        if self.unasked is not None:
            self.unasked.stop()
        own.unlink(self.quilt.root / COMPILES, root=self.quilt.root, missing_ok=True)
        if self.presence:
            self.presence.stop()
        if self.again:
            self.again.stop()
        self.publications.close()
        if self.watcher:
            self.watcher.stop()
        for server in (self.httpd, self.frames):
            if server:
                server.shutdown()
                server.server_close()
        # nothing is listening any more, so nothing should tell a command that something is, and no write may carry its token
        own.unlink(self.quilt.root / SERVE_JSON, root=self.quilt.root, missing_ok=True)
        from loom.machine import forget_token

        forget_token(self.quilt.root)
        if self.held:
            self.held.close()
        if self._listening:
            from loom.library.listen import unlisten

            self._listening = False
            unlisten(self.quilt.root)
        from loom.render.api import forget_place

        forget_place(self.quilt.root)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/"


def locate_bundle() -> Path | None:
    """The bundle to serve, or None; raises BundleEnvError for a LOOM_VIEWER_BUNDLE that names none."""
    info = find_bundle()
    return info.path if info else None
