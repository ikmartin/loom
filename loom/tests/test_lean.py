"""Loom's Lean check (`loom.lean`): its record, Lean's verdict in Lean's words, the hash of what a project pins, the refusals off macOS and to an agent fetching, and, where macOS and a Lean toolchain are here, a real check at both speeds, fenced, writing nowhere but Lake's build and loom's cache, and a fetch the fence refuses the network to in a check and opens to in a fetch. The Lean tests use a project with no Mathlib, made in the test, and the toolchains elan already holds; they are skipped where there are none, as on CI."""

from __future__ import annotations

import contextlib
import hashlib
import http.server
import json
import os
import pwd
import resource
import shutil
import socket
import subprocess
import sys
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest
from click.testing import CliRunner

from loom import fence, lean
from loom.cli import main

#: elan's home as the person has it, read for its toolchains: the tests' own HOME is empty.
ELAN = Path(os.environ.get("ELAN_HOME") or Path(pwd.getpwuid(os.getuid()).pw_dir) / ".elan")
TOOLCHAINS = sorted(
    f"leanprover/lean4:{t.name.partition('---')[2]}"
    for t in (ELAN / "toolchains").glob("leanprover--lean4---v*")
    if (t / "bin" / "lake").is_file()
)
#: The toolchain a test's project names: the newest elan holds, else one that need not be installed.
TOOLCHAIN = TOOLCHAINS[-1] if TOOLCHAINS else "leanprover/lean4:v4.36.0"
WHY_NOT = (
    "Lean runs only fenced, and the fence is macOS's sandbox"
    if sys.platform != "darwin"
    else "elan holds no Lean toolchain here"
    if not TOOLCHAINS
    else f"the fence is not up here ({fence.lean_state()})"
    if fence.lean_state() is not None
    else ""
)
needs_lean = pytest.mark.skipif(bool(WHY_NOT), reason=WHY_NOT)
#: How many processes more than run as it starts a test of fetching may come to.
SPARE = 300
SMALL = """theorem Small.plain : 1 + 1 = 2 := rfl
theorem Small.gap : 2 + 2 = 4 := sorry
axiom Small.wish : ∀ n : Nat, n = n + 0
theorem Small.wished (n : Nat) : n = n + 0 := Small.wish n
theorem Small.classical (p : Prop) : p ∨ ¬p := Classical.em p
"""


def _project(folder: Path, name: str, lib: str, source: str, requires: list[dict[str, str]] | None = None) -> None:
    """A Lake project of one library, `lib`, at `folder`, on the newest toolchain elan holds, pinning `requires`."""
    folder.mkdir(parents=True)
    pins = [
        {
            "url": r["git"],
            "type": "git",
            "subDir": None,
            "scope": "",
            "rev": r["rev"],
            "name": r["name"],
            "manifestFile": "lake-manifest.json",
            "inputRev": r["rev"],
            "inherited": False,
            "configFile": "lakefile.toml",
        }  # fmt: skip
        for r in requires or []
    ]
    required = "".join(
        f'[[require]]\nname = "{r["name"]}"\ngit = "{r["git"]}"\nrev = "{r["rev"]}"\n\n' for r in requires or []
    )
    (folder / "lakefile.toml").write_text(
        f'name = "{name}"\n\n{required}[[lean_lib]]\nname = "{lib}"\n', encoding="utf-8"
    )
    (folder / "lean-toolchain").write_text(TOOLCHAIN + "\n", encoding="utf-8")
    manifest = {"version": "1.3.0", "packagesDir": ".lake/packages", "packages": pins, "name": name, "lakeDir": ".lake"}
    (folder / "lake-manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    (folder / f"{lib}.lean").write_text(source, encoding="utf-8")


def _files(*roots: Path, skip: tuple[Path, ...] = ()) -> dict[str, str]:
    """Every file under `roots` but those under `skip`, by path, with its bytes' hash."""
    out = {}
    for root in roots:
        for f in sorted(root.rglob("*")):
            if f.is_file() and not f.is_symlink() and not any(f.is_relative_to(s) for s in skip):
                out[str(f)] = hashlib.sha256(f.read_bytes()).hexdigest()
    return out


@pytest.fixture
def elan(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ELAN_HOME", str(ELAN))


def _probed(*decls: dict[str, object]) -> dict[str, object]:
    base = {"module": "M", "kind": "theorem", "internal": False, "means": [], "axioms": []}
    return {"replay": None, "declarations": [{**base, **d} for d in decls]}


def test_a_verdict_names_sorry_and_every_axiom_beyond_the_standard_three() -> None:
    found = _probed(
        {"name": "a", "statement": "A", "axioms": ["propext", "Classical.choice", "Quot.sound"]},
        {"name": "b", "statement": "B", "axioms": ["sorryAx", "propext"]},
        {"name": "c", "statement": "C", "axioms": ["My.wish"]},
    )
    rows = {r["name"]: r for r in lean._verdicts(found, ("a", "b", "c", "d"), failed=False)}
    assert [rows[n]["verdict"] for n in "abcd"] == ["accepted", "sorry", "axioms", "missing"]
    assert rows["b"]["beyond"] == ["sorryAx"] and rows["c"]["beyond"] == ["My.wish"]
    assert lean._verdicts(found, ("d",), failed=True)[0]["verdict"] == "failed"
    words = [lean.said(r, speed) for r in rows.values() for speed in ("incremental", "record")]
    assert all("verified" not in w.lower() and "checked" not in w.lower() for w in words)
    assert "sorryAx" in lean.said(rows["b"], "record") and "My.wish" in lean.said(rows["c"], "incremental")
    found["replay"] = {"exit": 1, "output": "(kernel) declaration type mismatch"}
    assert {r["verdict"] for r in lean._verdicts(found, (), failed=False)} == {"rejected"}


def test_a_statement_hash_follows_the_project_s_definitions_it_names() -> None:
    def hashes(body: str) -> dict[str, str]:
        found = _probed(
            {"name": "t", "statement": "T", "means": ["d"]}, {"name": "d", "kind": "def", "statement": body}
        )
        return lean._statements({d["name"]: d for d in found["declarations"]})  # type: ignore[attr-defined]

    assert hashes("def := 1")["t"] != hashes("def := 2")["t"]
    assert hashes("def := 1")["t"] == hashes("def := 1")["t"]


def test_the_dependency_hash_changes_with_a_pinned_revision_or_a_dependency_s_manifest(tmp_path: Path) -> None:
    _project(tmp_path / "lean", "p", "P", "", [{"name": "dep", "git": "https://example.org/dep", "rev": "a" * 40}])
    dep = tmp_path / "lean" / ".lake" / "packages" / "dep"
    dep.mkdir(parents=True)
    (dep / "lake-manifest.json").write_text('{"packages": []}\n', encoding="utf-8")
    first = lean.dependencies(tmp_path / "lean")
    assert first["packages"]["dep"]["rev"] == "a" * 40 and lean._pinned(tmp_path / "lean")["dep"]["here"]
    (dep / "lake-manifest.json").write_text('{"packages": [], "edited": true}\n', encoding="utf-8")
    second = lean.dependencies(tmp_path / "lean")
    assert second["hash"] != first["hash"] and second["manifest"] == first["manifest"]
    manifest = tmp_path / "lean" / "lake-manifest.json"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace("a" * 40, "b" * 40), encoding="utf-8")
    third = lean.dependencies(tmp_path / "lean")
    assert third["hash"] != second["hash"] and third["manifest"] != second["manifest"]


def test_lake_s_failures_are_read_with_their_modules() -> None:
    said = "✖ [3/9] Building Small.Bad (243ms)\ntrace: .> LEAN_PATH=…\nerror: Small/Bad.lean:1:0: Not a definitional equality:\n  1\nis not 2\n⚠ [4/9] Built Small.Ok\nSome required targets logged failures:\n- Small.Bad\nerror: build failed\n"  # fmt: skip
    errors, failed = lean._failures(said)
    assert errors == ["Small/Bad.lean:1:0: Not a definitional equality:\n  1\nis not 2"] and failed == {"Small.Bad"}


def test_a_check_lake_takes_to_a_dependency_is_refused_naming_the_person_s_fetch() -> None:
    said = "info: plausible: fetching revision '0000' from https://github.com/x/plausible\nerror: plausible: failed to fetch the package revision\n"  # fmt: skip
    assert "a check never does; the person runs loom lean fetch" in str(lean._refusal(said, "Lake could not say"))
    assert str(lean._refusal(said, "Lake could not say", fetching=True)).startswith("Lake could not say:")


def test_off_macos_the_check_is_refused_and_says_why(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    done = CliRunner().invoke(main, ["lean", "check", "--quilt", str(tmp_path)])
    assert done.exit_code == 2 and "only inside macOS's sandbox" in done.output and "unfenced" in done.output
    assert not (tmp_path / lean.LOG).exists()


def test_an_agent_cannot_fetch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLAUDECODE", "1")
    done = CliRunner().invoke(main, ["lean", "fetch", "--quilt", str(tmp_path)])
    assert done.exit_code == 2 and "the person's to allow" in done.output and "loom lean fetch" in done.output


def test_loom_lean_reads_the_latest_verdicts_and_says_which_lean_changed_since(tmp_path: Path) -> None:
    _project(tmp_path / "lean", "p", "P", "theorem P.t : True := trivial\n")
    row = {"name": "P.t", "module": "P", "kind": "theorem", "statement": "sha256:x", "axioms": [], "beyond": []}
    entry = {"id": "l-aaaaaaaa", "event": "ran", "time": "2026-12-02T10:00:00+00:00", "by": "loom", "speed": "record", "toolchain": TOOLCHAIN, "dependencies": lean.dependencies(tmp_path / "lean"), "sources": lean._sources(tmp_path / "lean"), "build": 0, "replay": {"exit": 0, "output": ""}, "errors": [], "declarations": [{**row, "verdict": "accepted"}]}  # fmt: skip
    (tmp_path / ".loom").mkdir()
    (tmp_path / lean.LOG).write_text(json.dumps(entry) + "\n", encoding="utf-8")
    said = CliRunner().invoke(main, ["lean", "--quilt", str(tmp_path)]).output
    assert (
        said.splitlines()[1] == "  Lean accepted P.t on its kernel's replay, resting on no axiom (record, 2026-12-02)"
    )
    (tmp_path / "lean/P.lean").write_text("theorem P.t : 1 = 1 := rfl\n", encoding="utf-8")
    said = CliRunner().invoke(main, ["lean", "--quilt", str(tmp_path)]).output
    assert "1 of them read before lean/ changed" in said and said.splitlines()[1].endswith("; lean/ changed since)")
    assert (
        json.loads(CliRunner().invoke(main, ["lean", "--quilt", str(tmp_path), "--json"]).output)[0]["current"] is False
    )


def test_a_log_line_that_does_not_read_is_a_problem(tmp_path: Path) -> None:
    (tmp_path / ".loom").mkdir()
    (tmp_path / lean.LOG).write_text('{"id": "l-aaaaaaaa", "event": "ran"}\nnot json\n', encoding="utf-8")
    results, problems = lean.read(tmp_path)
    assert results == [] and len(problems) == 2


@pytest.mark.parametrize("record", [False, True], ids=["incremental", "record"])
@pytest.mark.usefixtures("elan")
@needs_lean
def test_a_real_check_records_lean_s_verdict_and_writes_only_lake_s_build_and_loom_s_cache(
    tmp_path: Path, isolated_home: Path, record: bool
) -> None:
    quilt = tmp_path / "q"
    _project(quilt / "lean", "small", "Small", SMALL)
    (quilt / "notes.md").write_text("mine\n", encoding="utf-8")
    before = _files(quilt, isolated_home, skip=(quilt / "lean/.lake/build", quilt / ".loom", fence.cache_dir()))
    done = lean.check(quilt, record=record)
    assert _files(quilt, isolated_home, skip=(quilt / "lean/.lake/build", quilt / ".loom", fence.cache_dir())) == before
    rows = {r["name"]: r for r in done["declarations"]}
    assert {n: r["verdict"] for n, r in rows.items()} == {
        "Small.plain": "accepted",
        "Small.gap": "sorry",
        "Small.wish": "axioms",
        "Small.wished": "axioms",
        "Small.classical": "accepted",
    }
    assert rows["Small.gap"]["beyond"] == ["sorryAx"] and rows["Small.wished"]["beyond"] == ["Small.wish"]
    assert sorted(rows["Small.classical"]["axioms"]) == sorted(lean.STANDARD)
    assert done["speed"] == ("record" if record else "incremental") and done["toolchain"] == TOOLCHAIN
    assert (done["replay"] == {"exit": 0, "output": ""}) if record else done["replay"] is None
    assert lean.read(quilt) == ([done], []) and all(r["current"] for r in lean.latest(quilt))
    (quilt / "lean/Small.lean").write_text(SMALL + "theorem Small.more : True := trivial\n", encoding="utf-8")
    assert not any(r["current"] for r in lean.latest(quilt))


@pytest.mark.usefixtures("elan")
@needs_lean
def test_a_module_that_fails_is_named_and_what_built_is_still_read(tmp_path: Path) -> None:
    """A library whose root imports a module that fails and one that builds: the check records Lean's error, reads the module that built, and gives the failed module's declaration as not built, before and after a fix; a named declaration is then read from its own module alone."""
    quilt = tmp_path / "q"
    _project(quilt / "lean", "small", "Small", "import Small.Good\nimport Small.Bad\n")
    (quilt / "lean/Small").mkdir()
    (quilt / "lean/Small/Good.lean").write_text("theorem Small.good : 1 = 1 := rfl\n", encoding="utf-8")
    (quilt / "lean/Small/Bad.lean").write_text("theorem Small.bad : 1 = 2 := rfl\n", encoding="utf-8")
    done = lean.check(quilt, ("Small.good", "Small.bad"))
    assert done["build"] != 0 and done["errors"][0].startswith("Small/Bad.lean:1:")
    assert [r["verdict"] for r in done["declarations"]] == ["accepted", "failed"]
    (quilt / "lean/Small/Bad.lean").write_text("theorem Small.bad : 2 = 2 := rfl\n", encoding="utf-8")
    fixed = lean.check(quilt, ("Small.bad",))
    assert fixed["build"] == 0 and fixed["declarations"][0]["verdict"] == "accepted"
    assert fixed["declarations"][0]["module"] == "Small.Bad"
    steps: list[str] = []
    again = lean.check(quilt, ("Small.good",), say=steps.append)
    assert again["declarations"][0]["verdict"] == "accepted" and "building Small.Good, reusing what is built" in steps


@pytest.fixture
def bounded(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Whatever the test starts can take at most `SPARE` more of the person's processes, and is stopped, its whole group, after two minutes."""
    soft, hard = resource.getrlimit(resource.RLIMIT_NPROC)
    running = len(subprocess.run(["ps", "-xo", "pid="], capture_output=True, text=True, check=True).stdout.split())
    monkeypatch.setattr(lean, "TIMEOUT", 120)
    resource.setrlimit(resource.RLIMIT_NPROC, (min(running + SPARE, soft), hard))
    yield
    # macOS holds the hard limit to the machine's own as it sets one
    hard = resource.getrlimit(resource.RLIMIT_NPROC)[1]
    resource.setrlimit(resource.RLIMIT_NPROC, (min(soft, hard), hard))


class _Files(http.server.SimpleHTTPRequestHandler):
    """A folder served as plain files, as git's dumb HTTP protocol reads a repository, each request kept."""

    asked: list[str]

    def log_message(self, *args: object) -> None:
        self.asked.append(self.path)


class _Git(_Files):
    """The same folder served by git itself, as GitHub and its like serve one."""

    def do_GET(self) -> None:
        path, _, query = self.path.partition("?")
        size = int(self.headers.get("Content-Length") or 0)
        said = {
            "GIT_PROJECT_ROOT": self.directory,
            "GIT_HTTP_EXPORT_ALL": "1",
            "PATH_INFO": path,
            "QUERY_STRING": query,
            "REQUEST_METHOD": self.command,
            "CONTENT_TYPE": self.headers.get("Content-Type", ""),
            "CONTENT_LENGTH": str(size),
            "HTTP_CONTENT_ENCODING": self.headers.get("Content-Encoding", ""),
            "GIT_PROTOCOL": self.headers.get("Git-Protocol", ""),
        }
        done = subprocess.run(["git", "http-backend"], input=self.rfile.read(size), capture_output=True, env={**os.environ, **said}, check=True)  # fmt: skip
        head, _, body = done.stdout.partition(b"\r\n\r\n")
        fields = dict(line.split(": ", 1) for line in head.decode().split("\r\n"))
        self.send_response(int(fields.pop("Status", "200").split()[0]))
        for name, value in fields.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    do_POST = do_GET


@contextlib.contextmanager
def _serving(by: type[_Files], folder: Path) -> Iterator[tuple[str, list[str]]]:
    asked: list[str] = []
    handler = type("Handler", (by,), {"asked": asked})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), lambda *a: handler(*a, directory=str(folder)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}", asked
    finally:
        server.shutdown()
        server.server_close()


def _commit(repo: Path, message: str) -> str:
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
    subprocess.run([*git, "add", "-A"], check=True, capture_output=True)
    subprocess.run([*git, "commit", "-qm", message], check=True, capture_output=True)
    return subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()


def _publish(repo: Path, bare: Path) -> None:
    shutil.rmtree(bare, ignore_errors=True)
    subprocess.run(["git", "clone", "-q", "--bare", str(repo), str(bare)], check=True, capture_output=True)
    for said in (["update-server-info"], ["config", "uploadpack.allowFilter", "true"], ["config", "uploadpack.allowReachableSHA1InWant", "true"]):  # fmt: skip
        subprocess.run(["git", "-C", str(bare), *said], check=True, capture_output=True)


@pytest.fixture
def served(tmp_path: Path) -> Iterator[tuple[str, list[str]]]:
    with _serving(_Git, tmp_path / "srv") as serving:
        yield serving


@pytest.mark.usefixtures("elan", "bounded")
@needs_lean
def test_a_check_reaches_no_network_and_a_fetch_does(tmp_path: Path, served: tuple[str, list[str]]) -> None:
    """The project pins a dependency served over HTTP on this machine. A check refuses it unfetched; Lake run as a check runs, fenced, reaches nothing; `fetch` reaches the server and checks out the pinned revision, after which a check reads it; a new pinned revision is refused by a check until fetched, and changes the record's dependency hash."""
    url, asked = served
    dep = tmp_path / "dep"
    _project(dep, "dep", "Dep", "def Dep.one : Nat := 1\n")
    subprocess.run(["git", "init", "-q", str(dep)], check=True)
    first = _commit(dep, "one")
    _publish(dep, tmp_path / "srv/dep.git")
    quilt = tmp_path / "q"
    _project(quilt / "lean", "small", "Small", "import Dep\ntheorem Small.uses : Dep.one = 1 := rfl\n", [{"name": "dep", "git": f"{url}/dep.git", "rev": first}])  # fmt: skip

    with pytest.raises(lean.Refused, match="pins dep, which is not fetched here"):
        lean.check(quilt)
    p = lean._project(quilt)
    with lean._running(p):
        fenced = lean._lake(p, ["build", "--no-cache", "Small"])
    assert fenced.returncode != 0 and asked == [], "a check's Lake reached the network"

    lean.fetch(quilt)
    assert asked, "the fetch never reached the server, so the check's refusal proves nothing"
    assert (quilt / "lean/.lake/packages/dep/.git/HEAD").read_text(encoding="utf-8").strip() == first
    done = lean.check(quilt, ("Small.uses",))
    assert done["declarations"][0]["verdict"] == "accepted" and done["dependencies"]["packages"]["dep"]["rev"] == first

    (dep / "Dep.lean").write_text("def Dep.one : Nat := 1\ndef Dep.two : Nat := 2\n", encoding="utf-8")
    second = _commit(dep, "two")
    _publish(dep, tmp_path / "srv/dep.git")
    manifest = quilt / "lean/lake-manifest.json"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace(first, second), encoding="utf-8")
    asked.clear()
    with pytest.raises(lean.Refused, match="loom lean fetch"):
        lean.check(quilt)
    assert asked == []
    lean.fetch(quilt)
    again = lean.check(quilt, ("Small.uses",))
    assert again["dependencies"]["packages"]["dep"]["rev"] == second
    assert again["dependencies"]["hash"] != done["dependencies"]["hash"]


@pytest.mark.usefixtures("elan", "bounded")
@needs_lean
def test_a_fetch_from_a_repository_served_as_plain_files_is_stopped_and_says_why(tmp_path: Path) -> None:
    """Git fetches from inside its own fetches without end there, until the person has no process left: loom stops the whole group within moments, names the address, and leaves nothing running."""
    dep, quilt = tmp_path / "dep", tmp_path / "q"
    _project(dep, "dep", "Dep", "def Dep.one : Nat := 1\n")
    subprocess.run(["git", "init", "-q", str(dep)], check=True)
    rev = _commit(dep, "one")
    _publish(dep, tmp_path / "srv/dep.git")
    with _serving(_Files, tmp_path / "srv") as (url, asked):
        _project(quilt / "lean", "small", "Small", "import Dep\n", [{"name": "dep", "git": f"{url}/dep.git", "rev": rev}])  # fmt: skip
        with pytest.raises(lean.Refused, match=f"{url}/dep.git serves its repository as plain files"):
            lean.fetch(quilt)
        assert sum("info/refs" in a for a in asked) < SPARE / 3, "it ran until it had no process left, or near it"
        left = subprocess.run(["ps", "-axo", "command="], capture_output=True, text=True, check=True).stdout
        assert url not in left


@needs_lean
def test_the_lean_fence_shuts_the_network_but_for_a_fetch(tmp_path: Path) -> None:
    """A program the Lean profile runs cannot connect to a server on this machine, and the same program in a fetch can: the network rule alone, apart from what else a fetch needs to read."""
    python = Path(fence.devdir()) / "usr/bin/python3"
    if not python.is_file():
        pytest.skip("the developer tools hold no python3 to reach the network with")
    with socket.create_server(("127.0.0.1", 0)) as listener:
        connect = f"import socket; socket.create_connection(('127.0.0.1', {listener.getsockname()[1]}), timeout=5)"
        for fetch in (None, tmp_path / "cache"):
            argv = fence.lean([str(python), "-I", "-c", connect], project=tmp_path, packages=tmp_path, toolchain=tmp_path, run=tmp_path, probe=tmp_path, fetch=fetch)  # fmt: skip
            done = subprocess.run(argv, capture_output=True, text=True, timeout=60)
            assert (done.returncode == 0) is (fetch is not None), done.stderr
            if fetch is None:
                assert "Operation not permitted" in done.stderr
