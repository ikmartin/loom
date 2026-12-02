"""`loom doctor` (DR-288-ikmartin): every item in each of its states, the bundle from each source, the JSON's shape, and the exit codes.

Each case runs on a clean PATH holding only the fake toolchain, a fake git and whatever the case writes, so nothing depends on what `/usr/bin` holds; the author comes from a user config and the bundle from LOOM_VIEWER_BUNDLE unless the case is about them.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from tests.helpers import PATIENCE, edit, exits, json_of, ok, run, the

FAKE_GIT = """import sys
if "--version" in sys.argv:
    print("git version 2.0 (fake)")
sys.exit(0 if "--version" in sys.argv else 1)
"""
HANG = "import time\ntime.sleep(600)\n"
XPDF = """import sys
if "-v" in sys.argv:
    sys.stderr.write("pdftotext version 4.05\\n")
    sys.exit(0)
if "-bbox-layout" in sys.argv:
    sys.stderr.write("Usage: pdftotext [options] <PDF-file> [<text-file>]\\n")
    sys.exit(99)
"""
REAL_GIT = shutil.which("git")


def stamp(commit: str = "abc1234") -> str:
    return f"viewer {commit} vendored 2026-09-24T00:00:00Z\n"


def bundle(d: Path, version: str | None = None) -> Path:
    """A bundle directory: an index.html, and a VERSION when given."""
    d.mkdir(parents=True, exist_ok=True)
    (d / "index.html").write_text("<!doctype html>", encoding="utf-8")
    if version is not None:
        (d / "VERSION").write_text(version, encoding="utf-8")
    return d


@dataclass
class Box:
    """The machine a case runs on: a clean PATH, a user config, a bundle, a directory outside any quilt."""

    tmp: Path
    bin: Path
    mp: pytest.MonkeyPatch

    def script(self, name: str, body: str) -> Path:
        p = self.bin / name
        p.unlink(missing_ok=True)
        p.write_text(f"#!{sys.executable}\n{body}", encoding="utf-8")
        p.chmod(0o755)
        return p

    def drop(self, *names: str) -> None:
        for n in names:
            (self.bin / n).unlink()

    def empty(self) -> None:
        for p in self.bin.iterdir():
            p.unlink()

    def author(self, text: str | None) -> None:
        p = Path(os.environ["XDG_CONFIG_HOME"]) / "loom" / "config.toml"
        if text is None:
            p.unlink(missing_ok=True)
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")

    def real_git(self) -> None:
        if REAL_GIT is None:
            pytest.skip("no git")
        self.bin.joinpath("git").unlink(missing_ok=True)
        self.bin.joinpath("git").symlink_to(REAL_GIT)


@pytest.fixture
def box(tmp_path: Path, fake_bin: Path, monkeypatch: pytest.MonkeyPatch) -> Box:
    b = Box(tmp_path, tmp_path / "bin", monkeypatch)
    b.bin.mkdir()
    for tool in os.listdir(fake_bin):
        (b.bin / tool).symlink_to(fake_bin / tool)
    b.script("git", FAKE_GIT)
    monkeypatch.setenv("PATH", str(b.bin))
    b.author('[author]\nname = "Ada"\n')
    monkeypatch.setenv("LOOM_VIEWER_BUNDLE", str(bundle(tmp_path / "viewer-build", stamp())))
    (tmp_path / "away").mkdir()
    return b


def doctor(box: Box, *args: str, code: int | None = None, cwd: Path | None = None) -> dict[str, Any]:
    """`loom doctor --json ARGS` from `cwd` (default outside any quilt); asserts the exit code the items imply unless one is given."""
    r = run("doctor", "--json", *args, cwd=cwd or box.tmp / "away")
    import json

    data: dict[str, Any] = json.loads(r.stdout)
    want = code if code is not None else (2 if data["failing"] or ("--strict" in args and data["warnings"]) else 0)
    problems = [(i["name"], i["detail"]) for i in data["items"] if i["status"] != "ok"]
    assert r.exit_code == want, f"exit {r.exit_code}, expected {want}: {problems}"
    return data


def item(data: dict[str, Any], name: str) -> dict[str, Any]:
    found: dict[str, Any] = the(data["items"], lambda i: i["name"] == name, f"item {name}")
    return found


def quilt(box: Box) -> Path:
    """The demo quilt, which starts with every quilt item ok."""
    ok("init", str(box.tmp / "q"), "--demo", cwd=box.tmp)
    return box.tmp / "q"


# ---- machine: the tools


REQUIRED = ["latexmk", "pdflatex", "dvisvgm"]
OPTIONAL = [
    "latex",
    "xelatex",
    "lualatex",
    "bibtex",
    "biber",
    "kpsewhich",
    "make4ht",
    "extractbb",
    "pdftotext",
    "pdfinfo",
    "pdftocairo",
    "git",
]


def test_every_tool_found_on_the_shim_is_ok(box: Box) -> None:
    data = doctor(box, code=0)
    for name in REQUIRED + OPTIONAL:
        got = item(data, name)
        assert (got["status"], got["path"]) == ("ok", str(box.bin / name)), got
        assert "fake" in got["detail"], got
    assert data["ok"] is True and data["failing"] == [] and data["warnings"] == []


@pytest.mark.parametrize(
    "name,status", [(n, "fail") for n in REQUIRED] + [(n, "warn") for n in OPTIONAL], ids=REQUIRED + OPTIONAL
)
def test_a_missing_tool_fails_when_required_and_warns_when_optional(box: Box, name: str, status: str) -> None:
    box.drop(name)
    got = item(doctor(box), name)
    assert (got["status"], got["path"]) == (status, None)
    assert got["detail"].startswith("not found: ")
    assert got["remedy"], got


def test_a_hung_tool_is_reported_not_waited_on(box: Box, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("loom.doctor.PROBE_TIMEOUT", 1.0)
    box.empty()  # nothing else to probe, so a slow machine cannot time out an honest tool
    box.script("latexmk", HANG)
    began = time.monotonic()
    got = item(doctor(box, code=2), "latexmk")
    assert time.monotonic() - began < PATIENCE, "doctor waited on the hung tool"
    assert got["status"] == "fail" and got["detail"].startswith("hung: -v did not answer in 1 s"), got
    assert "take" in got["remedy"] and str(box.bin / "latexmk") in got["remedy"]


def test_a_tool_that_cannot_start_fails(box: Box) -> None:
    p = box.bin / "dvisvgm"
    p.unlink()
    p.write_text("#!/nonexistent/interpreter\n", encoding="utf-8")
    p.chmod(0o755)
    got = item(doctor(box, code=2), "dvisvgm")
    assert got["status"] == "fail" and got["detail"].startswith("cannot run: "), got


def test_a_pdftotext_without_bbox_layout_fails(box: Box) -> None:
    box.script("pdftotext", XPDF)
    got = item(doctor(box, code=2), "pdftotext")
    assert got["status"] == "fail", got
    assert got["detail"].startswith("pdftotext version 4.05: no -bbox-layout"), got
    assert "poppler" in got["remedy"]


def biblatex(box: Box, version: str) -> None:
    """A biblatex.sty of `version` where a fake kpsewhich finds it."""
    sty = box.tmp / "texmf" / "biblatex.sty"
    sty.parent.mkdir(exist_ok=True)
    sty.write_text(f"\\def\\abx@date{{2024/03/21}}\n\\def\\abx@version{{{version}}}\n", encoding="utf-8")
    box.script(
        "kpsewhich",
        f"import sys\nif '--version' in sys.argv: print('kpathsea version 6.4.0')\nelse: print({str(sty)!r})\n",
    )


@pytest.mark.parametrize(
    "biber,biblatex_version,status,detail",
    [
        ("2.20", "3.20", "ok", "biber 2.20, biblatex 3.20"),
        ("2.19", "3.20", "warn", "biber 2.19, biblatex 3.20: by their version numbers they do not pair"),
        ("2.14", "3.18", "warn", "biber 2.14, biblatex 3.18: by their version numbers they do not pair"),
        ("2.13", "3.12", "ok", "biber 2.13, biblatex 3.12 (pairs this old are not compared)"),
    ],
)
def test_biber_is_compared_with_the_biblatex_kpsewhich_finds(
    box: Box, biber: str, biblatex_version: str, status: str, detail: str
) -> None:
    box.script("biber", f"print('biber version: {biber}')\n")
    biblatex(box, biblatex_version)
    got = item(doctor(box), "biber")
    assert got["status"] == status and got["detail"].startswith(detail), got
    assert ("tlmgr" in got["remedy"]) == (status == "warn")


def test_biber_without_a_readable_biblatex_is_only_run(box: Box) -> None:
    box.script("biber", "print('biber version: 2.20')\n")  # the shim's kpsewhich names a biblatex.sty that is not there
    got = item(doctor(box, code=0), "biber")
    assert (got["status"], got["detail"]) == ("ok", "biber version: 2.20")


# ---- machine: the author


def test_the_author(box: Box) -> None:
    got = item(doctor(box), "author")
    assert (got["status"], got["detail"]) == (
        "ok",
        f"Ada (from {Path(os.environ['XDG_CONFIG_HOME']) / 'loom' / 'config.toml'})",
    )
    box.author(None)
    got = item(doctor(box, code=0), "author")
    assert got["status"] == "warn" and got["detail"] == "none: accept and annotate refuse without one"
    assert 'name = "Your Name" under [author]' in got["remedy"] and "git config --global user.name" in got["remedy"]


def test_an_empty_tracked_author_does_not_override_local_identity(box: Box) -> None:
    q = quilt(box)
    with (q / "config.toml").open("a", encoding="utf-8") as fh:
        fh.write('\n[author]\nname = ""\n')
    got = item(doctor(box, cwd=q), "author")
    assert got["status"] == "ok" and "the author config.toml names is ignored" in got["detail"]


# ---- machine: the bundle, from each source


def vendored_at(box: Box, d: Path | None) -> None:
    """Point the vendored lookup at `d` and clear LOOM_VIEWER_BUNDLE."""
    box.mp.delenv("LOOM_VIEWER_BUNDLE")
    box.mp.setattr("loom.viewer_bundle.vendored_path", lambda: d or box.tmp / "no-bundle")


def checkout(box: Box, version: str) -> Path:
    """A checkout of this repository whose vendored bundle carries `version`; returns its root."""
    root = box.tmp / "ws"
    (root / ".git").mkdir(parents=True)
    (root / "viewer" / "src").mkdir(parents=True)
    (root / "viewer" / "package.json").write_text("{}")
    vendored_at(box, bundle(root / "loom" / "src" / "loom" / "assets" / "viewer", version))
    return root


Case = Callable[[Box], None]


def env_valid(box: Box) -> None:
    return None


def env_invalid(box: Box) -> None:
    vendored_at(box, bundle(box.tmp / "vendored", stamp()))
    (box.tmp / "empty").mkdir()
    box.mp.setenv("LOOM_VIEWER_BUNDLE", str(box.tmp / "empty"))


def env_invalid_alone(box: Box) -> None:
    vendored_at(box, None)
    box.mp.setenv("LOOM_VIEWER_BUNDLE", str(box.tmp / "nowhere"))


def env_unversioned(box: Box) -> None:
    box.mp.setenv("LOOM_VIEWER_BUNDLE", str(bundle(box.tmp / "dev-build")))


def vendored(box: Box) -> None:
    vendored_at(box, bundle(box.tmp / "site-packages" / "loom" / "assets" / "viewer", stamp()))


def none(box: Box) -> None:
    vendored_at(box, None)


def dirty_checkout(box: Box) -> None:
    checkout(box, stamp("abc1234-dirty"))


BUNDLES: list[tuple[str, Case, str, str | None, str, str]] = [
    # id, setup, status, source, detail starts with, remedy contains
    (
        "env",
        env_valid,
        "ok",
        "LOOM_VIEWER_BUNDLE",
        "the viewer LOOM_VIEWER_BUNDLE names, built from commit abc1234",
        "",
    ),
    ("env-invalid", env_invalid, "fail", None, "LOOM_VIEWER_BUNDLE=", "unset it"),
    ("env-invalid-alone", env_invalid_alone, "fail", None, "LOOM_VIEWER_BUNDLE=", "unset it"),
    (
        "unversioned",
        env_unversioned,
        "warn",
        "LOOM_VIEWER_BUNDLE",
        "the viewer LOOM_VIEWER_BUNDLE names, unversioned: its stamp",
        "vendor_viewer.py",
    ),
    ("vendored", vendored, "ok", "vendored", "the viewer loom ships, built from commit abc1234", ""),
    ("none", none, "fail", None, "not found: loom serve refuses", "reinstall loom"),
    (
        "dirty-checkout",
        dirty_checkout,
        "warn",
        "vendored",
        "the viewer loom ships, stamped abc1234-dirty",
        "commit the viewer's changes, then",
    ),
]


@pytest.mark.parametrize("setup,status,source,detail,remedy", [c[1:] for c in BUNDLES], ids=[c[0] for c in BUNDLES])
def test_the_bundle_from_each_source(
    box: Box, setup: Case, status: str, source: str | None, detail: str, remedy: str
) -> None:
    setup(box)
    got = item(doctor(box), "viewer bundle")
    assert (got["status"], got["source"]) == (status, source), got
    assert got["detail"].startswith(detail), got
    assert remedy in got["remedy"], got
    if source is None:
        assert got["path"] is None


def test_an_invalid_loom_viewer_bundle_is_a_refusal_not_a_fallback(box: Box) -> None:
    env_invalid(box)
    got = item(doctor(box), "viewer bundle")
    assert got["detail"] == f"LOOM_VIEWER_BUNDLE={box.tmp / 'empty'} has no index.html; loom serve refuses"
    assert got["status"] == "fail" and got["source"] is None


def test_a_vendored_bundle_behind_the_checkouts_viewer_warns(box: Box) -> None:
    box.real_git()
    root = box.tmp / "ws"
    (root / "viewer" / "src").mkdir(parents=True)
    (root / "viewer" / "package.json").write_text("{}")

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()

    git("init", "-q")
    (root / "viewer" / "src" / "app.ts").write_text("1")
    git("add", ".")
    git("commit", "-qm", "one")
    built = git("rev-parse", "--short", "HEAD")
    vendored_at(box, bundle(root / "loom" / "src" / "loom" / "assets" / "viewer", stamp(built)))
    assert item(doctor(box), "viewer bundle")["status"] == "ok"
    (root / "viewer" / "src" / "app.ts").write_text("2")
    git("commit", "-qam", "two")
    got = item(doctor(box), "viewer bundle")
    assert got["status"] == "warn" and f"built from {built}, but the viewer's sources changed in " in got["detail"], got
    assert (
        got["remedy"].endswith("scripts/vendor_viewer.py ../viewer/build") and "commit the viewer" not in got["remedy"]
    )


# ---- the quilt section


def test_no_quilt_section_outside_a_quilt(box: Box) -> None:
    data = doctor(box, code=0)
    assert data["quilt"] is None and not [i for i in data["items"] if i["severity"] == "quilt"]


@pytest.mark.tree
def test_the_demo_is_ok_in_every_quilt_item(box: Box) -> None:
    from loom.app import registry

    q = quilt(box)
    data = doctor(box, cwd=q / "drafting", code=0)
    assert data["quilt"] == str(q.resolve())
    got = {i["name"]: (i["status"], i["detail"]) for i in data["items"] if i["severity"] == "quilt"}
    # what .loom/ holds, which the demo's own files decide
    size = got.pop("size")
    assert size[0] == "ok" and size[1].startswith("records ") and "cache " in size[1]
    assert got == {
        "engine": ("ok", "pdflatex"),
        "permissions": ("ok", ".claude/settings.json, .codex/rules/loom.rules: agents here attach over MCP"),
        "mcp": ("ok", ".mcp.json, .codex/config.toml, .gemini/settings.json, .cursor/mcp.json"),
        "ai files": ("ok", "current"),
        "macro block": ("ok", "current"),
        "library": ("ok", "every node file passes the store's checks"),
        ".gitignore": ("ok", "has loom's lines"),
        "config": ("ok", "config.toml read cleanly"),
        "server": ("ok", f"not running; it keeps http://127.0.0.1:{registry.port_of(q)}/"),
        "lean": ("ok", "formalization is off here"),
        "writes": ("ok", "nothing loom wrote is left unsettled"),
    }


def test_doctor_says_whether_the_home_page_and_the_quilts_server_run_and_where(box: Box) -> None:
    """The home page's address, and the quilt's server's, or the port its quilt keeps on the home's list."""
    import json
    import os
    import socket
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    from loom.app import registry
    from loom.render.serve import write_serve_json

    class Home(BaseHTTPRequestHandler):
        """A home's `/_api`, as the home answers it, on a free port."""

        def do_GET(self) -> None:  # noqa: N802
            body = json.dumps({"home": True, "pid": os.getpid()}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args: object) -> None:
            pass

    q = quilt(box)
    registry.forget(registry.remember(q).id)  # `loom init` put it on the list
    data = doctor(box, cwd=q / "drafting", code=0)
    assert item(data, "app")["detail"] == "not running" and item(data, "server")["detail"] == "not running"
    kept = registry.remember(q).port
    assert item(doctor(box, cwd=q, code=0), "server")["detail"] == f"not running; it keeps http://127.0.0.1:{kept}/"
    write_serve_json(q, kept)  # this process stands in for the server, alive and accepting on its port
    serving = socket.create_server(("127.0.0.1", kept))
    server = HTTPServer(("127.0.0.1", 0), Home)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    try:
        registry.address().parent.mkdir(parents=True, exist_ok=True)
        registry.address().write_text(json.dumps({"port": server.server_address[1], "pid": os.getpid(), "url": url}))
        data = doctor(box, cwd=q, code=0)
    finally:
        server.shutdown()
        server.server_close()
        serving.close()
    assert item(data, "server")["detail"] == f"running at http://127.0.0.1:{kept}/"
    assert item(data, "app")["detail"] == f"the home page at {url}"


def test_quilt_option_names_the_quilt(box: Box) -> None:
    q = quilt(box)
    assert doctor(box, "--quilt", str(q))["quilt"] == str(q.resolve())
    got = item(doctor(box, "--quilt", str(box.tmp / "away"), code=2), "quilt")
    assert got["status"] == "fail" and got["detail"].startswith("not inside a quilt")


def test_an_unreadable_config_fails(box: Box) -> None:
    q = quilt(box)
    (q / "config.toml").write_text("[quilt\n")
    got = item(doctor(box, cwd=q, code=2), "quilt")
    assert "is not valid TOML" in got["detail"] and "fix config.toml" in got["remedy"]


def test_the_engine(box: Box) -> None:
    q = quilt(box)
    edit(q / "config.toml", 'engine = "pdflatex"', 'engine = "xelatex"')
    got = item(doctor(box, cwd=q), "engine")
    assert (got["status"], got["detail"], got["path"]) == ("ok", "xelatex", str(box.bin / "xelatex"))
    box.drop("xelatex")
    data = doctor(box, cwd=q, code=2)
    assert item(data, "xelatex")["status"] == "warn"  # optional on the machine; this quilt needs it
    got = item(data, "engine")
    assert (got["status"], got["detail"]) == ("fail", "xelatex: not found, so every compile here fails")
    edit(q / "config.toml", 'engine = "xelatex"', 'engine = "xetex"')
    got = item(doctor(box, cwd=q), "engine")
    assert got["status"] == "warn" and got["detail"].startswith("engine = 'xetex' is not one of")


def test_the_permission_files(box: Box) -> None:
    q = quilt(box)
    # the files as this loom writes them, whatever the committed demo was generated with
    ok("upgrade", cwd=q)
    edit(q / ".claude" / "settings.json", '"Bash(rm *)"', '"Bash(rm -rf *)"')
    got = item(doctor(box, cwd=q), "permissions")
    assert (got["status"], got["remedy"]) == ("warn", "loom upgrade")
    assert got["detail"] == ".claude/settings.json: not what this loom lets agents run"
    shutil.rmtree(q / ".loom/agents/instructions")
    assert item(doctor(box, cwd=q), "permissions")["remedy"] == "loom ai init"
    (q / ".claude" / "settings.json").unlink()
    (q / ".codex" / "rules" / "loom.rules").unlink()
    got = item(doctor(box, cwd=q), "permissions")
    assert got["status"] == "ok" and got["detail"].startswith("no .loom/agents/instructions/")
    # beside an .loom/agents/instructions/ both are due, so a missing one warns and `loom upgrade` writes it
    ok("ai", "init", cwd=q)
    (q / ".codex" / "rules" / "loom.rules").unlink()
    got = item(doctor(box, cwd=q), "permissions")
    assert (got["status"], got["remedy"]) == ("warn", "loom upgrade")
    assert got["detail"] == ".codex/rules/loom.rules missing: an agent here runs without loom's table"
    ok("upgrade", cwd=q)
    assert item(doctor(box, cwd=q), "permissions")["status"] == "ok"
    # the shell variant is checked against its own rendering, and said
    ok("ai", "init", "--shell", cwd=q)
    got = item(doctor(box, cwd=q), "permissions")
    assert got["status"] == "ok" and got["detail"].endswith("agents here run loom in a shell")
    assert got["variant"] == "shell"


def mcp_items(data: dict[str, Any]) -> list[dict[str, Any]]:
    return [i for i in data["items"] if i["name"] == "mcp"]


def test_the_client_files(box: Box) -> None:
    q = quilt(box)
    (q / ".cursor" / "mcp.json").unlink()
    edit(q / ".codex" / "config.toml", str(q.resolve()), "/elsewhere")
    [got] = mcp_items(doctor(box, cwd=q))
    assert (got["status"], got["remedy"]) == ("warn", "loom ai init")
    assert got["detail"].startswith("missing: .cursor/mcp.json; naming another loom or path: .codex/config.toml")
    (q / ".gemini" / "settings.json").write_text('{"theme": "Dracula"}\n')
    ok("ai", "init", cwd=q)
    [got] = mcp_items(doctor(box, cwd=q))
    assert (
        got["status"] == "warn" and got["detail"] == "settings of yours, without the loom server: .gemini/settings.json"
    )
    assert got["remedy"] == "add what loom ai init --client gemini-cli prints"
    (q / ".gemini" / "settings.json").unlink()
    ok("ai", "init", "--shell", cwd=q)
    [got] = mcp_items(doctor(box, cwd=q))
    assert got["status"] == "ok" and got["detail"] == "none: agents here run loom in a shell"


def test_a_client_file_git_tracks_fails(box: Box) -> None:
    """It names this machine's loom and quilt; committed, a clone would start them on another machine."""
    box.real_git()
    q = quilt(box)
    subprocess.run(["git", "init", "-q"], cwd=q, check=True)
    subprocess.run(["git", "add", "-f", ".mcp.json", ".gemini/settings.json"], cwd=q, check=True)
    got = mcp_items(doctor(box, cwd=q, code=2))[0]
    assert got["status"] == "fail" and got["remedy"] == "git rm --cached .mcp.json .gemini/settings.json"
    subprocess.run(["git", "rm", "-q", "--cached", ".mcp.json", ".gemini/settings.json"], cwd=q, check=True)
    assert [i["status"] for i in mcp_items(doctor(box, cwd=q))] == ["ok"]


def test_a_missing_mcp_sdk_warns(box: Box, monkeypatch: pytest.MonkeyPatch) -> None:
    import importlib.util

    from loom.mcp.sdk import reinstall_hint

    q = quilt(box)
    real = importlib.util.find_spec
    monkeypatch.setattr(importlib.util, "find_spec", lambda name, *a: None if name == "mcp" else real(name, *a))
    got = mcp_items(doctor(box, cwd=q))[-1]
    assert got["status"] == "warn" and "loom mcp cannot start" in got["detail"] and got["remedy"] == reinstall_hint()


def tree(q: Path) -> dict[str, bytes]:
    return {str(p.relative_to(q)): p.read_bytes() for p in sorted(q.rglob("*")) if p.is_file()}


def test_the_ai_files_by_upgrades_dry_run(box: Box) -> None:
    from loom.ai.layout import VERSION_FILE, sha

    q = quilt(box)
    # the agent files as this loom ships them, whatever the committed demo was generated with
    ok("upgrade", cwd=q)
    versions = q / ".loom/agents/instructions" / VERSION_FILE
    mode = q / ".loom/agents/instructions" / "modes" / "quick.md"
    # shipped by an older loom and never edited: the record holds its hash
    older = "an older quick mode\n"
    mode.write_text(older)
    record = next(ln for ln in versions.read_text().splitlines() if ln.startswith("quick.md "))
    edit(versions, record, f"quick.md {sha(older)}")
    before = tree(q)
    got = item(doctor(box, cwd=q), "ai files")
    assert tree(q) == before, "doctor wrote into the quilt"
    assert (got["status"], got["detail"], got["remedy"]) == (
        "warn",
        "older than this loom: .loom/agents/instructions/modes/quick.md",
        "loom upgrade (an edited file gets the new version beside it)",
    )
    # edited by the author against what is shipped now: theirs, nothing newer to offer
    ok("upgrade", cwd=q)
    mode.write_text(mode.read_text() + "my own rule\n")
    assert item(doctor(box, cwd=q), "ai files")["detail"] == "current, 1 edited"
    # edited, and a newer version ships: warned until upgrade puts it beside the file
    record = next(ln for ln in versions.read_text().splitlines() if ln.startswith("quick.md "))
    edit(versions, record, "quick.md 0000")
    got = item(doctor(box, cwd=q), "ai files")
    assert (got["status"], got["detail"]) == (
        "warn",
        "edited, with a newer version shipped: .loom/agents/instructions/modes/quick.md",
    )
    ok("upgrade", cwd=q)
    assert item(doctor(box, cwd=q), "ai files")["detail"] == "current, 1 edited"


def test_a_node_file_the_stores_checks_refuse_is_named(box: Box) -> None:
    """No write lets such a file into the library's store, so one there was put by hand: doctor names it and sends the person to lint."""
    from loom.paths import LIBRARY_NODES

    q = quilt(box)
    assert item(doctor(box, cwd=q), "library")["status"] == "ok"
    (q / LIBRARY_NODES).mkdir(parents=True, exist_ok=True)
    (q / LIBRARY_NODES / "dm-0Z01.node").write_text(
        '+++\nschema = 1\nid = "dm-0Z01"\ntaxon = "lemma"\n+++\nA lemma of no work.\n'
    )
    got = item(doctor(box, cwd=q), "library")
    assert (got["status"], got["remedy"]) == ("warn", "loom lint says each, with what to change")
    assert "dm-0Z01.node" in got["detail"] and "loom:node-incomplete" in got["codes"]


def test_an_older_macro_block_gets_its_patch(box: Box) -> None:
    """A document whose block an older loom wrote is named, and the JSON carries the patch that brings it up to date; loom never applies it (P7)."""
    q = quilt(box)
    main = q / "drafting" / "main.tex"
    current = main.read_text()
    edit(main, "\\providecommand{\\uses}[1]{}", "\\providecommand{\\uses}[1]{}% an older loom")
    got = item(doctor(box, cwd=q), "macro block")
    assert (got["status"], got["detail"]) == ("warn", "older than this loom's in drafting/main.tex")
    assert (
        "-\\providecommand{\\uses}[1]{}% an older loom" in got["patch"]
        and "+\\providecommand{\\uses}[1]{}" in got["patch"]
    )
    assert "% an older loom" in main.read_text()  # the patch is the person's to apply
    main.write_text(current)
    assert item(doctor(box, cwd=q), "macro block")["status"] == "ok"


def test_the_gitignore_lines(box: Box) -> None:
    q = quilt(box)
    edit(q / ".loom" / ".gitignore", "\n/cache/\n", "\n")
    got = item(doctor(box, cwd=q), ".gitignore")
    assert (got["status"], got["detail"], got["remedy"]) == (
        "warn",
        ".loom/.gitignore is missing or not this loom's",
        "loom upgrade",
    )
    ok("upgrade", cwd=q)
    assert item(doctor(box, cwd=q), ".gitignore")["status"] == "ok"
    edit(q / ".gitignore", "\n.mcp.json\n", "\n")
    got = item(doctor(box, cwd=q), ".gitignore")
    assert (got["status"], got["detail"]) == ("warn", "lacks .mcp.json")
    ok("upgrade", cwd=q)
    assert item(doctor(box, cwd=q), ".gitignore")["status"] == "ok"


def test_config_warnings_point_to_lint(box: Box) -> None:
    q = quilt(box)
    edit(q / "config.toml", "[lint]\n", "[lint]\nshout = true\n")
    got = item(doctor(box, cwd=q), "config")
    assert (got["status"], got["detail"], got["remedy"]) == (
        "warn",
        "config.toml: unknown key lint.shout; ignored",
        "loom lint",
    )


# ---- the report as a whole


def everything_wrong(box: Box) -> None:
    box.drop("latexmk", "biber")
    box.author(None)
    none(box)


@pytest.mark.parametrize("setup", [lambda b: None, everything_wrong], ids=["clean", "broken"])
@pytest.mark.parametrize("inside", [False, True], ids=["outside", "inside"])
def test_the_json_schema(box: Box, setup: Case, inside: bool) -> None:
    setup(box)
    data = doctor(box, cwd=quilt(box) if inside else None)
    envelope = {"verdict", "exit", "groups", "notes"}  # beside `ok`, which the envelope carries
    assert set(data) - envelope == {
        "python",
        "loom",
        "quilt",
        "ok",
        "failing",
        "warnings",
        "items",
    }
    names = [i["name"] for i in data["items"]]
    assert len(names) == len(set(names)), names
    for i in data["items"]:
        assert {"name", "status", "severity", "detail", "remedy"} <= set(i), i
        assert all(isinstance(i[k], str) for k in ("name", "status", "severity", "detail", "remedy")), i
        assert i["status"] in ("ok", "warn", "fail") and i["severity"] in ("required", "optional", "quilt"), i
        assert bool(i["remedy"]) == (i["status"] != "ok"), i
        assert i["detail"], i
    assert data["failing"] == [i["name"] for i in data["items"] if i["status"] == "fail"]
    assert data["warnings"] == [i["name"] for i in data["items"] if i["status"] == "warn"]
    assert data["ok"] == (not data["failing"])
    assert (data["quilt"] is not None) == inside == any(i["severity"] == "quilt" for i in data["items"])


def test_exit_codes_and_the_summary(box: Box) -> None:
    """The summary is the verdict, so it is the first line."""
    assert ok("doctor", cwd=box.tmp / "away").stdout.splitlines()[0] == "ok"
    assert ok("doctor", "--strict", cwd=box.tmp / "away").stdout.splitlines()[0] == "ok"
    box.author(None)
    box.drop("pdfinfo")
    assert ok("doctor", cwd=box.tmp / "away").stdout.splitlines()[0] == "ok (2 warnings)"
    r = exits(2, "doctor", "--strict", cwd=box.tmp / "away")
    assert r.stdout.splitlines()[0] == "warnings: pdfinfo, author"
    assert json_of("doctor", "--json", "--strict", cwd=box.tmp / "away", code=2)["ok"] is False
    box.drop("latexmk", "dvisvgm")
    r = exits(2, "doctor", cwd=box.tmp / "away")
    assert r.stdout.splitlines()[0] == "failing: latexmk, dvisvgm (2 warnings)"
    r = exits(2, "doctor", "--strict", cwd=box.tmp / "away")
    assert r.stdout.splitlines()[0] == "failing: latexmk, dvisvgm; warnings: pdfinfo, author"


def test_the_text_report_lines_up(box: Box) -> None:
    box.drop("pdfinfo")
    lines = ok("doctor", cwd=quilt(box)).stdout.splitlines()
    # what is fine is counted on one line a section, naming each check; what is not is listed, aligned, its fix beneath (T2)
    fine = [int(m.group(1)) for ln in lines if (m := re.match(r"^  ok    (\d+) checks?: ", ln))]
    checks = [m for ln in lines if (m := re.match(r"^  (?:warn|fail)\s+\S+(?: \S+)?\s{2,}", ln))]
    assert len(fine) == 2 and sum(fine) + len(checks) == 19 + 10, lines  # the machine's items and the quilt's
    assert len({m.end() for m in checks}) == 1, "the details do not start in one column"
    at = lines.index(next(ln for ln in lines if ln.startswith("  warn  pdfinfo")))
    assert lines[at + 1] == f"    fix: {item(doctor(box), 'pdfinfo')['remedy']}"  # beneath the item it fixes
    assert any(ln.startswith("machine (") for ln in lines) and any(ln.startswith("quilt ") for ln in lines)
    # each directory a tool was found in is said once, with the tools found there
    found = lines[lines.index(next(ln for ln in lines if ln.startswith("found in ("))) + 1 :]
    assert "latexmk" in found[0] and str(box.bin.name) in " ".join(found)


def test_a_remedy_several_checks_share_is_said_once(box: Box) -> None:
    """T2: with no TeX the re-grade's `doctor` printed one `fix:` line under ten items; it is said once, under the first of them."""
    box.drop("latexmk", "dvisvgm")
    lines = exits(2, "doctor", cwd=box.tmp / "away").stdout.splitlines()
    shared = item(doctor(box), "latexmk")["remedy"]
    assert shared == item(doctor(box), "dvisvgm")["remedy"]
    assert sum(1 for ln in lines if ln.strip() == f"fix: {shared}") == 1, lines


def test_a_quilt_path_with_no_quilt_at_it_names_loom_init(box: Box) -> None:
    """T3: `doctor --quilt /nonexistent/q` advised fixing a config.toml there is none of."""
    missing = box.tmp / "nowhere" / "q"
    got = next(i for i in json_of("doctor", "--quilt", str(missing), "--json", code=2)["items"] if i["name"] == "quilt")
    assert got["remedy"].startswith(f"loom init {missing} makes a quilt there"), got


# ---- machine: which TeX ---------------------------------------------------------------


def test_the_tex_row_names_the_persons_tex_and_its_year(box: Box) -> None:
    got = item(doctor(box), "tex")
    assert got["status"] == "ok" and got["kind"] == "mine" and got["detail"].startswith("your own TeX")


def test_with_no_tex_the_tex_row_fails_and_repair_tex_is_said_once_under_it(box: Box) -> None:
    """LIVE-4: the remedy stood under the wrong rows, and offered Homebrew and tlmgr on a machine with neither."""
    box.drop("latexmk", "pdflatex", "dvisvgm")
    data = doctor(box)
    got = item(data, "tex")
    assert (got["status"], got["kind"]) == ("fail", "none") and got["remedy"].startswith("Repair TeX")
    assert item(data, "latexmk")["remedy"] == got["remedy"]
    assert not any("brew" in i["remedy"] or "tlmgr" in i["remedy"] for i in data["items"] if i["name"] != "git"), data
    lines = exits(2, "doctor", cwd=box.tmp / "away").stdout.splitlines()
    at = next(n for n, ln in enumerate(lines) if ln.startswith("  fail  tex"))
    assert lines[at + 1].strip().startswith("fix: Repair TeX"), lines


def test_the_tex_row_names_loom_tex_when_it_is_installed(box: Box) -> None:
    from tests.unit.tex.test_private import make_tex

    make_tex(box.tmp / "data" / "tex")
    box.mp.setenv("LOOM_TEX_DIR", str(box.tmp / "data" / "tex"))
    got = item(doctor(box), "tex")
    assert (got["status"], got["kind"], got["year"]) == ("ok", "loom", 2026)
    assert got["detail"] == "loom's TeX (TeX Live 2026)"


def test_apples_git_stub_is_never_run(box: Box, monkeypatch: pytest.MonkeyPatch) -> None:
    from loom import gitprog

    box.script("git", "import sys\nopen(sys.argv[0] + '.ran', 'w').close()\n")
    monkeypatch.setattr(gitprog, "apple_stub", lambda path: True)
    got = item(doctor(box), "git")
    assert got["status"] == "warn" and "installer stub" in got["detail"]
    assert not (box.bin / "git.ran").exists()
