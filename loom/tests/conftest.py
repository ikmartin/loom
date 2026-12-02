"""Shared fixtures: the fake TeX shim on PATH, an isolated environment for every test, and the guard that nothing under ~/notes is ever touched.

Tests marked `tex` get the real TeX distribution instead of the shim (and are skipped when none is installed); either way HOME and every TEXMF tree point at empty temporary directories so a test can only read what it created.
"""

from __future__ import annotations

import os
import shutil
import socket
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[1]
SHIM = REPO / "tests" / "fake_latex" / "fake_tex.py"
TOOLS = [
    "latexmk",
    "pdflatex",
    "latex",
    "lualatex",
    "xelatex",
    "dvisvgm",
    "bibtex",
    "biber",
    "pdftotext",
    "pdfinfo",
    "kpsewhich",
    "pdftocairo",
    "make4ht",
    "extractbb",
    "gs",
]


def _real_bin(tool: str) -> Path | None:
    found = shutil.which(tool)
    return Path(found).parent if found else None


REAL_TEX_BIN = _real_bin("latexmk")
#: elan's home on this machine, read before a test's HOME is replaced, which the Lean tier keeps so it finds the toolchain loom pins.
REAL_ELAN = Path(os.environ.get("ELAN_HOME") or Path.home() / ".elan")
REAL_POPPLER_BIN = _real_bin("pdftotext")
NOTES = Path.home() / "notes"


#: What a tier reads to decide whether to run: the paper tier's sources, permission to use the network, permission to call a hosted model through the real client, and the Lake project with Mathlib's build the Lean tier clones.
TIER_GATES = ("LOOM_PAPER_FIXTURES", "LOOM_NETWORK", "LOOM_CLIENT_TESTS", "LOOM_LEAN_MATHLIB")


def leaking(environ: dict[str, str] | os._Environ[str]) -> list[str]:
    """The LOOM_* variables a shell carries into the suite -- a session, a quilt, a fixed clock -- which isolation clears; the tier gates are the harness's, not loom's."""
    return [v for v in environ if v.startswith("LOOM_") and v not in TIER_GATES]


@pytest.fixture(scope="session")
def fake_bin(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A directory holding the shim under every tool name, with the shebang pinned to this interpreter."""
    d = tmp_path_factory.mktemp("fakebin")
    body = SHIM.read_text(encoding="utf-8").split("\n", 1)[1]
    for tool in TOOLS:
        target = d / tool
        target.write_text(f"#!{sys.executable}\n{body}", encoding="utf-8")
        target.chmod(0o755)
    return d


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Keep the tests of one module that share its `once` fixture on one xdist worker under `--dist loadgroup`, so the module's expensive quilt is built once rather than once per worker."""
    for item in items:
        if "once" in getattr(item, "fixturenames", ()):
            item.add_marker(pytest.mark.xdist_group(f"once:{item.nodeid.split('::')[0]}"))


def _loopback_only(connect: Any) -> Any:
    """`socket.connect` refusing every address but this machine's, so a test not marked `network` that reaches the internet fails rather than passing slowly; in-process only, not in a subprocess."""

    def guarded(sock: socket.socket, address: Any) -> Any:
        host = address[0] if isinstance(address, tuple) else None
        if host is not None and host not in ("127.0.0.1", "::1", "localhost"):
            raise OSError(f"test tried to reach {address}; mark it network")
        return connect(sock, address)

    return guarded


@pytest.fixture(scope="session", autouse=True)
def templates(tmp_path_factory: pytest.TempPathFactory) -> None:
    """The worker's `helpers.templated` store; only a directory factory here, since anything built now would escape `isolated_env`."""
    from tests import helpers

    helpers.TEMPLATES = helpers.Once(tmp_path_factory)


@pytest.fixture(scope="session")
def par_cache(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Where the worker's `biber` unpacks itself: its own, not the one shared under the temp directory, which two workers unpacking at once can leave corrupt, after which every biblatex compile on the machine fails with no message."""
    return tmp_path_factory.mktemp("par")


@pytest.fixture(autouse=True)
def isolated_env(request: pytest.FixtureRequest, tmp_path: Path, fake_bin: Path, par_cache: Path) -> Iterator[Path]:
    """Isolate PATH, HOME, XDG_CONFIG_HOME, XDG_DATA_HOME, every TeX tree, elan's home, every LOOM_* variable but the tier gates and every agent marker; yield the temporary HOME. `tex` puts the real TeX first on PATH, `poppler` the real pdftotext, `lean` keeps the real elan's home, and each skips when what it needs is absent.

    The isolation is a `MonkeyPatch` of its own, undone after the test's: a test's `monkeypatch.undo()` takes back only what the test patched, so no test ever runs on in the shell's own HOME or with the markers of an agent that runs the suite.
    """
    monkeypatch = pytest.MonkeyPatch()
    assert not str(tmp_path.resolve()).startswith(str(NOTES)), "tests must never run under ~/notes"
    home = tmp_path / "home"
    (home / ".config").mkdir(parents=True)
    texmf = tmp_path / "texmf-empty"
    texmf.mkdir()
    if request.node.get_closest_marker("tex"):
        if REAL_TEX_BIN is None:
            pytest.skip("TeX tier: no latexmk on PATH")
        parts = [str(REAL_TEX_BIN)]
        if REAL_POPPLER_BIN is not None:
            parts.append(str(REAL_POPPLER_BIN))
        parts += ["/usr/bin", "/bin"]
        monkeypatch.setenv("PAR_GLOBAL_TEMP", str(par_cache))
    elif request.node.get_closest_marker("poppler"):
        # page text and word boxes from the real poppler; everything TeX is still the shim
        if REAL_POPPLER_BIN is None:
            pytest.skip("poppler: no pdftotext on PATH")
        parts = [str(REAL_POPPLER_BIN), str(fake_bin), "/usr/bin", "/bin"]
    else:
        parts = [str(fake_bin), "/usr/bin", "/bin"]
    monkeypatch.setenv("PATH", ":".join(parts))
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    # the machine's place (`loom.machine.data_dir`), where a server keeps its write token, under the temporary HOME on every system
    monkeypatch.setenv("XDG_DATA_HOME", str(home / ".local" / "share"))
    for var in ("TEXMFHOME", "TEXMFLOCAL", "TEXMFVAR", "TEXMFCONFIG"):
        monkeypatch.setenv(var, str(texmf))
    for var in ("TEXINPUTS", "BIBINPUTS", "BSTINPUTS", "FAKE_TEX_FAIL"):
        monkeypatch.delenv(var, raising=False)
    for var in leaking(os.environ):
        monkeypatch.delenv(var)
    # an agent running the suite must not make loom refuse the author's verbs in every test that uses them
    from loom.identity import AGENT_MARKERS

    for var in AGENT_MARKERS:
        monkeypatch.delenv(var, raising=False)
    # a command slow enough to show progress depends on how busy the machine is, and a test reads what the command said; the `progress` fixture lets it through
    monkeypatch.setenv("LOOM_PROGRESS", "off")
    if not request.node.get_closest_marker("tex"):
        # the shim TeX is a Python script in the test's temporary folder, which the fence lets no compile read; the TeX tier, with real TeX, runs fenced
        monkeypatch.setenv("LOOM_FENCE", "off")
    monkeypatch.setenv("FAKE_TEX_LOG", str(tmp_path / "fake-tex.log"))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(home / ".gitconfig-none"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    # the Overleaf mirror's credential helper: a file in the test's own folder stands in for the macOS Keychain, which no test reaches
    monkeypatch.setattr("loom.overleaf.HELPER", f"store --file={tmp_path / 'keychain-stand-in'}")
    # Overleaf's git stands in as a folder of bare repositories, one a project id, which a test's server may serve instead
    monkeypatch.setattr("loom.overleaf.BASE", str(tmp_path / "overleaf-projects"))
    monkeypatch.setattr("loom.overleaf.PROTOCOLS", ("https", "http", "file"))
    # the dialog that confirms a new-note command is never raised on the machine running the suite: unanswered, it is Cancel, and a test that needs Set says so
    monkeypatch.setattr("loom.notes.confirm", lambda command, quilt: False)
    if request.node.get_closest_marker("lean"):
        from loom.formal.install import TOOLCHAIN

        if not (REAL_ELAN / "toolchains" / TOOLCHAIN.replace(":", "---").replace("/", "--") / "bin" / "lake").is_file():
            pytest.skip(f"Lean tier: {TOOLCHAIN} is not installed under {REAL_ELAN}")
        monkeypatch.setenv("ELAN_HOME", str(REAL_ELAN))
    else:
        monkeypatch.delenv("ELAN_HOME", raising=False)
    if not request.node.get_closest_marker("network"):
        monkeypatch.setattr(socket.socket, "connect", _loopback_only(socket.socket.connect))
    # a fresh shim's first run waits on macOS for the system's check of a new executable, which a parallel suite can make longer than doctor's timeout; the hang test sets its own
    monkeypatch.setattr("loom.doctor.PROBE_TIMEOUT", 120.0)
    # what kpsewhich answered belongs to the PATH it was asked on, which differs by tier
    from loom.scan import expand

    expand._FOUND.clear()
    expand._MISSING.clear()
    try:
        yield home
    finally:
        monkeypatch.undo()


@pytest.fixture
def home(isolated_env: Path) -> Path:
    return isolated_env


@pytest.fixture
def accepting() -> Iterator[int]:
    """A loopback port that accepts connections, as a running server's does, for a test in which this process stands in for `loom serve`."""
    with socket.create_server(("127.0.0.1", 0)) as s:
        yield s.getsockname()[1]


@pytest.fixture
def progress(isolated_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Let loom's progress lines through, for a test of them; every other test runs with them off."""
    monkeypatch.delenv("LOOM_PROGRESS")
