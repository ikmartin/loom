"""Every test runs with HOME, the XDG folders and the TeX trees in its own temporary directory, so none reads or writes the person's own and no TeX compile passes because of a file elsewhere on the machine; and with no agent marker set, whatever ran the tests, so a test that wants one sets it."""

from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from loom import quiltfile, tex
from loom.cli import AGENT_MARKERS
from loom.serve import Session, shown

# On a Mac /usr/bin/git is Apple's xcrun, which writes its cache of some 100 MB again for each new HOME a test makes, so the folder of the git it stands for, which holds no other tool, goes first on the PATH.
if sys.platform == "darwin" and shutil.which("git") == "/usr/bin/git":
    with contextlib.suppress(OSError):
        if git := subprocess.run(["git", "--exec-path"], capture_output=True, text=True).stdout.strip():
            os.environ["PATH"] = f"{git}{os.pathsep}{os.environ['PATH']}"

#: For a test that runs latexmk: skipped where the machine has none, as on CI.
needs_tex = pytest.mark.skipif(shutil.which("latexmk") is None, reason="no latexmk on PATH")


@pytest.fixture(autouse=True)
def isolated_home(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty HOME, with XDG_CONFIG_HOME, XDG_DATA_HOME, XDG_STATE_HOME and XDG_CACHE_HOME inside it, empty TEXMFHOME, TEXMFLOCAL, TEXMFVAR and TEXMFCONFIG, no TEXINPUTS or its kin, and no agent marker."""
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("HOME", str(home))
    for name, sub in (("CONFIG", ".config"), ("DATA", ".local/share"), ("STATE", ".local/state"), ("CACHE", ".cache")):
        monkeypatch.setenv(f"XDG_{name}_HOME", str(home / sub))
    trees = tmp_path_factory.mktemp("texmf")
    for name in ("TEXMFHOME", "TEXMFLOCAL", "TEXMFVAR", "TEXMFCONFIG"):
        (trees / name).mkdir()
        monkeypatch.setenv(name, str(trees / name))
    for name in os.environ:
        if name.endswith("INPUTS") or name in AGENT_MARKERS:
            monkeypatch.delenv(name)
    return home


def stands(quilt: Path, document: str, out: Path) -> None:
    """Say of the compile a test wrote by hand in `out` that it is of the document as it stands, as `tex.Build.compile` says of its own, so that no command compiles it again."""
    (out / tex.ENGINE).write_text(quiltfile.engine(quilt, document))
    (out / tex.MADE).write_text(json.dumps(tex.Build(quilt, document).files()))


def serving(build: Any, *documents: str, **how: Any) -> Session:
    """A session whose every document is built by `build`, a stand-in's, with `documents`, by default its own, open in one viewer and the last of them on screen."""
    session = Session(build.quilt, make=lambda document: build, **how)
    opened = documents or (build.document,)
    session.attend("viewer", opened, opened[-1:], 1)
    return session


def drawn(session: Session, document: str = "main.tex") -> dict[str, Any]:
    """A document's records as the viewer draws them (`serve.shown`)."""
    return shown(session, session.named(document))


def unplaced(html: str | None) -> str:
    """A rendered page without where its words stand in the file (`loom.places`): no `data-at`, and no span that is there to carry one."""
    out: list[str] = []
    spans: list[bool] = []
    for part in re.split(r"(<[^>]*>)", html or ""):
        if part.startswith("<span"):
            spans.append(bool(re.fullmatch(r'<span data-at="[^"]*">', part)))
            part = "" if spans[-1] else part
        elif part == "</span>" and spans.pop():
            part = ""
        out.append(re.sub(r' data-at="[^"]*"', "", part))
    return "".join(out)
